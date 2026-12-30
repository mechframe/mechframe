"""Sign-up and email verification (SPEC.md 14.6, 14.7 and 14.10;
docs/contracts/auth-api.md): what the contract suite can't see from outside,
such as the stored rows, the audit, the site's modes and the mail limit. The
contract suite (`kernel/tests/contract/`) covers the answers it shares with
sign-in and reset."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from fastapi import FastAPI
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock
from kernel.app import create_app
from kernel.auth import passwords, sign_up, tokens
from kernel.auth.accounts import normal_email
from kernel.auth.hashing import keyed_hash
from kernel.auth.models import AuditEvent, Token, User, UserRole
from kernel.config import KernelConfig
from kernel.email import CapturingMailer, Mailer, Template
from kernel.models import Setting, SettingVersion
from kernel.settings import settings

from ..conftest import SITE, Client, Draining, Heard, make_config

PASSWORD = "quiet orbit lantern 4471 marsh"
OTHER = "amber walrus cello 5528 dune"
LEAKED = "copper heron valley 2093 tide"
_SAME_ORIGIN = {"Origin": SITE, "Sec-Fetch-Site": "same-origin"}


@pytest.fixture(autouse=True)
def _clock() -> Iterator[None]:
    clock.reset()
    yield
    clock.reset()


@dataclass
class Site:
    app: FastAPI
    http: httpx.AsyncClient
    mail: CapturingMailer
    #: Passwords the fake breach lookup reports; None makes it unreachable.
    breached: set[str] | None = field(default_factory=set)
    audit_from: int = 0

    def db(self) -> AsyncSession:
        made: AsyncSession = self.app.state.database.sessions()
        return made

    async def sign_up(self, email: str, password: str = PASSWORD, **more: Any) -> httpx.Response:
        return await self.http.post(
            "/api/auth/sign-up", json={"email": email, "password": password, **more}
        )

    async def verify(self, token: str) -> httpx.Response:
        return await self.http.post("/api/auth/verify-email", json={"token": token})

    async def user(self, email: str) -> User | None:
        async with self.db() as db:
            found: User | None = await db.scalar(
                select(User).where(User.email_normal == normal_email(email))
            )
            return found

    async def audit(self, action: str) -> list[AuditEvent]:
        async with self.db() as db:
            rows = await db.scalars(
                select(AuditEvent)
                .where(AuditEvent.id > self.audit_from, AuditEvent.action == action)
                .order_by(AuditEvent.id)
            )
            return list(rows)


def _fake_lookup(site_holder: list[Site]) -> passwords.RangeLookup:
    """Have I Been Pwned's range answer, for the passwords the site lists."""

    async def lookup(prefix: str) -> str | None:
        listed = site_holder[0].breached
        if listed is None:
            return None
        lines = []
        for password in listed:
            digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
            if digest.startswith(prefix):
                lines.append(f"{digest[5:]}:3")
        return "\r\n".join(lines)

    return lookup


@asynccontextmanager
async def _site(
    url: str,
    *,
    mailer: Mailer | None = None,
    emails: dict[str, Template] | None = None,
    **config: Any,
) -> AsyncIterator[Site]:
    mail = CapturingMailer()
    holder: list[Site] = []
    app = create_app(
        config=make_config(database_url=url, **({"sign_up_mode": "open"} | config)),
        mailer=mailer or mail,
        breach_lookup=_fake_lookup(holder),
        emails=emails,
    )
    async with Client(app) as http:
        http.headers.update(_SAME_ORIGIN)
        site = Site(app, http, mail)
        holder.append(site)
        async with site.db() as db:
            site.audit_from = await db.scalar(select(func.max(AuditEvent.id))) or 0
            # A mode saved by an earlier test would outrank this site's SIGN_UP_MODE.
            await _forget_saved_mode(db)
        yield site


async def _forget_saved_mode(db: AsyncSession) -> None:
    await db.execute(delete(SettingVersion).where(SettingVersion.module_id == sign_up.SECTION))
    await db.execute(delete(Setting).where(Setting.module_id == sign_up.SECTION))
    await db.commit()


@pytest_asyncio.fixture
async def site(migrated_url: str) -> AsyncIterator[Site]:
    async with _site(migrated_url) as made:
        yield made


def _address(name: str = "Sam") -> str:
    return f"{name}.{uuid.uuid4().hex[:10]}@Site.test"


def _token(text: str) -> str:
    links = [word for word in text.split() if "/auth/verify#" in word]
    assert len(links) == 1, text
    assert links[0].startswith(f"{SITE}/auth/verify#token="), links[0]
    return parse_qs(urlsplit(links[0].rstrip(".,)")).fragment)["token"][0]


