"""Invites (SPEC.md 14.7; contract `dev plans/contracts/k2-invites-and-keys.md`,
part A; decision 0099): who may send one, what its link does, what ends it
early, the unconfirmed account it claims, the races, the mail and the prune.

The races hold the moment that matters open on a connection of the test's own
and wait until the other side is blocked on a lock, so each can only pass if
the lock is there."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pyotp
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, crypto, jobs, moderation
from kernel.app import KERNEL_JOBS, create_app
from kernel.auth import invites, sign_up, tokens
from kernel.auth.accounts import normal_email
from kernel.auth.models import (
    AuditEvent,
    Identity,
    Passkey,
    Role,
    RolePermission,
    Session,
    Token,
    Totp,
    User,
    UserRole,
)
from kernel.email import Captured, CapturingMailer, Checked, LogMailer
from kernel.models import Setting, SettingVersion

from ..conftest import SITE, Client, Draining, Heard, make_config

PASSWORD = "quiet orbit lantern 4471 marsh"
FRESH = "amber walrus cello 5528 dune"
INVITES = "/api/auth/admin/invites"
READ = "/api/auth/invites/read"
ACCEPT = "/api/auth/invites/accept"
_SAME_ORIGIN = {"Origin": SITE, "Sec-Fetch-Site": "same-origin"}
DAY = 86400
#: What staff need to send one, over the role's own permissions.
SENDER = ("auth.user.manage", "auth.role.assign")


@pytest.fixture(autouse=True)
def _clock() -> Iterator[None]:
    clock.reset()
    yield
    clock.reset()


@dataclass
class Site:
    app: FastAPI
    mail: CapturingMailer
    audit_from: int = 0

    def db(self) -> AsyncSession:
        made: AsyncSession = self.app.state.database.sessions()
        return made

    def browser(self) -> httpx.AsyncClient:
        transport = Draining(app=self.app, raise_app_exceptions=False)
        return httpx.AsyncClient(transport=transport, base_url=SITE, headers=_SAME_ORIGIN)


@dataclass
class Person:
    id: uuid.UUID
    email: str
    totp_secret: str | None = None
    roles: list[str] = field(default_factory=list)


async def _no_breaches(prefix: str) -> str:
    """Have I Been Pwned's answer for a prefix it holds nothing under."""
    return ""


async def _site(url: str, **config: Any) -> tuple[FastAPI, CapturingMailer]:
    mail = CapturingMailer()
    made = create_app(
        config=make_config(database_url=url, **config), mailer=mail, breach_lookup=_no_breaches
    )
    return made, mail


async def _opened(app: FastAPI, mail: CapturingMailer) -> Site:
    made = Site(app, mail)
    async with made.db() as db:
        made.audit_from = await db.scalar(select(func.max(AuditEvent.id))) or 0
        # A mode saved by an earlier test would outrank the site's SIGN_UP_MODE.
        await db.execute(delete(SettingVersion).where(SettingVersion.module_id == sign_up.SECTION))
        await db.execute(delete(Setting).where(Setting.module_id == sign_up.SECTION))
        # Each test's list is its own: another's may be dated days ahead.
        await db.execute(delete(Token).where(Token.purpose == invites.PURPOSE))
        await db.commit()
    return made


@pytest_asyncio.fixture
async def site(migrated_url: str) -> AsyncIterator[Site]:
    app, mail = await _site(migrated_url)
    async with Client(app):
        yield await _opened(app, mail)


def _address() -> str:
    return f"in.{uuid.uuid4().hex[:10]}@site.test"


async def _person(
    site: Site,
    *role_ids: str,
    email: str | None = None,
    verified: bool = True,
    totp: bool = True,
    **columns: Any,
) -> Person:
    email = email or _address()
    secret = pyotp.random_base32() if totp else None
    held = list(role_ids or ("member",))
    async with site.db() as db:
        user = User(
            email=email,
            email_normal=normal_email(email),
            password_hash=await site.app.state.passwords.hash(PASSWORD),
            email_verified_at=clock.now() if verified else None,
            **columns,
        )
        db.add(user)
        await db.flush()
        db.add_all([UserRole(user_id=user.id, role_id=role) for role in held])
        if secret is not None:
            db.add(
                Totp(user_id=user.id, secret_sealed=crypto.seal(secret), confirmed_at=clock.now())
            )
        await db.commit()
        return Person(user.id, email, secret, held)


async def _role(site: Site, *permissions: str, name: str = "Helper") -> str:
    role_id = f"r-{uuid.uuid4().hex[:10]}"
    async with site.db() as db:
        db.add(Role(id=role_id, name=name))
        await db.flush()
        db.add_all([RolePermission(role_id=role_id, permission=key) for key in permissions])
        await db.commit()
    return role_id


async def _signed_in(site: Site, person: Person, password: str = PASSWORD) -> httpx.AsyncClient:
    browser = site.browser()
    body = (
        await browser.post("/api/auth/sign-in", json={"email": person.email, "password": password})
    ).json()
    if body["status"] == "second_factor":
        assert person.totp_secret is not None
        async with site.db() as db:  # the same 30 seconds may already have been used here
            await db.execute(update(Totp).where(Totp.user_id == person.id).values(last_step=0))
            await db.commit()
        code = pyotp.TOTP(person.totp_secret).now()  # the real time: codes ignore `clock`
        body = (
            await browser.post(
                "/api/auth/sign-in/second-factor",
                json={"challenge": body["challenge"], "totp": code},
            )
        ).json()
    assert body["status"] == "signed_in", body
    return browser


async def _owner(site: Site) -> tuple[Person, httpx.AsyncClient]:
    person = await _person(site, "member", "owner", display_name="Ro Vance")
    return person, await _signed_in(site, person)


async def _staff(site: Site, *permissions: str) -> tuple[Person, httpx.AsyncClient]:
    """Staff who may send invites, with `permissions` besides."""
    person = await _person(site, "member", await _role(site, *SENDER, *permissions))
    return person, await _signed_in(site, person)


async def _send(browser: httpx.AsyncClient, email: str, role: str = "editor") -> httpx.Response:
    return await browser.post(INVITES, json={"email": email, "role": role})


async def _sent(browser: httpx.AsyncClient, email: str, role: str = "editor") -> dict[str, Any]:
    response = await _send(browser, email, role)
    assert response.status_code == 201, response.text
    made: dict[str, Any] = response.json()
    return made


