"""Deleting an account (SPEC.md 14.7; decision 0096; contract
`dev plans/contracts/k2-lifecycle.md`).

**`POST /api/auth/account/delete`**, no body, with step-up and a confirmed
address: a module finds data by address, so an unconfirmed one could be
someone else's, whose data a deletion would erase (Codex on #239). The site's
last active owner is refused, 409 `auth.last_owner`; an owner's request locks
`owner`'s role row before counting the others, as `roles` does before it
removes an owner, so two owners asking at once take turns (CodeRabbit on
#239). Then, under the account's lock, in one transaction: `deleting`, due in
14 days; every session ended, this one too; the live sign-in codes, links,
reset link, second-factor challenges and email-change link voided, while the
undo links stay (decision 0030); the audit entry and a mail. It answers 202
with the date and clears the session cookie.

**Signing in cancels it** (`routes.open_session`, any way in, after the
second factor where there is one), with its audit entry and a mail. A reset
signs nobody in, so it cancels nothing.

**`kernel.delete_accounts`**, hourly, takes each due account in a transaction
of its own, locked with `skip_locked` as `kernel.remove_unverified` does: an
account a request holds waits for the next hour. It checks again that the
account is due, then runs every module's `delete_user_data` (hook 7), on or
off, and the kernel's own erasure (the account's copies, `exports.forget`,
and its words in moderation, `moderation.forget`), mails the address, deletes
the row (its sessions, tokens, factors, identities and roles go by cascade,
other keys are set to NULL), records `auth.user.deleted` under its id alone
and emits `auth.user.deleted`. An address that isn't confirmed by then (an
email change's undo can put one back) erases nothing held under it: the
hooks get `privacy.by_account`, so the account's own rows go by its id and a
guest's stay, and no mail goes to an address that may not be theirs. Anything
that raises rolls that account back alone: it's logged by its id and the
module's, never the address, and waits for the next hour.

**Races** are settled by the account's row lock: a sign-in, a step-up or any
request that waited on it while the job deleted the row finds no row, and
answers as for an unknown account or 401, never a 500.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import ColumnElement, delete, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from kernel import clock, events, jobs, moderation, privacy, revisions
from kernel.answers import Answer, When, answer
from kernel.auth import accounts, audit, exports, mails, roles, sessions, tokens
from kernel.auth.dependencies import require_recent_auth, signed_in, supersede
from kernel.auth.models import Role, Token, User, UserRole
from kernel.auth.permissions import OWNER
from kernel.auth.sessions import Resumed
from kernel.db import get_db
from kernel.errors import Problem

log = logging.getLogger(__name__)

router = APIRouter()

#: How long a person has to change their mind: signing in cancels the deletion.
GRACE = timedelta(days=14)
#: Accounts taken by one pass of the job before it looks again.
BATCH = 100
#: The audit entry each deletion leaves, by the kernel, under the account's id alone.
ACTION = "auth.user.deleted"
#: Every live way in the request ends besides sessions: what was sent or opened before it.
_ENDED = ("sign_in_code", "magic_link", "reset_password", "second_factor")

_stepped_up = require_recent_auth()


def _unconfirmed() -> Problem:
    return Problem(
        "auth.email_unverified",
        403,
        "Confirm your email address first: deleting your account erases what the site "
        "keeps under it.",
    )


async def _confirmed(user: User = Depends(_stepped_up)) -> None:
    """403 `auth.email_unverified` until the address is confirmed."""
    if user.email_verified_at is None:
        raise _unconfirmed()


class DeletionScheduled(Answer):
    """The account goes at `at`, unless it signs in before then."""

    status: Literal["deletion_scheduled"]
    at: When


@router.post(
    "/account/delete",
    status_code=202,
    response_model=DeletionScheduled,
    dependencies=[Depends(_stepped_up), Depends(_confirmed)],
)
async def ask_for_deletion(
    request: Request,
    user: User = Depends(_stepped_up),
    resumed: Resumed = Depends(signed_in),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Deletes the account in 14 days: every device is signed out now, and
    signing in before then keeps it."""
    user = await accounts.held(db, user.id, resumed.session.id)
    if user.email_verified_at is None:  # an email change's undo, since the check above
        await db.rollback()
        raise _unconfirmed()
    if await db.scalar(
        select(exists().where(UserRole.user_id == user.id, UserRole.role_id == OWNER))
    ):
        # `owner`'s row before counting: two owners asking at once take turns.
        await db.execute(select(Role.id).where(Role.id == OWNER).with_for_update())
        if not await roles._others_active_owners(db, user.id):
            await db.rollback()
            raise Problem(
                "auth.last_owner",
                409,
                "The site's last owner can't delete their account: make someone else an "
                "owner first.",
            )
    now = clock.now()
    due = now + GRACE
    user.status, user.deletion_due_at = "deleting", due
    await sessions.end_all(db, user)
    await tokens.void(db, user.id, _ENDED)
    # A pending email change too; its undo link, and any other, stays.
    await db.execute(
        update(Token)
        .where(
            Token.user_id == user.id,
            Token.purpose == "email_change",
            Token.data["kind"].astext == "confirm",
            Token.used_at.is_(None),
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    audit.record(
        db,
        request,
        "auth.deletion_scheduled",
        "success",
        actor=user.id,
        subject=user.id,
        details={"at": due.isoformat()},
    )
    await mails.queue(db, user.email, scheduled_mail(due))
    await db.commit()
    response = answer(
        DeletionScheduled,
        {"status": "deletion_scheduled", "at": due.isoformat()},
        status_code=202,
    )
    supersede(request)  # a replaced token must not set the cookie again
    sessions.clear_session_cookie(response)
    return response


def scheduled_mail(at: datetime) -> mails.Mail:
    """The mail the request sends: the date, and how to keep the account."""
    return mails.rendered("kernel.deletion_scheduled", when=mails.when(at))


def deleted_mail() -> mails.Mail:
    """The last mail, once the account is gone."""
    return mails.rendered("kernel.account_deleted", days=GRACE.days)


# --- the job -------------------------------------------------------------------------------


def _due(now: datetime) -> list[ColumnElement[bool]]:
    return [User.status == "deleting", User.deletion_due_at <= now]


async def _delete_due(ctx: jobs.Context) -> None:
    """Every due account, each on its own; one taken in this run isn't taken again."""
    tried: set[uuid.UUID] = set()
    while True:
        async with ctx.sessions() as db:
            found = select(User.id).where(*_due(clock.now()))
            if tried:
                found = found.where(User.id.not_in(tried))
            ids = list(
                await db.scalars(
                    found.order_by(User.deletion_due_at)
                    .limit(BATCH)
                    .with_for_update(skip_locked=True)
                )
            )
            await db.rollback()
        for user_id in ids:
            tried.add(user_id)
            await _delete_one(ctx, user_id)
        if len(ids) < BATCH:
            return


async def erase_account(db: AsyncSession, user: User, *, again: bool = False) -> list[uuid.UUID]:
    """The account whose row the caller holds, and everything the site keeps
    about it, gone in the caller's transaction, with its audit entry and its
    event. Answers its export files, for `exports.drop_files` once the caller
    commits. `again` is a restored database's (`kernel.recovery`): the person
    was told when it happened, so no second mail, and the entry says so.
    Raises `privacy.EraseFailed` for a module's part, or whatever the kernel's
    own raised: the caller rolls back."""
    # Plain values: the caller's rollback expires the row (decision 0021's order).
    user_id, email, confirmed = user.id, user.email, user.email_verified_at is not None
    subject = privacy.Subject(user_id, email) if confirmed else privacy.by_account(user_id)
    await privacy.erase(db, subject)
    ready = await exports.forget(db, user_id)
    await moderation.forget(db, user_id)
    # After the modules' own part: what they had in the trash, a module can't find.
    await revisions.forget_person(db, user_id)
    if confirmed:
        # Invites sent to the address: it was theirs (decision 0099).
        await db.execute(
            delete(Token).where(
                Token.purpose == "invite",
                Token.email_normal == accounts.normal_email(email),
            )
        )
        if not again:
            await mails.queue(db, email, deleted_mail())
    await db.execute(delete(User).where(User.id == user_id))
    details: dict[str, str | bool] = {"by": "address" if confirmed else "account"}
    if again:
        details["again"] = True
    audit.record_by_kernel(db, ACTION, "success", subject=user_id, details=details)
    await events.emit(db, "auth.user.deleted", events.UserDeleted(user_id=user_id))
    return ready


async def _delete_one(ctx: jobs.Context, user_id: uuid.UUID) -> None:
    """One account, in a transaction of its own; it waits for the next hour
    if a request holds it or anything raises."""
    ready: list[uuid.UUID] = []
    async with ctx.sessions() as db:
        user = await db.scalar(
            select(User)
            .where(User.id == user_id, *_due(clock.now()))
            .with_for_update(skip_locked=True)
        )
        if user is None:  # cancelled meanwhile, or held by a request
            await db.rollback()
            return
        try:
            ready = await erase_account(db, user)
            await db.commit()
        except privacy.EraseFailed as failed:
            await db.rollback()
            log.error(
                "Account %s waits for the next hour: %s's delete_user_data raised %s.",
                user_id,
                failed.module,
                type(failed.__cause__).__name__,
            )
            return
        except Exception as error:  # the kernel's own part; never the address in the log
            await db.rollback()
            log.error(
                "Account %s waits for the next hour: deleting it raised %s.",
                user_id,
                type(error).__name__,
            )
            return
    await exports.drop_files(ready)


DELETE = jobs.scheduled("41 * * * *", "kernel.delete_accounts", timeout=900)(_delete_due)