async def _person(site: Site, email: str, password: str = PASSWORD) -> User:
    async with site.db() as db:
        user = User(
            email=email,
            email_normal=normal_email(email),
            password_hash=await site.app.state.passwords.hash(password),
        )
        db.add(user)
        await db.flush()
        db.add(UserRole(user_id=user.id, role_id="member"))
        await db.commit()
        return user


# --- a new account ---------------------------------------------------------------


async def test_a_new_address_gets_an_unverified_member_account_and_a_link(site: Site) -> None:
    email = _address()
    response = await site.sign_up(f"  {email} ")
    assert (response.status_code, response.json()) == (202, {"status": "check_email"})
    assert "set-cookie" not in response.headers  # signing up signs nobody in

    user = await site.user(email)
    assert user is not None
    assert (user.email, user.email_normal, user.email_verified_at) == (email, email.lower(), None)
    assert user.status == "active"
    assert user.password_hash is not None
    assert user.password_hash.startswith("$argon2id$")
    assert await site.app.state.passwords.check(PASSWORD, user.password_hash)
    async with site.db() as db:
        roles = list(await db.scalars(select(UserRole.role_id).where(UserRole.user_id == user.id)))
        tokens = list(await db.scalars(select(Token).where(Token.user_id == user.id)))
    assert roles == ["member"]

    [message] = site.mail.to(email)
    assert "MechFrame site" in message.subject
    token = _token(message.text)
    [row] = tokens
    assert (row.purpose, row.email_normal, row.used_at) == ("verify_email", email.lower(), None)
    assert row.token_hash == keyed_hash("verify_email", token) != token
    assert row.expires_at - row.created_at == timedelta(hours=24)

    [event] = await site.audit("auth.sign_up")
    assert (event.result, event.subject_id, event.actor_id) == ("success", user.id, user.id)
    assert email.lower() not in str(event.details).lower()


async def test_the_link_verifies_the_address_once(site: Site) -> None:
    email = _address()
    await site.sign_up(email)
    token = _token(site.mail.to(email)[-1].text)

    first = await site.verify(token)
    assert (first.status_code, first.json()) == (200, {"status": "verified"})
    assert "set-cookie" not in first.headers  # nor does verifying
    user = await site.user(email)
    assert user is not None
    assert user.email_verified_at is not None
    [event] = await site.audit("auth.email_verified")
    assert (event.result, event.subject_id) == ("success", user.id)

    again = await site.verify(token)
    assert (again.status_code, again.json()["code"]) == (400, "auth.token_invalid")


async def test_a_get_on_the_link_verifies_nothing(site: Site) -> None:
    """A mail scanner following the link changes nothing: only the confirm
    page's POST verifies."""
    email = _address()
    await site.sign_up(email)
    token = _token(site.mail.to(email)[-1].text)
    assert (await site.http.get(f"/api/auth/verify-email?token={token}")).status_code == 405
    user = await site.user(email)
    assert user is not None
    assert user.email_verified_at is None
    assert (await site.verify(token)).status_code == 200


async def test_the_link_lasts_24_hours(site: Site) -> None:
    early, late = _address("Early"), _address("Late")
    await site.sign_up(early)
    await site.sign_up(late)
    clock.advance(24 * 3600 - 60)
    assert (await site.verify(_token(site.mail.to(early)[-1].text))).status_code == 200
    clock.advance(120)
    gone = await site.verify(_token(site.mail.to(late)[-1].text))
    assert (gone.status_code, gone.json()["code"]) == (400, "auth.token_invalid")
    user = await site.user(late)
    assert user is not None
    assert user.email_verified_at is None


@pytest.mark.parametrize("token", ["", "nope", "x" * 43, "é" * 43])
async def test_a_made_up_token_verifies_nothing(site: Site, token: str) -> None:
    response = await site.verify(token)
    assert (response.status_code, response.json()["code"]) == (400, "auth.token_invalid")


async def test_a_link_for_an_address_since_changed_verifies_nothing(site: Site) -> None:
    email, moved = _address(), _address("Moved")
    await site.sign_up(email)
    async with site.db() as db:
        await db.execute(
            update(User)
            .where(User.email_normal == email.lower())
            .values(email=moved, email_normal=moved.lower())
        )
        await db.commit()
    response = await site.verify(_token(site.mail.to(email)[-1].text))
    assert (response.status_code, response.json()["code"]) == (400, "auth.token_invalid")
    user = await site.user(moved)
    assert user is not None
    assert user.email_verified_at is None