async def _mails(site: Site, email: str) -> list[Captured]:
    await site.app.state.worker.run_due(wait=0)
    return site.mail.to(email)


def _token_of(mail: Captured) -> str:
    (link,) = [word for word in mail.text.split() if "/auth/invite#token=" in word]
    return parse_qs(urlsplit(link).fragment)["token"][0]


async def _link(site: Site, email: str) -> str:
    """The token of the newest invite mailed to the address."""
    return _token_of((await _mails(site, email))[-1])


async def _invited(
    site: Site, browser: httpx.AsyncClient, email: str, role: str = "editor"
) -> tuple[str, str]:
    """An invite sent: its id, and the token in its mail."""
    made = await _sent(browser, email, role)
    return made["id"], await _link(site, email)


async def _accept(site: Site, token: str, password: str = FRESH) -> httpx.Response:
    return await site.browser().post(ACCEPT, json={"token": token, "password": password})


async def _reads(site: Site, token: str) -> httpx.Response:
    return await site.browser().post(READ, json={"token": token})


def _code(response: httpx.Response) -> tuple[int, str | None]:
    return response.status_code, response.json().get("code") if response.content else None


DEAD = (400, "auth.token_invalid")


async def _dead(site: Site, token: str) -> bool:
    """Neither route takes the token, and both say the same."""
    read, accepted = await _reads(site, token), await _accept(site, token)
    answers = {_code(read), _code(accepted)}
    if answers == {DEAD}:
        assert read.json()["detail"] == accepted.json()["detail"]
        return True
    return False


async def _account(site: Site, email: str) -> User | None:
    async with site.db() as db:
        found: User | None = await db.scalar(
            select(User).where(User.email_normal == normal_email(email))
        )
        return found


async def _roles(site: Site, user_id: uuid.UUID) -> dict[str, uuid.UUID | None]:
    async with site.db() as db:
        rows = await db.execute(
            select(UserRole.role_id, UserRole.granted_by_id).where(UserRole.user_id == user_id)
        )
        return {row.role_id: row.granted_by_id for row in rows}


async def _set_roles(site: Site, user_id: uuid.UUID, *role_ids: str) -> None:
    async with site.db() as db:
        await db.execute(delete(UserRole).where(UserRole.user_id == user_id))
        db.add_all([UserRole(user_id=user_id, role_id=role) for role in role_ids])
        await db.commit()


async def _audit(site: Site, action: str, invite: str) -> list[AuditEvent]:
    async with site.db() as db:
        return list(
            await db.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.action == action,
                    AuditEvent.target_type == "auth.invite",
                    AuditEvent.target_id == invite,
                    AuditEvent.id > site.audit_from,
                )
                .order_by(AuditEvent.id)
            )
        )


async def _until_one_waits_on_a_lock(site: Site, *, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    async with site.db() as db:
        while time.monotonic() < deadline:
            waiting = await db.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            )
            await db.rollback()
            if waiting:
                return True
            await asyncio.sleep(0.02)
    return False


# --- sending --------------------------------------------------------------------------


async def test_an_invite_is_mailed_and_listed_and_its_link_is_nowhere_else(site: Site) -> None:
    owner, browser = await _owner(site)
    email = f"New.{uuid.uuid4().hex[:8]}@Site.test"
    response = await _send(browser, f"  {email} ")
    assert response.status_code == 201, response.text
    made = response.json()
    sent = datetime.fromisoformat(made["sent_at"])
    assert made == {
        "id": made["id"],
        "email": email,
        "role": "editor",
        "invited_by": {"id": str(owner.id), "name": "Ro Vance"},
        "sent_at": made["sent_at"],
        "ends_at": (sent + timedelta(days=7)).isoformat(),
        "status": "waiting",
    }
    (mail,) = await _mails(site, email)
    token = _token_of(mail)
    assert "Ro Vance" in mail.text
    assert "Editor" in mail.text
    assert "7 days" in mail.text
    assert owner.email not in mail.subject + mail.text
    assert f"{SITE}/auth/invite#token={token}" in mail.text

    listed = await browser.get(INVITES)
    assert made in listed.json()["items"]
    assert token not in response.text + listed.text
    (entry,) = await _audit(site, "auth.invite.sent", made["id"])
    assert (entry.actor_id, entry.subject_id, entry.details) == (
        owner.id,
        None,
        {"role": "editor"},
    )
    async with site.db() as db:
        row = await db.get(Token, uuid.UUID(made["id"]))
        assert row is not None
        assert token not in f"{row.token_hash} {row.data}"


async def test_an_inviter_without_a_name_is_the_sites_team_never_their_address(site: Site) -> None:
    person, browser = await _staff(site)
    email = _address()
    made = await _sent(browser, email, "member")
    assert made["invited_by"] == {"id": str(person.id), "name": None}
    (mail,) = await _mails(site, email)
    assert person.email not in mail.text
    assert f"The team at {site.app.state.config.site_name}" in mail.text


async def test_a_role_that_doesnt_exist_is_refused(site: Site) -> None:
    _, browser = await _owner(site)
    assert _code(await _send(browser, _address(), "nobody")) == (422, "auth.role_unknown")


async def test_an_owner_is_never_made_by_invite(site: Site) -> None:
    _, browser = await _owner(site)
    email = _address()
    assert _code(await _send(browser, email, "owner")) == (422, "auth.invite_not_owner")
    assert await _mails(site, email) == []


@pytest.mark.parametrize("missing", SENDER)
async def test_sending_needs_both_permissions(site: Site, missing: str) -> None:
    """One to see who has an account, one to give a role."""
    held = await _role(site, *(key for key in SENDER if key != missing))
    browser = await _signed_in(site, await _person(site, "member", held))
    assert _code(await _send(browser, _address(), "member")) == (403, "kernel.forbidden")


async def test_nobody_sends_resends_or_revokes_above_what_they_hold(site: Site) -> None:
    _, owner = await _owner(site)
    above = await _role(site, "kernel.settings.manage")
    _, browser = await _staff(site)
    refused = (403, "auth.role_not_yours")
    assert _code(await _send(browser, _address(), above)) == refused
    invite, token = await _invited(site, owner, _address(), above)
    assert _code(await browser.post(f"{INVITES}/{invite}/resend")) == refused
    assert _code(await browser.delete(f"{INVITES}/{invite}")) == refused
    assert (await _reads(site, token)).status_code == 200  # and the link is as it was
    _, peer = await _staff(site, "kernel.settings.manage")
    assert (await _send(peer, _address(), above)).status_code == 201


