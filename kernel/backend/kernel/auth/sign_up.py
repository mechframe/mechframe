"""Sign-up and email verification at /api/auth (SPEC.md 14.6, 14.7 and 14.10;
docs/contracts/auth-api.md; decision 0020).

**The site's mode** comes first: the settings section `kernel.auth`'s
`sign_up_mode`, whose default is `SIGN_UP_MODE` (the deploy's variable stands
until someone saves the setting; K4 contract change 19, decision 0020's
plan). Closed answers 403 `auth.sign_up_closed`, invite-only 403
`auth.invite_required`: an invite is accepted on its own page, in every mode
(`kernel.auth.invites`, decision 0099), never here. Public sign-up makes only
`member` accounts (14.1). `GET /sign-up` says the mode to anyone, so the page
draws no form the site would refuse (decision 0164).

**Nothing says whether an account exists.** The password is judged before the
address is looked at, and either way one Argon2 run is spent (a hash for a new
address, a check for one that has an account) and one audit row written. A new
address gets an unverified account and a link to `/auth/verify#token=…`. An
address that has an account gets a notice instead, at the address as the
account keeps it, and its account is left exactly as it was, its name too.
Both answer 202 `{"status": "check_email"}`, and the mail is queued with the
change (`mails.queue`), for the worker to send. Two sign-ups
for one new address at once make one account: the insert skips a taken
address, and the later one is sent the notice.

**Send it again** (decision 0104): for an address whose account isn't
confirmed yet, the account's own password gets a new link in place of the
notice, and the last link is voided. Within 60 seconds of the last one it
sends nothing. The answer is the same, so a guesser learns nothing: only the
mailbox sees which mail came.

**News** (decision 0104): `news` waits on the link's row, and is dropped where
no module hears `auth.news.requested`. Pressing that link emits the event,
since its own email said it would. Nothing else that confirms the address
does. A new link carries the wish over, and a form sent again gives its own.

**Limits:** 5 sign-ups per IP an hour (14.6). Past 3 sign-up mails to one
address in 15 minutes, a sign-up is answered the same and sends no notice and
no new link, so the form can't be used to flood someone's inbox. A new
account's first link counts toward the 3 but always goes out: there is only
one per account, and notices from sign-ups racing it mustn't crowd it out.

**Verifying** takes the link's token once, within 24 hours, and only while
the account still has the address it was sent to. It signs nobody in. It
locks the account before the link's row, as a resend does.

**A new link** (`POST /verify-email/resend`, decision 0023) goes to a
signed-in account whose address isn't verified yet, at the address it has
now, and voids the last one. It is limited as codes are: 3 per account in
15 minutes, and a request within 60 seconds of the last link (by
`kernel.clock`) answers the same and sends nothing. The account row is
locked while that is decided, so requests at once send one link. A
verified address answers 409 `auth.already_verified`: the account is the
caller's own, so there is nothing to hide.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, events
from kernel.access import public
from kernel.auth import accounts, audit, mails, tokens
from kernel.auth.answers import CheckEmail, SignUpMode, Verified
from kernel.auth.dependencies import current_user
from kernel.auth.models import Token, User, UserRole
from kernel.auth.names import MAX_SENT, clean_name
from kernel.auth.passwords import Passwords, refusal, site_context
from kernel.config import KernelConfig
from kernel.db import get_db
from kernel.email import MAX_ADDRESS, is_address
from kernel.errors import Problem
from kernel.ratelimit import RateLimiter, rate_limit, too_many
from kernel.settings import settings

log = logging.getLogger(__name__)

router = APIRouter()

SIGN_UPS_PER_IP = "5/1h"
SIGN_UP_MAILS = "3/15m"
VERIFY_LIFETIME_HOURS = 24
RESENDS_PER_ACCOUNT = "3/15m"
RESEND_WAIT = timedelta(seconds=60)
_MAIL_SCOPE = "auth.sign_up.mail"
_RESEND_SCOPE = "auth.verify_email.resend"
_VERIFY = "verify_email"
_MEMBER = "member"
#: Heard by the module that keeps the site's news list (decision 0104).
_NEWS_EVENT = "auth.news.requested"


class SignUp(BaseModel):
    model_config = ConfigDict(strict=True)

    email: str = Field(max_length=MAX_ADDRESS + 64)
    password: str = Field(max_length=1024)
    #: The name people see, by the Profile page's rules; none when empty or left out.
    name: str | None = Field(default=None, max_length=MAX_SENT)
    #: Whether they ticked "Send me news": kept on the link, acted on once it's pressed.
    news: bool = False

    @field_validator("name")
    @classmethod
    def _cleaned(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value)

    @field_validator("email")
    @classmethod
    def _one_address(cls, value: str) -> str:
        value = value.strip()
        if not is_address(value):
            raise ValueError("Enter one email address, like name@example.com.")
        return value


class VerifyEmail(BaseModel):
    model_config = ConfigDict(strict=True)

    token: str = Field(max_length=128)


#: The settings section that holds who may make an account.
SECTION = "kernel.auth"

Mode = Literal["open", "invite", "closed"]


def settings_model(default: Mode) -> type[BaseModel]:
    """The section `kernel.auth`'s model, its mode defaulting to the
    deploy's SIGN_UP_MODE, so a site keeps its variable until it saves."""

    class AuthSettings(BaseModel):
        """The settings section `kernel.auth`: who may make an account."""

        model_config = ConfigDict(extra="forbid")

        #: Open to anyone, by invitation only, or closed.
        sign_up_mode: Mode = default

    return AuthSettings