async def test_a_deleted_account_is_not_verified(site: Site) -> None:
    email = _address()
    await site.sign_up(email)
    async with site.db() as db:
        await db.execute(
            update(User).where(User.email_normal == email.lower()).values(status="deleted")
        )
        await db.commit()
    response = await site.verify(_token(site.mail.to(email)[-1].text))
    assert (response.status_code, response.json()["code"]) == (400, "auth.token_invalid")


# --- an address that has an account ------------------------------------------------


async def test_a_known_address_is_sent_a_notice_and_keeps_its_password(site: Site) -> None:
    email = _address()
    person = await _person(site, email)
    response = await site.sign_up(f" {email.upper()} ", OTHER)
    assert (response.status_code, response.json()) == (202, {"status": "check_email"})

    user = await site.user(email)
    assert user is not None
    assert user.password_hash == person.password_hash
    async with site.db() as db:
        accounts = await db.scalar(
            select(func.count()).select_from(User).where(User.email_normal == email.lower())
        )
        tokens = await db.scalar(
            select(func.count()).select_from(Token).where(Token.user_id == person.id)
        )
    assert (accounts, tokens) == (1, 0)

    [notice] = site.mail.to(email)
    assert notice.to == email  # the account's own address, not the variant typed
    assert "/auth/verify" not in notice.text
    assert f"{SITE}/sign-in" in notice.text
    [event] = await site.audit("auth.sign_up")
    assert (event.result, event.subject_id, event.actor_id) == ("existing", person.id, None)


@pytest.mark.parametrize("known", [False, True])
async def test_either_way_one_password_is_hashed(site: Site, known: bool) -> None:
    """The time says nothing: an address that has an account costs the same
    one Argon2 run as a new one (14.6), a check in place of a hash, whether
    the password is its own or not (decision 0104)."""
    email = _address()
    if known:
        await _person(site, email)
    passwords_ = site.app.state.passwords
    run = passwords_._run
    calls: list[str] = []

    async def counting(work: Any, *args: Any) -> Any:
        calls.append(work.__name__)
        return await run(work, *args)

    passwords_._run = counting
    try:
        assert (await site.sign_up(email, OTHER)).status_code == 202
        if known:
            assert (await site.sign_up(email, PASSWORD)).status_code == 202
    finally:
        del passwords_._run
    assert calls == (["_verify"] * 2 if known else ["hash"])


async def test_sign_ups_at_once_for_one_address_make_one_account(site: Site) -> None:
    email = _address()
    answers = await asyncio.gather(*(site.sign_up(email) for _ in range(5)))
    assert [answer.status_code for answer in answers] == [202] * 5
    async with site.db() as db:
        made = await db.scalar(
            select(func.count()).select_from(User).where(User.email_normal == email.lower())
        )
    assert made == 1
    texts = [message.text for message in site.mail.to(email)]
    assert sum("/auth/verify#token=" in text for text in texts) == 1
    # The link, then notices to those that raced it, until the address's budget of 3 is spent;
    # one more when they spent it before the link went. One that came after the account was
    # made gave its own password, within 60 seconds of the link, so it was sent nothing.
    assert 1 <= len(texts) <= 4


async def test_past_3_mails_in_15_minutes_an_address_is_sent_no_more_notices(
    site: Site,
) -> None:
    email = _address()
    await site.sign_up(email)
    answers = [(await site.sign_up(email, OTHER)).status_code for _ in range(3)]
    assert answers == [202] * 3
    assert len(site.mail.to(email)) == 3
    # Nor another link, for the account's own password (the 5th sign-up an hour allows).
    clock.advance(61)
    assert (await site.sign_up(email)).status_code == 202
    assert len(site.mail.to(email)) == 3
    assert [event.result for event in await site.audit("auth.sign_up")][-1] == "limited"


async def test_the_link_goes_out_even_when_notices_spent_the_budget(site: Site) -> None:
    """Sign-ups racing the one that makes the account can find it made and
    spend the address's budget on notices before its link is sent: the link
    must still go, or the account could never be verified (Codex on #39)."""
    email = _address()
    for _ in range(3):
        await site.app.state.limiter.hit("3/15m", "auth.sign_up.mail", email.lower())
    assert (await site.sign_up(email)).status_code == 202
    [message] = site.mail.to(email)
    assert _token(message.text)


# --- what's refused ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("password", "reason"),
    [
        ("short one", passwords.TOO_SHORT),
        ("a" * 16, passwords.FEW_CHARACTERS),
        ("sunshine1234", passwords.COMMON),
    ],
)
async def test_a_refused_password_makes_nothing(site: Site, password: str, reason: str) -> None:
    email = _address()
    response = await site.sign_up(email, password)
    assert response.status_code == 422
    assert (response.json()["code"], response.json()["detail"]) == (
        "auth.password_rejected",
        reason,
    )
    assert await site.user(email) is None
    assert site.mail.to(email) == []