async def test_an_address_with_an_account_is_refused(site: Site) -> None:
    _, browser = await _owner(site)
    there = await _person(site)
    response = await _send(browser, there.email.upper())
    assert _code(response) == (409, "auth.invite_has_account")
    assert await _mails(site, there.email) == []


async def test_an_unconfirmed_account_doesnt_stop_an_invite(site: Site) -> None:
    _, browser = await _owner(site)
    squatter = await _person(site, verified=False, totp=False)
    assert (await _send(browser, squatter.email)).status_code == 201


async def test_one_waiting_invite_an_address(site: Site) -> None:
    _, browser = await _owner(site)
    email = _address()
    _, token = await _invited(site, browser, email)
    assert _code(await _send(browser, email.upper(), "member")) == (409, "auth.invite_waiting")
    assert (await _reads(site, token)).json()["role"] == "editor"


async def test_one_that_ended_is_replaced(site: Site) -> None:
    owner, browser = await _owner(site)
    email = _address()
    old, stale = await _invited(site, browser, email)
    clock.advance(7 * DAY + 60)
    browser = await _signed_in(site, owner)
    new, token = await _invited(site, browser, email, "member")
    assert new != old
    assert await _dead(site, stale)
    listed = {item["id"] for item in (await browser.get(INVITES)).json()["items"]}
    assert new in listed
    assert old not in listed
    assert (await _accept(site, token)).status_code == 200


async def test_one_its_sender_could_no_longer_send_is_replaced(site: Site) -> None:
    """Listed as ended, so it's no invite waiting: staff who can't grant its
    role could neither resend nor revoke it, and it'd hold the address for days."""
    person, browser = await _staff(site, "kernel.settings.manage")
    above = await _role(site, "kernel.settings.manage")
    email = _address()
    old, stale = await _invited(site, browser, email, above)
    _, other = await _staff(site)
    waiting = (409, "auth.invite_waiting")
    assert _code(await _send(other, email, "member")) == waiting  # the control: still live
    await _set_roles(site, person.id, "member", await _role(site, *SENDER))
    assert _code(await other.delete(f"{INVITES}/{old}")) == (403, "auth.role_not_yours")
    new = await _sent(other, email, "member")
    assert new["id"] != old
    await _set_roles(site, person.id, *person.roles)  # the rank back, and the link still dead
    assert await _dead(site, stale)
    assert (await _accept(site, await _link(site, email))).status_code == 200
    made = await _account(site, email)
    assert made is not None
    assert set(await _roles(site, made.id)) == {"member"}


async def test_a_site_that_sends_no_mail_says_so_and_sends_nothing(site: Site) -> None:
    _, browser = await _owner(site)
    invite, _ = await _invited(site, browser, _address())
    email = _address()
    working, site.app.state.mailer = site.app.state.mailer, Checked(LogMailer())
    try:
        assert _code(await _send(browser, email)) == (503, "kernel.mail_off")
        assert _code(await browser.post(f"{INVITES}/{invite}/resend")) == (503, "kernel.mail_off")
        site.app.state.config = site.app.state.config.model_copy(update={"debug": True})
        assert (await _send(browser, email)).status_code == 201  # a developer's own machine
    finally:
        site.app.state.mailer = working
        site.app.state.config = site.app.state.config.model_copy(update={"debug": False})


async def test_20_sends_and_resends_an_hour_for_one_account(site: Site) -> None:
    _, browser = await _owner(site)
    invite = (await _sent(browser, _address()))["id"]
    assert (await browser.post(f"{INVITES}/{invite}/resend")).status_code == 200
    for _ in range(18):
        await _sent(browser, _address())
    refused = await _send(browser, _address())
    assert _code(refused) == (429, "kernel.rate_limited")
    assert int(refused.headers["retry-after"]) >= 1
    assert _code(await browser.post(f"{INVITES}/{invite}/resend")) == (429, "kernel.rate_limited")
    _, other = await _owner(site)
    assert (await _send(other, _address())).status_code == 201


async def test_3_mails_to_one_address_in_15_minutes(site: Site) -> None:
    _, browser = await _owner(site)
    email = _address()
    invite = (await _sent(browser, email))["id"]
    for _ in range(2):
        assert (await browser.post(f"{INVITES}/{invite}/resend")).status_code == 200
    _, other = await _owner(site)
    for _ in range(25):  # more than an hour's sends, and none of them counts
        refused = await other.post(f"{INVITES}/{invite}/resend")
        assert _code(refused) == (429, "kernel.rate_limited")
    assert int(refused.headers["retry-after"]) >= 1
    assert len(await _mails(site, email)) == 3
    for _ in range(20):
        await _sent(other, _address())
    assert _code(await _send(other, _address())) == (429, "kernel.rate_limited")


async def test_a_refused_send_counts_toward_no_limit(site: Site) -> None:
    _, browser = await _owner(site)
    there = await _person(site)
    for _ in range(25):
        assert (await _send(browser, there.email)).status_code == 409
    assert (await _send(browser, _address())).status_code == 201


# --- the list ------------------------------------------------------------------------


async def test_the_list_holds_whats_waiting_and_what_ended_unused_lately(site: Site) -> None:
    owner, browser = await _owner(site)
    used, token = await _invited(site, browser, _address())
    assert (await _accept(site, token)).status_code == 200
    revoked = (await _sent(browser, _address()))["id"]
    assert (await browser.delete(f"{INVITES}/{revoked}")).status_code == 204
    old = (await _sent(browser, _address()))["id"]
    clock.advance(30 * DAY)
    browser = await _signed_in(site, owner)
    ended = old  # 7 days live, then 23 ended
    waiting = (await _sent(browser, _address()))["id"]

    items = (await browser.get(INVITES, params={"limit": 100})).json()["items"]
    states = {item["id"]: item["status"] for item in items}
    assert states[waiting] == "waiting"
    assert states[ended] == "ended"
    assert used not in states
    assert revoked not in states
    assert items[0]["id"] == waiting  # the newest first

    clock.advance(7 * DAY + 60)  # the older one is now 30 days past its end
    browser = await _signed_in(site, owner)
    items = (await browser.get(INVITES, params={"limit": 100})).json()["items"]
    assert ended not in {item["id"] for item in items}


