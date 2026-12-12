"""Invites (SPEC.md 14.7; docs/contracts/auth-api.md; contract
`dev plans/contracts/k2-invites-and-keys.md`, part A; decision 0099).

Staff give an address a role before it has an account: the site mails a
single-use link that lasts 7 days, and whoever opens it picks a password and
has a confirmed account with that role, whatever the sign-up mode is.

**Who may send one.** Whoever may give the role in People (`roles.why_not_grant`,
decision 0013), holding `auth.role.assign` to give it and `auth.user.manage`,
since a refusal says whether an address has an account. `owner` is never
invited. Resending and revoking follow the same rule.

**An invite is worth what its sender could do now.** Reading and accepting
judge the sender again: active, with a second factor, both permissions and
the role within their own. A suspension voids a sender's invites for good,
and so does deleting the role; the sender's deletion takes the rows along.

**The link travels only by the site's mail** (the owner, 2026-12-12), so
opening it proves the mailbox and the account starts confirmed. No answer, log
or audit entry ever holds the token, and a site that sends no mail refuses to
send instead of saying it did.

**An account already at the address** is refused with 409, except one that
never confirmed it: that one is claimed, as a reset claims one (decision
0022). Its password, name, sessions, live links and codes and unfinished
authenticator go, so nothing is left to whoever made it. One with anything
more to it (a role, a passkey, an authenticator, a provider, a suspension) is
left as it was.

**Rows.** An invite is an `auth_token` row: `user_id` the sender,
`email_normal` the address, `data` the address as typed and the role. One
waits per address (`uq_auth_token_live_invite`); a resend gives the row a new
hash, sender and 7 days, so its id stays. **Locks:** accounts in id order,
then the role, then the token, as `kernel.auth.roles` and every token route
take them.

`kernel.prune_invites` deletes each invite 30 days after its end: an invitee
may never have an account for the row to go with.
"""

from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from kernel import audit, clock, events, jobs
from kernel.access import public
from kernel.answers import Answer, Id, When, answer
from kernel.auth import accounts, mails, roles, sessions, tokens
from kernel.auth.dependencies import (
    current_user,
    has_second_factor,
    require_permission,
    require_recent_auth,
)
from kernel.auth.models import Identity, Role, Token, Totp, User, UserRole
from kernel.auth.passwords import Passwords, refusal, site_context
from kernel.auth.permissions import OWNER, roles_of
from kernel.auth.routes import forget_sign_in_failures
from kernel.config import KernelConfig
from kernel.db import get_db
from kernel.email import MAX_ADDRESS, Checked, LogMailer, is_address, queue_message
from kernel.errors import Problem
from kernel.ratelimit import RateLimiter, rate_limit, too_many

router = APIRouter()

PURPOSE = "invite"
#: What an invite is in the audit log, which never holds its address.
KIND = "auth.invite"
LIFETIME = timedelta(days=7)
#: How long an invite is kept once its 7 days are over.
KEEP = timedelta(days=30)
#: Invites deleted by one statement of the prune.
BATCH = 500
SENDS_PER_ACCOUNT = "20/1h"
MAILS_PER_ADDRESS = "3/15m"
TRIES_PER_IP = "10/1m"
_ACCOUNT_SCOPE = "auth.invite.account"
_ADDRESS_SCOPE = "auth.invite.address"
#: Seeing who has an account, then giving a role.
SENDS = frozenset({"auth.user.manage", "auth.role.assign"})
#: Tries at an accept that a sign-up of the same address keeps beating.
_TRIES = 3

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_CURSOR = re.compile(r"([0-9]{1,19})\.([0-9a-f]{32})")

#: First, so someone without them is refused before being asked to confirm it's them.
_HOLDS = [Depends(require_permission(key)) for key in sorted(SENDS)]
_SENDER = [*_HOLDS, Depends(require_recent_auth())]

InviteId = Annotated[uuid.UUID, Path(alias="id")]