async def test_a_password_made_of_the_address_is_refused(site: Site) -> None:
    email = "marigold.hollow@site.test"
    response = await site.sign_up(email, "Marigold.Hollow@Site.test")
    assert response.status_code == 422
    assert response.json()["detail"] == passwords.ABOUT_THIS_SITE


async def test_a_breached_password_is_refused(site: Site) -> None:
    site.breached = {LEAKED}
    email = _address()
    response = await site.sign_up(email, LEAKED)
    assert response.status_code == 422
    assert response.json()["detail"] == passwords.BREACHED
    assert (await site.sign_up(email, PASSWORD)).status_code == 202


async def test_an_unreachable_breach_lookup_lets_the_password_through(site: Site) -> None:
    site.breached = None
    email = _address()
    assert (await site.sign_up(email, LEAKED)).status_code == 202
    assert await site.user(email) is not None


@pytest.mark.parametrize(
    "email", ["not-an-address", "two@at@site.test", "a b@site.test", "x" * 250 + "@site.test"]
)
async def test_a_malformed_address_is_refused(site: Site, email: str) -> None:
    response = await site.sign_up(email)
    assert (response.status_code, response.json()["code"]) == (422, "kernel.invalid_request")
    assert site.mail.to(email) == []


@pytest.mark.parametrize(
    ("mode", "code", "extra"),
    [
        ("closed", "auth.sign_up_closed", {}),
        ("invite", "auth.invite_required", {}),
        ("invite", "auth.invite_required", {"invite": "an-invite-we-never-made"}),
    ],
)
async def test_a_closed_or_invite_only_site_makes_no_account(
    migrated_url: str, mode: str, code: str, extra: dict[str, str]
) -> None:
    async with _site(migrated_url, sign_up_mode=mode) as site:
        email = _address()
        response = await site.sign_up(email, **extra)
        assert (response.status_code, response.json()["code"]) == (403, code)
        assert await site.user(email) is None
        assert site.mail.to(email) == []


def test_sign_up_is_closed_until_a_site_opens_it() -> None:
    assert KernelConfig.model_fields["sign_up_mode"].default == "closed"


async def test_a_saved_mode_outranks_sign_up_mode_which_stands_until_then(
    migrated_url: str,
) -> None:
    """The settings section kernel.auth takes the mode over from SIGN_UP_MODE
    once saved (K4 contract change 19; decision 0020's plan)."""
    async with _site(migrated_url, sign_up_mode="closed") as site:
        async with site.db() as db:
            form = await settings.form(db, sign_up.SECTION)
        assert form == {"version": 0, "values": {"sign_up_mode": "closed"}}
        refused = await site.sign_up(_address())
        assert (refused.status_code, refused.json()["code"]) == (403, "auth.sign_up_closed")
        try:
            async with site.db() as db:
                await settings.save(db, sign_up.SECTION, {"sign_up_mode": "open"}, version=0)
            assert (await site.sign_up(_address())).status_code == 202
        finally:
            async with site.db() as db:
                await _forget_saved_mode(db)


# --- the mail ------------------------------------------------------------------------


class _Failing:
    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        raise RuntimeError(f"the provider refused {to}")


async def test_a_failing_mailer_changes_nothing(
    migrated_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    async with _site(migrated_url, mailer=_Failing()) as site:
        email = _address()
        # The mail is a job now: the worker that runs it logs the failure.
        with caplog.at_level(logging.WARNING, logger="kernel.worker"):
            response = await site.sign_up(email)
        assert response.status_code == 202
        assert await site.user(email) is not None
        assert "kernel.send_mail failed on try 1 (RuntimeError)" in caplog.text
        assert email.lower() not in caplog.text.lower()


# --- a new verification link (decision 0023) ------------------------------------


async def _signed_up_and_in(site: Site) -> tuple[str, str]:
    """A new account, signed in on `site.http`: its address and first link."""
    email = _address()
    await site.sign_up(email)
    first = _last_link(site, email)
    signed = await site.http.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})
    assert signed.json()["status"] == "signed_in", signed.text
    return email, first


def _verify_mails(site: Site, email: str) -> list[str]:
    return [m.text for m in site.mail.to(email) if "/auth/verify#" in m.text]


def _last_link(site: Site, email: str) -> str:
    mails = _verify_mails(site, email)
    assert mails, site.mail.to(email)
    return _token(mails[-1])


async def _resend(http: httpx.AsyncClient) -> httpx.Response:
    return await http.post("/api/auth/verify-email/resend")