async def test_the_list_comes_in_pages(site: Site) -> None:
    _, browser = await _owner(site)
    made = []
    for _ in range(3):
        made.append((await _sent(browser, _address()))["id"])
        clock.advance(1)
    first = (await browser.get(INVITES, params={"limit": 2})).json()
    assert [item["id"] for item in first["items"]] == [made[2], made[1]]
    rest = await browser.get(INVITES, params={"limit": 1, "cursor": first["next_cursor"]})
    assert [item["id"] for item in rest.json()["items"]] == [made[0]]
    bad = await browser.get(INVITES, params={"cursor": "nonsense"})
    assert _code(bad) == (422, "kernel.invalid_request")


async def test_an_invite_whose_sender_could_no_longer_send_it_is_listed_as_ended(
    site: Site,
) -> None:
    _, owner = await _owner(site)
    person, browser = await _staff(site)
    invite, token = await _invited(site, browser, _address(), "member")
    await _set_roles(site, person.id, "member")
    items = (await owner.get(INVITES, params={"limit": 100})).json()["items"]
    assert {item["id"]: item["status"] for item in items}[invite] == "ended"
    assert await _dead(site, token)


# --- resending and revoking ------------------------------------------------------------


async def test_a_resend_is_a_new_link_for_7_days_from_whoever_resent_it(site: Site) -> None:
    first, browser = await _owner(site)
    email = _address()
    invite, stale = await _invited(site, browser, email)
    clock.advance(6 * DAY)
    second, other = await _owner(site)
    response = await other.post(f"{INVITES}/{invite}/resend")
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["id"], body["invited_by"]["id"]) == (invite, str(second.id))
    assert datetime.fromisoformat(body["ends_at"]) - datetime.fromisoformat(
        body["sent_at"]
    ) == timedelta(days=7)
    token = await _link(site, email)
    assert token != stale
    assert await _dead(site, stale)
    (entry,) = await _audit(site, "auth.invite.resent", invite)
    assert (entry.actor_id, entry.details) == (second.id, {"role": "editor"})
    # It stands on the second's word now, so the first may go.
    await _set_roles(site, first.id, "member")
    clock.advance(6 * DAY)
    assert (await _accept(site, token)).status_code == 200
    made = await _account(site, email)
    assert made is not None
    assert (await _roles(site, made.id))["editor"] == second.id


async def test_an_ended_invite_can_be_resent(site: Site) -> None:
    owner, browser = await _owner(site)
    email = _address()
    invite, _ = await _invited(site, browser, email)
    clock.advance(8 * DAY)
    browser = await _signed_in(site, owner)
    assert (await browser.post(f"{INVITES}/{invite}/resend")).status_code == 200
    assert (await _accept(site, await _link(site, email))).status_code == 200


async def test_a_resend_is_refused_once_the_address_has_an_account(site: Site) -> None:
    _, browser = await _owner(site)
    email = _address()
    invite = (await _sent(browser, email))["id"]
    await _person(site, email=email)
    response = await browser.post(f"{INVITES}/{invite}/resend")
    assert _code(response) == (409, "auth.invite_has_account")


async def test_a_revoked_link_is_dead_and_audited(site: Site) -> None:
    owner, browser = await _owner(site)
    email = _address()
    invite, token = await _invited(site, browser, email)
    assert (await browser.delete(f"{INVITES}/{invite}")).status_code == 204
    assert await _dead(site, token)
    (entry,) = await _audit(site, "auth.invite.revoked", invite)
    assert (entry.actor_id, entry.details) == (owner.id, {"role": "editor"})
    gone = (404, "auth.invite_not_found")
    assert _code(await browser.delete(f"{INVITES}/{invite}")) == gone
    assert _code(await browser.post(f"{INVITES}/{invite}/resend")) == gone
    assert _code(await browser.delete(f"{INVITES}/{uuid.uuid4()}")) == gone
    assert (await _send(browser, email)).status_code == 201  # and the address is free


async def test_only_an_invite_is_found_by_its_id(site: Site) -> None:
    """The row of any other one-time token is no invite."""
    _, browser = await _owner(site)
    there = await _person(site)
    async with site.db() as db:
        await tokens.issue(
            db, "reset_password", there.id, there.email, lifetime=timedelta(minutes=30)
        )
        other = await db.scalar(select(Token.id).where(Token.user_id == there.id))
        await db.commit()
    assert (await browser.delete(f"{INVITES}/{other}")).status_code == 404
    assert (await browser.post(f"{INVITES}/{other}/resend")).status_code == 404


async def test_sending_and_resending_want_a_recent_sign_in_and_revoking_doesnt(
    site: Site,
) -> None:
    _, browser = await _owner(site)
    invite = (await _sent(browser, _address()))["id"]
    clock.advance(11 * 60)
    wanted = (403, "auth.step_up_required")
    assert _code(await _send(browser, _address())) == wanted
    assert _code(await browser.post(f"{INVITES}/{invite}/resend")) == wanted
    assert (await browser.delete(f"{INVITES}/{invite}")).status_code == 204


# --- the link ------------------------------------------------------------------------


async def test_reading_the_link_says_what_it_offers_and_changes_nothing(site: Site) -> None:
    _, browser = await _owner(site)
    role = await _role(site, name="Artist")
    email = _address()
    made = await _sent(browser, email, role)
    token = await _link(site, email)
    for _ in range(2):
        response = await _reads(site, token)
        assert response.status_code == 200, response.text
        assert response.json() == {
            "email": email,
            "role": role,
            "role_name": "Artist",
            "ends_at": made["ends_at"],
        }
    assert await _account(site, email) is None