class NewInvite(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    email: str = Field(max_length=MAX_ADDRESS + 64)
    role: str = Field(max_length=64)

    @field_validator("email")
    @classmethod
    def _one_address(cls, value: str) -> str:
        value = value.strip()
        if not is_address(value):
            raise ValueError("Enter one email address, like name@example.com.")
        return value


class InviteLink(BaseModel):
    model_config = ConfigDict(strict=True)

    token: str = Field(max_length=128)


class AcceptInvite(InviteLink):
    password: str = Field(max_length=1024)


class Inviter(Answer):
    id: Id
    name: str | None


class InviteView(Answer):
    """An invite as staff see it. `ended` when its 7 days are over, or its
    sender could no longer send it: resending it starts it again."""

    id: Id
    email: str
    role: str
    invited_by: Inviter
    sent_at: When
    ends_at: When
    status: Literal["waiting", "ended"]


class Invites(Answer):
    items: list[InviteView]
    next_cursor: str | None


class InviteOffer(Answer):
    """What the link offers whoever opened it."""

    email: str
    role: str
    role_name: str
    ends_at: When


class InviteAccepted(Answer):
    status: Literal["invite_accepted"]


def _view(invite: Token, sender: User, *, waiting: bool) -> dict[str, Any]:
    return {
        "id": str(invite.id),
        "email": str(invite.data["email"]),
        "role": str(invite.data["role"]),
        "invited_by": {"id": str(sender.id), "name": sender.display_name or None},
        "sent_at": invite.created_at.isoformat(),
        "ends_at": invite.expires_at.isoformat(),
        "status": "waiting" if waiting else "ended",
    }


# --- who may send ---------------------------------------------------------------------


async def _could_send(db: AsyncSession, request: Request, sender: User, role: str) -> bool:
    """Whether the sender could send an invite to this role now."""
    if sender.status != "active" or not await has_second_factor(db, sender.id):
        return False
    held, owner = await roles.held(db, request, sender.id)
    if not owner and not held >= SENDS:
        return False
    return await roles.why_not_grant(db, request, sender.id, [role], []) is None


async def _sending(db: AsyncSession, request: Request, actor: User, role: str) -> User:
    """Locks the sender and the role, and refuses a role they can't invite
    to. Locked, a suspension being written is waited for, so it can't miss
    an invite written beside it, and what they hold is asked again."""
    sender: User | None = await db.scalar(
        select(User)
        .where(User.id == actor.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if sender is None or sender.status != "active":
        await db.rollback()
        raise Problem("auth.account_not_active", 409, "Your account is no longer active.")
    if not await _role_held(db, role):
        await db.rollback()
        raise Problem(
            "auth.role_unknown",
            422,
            "There's no such role.",
            errors={"role": [f"No role is called {role}."]},
        )
    if role == OWNER:
        await db.rollback()
        raise Problem(
            "auth.invite_not_owner",
            422,
            "An owner is never made by invite: invite them to another role, then make them an "
            "owner in People.",
            errors={"role": ["Choose another role."]},
        )
    await _yours(db, request, sender.id, role)
    if not await _could_send(db, request, sender, role):  # not since the route's own checks
        await db.rollback()
        raise Problem("kernel.forbidden", 403, "You don't have permission to do that.")
    return sender


async def _yours(db: AsyncSession, request: Request, sender: uuid.UUID, role: str) -> None:
    if await roles.why_not_grant(db, request, sender, [role], []) is not None:
        await db.rollback()
        raise Problem(
            "auth.role_not_yours",
            403,
            "You can invite someone only to a role whose permissions you all hold.",
        )


async def _role_held(db: AsyncSession, role: str, *, as_it_is: bool = False) -> bool:
    """Whether the role exists, kept from being deleted until the commit, and
    from being changed too when it's wanted `as_it_is`."""
    found = select(Role.id).where(Role.id == role)
    return await db.scalar(found.with_for_update(read=True, key_share=not as_it_is)) is not None


async def _claimable(db: AsyncSession, user: User) -> bool:
    """Whether the account never proved its address and has nothing more to it."""
    if user.status != "active" or user.email_verified_at is not None:
        return False
    if await roles_of(db, user.id) - {roles.MEMBER} or await has_second_factor(db, user.id):
        return False
    return not await db.scalar(select(exists().where(Identity.user_id == user.id)))


def _has_account() -> Problem:
    return Problem(
        "auth.invite_has_account",
        409,
        "This address already has an account. Staff can give it the role in People.",
    )


async def _no_account(db: AsyncSession, normal: str) -> None:
    """Refuses an address with an account, unless accepting would claim it."""
    there = await accounts.by_email(db, normal)
    if there is not None and not await _claimable(db, there):
        await db.rollback()
        raise _has_account()


async def _count(db: AsyncSession, request: Request, sender: uuid.UUID, normal: str) -> None:
    """503 when the site sends no mail, then 429 past either limit, a refusal
    counting toward neither. Called once nothing else can refuse the send."""
    mailer = request.app.state.mailer
    inner = mailer.inner if isinstance(mailer, Checked) else mailer
    if isinstance(inner, LogMailer) and not request.app.state.config.debug:
        await db.rollback()
        raise Problem(
            "kernel.mail_off",
            503,
            "This site can't send mail yet, so the invite would never arrive. Set up mail first.",
        )
    limiter = cast(RateLimiter, request.app.state.limiter)
    account = (SENDS_PER_ACCOUNT, _ACCOUNT_SCOPE, str(sender))
    address = (MAILS_PER_ADDRESS, _ADDRESS_SCOPE, normal)
    # The sender's row is locked, so their own count can't fill up between
    # being looked at here and counted below.
    spent = account if await limiter.used_up(*account) else None
    if spent is None and not await limiter.hit(*address):
        spent = address
    if spent is not None:
        await db.rollback()
        raise too_many(await limiter.wait_seconds(*spent))
    await limiter.hit(*account)


async def _mail(
    db: AsyncSession, config: KernelConfig, to: str, sender: User, role: str, token: str
) -> None:
    name = await db.scalar(select(Role.name).where(Role.id == role))
    message = invite_mail(config, token, role=name or role, sender=sender.display_name)
    await queue_message(db, to, *message)


def invite_mail(config: KernelConfig, token: str, *, role: str, sender: str | None) -> mails.Mail:
    """The sender by name, or the site's team: never their address."""
    return mails.rendered(
        "kernel.invite",
        sender=sender or f"The team at {config.site_name}",
        role=role,
        link=f"{config.site_url.rstrip('/')}/auth/invite?token={token}",
        days=LIFETIME.days,
    )


# --- staff's routes ---------------------------------------------------------------------


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    found = _CURSOR.fullmatch(cursor)
    try:
        if found is None:
            raise ValueError(cursor)
        return _EPOCH + timedelta(microseconds=int(found[1])), uuid.UUID(hex=found[2])
    except (ValueError, OverflowError):
        raise Problem(
            "kernel.invalid_request",
            422,
            "Some of what was sent isn't valid.",
            errors={"cursor": ["Not a page of invites."]},
        ) from None


@router.get(
    "/admin/invites",
    dependencies=[Depends(require_permission("auth.user.manage"))],
    response_model=Invites,
)
async def list_invites(
    request: Request,
    db: AsyncSession = Depends(get_db),
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
) -> dict[str, Any]:
    """The invites waiting and those that ended unused in the last 30 days,
    the newest first."""
    now = clock.now()
    query = (
        select(Token, User)
        .join(User, User.id == Token.user_id)
        .where(
            Token.purpose == PURPOSE,
            Token.used_at.is_(None),
            Token.expires_at > now - KEEP,
        )
    )
    if cursor is not None:
        at, last = _after(cursor)
        query = query.where(
            or_(Token.created_at < at, (Token.created_at == at) & (Token.id < last))
        )
    found = (
        await db.execute(query.order_by(Token.created_at.desc(), Token.id.desc()).limit(limit + 1))
    ).all()
    page = found[:limit]
    could: dict[tuple[uuid.UUID, str], bool] = {}
    items = []
    for invite, sender in page:
        asked = (sender.id, str(invite.data["role"]))
        if asked not in could:
            could[asked] = await _could_send(db, request, sender, asked[1])
        items.append(_view(invite, sender, waiting=could[asked] and invite.expires_at > now))
    more = len(found) > limit
    return {"items": items, "next_cursor": _cursor_of(page[-1][0]) if more else None}


def _cursor_of(invite: Token) -> str:
    micros = (invite.created_at - _EPOCH) // timedelta(microseconds=1)
    return f"{micros}.{invite.id.hex}"


@router.post("/admin/invites", dependencies=_SENDER, status_code=201, response_model=InviteView)
async def send_invite(
    request: Request,
    body: NewInvite,
    actor: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Mails the address an invite to the role, in place of one that ended."""
    normal = accounts.normal_email(body.email)
    sender = await _sending(db, request, actor, body.role)
    # Locked before looking for an account, so an accept of it is either over,
    # and its account found, or finds the link gone.
    there = (
        await db.execute(
            select(Token, User)
            .join(User, User.id == Token.user_id)
            .where(Token.purpose == PURPOSE, Token.email_normal == normal, Token.used_at.is_(None))
            .with_for_update(of=Token)
        )
    ).first()
    await _no_account(db, normal)
    now = clock.now()
    if there is not None:
        if not await _ended(db, request, there[0], there[1], now):
            await db.rollback()
            raise _waiting()
        await db.execute(
            delete(Token)
            .where(Token.id == there[0].id)
            .execution_options(synchronize_session=False)
        )
    token = secrets.token_urlsafe(32)
    made = await db.scalar(
        insert(Token)
        .values(
            purpose=PURPOSE,
            token_hash=tokens.token_hash(PURPOSE, token),
            user_id=sender.id,
            email_normal=normal,
            data={"email": body.email, "role": body.role},
            created_at=now,
            expires_at=now + LIFETIME,
        )
        .on_conflict_do_nothing()  # another send to this address, a moment ago
        .returning(Token)
    )
    if made is None:
        await db.rollback()
        raise _waiting()
    await _count(db, request, sender.id, normal)
    audit.record(
        db,
        "auth.invite.sent",
        actor=sender.id,
        target=(KIND, made.id),
        details={"role": body.role},
        request=request,
    )
    await _mail(db, request.app.state.config, body.email, sender, body.role, token)
    view = _view(made, sender, waiting=True)
    await db.commit()
    return answer(InviteView, view, status_code=201)


async def _ended(
    db: AsyncSession, request: Request, invite: Token, sender: User, now: datetime
) -> bool:
    """Whether an unused invite is over, by the list's own rule: its link works
    no more, so another may take its place."""
    return invite.expires_at <= now or not await _could_send(
        db, request, sender, str(invite.data["role"])
    )


def _waiting() -> Problem:
    return Problem(
        "auth.invite_waiting",
        409,
        "This address already has an invite waiting. Resend that one, or revoke it first.",
    )


async def _unused(db: AsyncSession, invite_id: uuid.UUID, *, lock: bool = False) -> Token:
    """The invite, unless it was accepted or revoked: 404."""
    query = select(Token).where(
        Token.id == invite_id, Token.purpose == PURPOSE, Token.used_at.is_(None)
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    found: Token | None = await db.scalar(query)
    if found is None:
        await db.rollback()
        raise Problem("auth.invite_not_found", 404, "There's no such invite waiting.")
    return found


@router.post("/admin/invites/{id}/resend", dependencies=_SENDER, response_model=InviteView)
async def resend_invite(
    request: Request,
    invite_id: InviteId,
    actor: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A new link for 7 days, on the word of whoever resends it. The old
    link stops working."""
    invite = await _unused(db, invite_id)
    role, normal = str(invite.data["role"]), str(invite.email_normal)
    sender = await _sending(db, request, actor, role)
    await _no_account(db, normal)
    invite = await _unused(db, invite_id, lock=True)  # after the accounts and the role
    await _count(db, request, sender.id, normal)
    token, now = secrets.token_urlsafe(32), clock.now()
    invite.token_hash = tokens.token_hash(PURPOSE, token)
    invite.user_id = sender.id
    invite.created_at, invite.expires_at = now, now + LIFETIME
    audit.record(
        db,
        "auth.invite.resent",
        actor=sender.id,
        target=(KIND, invite.id),
        details={"role": role},
        request=request,
    )
    await _mail(db, request.app.state.config, str(invite.data["email"]), sender, role, token)
    view = _view(invite, sender, waiting=True)
    await db.commit()
    return view


@router.delete("/admin/invites/{id}", dependencies=_HOLDS, status_code=204)
async def revoke_invite(
    request: Request,
    invite_id: InviteId,
    actor: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The link stops working. No step-up: it only takes away."""
    invite = await _unused(db, invite_id, lock=True)
    role = str(invite.data["role"])
    await _yours(db, request, actor.id, role)
    invite.used_at = clock.now()
    audit.record(
        db,
        "auth.invite.revoked",
        actor=actor.id,
        target=(KIND, invite.id),
        details={"role": role},
        request=request,
    )
    await db.commit()
    return Response(status_code=204)


# --- the invitee's routes -----------------------------------------------------------------


@dataclass(frozen=True)
class _Offer:
    """A live invite, as plain values: a rollback expires its row."""

    id: uuid.UUID
    sender: uuid.UUID
    email: str
    normal: str
    role: str
    role_name: str
    ends_at: datetime


def _invalid() -> Problem:
    return Problem("auth.token_invalid", 400, "This link has expired or has already been used.")


async def _offer(db: AsyncSession, request: Request, token: str) -> _Offer:
    """What the link offers, locking nothing; 400 when it offers nothing,
    the same answer whatever the reason."""
    owner = await tokens.owner_of(db, PURPOSE, token)
    row = None
    if owner is not None:
        row = (
            await db.execute(
                select(Token, User, Role)
                .join(User, User.id == Token.user_id)
                .join(Role, Role.id == Token.data["role"].astext)
                .where(
                    Token.purpose == PURPOSE,
                    Token.token_hash == tokens.token_hash(PURPOSE, token),
                    Token.used_at.is_(None),
                )
            )
        ).first()
    if row is None:
        await db.rollback()
        raise _invalid()
    invite, sender, role = row
    if not await _could_send(db, request, sender, role.id):
        await db.rollback()
        raise _invalid()
    return _Offer(
        id=invite.id,
        sender=sender.id,
        email=str(invite.data["email"]),
        normal=str(invite.email_normal),
        role=role.id,
        role_name=role.name,
        ends_at=invite.expires_at,
    )


@router.post(
    "/invites/read",
    response_model=InviteOffer,
    dependencies=[Depends(public), Depends(rate_limit(TRIES_PER_IP))],
)
async def read_invite(
    body: InviteLink, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """What the link offers: the address and the role. It changes nothing,
    and it's a POST so the token is in no URL the server logs."""
    offer = await _offer(db, request, body.token)
    return {
        "email": offer.email,
        "role": offer.role,
        "role_name": offer.role_name,
        "ends_at": offer.ends_at.isoformat(),
    }


@router.post(
    "/invites/accept",
    response_model=InviteAccepted,
    dependencies=[Depends(public), Depends(rate_limit(TRIES_PER_IP))],
)
async def accept_invite(
    body: AcceptInvite, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    """Makes the account with this password and the invite's role. It signs
    nobody in."""
    offer = await _offer(db, request, body.token)
    # No connection held through the lookup and the hash.
    await db.rollback()
    reason = await refusal(
        body.password,
        site_context(request.app.state.config, offer.email),
        lookup=request.app.state.breach_lookup,
    )
    if reason is not None:
        raise Problem("auth.password_rejected", 422, reason)
    hashed = await cast(Passwords, request.app.state.passwords).hash(body.password)
    for _ in range(_TRIES):
        if await _take(db, request, body.token, offer, hashed):
            break
    else:  # sign-ups and removals of the same address, over and over
        raise _has_account()
    await forget_sign_in_failures(cast(RateLimiter, request.app.state.limiter), offer.normal)
    return {"status": "invite_accepted"}


async def _take(db: AsyncSession, request: Request, token: str, offer: _Offer, hashed: str) -> bool:
    """The invite used and the account made or claimed, in one transaction,
    committed. False, having changed nothing, when someone signed up with the
    address since it was looked for: look again.

    The role comes before the accounts here, as a change to it takes them
    (`roles.change_role`): one being written is waited for, so what's judged
    is what's given, and the two can't deadlock when the sender holds it."""
    offered = await _role_held(db, offer.role, as_it_is=True)
    people = {
        person.id: person
        for person in await db.scalars(
            select(User)
            .where(or_(User.id == offer.sender, User.email_normal == offer.normal))
            .order_by(User.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    sender = people.pop(offer.sender, None)
    there = next(iter(people.values()), None)
    if sender is None or not offered or not await _could_send(db, request, sender, offer.role):
        await db.rollback()
        raise _invalid()
    # A resend changes the hash, so a token that redeems is still this sender's.
    if await tokens.redeem(db, PURPOSE, token) is None:
        await db.rollback()
        raise _invalid()
    if there is not None and not await _claimable(db, there):
        await db.rollback()
        raise _has_account()
    now = clock.now()
    if there is not None:
        user_id = there.id
        await _claim(db, there, offer, hashed)
    else:
        made: uuid.UUID | None = await db.scalar(
            insert(User)
            .values(
                email=offer.email,
                email_normal=offer.normal,
                password_hash=hashed,
                email_verified_at=now,
                email_set_at=now,
            )
            .on_conflict_do_nothing(index_elements=[User.email_normal])
            .returning(User.id)
        )
        if made is None:
            await db.rollback()
            return False
        user_id = made
        await events.emit(db, "auth.user.created", events.UserCreated(user_id=user_id))
    missing = {roles.MEMBER, offer.role} - await roles_of(db, user_id)
    db.add_all(
        [
            UserRole(user_id=user_id, role_id=role, granted_by_id=offer.sender)
            for role in sorted(missing)
        ]
    )
    await events.emit(
        db, "auth.user.verified", events.UserVerified(user_id=user_id, email=offer.email)
    )
    if offer.role != roles.MEMBER:
        await events.emit(
            db,
            "auth.user.role_changed",
            events.UserRoleChanged(user_id=user_id, added=[offer.role], removed=[]),
        )
    audit.record(
        db,
        "auth.invite.accepted",
        actor=user_id,
        target=(KIND, offer.id),
        subject=user_id,
        details={"role": offer.role, **({"claimed": True} if there is not None else {})},
        request=request,
    )
    await db.commit()
    return True


async def _claim(db: AsyncSession, user: User, offer: _Offer, hashed: str) -> None:
    """The unconfirmed account becomes the invitee's, with nothing left to
    whoever made it: every live token of any purpose goes, an email change's
    undo link too, since it would take the account to their own address."""
    user.email, user.password_hash, user.display_name = offer.email, hashed, None
    user.email_verified_at = clock.now()
    user.role_version += 1
    await sessions.end_all(db, user)
    await db.execute(
        update(Token)
        .where(Token.user_id == user.id, Token.used_at.is_(None))
        .values(used_at=clock.now())
        .execution_options(synchronize_session=False)
    )
    # An authenticator never confirmed (a confirmed one isn't claimable).
    await db.execute(delete(Totp).where(Totp.user_id == user.id))


# --- the job -----------------------------------------------------------------------------


async def _prune(ctx: jobs.Context) -> None:
    """Deletes every invite 30 days after its end, used or not, in batches."""
    gone = (Token.purpose == PURPOSE, Token.expires_at <= clock.now() - KEEP)
    while True:
        async with ctx.sessions() as db:
            doomed = select(Token.id).where(*gone).limit(BATCH)
            # `gone` again on the row itself: a resend may have just renewed it.
            result = await db.execute(delete(Token).where(Token.id.in_(doomed), *gone))
            await db.commit()
        if getattr(result, "rowcount", 0) < BATCH:
            return


PRUNE = jobs.scheduled("13 4 * * *", "kernel.prune_invites", timeout=900)(_prune)