async def test_a_signed_in_account_gets_a_new_link_and_the_last_one_goes(site: Site) -> None:
    email, first = await _signed_up_and_in(site)
    clock.advance(61)
    sent = await _resend(site.http)
    assert (sent.status_code, sent.json()) == (202, {"status": "check_email"})
    second = _last_link(site, email)
    assert second != first
    async with site.db() as db:
        row = await db.scalar(
            select(Token).where(Token.token_hash == keyed_hash("verify_email", second))
        )
    assert row is not None
    assert row.expires_at - row.created_at == timedelta(hours=24)
    gone = await site.verify(first)
    assert (gone.status_code, gone.json()["code"]) == (400, "auth.token_invalid")
    assert (await site.verify(second)).json() == {"status": "verified"}


async def test_a_resend_within_60_seconds_sends_nothing(site: Site) -> None:
    email, first = await _signed_up_and_in(site)
    clock.advance(59)
    sent = await _resend(site.http)
    assert (sent.status_code, sent.json()) == (202, {"status": "check_email"})
    assert len(_verify_mails(site, email)) == 1
    assert (await site.verify(first)).json() == {"status": "verified"}  # still the live one


async def test_resends_are_limited_per_account(site: Site) -> None:
    email, _ = await _signed_up_and_in(site)
    for _ in range(3):
        clock.advance(61)  # past the wait, so each one sends
        assert (await _resend(site.http)).status_code == 202
    assert len(_verify_mails(site, email)) == 4  # sign-up's, then three
    clock.advance(61)
    refused = await _resend(site.http)
    assert (refused.status_code, refused.json()["code"]) == (429, "kernel.rate_limited")


async def test_a_verified_account_is_told_so(site: Site) -> None:
    email, first = await _signed_up_and_in(site)
    await site.verify(first)
    clock.advance(61)
    refused = await _resend(site.http)
    assert (refused.status_code, refused.json()["code"]) == (409, "auth.already_verified")
    assert len(_verify_mails(site, email)) == 1


async def test_resending_needs_a_session(site: Site) -> None:
    transport = Draining(app=site.app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url=SITE, headers=_SAME_ORIGIN) as new:
        refused = await _resend(new)
    assert (refused.status_code, refused.json()["code"]) == (401, "kernel.not_signed_in")


async def test_the_link_goes_to_the_address_the_account_has_now(site: Site) -> None:
    email, _ = await _signed_up_and_in(site)
    moved = _address("Moved")
    async with site.db() as db:
        await db.execute(
            update(User)
            .where(User.email_normal == normal_email(email))
            .values(email=moved, email_normal=normal_email(moved))
        )
        await db.commit()
    clock.advance(61)
    await _resend(site.http)
    assert (await site.verify(_last_link(site, moved))).json() == {"status": "verified"}


def _browser(site: Site) -> httpx.AsyncClient:
    transport = Draining(app=site.app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url=SITE, headers=_SAME_ORIGIN)


async def _warm(site: Site) -> None:
    """A warm pool, or requests at once never overlap (`test_codes.py:_warm`)."""
    opened = [site.db() for _ in range(3)]
    try:
        await asyncio.gather(*(db.execute(select(1)) for db in opened))
    finally:
        for db in opened:
            await db.close()


async def test_resends_at_once_send_one_link(site: Site) -> None:
    """From three browsers signed in to the account: one browser's requests
    overlapped only some of the time, three browsers' every time (seen
    without the account lock: two links from one browser, three from three)."""
    email, _ = await _signed_up_and_in(site)
    browsers = [_browser(site) for _ in range(3)]
    for browser in browsers:
        signed = await browser.post(
            "/api/auth/sign-in", json={"email": email, "password": PASSWORD}
        )
        assert signed.status_code == 200
    await _warm(site)
    clock.advance(61)
    answers = await asyncio.gather(*(_resend(b) for b in browsers))
    assert [a.status_code for a in answers] == [202] * 3
    assert len(_verify_mails(site, email)) == 2  # sign-up's, then one


async def test_a_verified_accounts_requests_spend_no_budget(site: Site) -> None:
    """The verified check comes before the limit: a verified account's
    requests are all told so, never 429."""
    _, first = await _signed_up_and_in(site)
    await site.verify(first)
    answers = [(await _resend(site.http)).status_code for _ in range(4)]
    assert answers == [409] * 4