@pytest.mark.parametrize("mode", ["open", "invite", "closed"])
async def test_an_invite_makes_a_confirmed_account_in_every_sign_up_mode(
    migrated_url: str, mode: str
) -> None:
    app, mail = await _site(migrated_url, sign_up_mode=mode)
    async with Client(app):
        site = await _opened(app, mail)
        async with site.db() as db:
            assert await sign_up.sign_up_mode(db) == mode
        owner, browser = await _owner(site)
        email = f"New.{uuid.uuid4().hex[:8]}@Site.test"
        invite, token = await _invited(site, browser, email)
        visitor = site.browser()
        response = await visitor.post(ACCEPT, json={"token": token, "password": FRESH})
        assert response.status_code == 200, response.text
        assert response.json() == {"status": "invite_accepted"}
        assert "set-cookie" not in response.headers  # it signs nobody in
        made = await _account(site, email)
        assert made is not None
        assert (made.email, made.status) == (email, "active")
        assert made.email_verified_at is not None
        assert await _roles(site, made.id) == {"member": owner.id, "editor": owner.id}
        (entry,) = await _audit(site, "auth.invite.accepted", invite)
        assert (entry.actor_id, entry.subject_id, entry.details) == (
            made.id,
            made.id,
            {"role": "editor"},
        )
        await _signed_in(site, Person(made.id, email), FRESH)
        assert await _dead(site, token)


async def test_what_accepting_emits(site: Site, heard: Heard) -> None:
    _, browser = await _owner(site)
    for role in ("editor", "member"):
        email = _address()
        _, token = await _invited(site, browser, email, role)
        assert (await _accept(site, token)).status_code == 200
        made = await _account(site, email)
        assert made is not None
        mine = [
            (name, payload)
            for name, payload in await heard.drain()
            if payload.get("user_id") == str(made.id)
        ]
        changed = {"user_id": str(made.id), "added": ["editor"], "removed": []}
        assert sorted(mine, key=lambda event: event[0]) == [
            ("auth.user.created", {"user_id": str(made.id)}),
            *([("auth.user.role_changed", changed)] if role == "editor" else []),
            ("auth.user.verified", {"user_id": str(made.id), "email": email}),
        ]


async def test_a_link_lasts_7_days(site: Site) -> None:
    _, browser = await _owner(site)
    first, second = _address(), _address()
    _, lasting = await _invited(site, browser, first)
    _, late = await _invited(site, browser, second)
    clock.advance(7 * DAY - 60)
    assert (await _accept(site, lasting)).status_code == 200
    clock.advance(120)
    assert await _dead(site, late)


@pytest.mark.parametrize("token", ["", "x", "A" * 43, "A" * 128])
async def test_a_token_never_issued_gets_the_same_answer(site: Site, token: str) -> None:
    assert await _dead(site, token)


async def test_another_purposes_token_is_no_invite(site: Site) -> None:
    there = await _person(site)
    async with site.db() as db:
        token = await tokens.issue(
            db, "reset_password", there.id, there.email, lifetime=timedelta(minutes=30)
        )
        await db.commit()
    assert await _dead(site, token)


async def test_a_refused_password_leaves_the_link_working(site: Site) -> None:
    _, browser = await _owner(site)
    email = _address()
    _, token = await _invited(site, browser, email)
    assert _code(await _accept(site, token, "short")) == (422, "auth.password_rejected")
    assert _code(await _accept(site, token, email)) == (422, "auth.password_rejected")
    assert await _account(site, email) is None
    assert (await _accept(site, token)).status_code == 200


@pytest.mark.parametrize("path", [READ, ACCEPT])
async def test_10_tries_a_minute_for_one_address(site: Site, path: str) -> None:
    browser = site.browser()
    body = {"token": "A" * 43, "password": FRESH}
    codes = [(await browser.post(path, json=body)).status_code for _ in range(11)]
    assert codes == [400] * 10 + [429]


# --- what ends one early ---------------------------------------------------------------


async def test_a_senders_lost_rank_ends_the_invite_until_its_back(site: Site) -> None:
    """The role carries what the sender held then and doesn't now."""
    person, browser = await _staff(site, "kernel.settings.manage")
    above = await _role(site, "kernel.settings.manage")
    _, token = await _invited(site, browser, _address(), above)
    await _set_roles(site, person.id, "member", await _role(site, *SENDER))
    assert await _dead(site, token)
    await _set_roles(site, person.id, *person.roles)
    assert (await _accept(site, token)).status_code == 200


@pytest.mark.parametrize("missing", SENDER)
async def test_a_sender_who_may_send_no_more_ends_the_invite(site: Site, missing: str) -> None:
    person, browser = await _staff(site)
    _, token = await _invited(site, browser, _address(), "member")
    left = await _role(site, *(key for key in SENDER if key != missing))
    await _set_roles(site, person.id, "member", left)
    assert await _dead(site, token)


async def test_a_role_raised_above_its_sender_ends_the_invite(site: Site) -> None:
    _, browser = await _staff(site)
    role = await _role(site)
    _, token = await _invited(site, browser, _address(), role)
    async with site.db() as db:
        db.add(RolePermission(role_id=role, permission="kernel.settings.manage"))
        await db.commit()
    assert await _dead(site, token)


async def test_a_sender_without_a_second_factor_ends_the_invite(site: Site) -> None:
    """They couldn't reach the admin now, so their word grants nothing."""
    person, browser = await _owner(site)
    _, token = await _invited(site, browser, _address())
    async with site.db() as db:
        await db.execute(delete(Totp).where(Totp.user_id == person.id))
        await db.commit()
    assert await _dead(site, token)


async def test_a_suspension_ends_its_senders_invites_for_good(site: Site) -> None:
    _, owner = await _owner(site)
    person, browser = await _staff(site)
    _, token = await _invited(site, browser, _address(), "member")
    path = f"/api/auth/admin/users/{person.id}"
    assert (await owner.post(f"{path}/suspend", json={"reason": "other"})).status_code == 200
    assert await _dead(site, token)
    assert (await owner.post(f"{path}/restore")).status_code == 200
    assert await _dead(site, token)
    _, theirs = await _invited(site, owner, _address())  # no one else's
    assert (await _reads(site, theirs)).status_code == 200


async def test_a_senders_account_takes_its_invites_with_it(site: Site) -> None:
    person, browser = await _staff(site)
    invite, token = await _invited(site, browser, _address(), "member")
    async with site.db() as db:
        await db.execute(delete(User).where(User.id == person.id))
        await db.commit()
        assert await db.get(Token, uuid.UUID(invite)) is None
    assert await _dead(site, token)