async def sign_up_mode(db: AsyncSession) -> Mode:
    """The site's sign-up mode as saved, else SIGN_UP_MODE."""
    found: Mode = cast(Any, await settings.for_module(db, SECTION)).sign_up_mode
    return found


@router.get("/sign-up", dependencies=[Depends(public)], response_model=SignUpMode)
async def who_may_sign_up(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Who may make an account, for the sign-up page to read before it draws a form."""
    return {"mode": await sign_up_mode(db)}


@router.post(
    "/sign-up",
    status_code=202,
    response_model=CheckEmail,
    dependencies=[Depends(public), Depends(rate_limit(SIGN_UPS_PER_IP))],
)
async def sign_up(
    body: SignUp,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    config: KernelConfig = request.app.state.config
    mode = await sign_up_mode(db)
    if mode == "closed":
        raise Problem("auth.sign_up_closed", 403, "This site isn't taking new accounts.")
    if mode == "invite":
        raise Problem(
            "auth.invite_required", 403, "This site takes new accounts by invitation only."
        )
    email, normal = body.email, accounts.normal_email(body.email)
    reason = await refusal(
        body.password, site_context(config, email), lookup=request.app.state.breach_lookup
    )
    if reason is not None:
        raise Problem("auth.password_rejected", 422, reason)
    passwords = cast(Passwords, request.app.state.passwords)
    news = body.news and bool(events.listeners(_NEWS_EVENT))
    existing = await accounts.by_email(db, normal)
    made: uuid.UUID | None = None
    # One Argon2 run either way, so the time says nothing.
    if existing is None:
        hashed = await passwords.hash(body.password)
        made = await db.scalar(
            insert(User)
            .values(email=email, email_normal=normal, password_hash=hashed, display_name=body.name)
            .on_conflict_do_nothing(index_elements=[User.email_normal])
            .returning(User.id)
        )
        if made is None:  # another sign-up made it meanwhile
            existing = await accounts.by_email(db, normal)
    else:
        kept = existing.password_hash if _unconfirmed(existing) else None
        # One made with other parameters would take its own time to check, so
        # it isn't: its owner gets the notice (CodeRabbit on #272).
        if kept is not None and passwords.needs_rehash(kept):
            kept = None
        if await passwords.check(body.password, kept) and await _send_again(
            db, request, existing.id, kept, news=news
        ):
            return {"status": "check_email"}
    to = email
    if made is None:
        audit.record(
            db,
            request,
            "auth.sign_up",
            "existing",
            subject=existing.id if existing is not None else None,
        )
        mail = _notice(config)
        if existing is not None:
            to = existing.email  # the owner's own form of it
    else:
        db.add(UserRole(user_id=made, role_id=_MEMBER))
        await events.emit(db, "auth.user.created", events.UserCreated(user_id=made))
        token = await _issue(db, made, normal, news=news)
        audit.record(db, request, "auth.sign_up", "success", actor=made, subject=made)
        mail = _verify_mail(config, token, news=news)
    limiter = cast(RateLimiter, request.app.state.limiter)
    allowed = await limiter.hit(SIGN_UP_MAILS, _MAIL_SCOPE, normal)
    if allowed or made is not None:
        await mails.queue(db, to, mail)
    await db.commit()
    return {"status": "check_email"}


def _unconfirmed(user: User) -> bool:
    """Whether the account waits on its address, so its own password may ask
    for another link."""
    return user.email_verified_at is None and user.status == "active"


async def _send_again(
    db: AsyncSession, request: Request, user_id: uuid.UUID, kept: str | None, *, news: bool
) -> bool:
    """A new link for an unconfirmed account whose password was given, in
    place of the last. False when the account has moved on since it was read
    (confirmed, suspended, gone or its password changed): the caller answers
    as for any address with an account. Commits when it's True."""
    await accounts.lock(db, user_id)  # before its token rows, as every route does
    user = await db.get(User, user_id, populate_existing=True)
    if user is None or not _unconfirmed(user) or user.password_hash != kept:
        return False
    limiter = cast(RateLimiter, request.app.state.limiter)
    if await _sent_lately(db, user.id):
        result = "waiting"
    elif not await limiter.hit(SIGN_UP_MAILS, _MAIL_SCOPE, user.email_normal):
        result = "limited"
    else:
        result = "sent_again"
        await tokens.void(db, user.id, (_VERIFY,))
        token = await _issue(db, user.id, user.email_normal, news=news)
        mail = _resend_mail(request.app.state.config, token, news=news)
        await mails.queue(db, user.email, mail)
    audit.record(db, request, "auth.sign_up", result, subject=user.id)
    await db.commit()
    return True


async def _issue(db: AsyncSession, user_id: uuid.UUID, normal: str, *, news: bool) -> str:
    """A link's token for the account's address, with its wish for the news."""
    return await tokens.issue(
        db,
        _VERIFY,
        user_id,
        normal,
        lifetime=timedelta(hours=VERIFY_LIFETIME_HOURS),
        data={"news": True} if news else None,
    )


async def _sent_lately(db: AsyncSession, user_id: uuid.UUID) -> bool:
    """Whether a link went to the account within the resend wait."""
    recent = exists().where(
        Token.purpose == _VERIFY,
        Token.user_id == user_id,
        Token.created_at > clock.now() - RESEND_WAIT,
    )
    return bool(await db.scalar(select(recent)))


async def _asked_for_news(db: AsyncSession, user: User) -> bool:
    """Whether the last link to the account's address carried the news."""
    data = await db.scalar(
        select(Token.data)
        .where(
            Token.purpose == _VERIFY,
            Token.user_id == user.id,
            Token.email_normal == user.email_normal,
        )
        .order_by(Token.created_at.desc())
        .limit(1)
    )
    return data is not None and data.get("news") is True and bool(events.listeners(_NEWS_EVENT))


def _verify_mail(config: KernelConfig, token: str, *, news: bool = False) -> mails.Mail:
    return mails.rendered(
        "kernel.verify_email_news" if news else "kernel.verify_email",
        link=tokens.link(config.site_url, "/auth/verify", token),
        hours=VERIFY_LIFETIME_HOURS,
    )


def _notice(config: KernelConfig) -> mails.Mail:
    return mails.rendered("kernel.sign_up_exists")


#: The role every public sign-up gets, an outside provider's too (`oauth_routes`).
MEMBER = _MEMBER


@router.post("/verify-email", dependencies=[Depends(public)], response_model=Verified)
async def verify_email(
    body: VerifyEmail, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    # The account before the link's row, as a resend takes them (Codex on #44).
    owner = await tokens.owner_of(db, _VERIFY, body.token)
    if owner is not None:
        await accounts.lock(db, owner)
    redeemed = await tokens.redeem(db, _VERIFY, body.token) if owner is not None else None
    user = (
        await db.get(User, redeemed.user_id, populate_existing=True)
        if redeemed is not None
        else None
    )
    if (
        redeemed is None
        or user is None
        or user.status == "deleted"
        or user.email_normal != redeemed.email_normal
    ):
        await db.rollback()
        raise Problem(
            "auth.token_invalid",
            400,
            "This link has expired or has already been used.",
        )
    if user.email_verified_at is None:
        user.email_verified_at = clock.now()
        await events.emit(
            db, "auth.user.verified", events.UserVerified(user_id=user.id, email=user.email)
        )
    if redeemed.data.get("news") is True:
        # This link's own email said so (decision 0104), whatever else confirmed the address since.
        await events.emit(
            db,
            _NEWS_EVENT,
            events.NewsRequested(user_id=user.id, email=user.email, name=user.display_name or ""),
        )
    audit.record(db, request, "auth.email_verified", "success", actor=user.id, subject=user.id)
    await db.commit()
    return {"status": "verified"}


@router.post("/verify-email/resend", status_code=202, response_model=CheckEmail)
async def resend_verification(
    request: Request,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """A new verification link for the signed-in account (decision 0023)."""
    if user.email_verified_at is not None:
        raise _already_verified()
    limiter = cast(RateLimiter, request.app.state.limiter)
    key = str(user.id)
    if not await limiter.hit(RESENDS_PER_ACCOUNT, _RESEND_SCOPE, key):
        raise too_many(await limiter.wait_seconds(RESENDS_PER_ACCOUNT, _RESEND_SCOPE, key))
    await accounts.lock(db, user.id)  # before its token rows, as every route does
    fresh = await db.get(User, user.id, populate_existing=True)
    if fresh is None or fresh.email_verified_at is not None:
        await db.rollback()
        raise _already_verified()
    if await _sent_lately(db, fresh.id):
        audit.record(
            db, request, "auth.verification_resent", "waiting", actor=fresh.id, subject=fresh.id
        )
        await db.commit()
        return {"status": "check_email"}
    news = await _asked_for_news(db, fresh)
    await tokens.void(db, fresh.id, (_VERIFY,))
    token = await _issue(db, fresh.id, fresh.email_normal, news=news)
    audit.record(
        db, request, "auth.verification_resent", "success", actor=fresh.id, subject=fresh.id
    )
    to = fresh.email
    await mails.queue(db, to, _resend_mail(request.app.state.config, token, news=news))
    await db.commit()
    return {"status": "check_email"}


def _already_verified() -> Problem:
    return Problem("auth.already_verified", 409, "This address is verified already.")


def _resend_mail(config: KernelConfig, token: str, *, news: bool = False) -> mails.Mail:
    return mails.rendered(
        "kernel.verify_email_again_news" if news else "kernel.verify_email_again",
        link=tokens.link(config.site_url, "/auth/verify", token),
        hours=VERIFY_LIFETIME_HOURS,
    )