async def test_a_verification_landing_while_a_resend_waits_wins(site: Site) -> None:
    """The check under the account lock: a request waiting for the lock while
    the address is verified answers 409 and sends nothing."""
    email, _ = await _signed_up_and_in(site)
    user = await site.user(email)
    assert user is not None
    clock.advance(61)
    async with site.db() as holder, site.db() as watcher:
        await holder.execute(select(User.id).where(User.id == user.id).with_for_update())
        waiting = asyncio.create_task(_resend(site.http))
        try:
            for _ in range(250):
                await asyncio.sleep(0.02)
                blocked = await watcher.scalar(
                    text(
                        "SELECT count(*) FROM pg_stat_activity"
                        " WHERE wait_event_type = 'Lock' AND datname = current_database()"
                    )
                )
                await watcher.rollback()
                if blocked:
                    break
            assert blocked, "the resend never waited for the account row"
            await holder.execute(
                update(User).where(User.id == user.id).values(email_verified_at=clock.now())
            )
            await holder.commit()
        finally:
            await holder.rollback()
            answer = await waiting
    assert (answer.status_code, answer.json()["code"]) == (409, "auth.already_verified")
    assert len(_verify_mails(site, email)) == 1


async def test_a_resend_is_audited(site: Site) -> None:
    email, _ = await _signed_up_and_in(site)
    clock.advance(61)
    await _resend(site.http)
    user = await site.user(email)
    assert user is not None
    [event] = await site.audit("auth.verification_resent")
    assert (event.result, event.actor_id, event.subject_id) == ("success", user.id, user.id)
    assert email.lower() not in str(event.details).lower()


async def test_a_failing_mailer_doesnt_fail_a_resend(site: Site) -> None:
    class Broken:
        async def send(self, *args: object, **kwargs: object) -> None:
            raise ConnectionError("the mail host is down")

    await _signed_up_and_in(site)
    site.app.state.mailer.inner = Broken()
    clock.advance(61)
    assert (await _resend(site.http)).status_code == 202


async def test_verifying_locks_the_account_before_its_link(site: Site) -> None:
    """A resend locks the account, then voids the live link; verifying took
    the link first, then the account when it marked the address, and the two
    deadlocked (Codex on #44). Hold the account row, wait until verifying is
    blocked, and check it hasn't taken its link's row yet."""
    email, first = await _signed_up_and_in(site)
    user = await site.user(email)
    assert user is not None
    async with site.db() as db:
        row_id = await db.scalar(
            select(Token.id).where(Token.token_hash == keyed_hash("verify_email", first))
        )
    async with site.db() as holder, site.db() as watcher:
        await holder.execute(select(User.id).where(User.id == user.id).with_for_update())
        verifying = asyncio.create_task(site.verify(first))
        try:
            blocked = False
            for _ in range(250):
                await asyncio.sleep(0.02)
                blocked = bool(
                    await watcher.scalar(
                        text(
                            "SELECT count(*) FROM pg_stat_activity"
                            " WHERE wait_event_type = 'Lock' AND datname = current_database()"
                        )
                    )
                )
                await watcher.rollback()
                if blocked:
                    break
            assert blocked, "verifying never waited for the account row"
            free = await watcher.scalar(
                text("SELECT id FROM auth_token WHERE id = :id FOR UPDATE NOWAIT"),
                {"id": row_id},
            )
            assert free == row_id
        finally:
            await watcher.rollback()
            await holder.rollback()
            answer = await verifying
    assert answer.json() == {"status": "verified"}


async def test_a_verify_and_a_resend_at_once_never_fail(site: Site) -> None:
    """The real overlap (CodeRabbit on #44): a verify of the live link and a
    resend past the wait, at once. Either may come first, so the verify is a
    200 or a 400 and the resend a 202 or a 409, but never a deadlock's 500."""
    await _warm(site)
    for _ in range(3):
        email, first = await _signed_up_and_in(site)
        other = _browser(site)
        signed = await other.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})
        assert signed.status_code == 200
        clock.advance(61)
        verified, resent = await asyncio.gather(
            _browser(site).post("/api/auth/verify-email", json={"token": first}), _resend(other)
        )
        assert verified.status_code in {200, 400}
        assert resent.status_code in {202, 409}


async def test_a_token_never_issued_is_refused_before_any_lookup(site: Site) -> None:
    """Every route asks `owner_of` before `redeem`, so `redeem`'s own check of
    the token's form only guards a future caller; both refuse the same way."""
    async with site.db() as db:
        for bad in ("not a token", "x" * 44, ""):
            assert await tokens.owner_of(db, "verify_email", bad) is None
            assert await tokens.redeem(db, "verify_email", bad) is None


async def test_a_site_s_html_wording_reaches_both_sign_up_mails(migrated_url: str) -> None:
    # A site's HTML for a kernel mail is sent, not dropped (Codex on #60).
    emails = {
        "kernel.verify_email": Template(
            "Confirm for $site_name",
            "Open $link within $hours hours.\n",
            '<p><a href="$link">Confirm</a></p>',
        ),
        "kernel.sign_up_exists": Template(
            "Sign-up attempt", "You have an account.\n", "<p>You have an account.</p>"
        ),
    }
    async with _site(migrated_url, emails=emails) as site:
        email = _address()
        assert (await site.sign_up(email)).status_code == 202
        assert (await site.sign_up(email, OTHER)).status_code == 202
        verify, notice = site.mail.to(email)
    assert verify.html is not None
    assert verify.html.startswith('<p><a href="')
    assert "/auth/verify#token=" in verify.html
    assert notice.html == "<p>You have an account.</p>"