async def test_a_deleted_role_ends_its_invites_even_if_one_comes_back(site: Site) -> None:
    _, browser = await _owner(site)
    role = await _role(site)
    _, token = await _invited(site, browser, _address(), role)
    _, other = await _invited(site, browser, _address())
    assert (await browser.delete(f"/api/auth/admin/roles/{role}")).status_code == 204
    assert await _dead(site, token)
    async with site.db() as db:  # the same id again, with more in it
        db.add(Role(id=role, name="Not the same"))
        await db.commit()
    assert await _dead(site, token)
    assert (await _reads(site, other)).status_code == 200


# --- an account already at the address --------------------------------------------------


async def test_an_unconfirmed_account_is_claimed_with_nothing_left_to_who_made_it(
    site: Site, heard: Heard
) -> None:
    owner, browser = await _owner(site)
    squatter = await _person(site, verified=False, totp=False, display_name="Not Them")
    theirs = await _signed_in(site, squatter)
    async with site.db() as db:
        left = {
            purpose: await tokens.issue(
                db, purpose, squatter.id, squatter.email, lifetime=timedelta(days=7), data=data
            )
            for purpose, data in {
                # Whoever made it ticked the news box: the invitee never said yes (decision 0104).
                "verify_email": {"news": True},
                "reset_password": {},
                "magic_link": {},
                "email_change": {"kind": "undo", "email": "other@site.test"},
            }.items()
        }
        db.add(Totp(user_id=squatter.id, secret_sealed=crypto.seal("A" * 32)))  # never confirmed
        await db.commit()
    invite, token = await _invited(site, browser, squatter.email)
    await heard.drain()
    heard.seen.clear()
    assert (await _accept(site, token)).status_code == 200

    made = await _account(site, squatter.email)
    assert made is not None
    assert made.id == squatter.id
    assert made.email_verified_at is not None
    assert made.display_name is None
    assert await _roles(site, made.id) == {"member": None, "editor": owner.id}
    who = await theirs.get("/api/auth/session")
    assert who.json()["user"] is None
    old = await site.browser().post(
        "/api/auth/sign-in", json={"email": squatter.email, "password": PASSWORD}
    )
    assert _code(old) == (401, "auth.invalid_credentials")
    await _signed_in(site, Person(made.id, squatter.email), FRESH)
    async with site.db() as db:
        live = await db.scalar(
            select(func.count())
            .select_from(Token)
            .where(Token.user_id == squatter.id, Token.used_at.is_(None))
        )
        assert live == 0, left
        assert await db.scalar(select(func.count(Totp.user_id)).filter_by(user_id=made.id)) == 0
    names = [name for name, payload in await heard.drain() if payload["user_id"] == str(made.id)]
    assert sorted(names) == ["auth.user.role_changed", "auth.user.verified"]
    (entry,) = await _audit(site, "auth.invite.accepted", invite)
    assert entry.details == {"role": "editor", "claimed": True}


async def test_a_claimed_account_isnt_kept_waiting_for_a_strangers_guesses(site: Site) -> None:
    _, browser = await _owner(site)
    squatter = await _person(site, verified=False, totp=False)
    for _ in range(5):
        await site.browser().post(
            "/api/auth/sign-in", json={"email": squatter.email, "password": "a wrong password 1"}
        )
    _, token = await _invited(site, browser, squatter.email)
    assert (await _accept(site, token)).status_code == 200
    await _signed_in(site, Person(squatter.id, squatter.email), FRESH)


