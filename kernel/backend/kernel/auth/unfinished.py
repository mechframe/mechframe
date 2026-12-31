"""Accounts whose setup isn't finished, for the admin's People page
(docs/contracts/auth-api.md, Staff).

- **`GET /admin/unfinished`** (`auth.user.manage`): what the page's two notices
  count. The staff without a second factor, whom the admin turns away (SPEC.md
  14.1: `auth.second_factor_required`), each with when they were last reminded
  and whether another may go (`due`); and how many people never confirmed their email, whom
  `GET /admin/users?unconfirmed=true` lists. Only active accounts count: a
  suspended one or one on its way out has nothing to finish.
- **`POST /admin/unfinished/remind`** (`auth.user.manage`): emails the people
  named, never "everyone", so whoever presses has seen who it goes to. Nothing
  else sends this email: no job, and no reading of the page.

**One reminder a day each.** The audit log is the record of who was reminded
and when, so the limit holds across processes and restarts, which a counter in
memory wouldn't. Each account is locked, in id order, before its last reminder
is read, so two people pressing at once send one email. Someone who has set a
factor up since, was reminded in the last day, or is no longer active staff is
passed over, and the answer says how many were emailed.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, ScalarSelect, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, clock
from kernel.auth import mails, unverified
from kernel.auth.answers import Reminded, Unfinished
from kernel.auth.dependencies import current_user, require_permission
from kernel.auth.models import AuditEvent, Passkey, Totp, User, UserRole
from kernel.db import get_db
from kernel.email import sends
from kernel.errors import Problem

router = APIRouter()

REMINDED = "auth.user.second_factor_reminded"
#: How long after one reminder a person can be sent another.
AGAIN = timedelta(days=1)
#: The people a notice names, and one press emails, at most.
MOST = 50

_READER = [Depends(require_permission("auth.user.manage"))]


def unconfirmed() -> list[ColumnElement[bool]]:
    """Active accounts whose address was never confirmed."""
    return [User.status == "active", User.email_verified_at.is_(None)]


def staff() -> ColumnElement[bool]:
    """Whoever holds a role other than `member`: the people the admin is for."""
    return (
        select(UserRole.role_id)
        .where(UserRole.user_id == User.id, UserRole.role_id != "member")
        .exists()
    )


def _without_a_factor() -> list[ColumnElement[bool]]:
    """Active staff with neither a passkey nor a confirmed authenticator app,
    as `dependencies.has_second_factor` asks."""
    app = select(Totp.user_id).where(Totp.user_id == User.id, Totp.confirmed_at.is_not(None))
    passkey = select(Passkey.id).where(Passkey.user_id == User.id)
    return [User.status == "active", staff(), ~app.exists(), ~passkey.exists()]


def _last_reminded() -> ScalarSelect[datetime]:
    return (
        select(func.max(AuditEvent.at))
        .where(AuditEvent.subject_id == User.id, AuditEvent.action == REMINDED)
        .correlate(User)
        .scalar_subquery()
    )


def _due(now: datetime) -> ColumnElement[bool]:
    last = _last_reminded()
    return or_(last.is_(None), last <= now - AGAIN)


@router.get("/admin/unfinished", dependencies=_READER, response_model=Unfinished)
async def read_unfinished(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Who the People page's notices are about: the staff to remind first, then
    those reminded in the last day, the newest account first."""
    lacking = _without_a_factor()
    staff = await db.scalar(select(func.count()).select_from(User).where(*lacking))
    due = _due(clock.now())
    named = await db.execute(
        select(User.id, User.email, User.display_name, _last_reminded(), due)
        .where(*lacking)
        .order_by(due.desc(), User.created_at.desc(), User.id.desc())
        .limit(MOST)
    )
    waiting = await db.scalar(select(func.count()).select_from(User).where(*unconfirmed()))
    return {
        "second_factor": {
            "count": staff or 0,
            "people": [
                {
                    "id": str(user_id),
                    "email": email,
                    "name": name or None,
                    "reminded_at": last.isoformat() if last is not None else None,
                    "due": can_go,
                }
                for user_id, email, name, last, can_go in named
            ],
        },
        "unconfirmed": {"count": waiting or 0, "removed_after_days": unverified.AGE.days},
    }


class Remind(BaseModel):
    """`{people: [ids]}`: the people the notice named, 1 to 50 of them."""

    model_config = ConfigDict(strict=True, extra="forbid")

    people: list[Annotated[uuid.UUID, Field(strict=False)]] = Field(min_length=1, max_length=50)


async def to_remind(
    db: AsyncSession, people: Collection[uuid.UUID], *, now: datetime
) -> list[User]:
    """Those of `people` a reminder may go to at `now`, their rows locked.

    Two statements on purpose: the second reads what the request holding the
    lock before this one wrote."""
    await db.execute(select(User.id).where(User.id.in_(people)).order_by(User.id).with_for_update())
    found = await db.scalars(
        select(User)
        .where(User.id.in_(people), *_without_a_factor(), _due(now))
        .order_by(User.id)
        .execution_options(populate_existing=True)
    )
    return list(found)


def _reminder() -> mails.Mail:
    return mails.rendered("kernel.second_factor_reminder")


@router.post("/admin/unfinished/remind", dependencies=_READER, response_model=Reminded)
async def remind(
    request: Request,
    body: Remind,
    actor: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Emails each person named who still needs a second factor and wasn't
    reminded in the last day."""
    if not sends(request.app.state.mailer) and not request.app.state.config.debug:
        raise Problem(
            "kernel.mail_off",
            503,
            "This site can't send mail yet, so the reminder would never arrive. "
            "Set up mail first.",
        )
    people = await to_remind(db, set(body.people), now=clock.now())
    for person in people:
        audit.record(
            db,
            REMINDED,
            actor=actor.id,
            target=("auth.user", person.id),
            subject=person.id,
            request=request,
        )
        await mails.queue(db, person.email, _reminder())
    await db.commit()
    return {"reminded": len(people)}