# --- events ------------------------------------------------------------------------


async def test_a_new_account_and_its_verification_are_each_heard_once(
    site: Site, heard: Heard
) -> None:
    email = _address()
    await site.sign_up(email)
    await site.sign_up(email, OTHER)  # the address has an account now: a notice, nothing new
    user = await site.user(email)
    assert user is not None
    made = ("auth.user.created", {"user_id": str(user.id)})
    assert await heard.drain() == [made]

    token = _token(site.mail.to(email)[0].text)
    assert (await site.verify(token)).status_code == 200
    assert (await site.verify(token)).status_code == 400
    verified = ("auth.user.verified", {"user_id": str(user.id), "email": user.email})
    assert await heard.drain() == [made, verified]


async def test_a_link_for_an_address_already_verified_isn_t_heard(site: Site, heard: Heard) -> None:
    email = _address()
    await site.sign_up(email)
    user = await site.user(email)
    assert user is not None
    async with site.db() as db:  # as a reset would have verified it first
        account = await db.get(User, user.id)
        assert account is not None
        account.email_verified_at = clock.now()
        await db.commit()
    assert (await site.verify(_token(site.mail.to(email)[0].text))).status_code == 200
    assert [name for name, _ in await heard.drain()] == ["auth.user.created"]


# --- Send it again, the name and the news (decision 0104) --------------------------------


async def test_the_same_form_again_sends_a_new_link_and_voids_the_last(site: Site) -> None:
    email = _address()
    await site.sign_up(email)
    first = _last_link(site, email)
    clock.advance(61)
    assert (await site.sign_up(email.upper())).json() == {"status": "check_email"}
    second = _last_link(site, email)
    assert second != first
    assert (await site.verify(first)).status_code == 400
    assert (await site.verify(second)).json() == {"status": "verified"}
    results = [event.result for event in await site.audit("auth.sign_up")]
    assert results == ["success", "sent_again"]


async def test_the_same_form_again_within_60_seconds_sends_nothing(site: Site) -> None:
    email = _address()
    await site.sign_up(email)
    first = _last_link(site, email)
    clock.advance(59)
    await site.sign_up(email, news=True)
    assert len(site.mail.to(email)) == 1
    assert (await site.verify(first)).json() == {"status": "verified"}
    assert [event.result for event in await site.audit("auth.sign_up")] == ["success", "waiting"]


@pytest.mark.parametrize("state", ["confirmed", "suspended"])
async def test_an_account_past_waiting_gets_the_notice_for_its_own_password(
    site: Site, state: str
) -> None:
    email = _address()
    person = await _person(site, email)
    async with site.db() as db:
        changed = {"email_verified_at": clock.now()} if state == "confirmed" else {"status": state}
        await db.execute(update(User).where(User.id == person.id).values(**changed))
        await db.commit()
    assert (await site.sign_up(email)).json() == {"status": "check_email"}
    [notice] = site.mail.to(email)
    assert "/auth/verify" not in notice.text
    assert [event.result for event in await site.audit("auth.sign_up")] == ["existing"]


async def test_a_hash_with_other_parameters_is_never_checked_at_sign_up(site: Site) -> None:
    """A check of it costs what it was made with, not what a new address's
    hash costs now, so the time would say there's an account (CodeRabbit on
    #272). Its owner gets the notice; signing in makes the hash again."""
    email = _address()
    person = await _person(site, email)
    other = PasswordHasher(memory_cost=24 * 1024, time_cost=3, parallelism=2).hash(PASSWORD)
    async with site.db() as db:
        await db.execute(update(User).where(User.id == person.id).values(password_hash=other))
        await db.commit()
    passwords_ = site.app.state.passwords
    check, checked = passwords_.check, []

    async def seen(password: str, hashed: str | None) -> bool:
        checked.append(hashed)
        found: bool = await check(password, hashed)
        return found

    passwords_.check = seen
    try:
        assert (await site.sign_up(email)).json() == {"status": "check_email"}
    finally:
        passwords_.check = check
    assert checked == [None]
    [notice] = site.mail.to(email)
    assert "/auth/verify" not in notice.text