async def test_an_accept_stands_when_the_limits_store_fails_after_it(
    site: Site, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The account is made and the link used by then: an error would send the
    invitee back to a dead link."""
    _, browser = await _owner(site)
    email = _address()
    _, token = await _invited(site, browser, email)

    async def down(*_: object) -> None:
        raise ConnectionError(f"the store is down for {email}")

    monkeypatch.setattr(site.app.state.limiter, "forget", down)
    with caplog.at_level("WARNING"):
        assert (await _accept(site, token)).status_code == 200
    assert "ConnectionError" in caplog.text
    assert email not in caplog.text
    await _signed_in(site, Person(uuid.uuid4(), email), FRESH)


async def _with_passkey(db: AsyncSession, user_id: uuid.UUID) -> None:
    db.add(Passkey(user_id=user_id, credential_id=uuid.uuid4().bytes, public_key=b"k", name="Key"))


async def _with_totp(db: AsyncSession, user_id: uuid.UUID) -> None:
    db.add(Totp(user_id=user_id, secret_sealed=crypto.seal("A" * 32), confirmed_at=clock.now()))


async def _with_provider(db: AsyncSession, user_id: uuid.UUID) -> None:
    db.add(Identity(user_id=user_id, provider="google", subject=uuid.uuid4().hex))


async def _with_role(db: AsyncSession, user_id: uuid.UUID) -> None:
    db.add(UserRole(user_id=user_id, role_id="editor"))


async def _confirmed(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(update(User).where(User.id == user_id).values(email_verified_at=clock.now()))


async def _suspended(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(update(User).where(User.id == user_id).values(status="suspended"))


async def _deleting(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(User)
        .where(User.id == user_id)
        .values(status="deleting", deletion_due_at=clock.now() + timedelta(days=14))
    )


@pytest.mark.parametrize(
    "with_",
    [_with_passkey, _with_totp, _with_provider, _with_role, _confirmed, _suspended, _deleting],
    ids=lambda made: made.__name__.strip("_"),
)
async def test_an_account_with_more_to_it_is_left_as_it_was(site: Site, with_: Any) -> None:
    """Refused when sending, and when it came to be so after."""
    _, browser = await _owner(site)
    email = _address()
    invite, token = await _invited(site, browser, email)
    there = await _person(site, email=email, verified=False, totp=False)
    async with site.db() as db:
        await with_(db, there.id)
        await db.commit()
    before, roles = await _account(site, email), await _roles(site, there.id)
    assert before is not None
    refused = (409, "auth.invite_has_account")
    assert _code(await _accept(site, token)) == refused
    after = await _account(site, email)
    assert after is not None
    assert (after.password_hash, after.status, after.email_verified_at, after.session_epoch) == (
        before.password_hash,
        before.status,
        before.email_verified_at,
        before.session_epoch,
    )
    assert await _roles(site, there.id) == roles
    assert await _audit(site, "auth.invite.accepted", invite) == []
    assert (await browser.delete(f"{INVITES}/{invite}")).status_code == 204  # still unused
    assert _code(await _send(browser, email)) == refused


# --- races ---------------------------------------------------------------------------


async def test_one_link_opened_twice_at_once_makes_one_account(site: Site) -> None:
    _, browser = await _owner(site)
    email = _address()
    _, token = await _invited(site, browser, email)
    answers = await asyncio.gather(_accept(site, token), _accept(site, token, PASSWORD))
    assert sorted(_code(answer) for answer in answers) == [(200, None), DEAD]


async def test_two_invites_to_one_address_at_once_leave_one(site: Site) -> None:
    (_, one), (_, two) = await _owner(site), await _owner(site)
    email = _address()
    answers = await asyncio.gather(_send(one, email), _send(two, email, "member"))
    assert sorted(_code(answer) for answer in answers) == [
        (201, None),
        (409, "auth.invite_waiting"),
    ]
    assert len(await _mails(site, email)) == 1


async def test_a_send_at_the_same_moment_waits_on_the_index_and_counts_toward_no_limit(
    site: Site,
) -> None:
    """Past its own look for one waiting, only `uq_auth_token_live_invite` can
    stop the second: without it the send wouldn't wait."""
    sender, _ = await _owner(site)
    email = _address()

    async def sending(db: AsyncSession) -> None:
        await tokens.issue(
            db,
            invites.PURPOSE,
            sender.id,
            email,
            data={"email": email, "role": "editor"},
            lifetime=invites.LIFETIME,
        )
        await db.flush()

    _, other = await _owner(site)
    response = await _held_while(site, sending, _send(other, email))
    assert _code(response) == (409, "auth.invite_waiting")
    async with site.db() as db:
        (held,) = await db.scalars(select(Token.id).where(Token.email_normal == email))
    assert (await other.delete(f"{INVITES}/{held}")).status_code == 204
    again = (await _sent(other, email))["id"]
    for _ in range(2):  # all 3 of the address's mails are still there
        assert (await other.post(f"{INVITES}/{again}/resend")).status_code == 200


async def _held_while(site: Site, holding: Any, request: Any) -> httpx.Response:
    """Runs `holding` in a transaction left open until `request` waits on a
    lock it took, then commits it and gives the request's answer."""
    async with site.db() as db:
        await holding(db)
        started = asyncio.create_task(request)
        waited = await _until_one_waits_on_a_lock(site)
        await db.commit()
        response: httpx.Response = await started
    assert waited, "the request never waited: it takes no lock here"
    return response


async def test_a_suspension_being_written_ends_an_accept_at_the_same_moment(site: Site) -> None:
    chief, _ = await _owner(site)
    person, browser = await _staff(site)
    email = _address()
    _, token = await _invited(site, browser, email, "member")

    async def suspending(db: AsyncSession) -> None:
        actor = await db.get(User, chief.id)
        assert actor is not None
        await moderation.suspend(db, person.id, actor=actor, reason="other")

    assert _code(await _held_while(site, suspending, _accept(site, token))) == DEAD
    assert await _account(site, email) is None


async def test_a_senders_roles_going_at_the_same_moment_end_an_accept(site: Site) -> None:
    """Judged when the link was looked up, then again once its sender is locked."""
    person, browser = await _staff(site)
    email = _address()
    _, token = await _invited(site, browser, email, "member")

    async def taking_away(db: AsyncSession) -> None:
        await db.execute(select(User.id).where(User.id == person.id).with_for_update())
        await db.execute(
            delete(UserRole).where(UserRole.user_id == person.id, UserRole.role_id != "member")
        )

    assert _code(await _held_while(site, taking_away, _accept(site, token))) == DEAD
    assert await _account(site, email) is None


async def test_a_suspension_being_written_stops_a_send_at_the_same_moment(site: Site) -> None:
    """Else the invite would be written after the suspension voided the others."""
    chief, _ = await _owner(site)
    person, browser = await _staff(site)
    email = _address()

    async def suspending(db: AsyncSession) -> None:
        actor = await db.get(User, chief.id)
        assert actor is not None
        await moderation.suspend(db, person.id, actor=actor, reason="other")

    response = await _held_while(site, suspending, _send(browser, email, "member"))
    assert response.status_code == 409, response.text
    async with site.db() as db:
        found = select(func.count()).select_from(Token).where(Token.email_normal == email)
        assert await db.scalar(found) == 0


async def test_a_senders_roles_going_at_the_same_moment_stop_a_send(site: Site) -> None:
    """Even to `member`, which is no rank: the link would be dead on arrival."""
    person, browser = await _staff(site)
    email = _address()

    async def taking_away(db: AsyncSession) -> None:
        await db.execute(select(User.id).where(User.id == person.id).with_for_update())
        await db.execute(
            delete(UserRole).where(UserRole.user_id == person.id, UserRole.role_id != "member")
        )

    response = await _held_while(site, taking_away, _send(browser, email, "member"))
    assert _code(response) == (403, "kernel.forbidden")
    assert await _mails(site, email) == []
    async with site.db() as db:
        found = select(func.count()).select_from(Token).where(Token.email_normal == email)
        assert await db.scalar(found) == 0


async def test_a_role_being_raised_is_waited_for_by_an_accept(site: Site) -> None:
    """Judged on what the role carries when it's given, never a moment before."""
    _, browser = await _staff(site)
    role = await _role(site)
    email = _address()
    _, token = await _invited(site, browser, email, role)

    async def raising(db: AsyncSession) -> None:  # as `roles.change_role` locks it
        await db.execute(select(Role.id).where(Role.id == role).with_for_update(key_share=True))
        db.add(RolePermission(role_id=role, permission="kernel.settings.manage"))
        await db.flush()

    assert _code(await _held_while(site, raising, _accept(site, token))) == DEAD
    assert await _account(site, email) is None


async def test_a_change_to_the_senders_own_role_and_an_accept_never_deadlock(site: Site) -> None:
    """A change locks the role, then its holders; the accept takes them in the
    same order when the role offered is the sender's own."""
    person, browser = await _staff(site)
    own = person.roles[-1]
    email = _address()
    _, token = await _invited(site, browser, email, own)
    async with site.db() as db:
        await db.execute(select(Role.id).where(Role.id == own).with_for_update(key_share=True))
        db.add(RolePermission(role_id=own, permission="kernel.settings.manage"))
        await db.flush()
        accepting = asyncio.create_task(_accept(site, token))
        assert await _until_one_waits_on_a_lock(site)
        await db.execute(
            update(User)
            .where(User.id == person.id)
            .values(role_version=User.role_version + 1)
            .execution_options(synchronize_session=False)
        )
        await db.commit()
    assert (await accepting).status_code == 200  # the sender holds what was added


async def test_a_role_being_deleted_ends_an_accept_at_the_same_moment(site: Site) -> None:
    _, browser = await _owner(site)
    role = await _role(site)
    email = _address()
    _, token = await _invited(site, browser, email, role)

    async def deleting(db: AsyncSession) -> None:
        await db.execute(select(Role.id).where(Role.id == role).with_for_update())
        await tokens.void_invites_to(db, role)
        await db.execute(delete(Role).where(Role.id == role))

    assert _code(await _held_while(site, deleting, _accept(site, token))) == DEAD
    assert await _account(site, email) is None


async def test_a_revoke_being_written_ends_an_accept_at_the_same_moment(site: Site) -> None:
    _, browser = await _owner(site)
    email = _address()
    invite, token = await _invited(site, browser, email)

    async def revoking(db: AsyncSession) -> None:
        await db.execute(
            update(Token).where(Token.id == uuid.UUID(invite)).values(used_at=clock.now())
        )

    assert _code(await _held_while(site, revoking, _accept(site, token))) == DEAD
    assert await _account(site, email) is None


async def test_an_address_signed_up_at_the_same_moment_is_claimed(site: Site) -> None:
    """The sign-up commits between the accept's look and its insert."""
    _, browser = await _owner(site)
    email = _address()
    _, token = await _invited(site, browser, email)

    async def signing_up(db: AsyncSession) -> None:
        user = User(email=email, email_normal=email, password_hash="theirs")
        db.add(user)
        await db.flush()
        db.add(UserRole(user_id=user.id, role_id="member"))

    response = await _held_while(site, signing_up, _accept(site, token))
    assert response.status_code == 200, response.text
    made = await _account(site, email)
    assert made is not None
    assert made.email_verified_at is not None
    assert made.password_hash != "theirs"
    assert set(await _roles(site, made.id)) == {"member", "editor"}


# --- keeping ---------------------------------------------------------------------------


def _context(site: Site) -> jobs.Context:
    return jobs.Context(uuid.uuid4(), invites.PRUNE.name, 1, site.app.state.database, LogMailer())


def test_the_prune_is_one_of_the_kernels_nightly_jobs() -> None:
    assert invites.PRUNE in KERNEL_JOBS
    assert invites.PRUNE.name == "kernel.prune_invites"
    assert invites.PRUNE.schedule is not None
    assert invites.PRUNE.schedule.line == "13 4 * * *"


async def test_every_invite_goes_30_days_after_its_end_and_no_other_token(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(invites, "BATCH", 2)
    owner, browser = await _owner(site)
    old = [uuid.UUID((await _sent(browser, _address()))["id"]) for _ in range(3)]
    used, token = await _invited(site, browser, _address())
    assert (await _accept(site, token)).status_code == 200
    old.append(uuid.UUID(used))
    async with site.db() as db:
        await tokens.issue(
            db, "reset_password", owner.id, owner.email, lifetime=timedelta(minutes=30)
        )
        kept = await db.scalar(
            select(Token.id).where(Token.user_id == owner.id, Token.purpose == "reset_password")
        )
        await db.commit()
    clock.advance(DAY)
    browser = await _signed_in(site, owner)
    young = uuid.UUID((await _sent(browser, _address()))["id"])

    async def left() -> set[uuid.UUID]:
        async with site.db() as db:
            return set(await db.scalars(select(Token.id).where(Token.id.in_([*old, young, kept]))))

    clock.advance(36 * DAY - 3600)  # an hour short of 30 days past the older ones' end
    await invites.PRUNE.run(_context(site), {})
    assert await left() == {*old, young, kept}
    clock.advance(2 * 3600)
    await invites.PRUNE.run(_context(site), {})
    assert await left() == {young, kept}


async def test_an_invite_resent_while_the_prune_runs_is_kept(site: Site) -> None:
    """The prune picked it as 30 days over, then waited for the resend."""
    _, browser = await _owner(site)
    invite = uuid.UUID((await _sent(browser, _address()))["id"])
    clock.advance(38 * DAY)
    async with site.db() as db:
        await db.execute(
            update(Token)
            .where(Token.id == invite)
            .values(created_at=clock.now(), expires_at=clock.now() + invites.LIFETIME)
        )
        pruning = asyncio.create_task(invites.PRUNE.run(_context(site), {}))
        waited = await _until_one_waits_on_a_lock(site)
        await db.commit()
        await pruning
    assert waited
    async with site.db() as db:
        assert await db.scalar(select(Token.id).where(Token.id == invite)) == invite


async def test_deleting_an_account_deletes_the_invites_sent_to_its_address(site: Site) -> None:
    from kernel.auth import deletion

    _, browser = await _owner(site)
    email = _address()
    invite, token = await _invited(site, browser, email)
    assert (await _accept(site, token)).status_code == 200
    other = (await _sent(browser, _address()))["id"]
    made = await _account(site, email)
    assert made is not None
    async with site.db() as db:
        await db.execute(
            update(User)
            .where(User.id == made.id)
            .values(status="deleting", deletion_due_at=clock.now() - timedelta(seconds=1))
        )
        await db.commit()
    await deletion.DELETE.run(
        jobs.Context(uuid.uuid4(), deletion.DELETE.name, 1, site.app.state.database, LogMailer()),
        {},
    )
    async with site.db() as db:
        assert await db.get(User, made.id) is None
        assert await db.get(Token, uuid.UUID(invite)) is None
        assert await db.get(Token, uuid.UUID(other)) is not None


async def test_a_claimed_session_row_is_gone_too(site: Site) -> None:
    _, browser = await _owner(site)
    squatter = await _person(site, verified=False, totp=False)
    await _signed_in(site, squatter)
    _, token = await _invited(site, browser, squatter.email)
    assert (await _accept(site, token)).status_code == 200
    async with site.db() as db:
        found = select(func.count()).select_from(Session).where(Session.user_id == squatter.id)
        assert await db.scalar(found) == 0