async def test_a_password_changed_while_the_form_was_checked_sends_no_link(site: Site) -> None:
    """A reset by the address's owner lands between the check and the lock:
    whoever knew the old password gets the notice, not a link."""
    email = _address()
    person = await _person(site, email)
    passwords_ = site.app.state.passwords
    check = passwords_.check
    fresh = await passwords_.hash(OTHER)

    async def meanwhile(password: str, hashed: str | None) -> bool:
        found: bool = await check(password, hashed)
        async with site.db() as db:
            await db.execute(update(User).where(User.id == person.id).values(password_hash=fresh))
            await db.commit()
        return found

    passwords_.check = meanwhile
    try:
        await site.sign_up(email)
    finally:
        del passwords_.check
    [notice] = site.mail.to(email)
    assert "/auth/verify" not in notice.text


async def test_a_name_is_kept_clean_and_an_empty_one_is_none(site: Site) -> None:
    for given, kept in (("  Ann \t Lee ", "Ann Lee"), ("   ", None), (None, None)):
        email = _address()
        assert (await site.sign_up(email, name=given)).status_code == 202
        user = await site.user(email)
        assert user is not None
        assert user.display_name == kept


NEWS = "Confirming also signs you up for our news. You can stop it from any email."


async def _news_heard(heard: Heard) -> list[dict[str, Any]]:
    return [body for name, body in await heard.drain() if name == "auth.news.requested"]


async def test_the_link_of_an_email_that_says_so_asks_for_the_news_once(
    site: Site, heard: Heard
) -> None:
    email = _address()
    await site.sign_up(email, name="Ann Lee", news=True)
    assert NEWS in site.mail.to(email)[-1].text
    user = await site.user(email)
    assert user is not None
    assert await _news_heard(heard) == []  # nothing until the address is proven
    token = _last_link(site, email)
    assert (await site.verify(token)).status_code == 200
    assert (await site.verify(token)).status_code == 400
    asked = {"user_id": str(user.id), "email": user.email, "name": "Ann Lee"}
    assert await _news_heard(heard) == [asked]


async def test_without_the_box_the_news_is_never_mentioned_or_asked_for(
    site: Site, heard: Heard
) -> None:
    email = _address()
    await site.sign_up(email)
    assert "news" not in site.mail.to(email)[-1].text
    await site.verify(_last_link(site, email))
    assert await _news_heard(heard) == []


async def test_the_news_is_dropped_where_no_module_hears_of_it(site: Site) -> None:
    email = _address()
    await site.sign_up(email, news=True)
    assert "news" not in site.mail.to(email)[-1].text
    async with site.db() as db:
        kept = await db.scalar(select(Token.data).where(Token.email_normal == email.lower()))
    assert kept == {}


async def test_a_reset_confirms_the_address_without_the_news(site: Site, heard: Heard) -> None:
    """Someone else may have ticked the box: the reset's email never mentions
    the news, so it can't be taken as a yes (Codex on #266)."""
    email = _address()
    await site.sign_up(email, "a stranger's own words 77", news=True)
    link = _last_link(site, email)
    await site.http.post("/api/auth/password/reset-request", json={"email": email})
    [word] = [w for w in site.mail.to(email)[-1].text.split() if "/auth/reset#" in w]
    token = parse_qs(urlsplit(word).fragment)["token"][0]
    answer = await site.http.post(
        "/api/auth/password/reset", json={"token": token, "password": PASSWORD}
    )
    assert answer.status_code == 200, answer.text
    names = [name for name, _ in await heard.drain()]
    assert "auth.user.verified" in names
    assert "auth.news.requested" not in names
    # The link whose own email said so still asks, once they press it themselves.
    assert (await site.verify(link)).status_code == 200
    assert len(await _news_heard(heard)) == 1


async def test_a_new_link_from_the_account_carries_the_news_and_says_so(
    site: Site, heard: Heard
) -> None:
    email = _address()
    await site.sign_up(email, news=True)
    signed_in = await site.http.post(
        "/api/auth/sign-in", json={"email": email, "password": PASSWORD}
    )
    assert signed_in.status_code == 200
    for _ in range(2):  # and the one after that, from the one before
        clock.advance(61)
        assert (await _resend(site.http)).status_code == 202
        assert NEWS in site.mail.to(email)[-1].text
    await site.verify(_last_link(site, email))
    assert len(await _news_heard(heard)) == 1


@pytest.mark.parametrize("last", [True, False])
async def test_a_form_sent_again_gives_its_own_wish_for_the_news(
    site: Site, heard: Heard, last: bool
) -> None:
    email = _address()
    await site.sign_up(email, news=not last)
    clock.advance(61)
    await site.sign_up(email, news=last)
    assert (NEWS in site.mail.to(email)[-1].text) is last
    await site.verify(_last_link(site, email))
    assert len(await _news_heard(heard)) == int(last)
