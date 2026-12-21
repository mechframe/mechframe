"""Signing in with an outside provider (SPEC.md 14.2 to 14.4; decision 0095;
`dev plans/contracts/k2-oauth.md` §7): what the contract suite can't see from
outside. Each ID token check refuses its own spoiling, a known identity with
a second factor goes through that step, each sign-up mode, linking and
unlinking with their rules, audit and mail, the name kept once, what a state
row keeps, and the owner's page for the keys.

Every sign-in here goes through the harness's fake provider's real flow: the
start's redirect, the fake's approval of that very request (a code bound to
it), and the callback. No test reaches Google.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import httpx2
import pyotp
import pytest
import pytest_asyncio
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from harness.oauth_fake import (
    CLIENT_ID,
    CLIENT_SECRET,
    DISCORD_ME,
    GITHUB_EMAILS,
    GITHUB_TOKEN,
    GITHUB_USER,
    JWKS,
    FakeDiscord,
    FakeGitHub,
    FakeOAuth,
)
from kernel import clock, crypto
from kernel.app import create_app
from kernel.auth import accounts, oauth
from kernel.auth.accounts import normal_email
from kernel.auth.hashing import keyed_hash
from kernel.auth.models import AuditEvent, Identity, Token, Totp, User, UserRole
from kernel.email import CapturingMailer
from kernel.models import Setting, SettingVersion

from .conftest import SITE, Client, Draining, Heard, make_config

PASSWORD = "quiet orbit lantern 4471 marsh"
_SAME_ORIGIN = {"Origin": SITE, "Sec-Fetch-Site": "same-origin"}
START = "/api/auth/oauth/test/start"
#: What a browser sends when it opens a page.
PAGE = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
_SECTIONS = (oauth.SECTION, "kernel.auth")


@pytest.fixture(autouse=True)
def _clock() -> Iterator[None]:
    clock.reset()
    yield
    clock.reset()


@dataclass
class Site:
    app: FastAPI
    mail: CapturingMailer
    fake: FakeOAuth
    audit_from: int = 0

    def db(self) -> AsyncSession:
        made: AsyncSession = self.app.state.database.sessions()
        return made

    def browser(self) -> httpx.AsyncClient:
        transport = Draining(app=self.app, raise_app_exceptions=False)
        return httpx.AsyncClient(transport=transport, base_url=SITE, headers=_SAME_ORIGIN)


async def _forget_saved(site: Site) -> None:
    """A mode or keys saved by an earlier test would outrank this site's config."""
    async with site.db() as db:
        await db.execute(delete(SettingVersion).where(SettingVersion.module_id.in_(_SECTIONS)))
        await db.execute(delete(Setting).where(Setting.module_id.in_(_SECTIONS)))
        await db.commit()


@asynccontextmanager
async def _site(url: str, fake: FakeOAuth | None = None, **config: Any) -> AsyncIterator[Site]:
    """A site with the fake `test` provider on; `fake`, when given (Discord's),
    answers every call to a provider in its place."""
    mail = CapturingMailer()
    # No provider's pair from the machine's environment or .env unless a test gives one (CodeRabbit on #235).
    chosen = {
        "sign_up_mode": "open",
        "oauth_google_client_id": "",
        "oauth_google_client_secret": SecretStr(""),
        "oauth_discord_client_id": "",
        "oauth_discord_client_secret": SecretStr(""),
        "oauth_github_client_id": "",
        "oauth_github_client_secret": SecretStr(""),
    } | config
    app = create_app(config=make_config(database_url=url, **chosen), mailer=mail)
    test_fake = FakeOAuth(site_url=SITE)
    fake = fake or test_fake
    provider_before = oauth.install_provider(test_fake.provider, test_fake.keys)
    transport_before = oauth.use_transport(fake.transport)
    try:
        async with Client(app):
            made = Site(app, mail, fake)
            await _forget_saved(made)
            async with made.db() as db:
                made.audit_from = await db.scalar(select(func.max(AuditEvent.id))) or 0
            try:
                yield made
            finally:  # a failed test's saved keys mustn't outlive it (CodeRabbit on #235)
                await _forget_saved(made)
    finally:
        oauth.use_transport(transport_before)
        oauth.restore_provider("test", provider_before)


@pytest_asyncio.fixture
async def site(migrated_url: str) -> AsyncIterator[Site]:
    async with _site(migrated_url) as made:
        yield made


def _subject() -> str:
    return f"sub-{uuid.uuid4().hex[:12]}"


def _address() -> str:
    return f"ada.{uuid.uuid4().hex[:10]}@site.test"


async def _account(
    site: Site,
    *,
    email: str | None = None,
    verified: bool = True,
    password: bool = True,
    name: str | None = None,
    roles: tuple[str, ...] = ("member",),
) -> tuple[uuid.UUID, str]:
    email = email or _address()
    async with site.db() as db:
        user = User(
            email=email,
            email_normal=normal_email(email),
            password_hash=await site.app.state.passwords.hash(PASSWORD) if password else None,
            email_verified_at=clock.now() if verified else None,
            display_name=name,
        )
        db.add(user)
        await db.flush()
        for role in roles:
            db.add(UserRole(user_id=user.id, role_id=role))
        await db.commit()
        return user.id, email


async def _signed_in(site: Site, email: str) -> httpx.AsyncClient:
    browser = site.browser()
    signed = await browser.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})
    assert signed.json()["status"] == "signed_in", signed.text
    return browser


async def _flow(
    site: Site,
    browser: httpx.AsyncClient,
    *,
    subject: str,
    email: str | None,
    verified: bool = True,
    name: str | None = None,
    next_: str = "/account",
    link: bool = False,
    provider: str = "test",
) -> httpx.Response:
    """Start, approve that very request at the fake provider, call back."""
    params = {"next": next_} | ({"link": "1"} if link else {})
    start = await browser.get(f"/api/auth/oauth/{provider}/start", params=params)
    assert start.status_code == 302, start.text
    seen = site.fake.saw_authorize(start.headers["location"])
    assert seen is not None
    back = site.fake.approve(seen.challenge, subject, email, verified, name)
    assert back is not None
    return await browser.get(back)


async def _who(browser: httpx.AsyncClient) -> dict[str, Any] | None:
    found: dict[str, Any] | None = (await browser.get("/api/auth/session")).json()["user"]
    return found


async def _audit(site: Site, action: str) -> list[AuditEvent]:
    async with site.db() as db:
        found = await db.scalars(
            select(AuditEvent)
            .where(AuditEvent.action == action, AuditEvent.id > site.audit_from)
            .order_by(AuditEvent.id)
        )
        return list(found)


async def _identities(site: Site, user_id: uuid.UUID) -> list[Identity]:
    async with site.db() as db:
        return list(await db.scalars(select(Identity).where(Identity.user_id == user_id)))


async def _user(site: Site, user_id: uuid.UUID) -> User:
    async with site.db() as db:
        found = await db.get(User, user_id)
        assert found is not None
        return found


def _failed_reasons(events: list[AuditEvent]) -> list[str]:
    return [event.details["reason"] for event in events if event.result == "failure"]


# --- a sign-in, and what the state keeps ------------------------------------------------


async def test_a_known_identity_signs_its_account_in(site: Site) -> None:
    user_id, email = await _account(site)
    subject = _subject()
    first = await _flow(site, site.browser(), subject=subject, email=email)
    assert (first.status_code, first.headers["location"]) == (302, "/account")
    browser = site.browser()
    again = await _flow(site, browser, subject=subject, email=email, next_="/blog")
    assert (again.status_code, again.headers["location"]) == (302, "/blog")
    who = await _who(browser)
    assert who is not None
    assert who["id"] == str(user_id)
    [identity] = await _identities(site, user_id)
    assert (identity.provider, identity.subject, identity.email_verified) == ("test", subject, True)
    assert identity.last_used_at is not None
    assert identity.access_token_sealed is None
    methods = [event.details["method"] for event in await _audit(site, "auth.sign_in")]
    assert methods == ["oauth:test", "oauth:test"]


async def test_a_state_is_kept_as_a_keyed_hash_with_its_secrets_sealed(site: Site) -> None:
    browser = site.browser()
    start = await browser.get(START, params={"next": "/account"})
    query = parse_qs(urlsplit(start.headers["location"]).query)
    state, nonce = query["state"][0], query["nonce"][0]
    assert (query["code_challenge_method"], query["response_type"]) == (["S256"], ["code"])
    assert query["redirect_uri"] == [f"{SITE}/api/auth/oauth/test/callback"]
    async with site.db() as db:
        row = await db.scalar(
            select(Token).where(Token.token_hash == keyed_hash(oauth.PURPOSE, state))
        )
    assert row is not None
    assert row.purpose == oauth.PURPOSE
    assert row.user_id is None
    assert row.expires_at - row.created_at == oauth.LIFETIME
    assert state not in str(row.data)
    assert nonce not in str(row.data)
    assert crypto.open(row.data["nonce"]) == nonce
    cookie = browser.cookies.get(oauth.COOKIE)
    assert cookie is not None
    assert row.data["browser"] == oauth.browser_hash(cookie)
    assert cookie not in str(row.data)
    assert row.data["next"] == "/account"
    assert row.data["provider"] == "test"


async def test_another_browsers_state_is_refused_though_this_one_has_its_own(site: Site) -> None:
    """The contract case's victim holds no cookie at all; here it holds its
    own, from a start of its own, so only the binding itself can refuse."""
    _, email = await _account(site)
    attacker, victim = site.browser(), site.browser()
    start = await attacker.get(START, params={"next": "/"})
    seen = site.fake.saw_authorize(start.headers["location"])
    assert seen is not None
    await victim.get(START, params={"next": "/"})  # the victim's own cookie
    back = site.fake.approve(seen.challenge, _subject(), email, True)
    assert back is not None
    refused = await victim.get(back)
    assert (refused.status_code, refused.json()["code"]) == (400, "auth.oauth_state_invalid")
    assert await _who(victim) is None
    # Refused, the state stays as it was: the browser that started it still can.
    assert (await attacker.get(back)).headers["location"] == "/"


@pytest.mark.parametrize(
    "next_", ["/" + chr(92) + "evil.test/x", "/ /evil.test", "/a" + chr(9) + "b", ""]
)
async def test_next_with_a_backslash_or_a_space_becomes_the_home_page(
    site: Site, next_: str
) -> None:
    _, email = await _account(site)
    back = await _flow(site, site.browser(), subject=_subject(), email=email, next_=next_)
    assert back.headers["location"] == "/"


async def test_a_state_lasts_10_minutes(site: Site) -> None:
    _, email = await _account(site)
    late, on_time = site.browser(), site.browser()
    for browser in (late, on_time):
        start = await browser.get(START, params={"next": "/"})
        seen = site.fake.saw_authorize(start.headers["location"])
        assert seen is not None
        browser.headers["x-back"] = site.fake.approve(seen.challenge, _subject(), email, True) or ""
    clock.advance(9 * 60)
    assert (await on_time.get(on_time.headers["x-back"])).status_code == 302
    clock.advance(2 * 60)
    expired = await late.get(late.headers["x-back"])
    assert (expired.status_code, expired.json()["code"]) == (400, "auth.oauth_state_invalid")


async def test_starts_are_limited_as_sign_in_is(site: Site) -> None:
    browser = site.browser()
    answers = [(await browser.get(START)).status_code for _ in range(11)]
    assert answers == [302] * 10 + [429]


async def test_a_browser_past_the_limit_gets_the_page(site: Site) -> None:
    browser = site.browser()
    for _ in range(10):
        assert (await browser.get(START, headers=PAGE)).status_code == 302
    landed = await browser.get(START, headers=PAGE)
    assert (landed.status_code, landed.headers["location"]) == (302, "/sign-in?oauth=failed")


async def test_a_browser_refused_a_link_lands_on_its_account(site: Site) -> None:
    """Stale, unconfirmed or set off by another site: the account page says
    nothing changed. Only someone signed out is sent to sign in."""
    link = {"link": "1", "next": "/blog"}
    signed_out = await site.browser().get(START, params=link, headers=PAGE)
    assert signed_out.headers["location"] == "/sign-in?next=%2Faccount"
    _, unverified = await _account(site, verified=False)
    fresh = await _signed_in(site, unverified)
    _, email = await _account(site)
    browser = await _signed_in(site, email)
    elsewhere = {**PAGE, "Sec-Fetch-Site": "cross-site"}
    refused = [
        await fresh.get(START, params=link, headers=PAGE),
        await browser.get(START, params=link, headers=elsewhere),
        await browser.get("/api/auth/oauth/nowhere/start", params=link, headers=PAGE),
    ]
    clock.advance(11 * 60)
    refused.append(await browser.get(START, params=link, headers=PAGE))
    assert [(each.status_code, each.headers["location"]) for each in refused] == [
        (302, "/account?oauth=failed")
    ] * 4


async def test_a_mangled_address_gets_the_page_too(site: Site) -> None:
    landed = await site.browser().get(START, params={"link": "perhaps"}, headers=PAGE)
    assert (landed.status_code, landed.headers["location"]) == (302, "/sign-in?oauth=failed")


async def test_a_code_is_exchanged_once(site: Site) -> None:
    _, email = await _account(site)
    browser = site.browser()
    start = await browser.get(START, params={"next": "/"})
    seen = site.fake.saw_authorize(start.headers["location"])
    assert seen is not None
    back = site.fake.approve(seen.challenge, _subject(), email, True)
    assert back is not None
    assert (await browser.get(back)).headers["location"] == "/"
    # The code again, with a new state of this browser's: the provider refuses it.
    code = parse_qs(urlsplit(back).query)["code"][0]
    start = await browser.get(START, params={"next": "/"})
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    again = await browser.get(
        "/api/auth/oauth/test/callback", params={"code": code, "state": state}
    )
    assert again.headers["location"] == "/sign-in?oauth=failed"
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == ["code_refused"]


async def test_the_person_cancelling_at_the_provider_signs_no_one_in(site: Site) -> None:
    browser = site.browser()
    start = await browser.get(START, params={"next": "/"})
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    back = await browser.get(
        "/api/auth/oauth/test/callback", params={"error": "access_denied", "state": state}
    )
    assert back.headers["location"] == "/sign-in?oauth=failed"
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == ["cancelled"]


async def test_an_unknown_provider_is_404(site: Site) -> None:
    response = await site.browser().get("/api/auth/oauth/nowhere/start")
    assert (response.status_code, response.json()["code"]) == (
        404,
        "auth.oauth_provider_unknown",
    )


async def test_the_providers_on_are_listed_for_the_sign_in_page(site: Site) -> None:
    listed = (await site.browser().get("/api/auth/oauth/providers")).json()["providers"]
    assert {"id": "test", "name": "Test provider"} in listed
    assert "google" not in [each["id"] for each in listed]  # no keys, so off


# --- the ID token's checks (14.2) -------------------------------------------------------------


@pytest.mark.parametrize(
    ("spoil", "reason"),
    [
        ({"iss": "https://elsewhere.test"}, "id_token_iss"),
        ({"aud": "another-client"}, "id_token_aud"),
        ({"exp": 1_000_000_000}, "id_token_exp"),
        ({"nonce": "not-the-nonce"}, "id_token_nonce"),
        ({"key": "other"}, "id_token_signature"),
        ({"alg": "none"}, "id_token_signature"),
    ],
)
async def test_an_id_token_that_doesnt_hold_up_is_refused(
    site: Site, spoil: dict[str, Any], reason: str
) -> None:
    _, email = await _account(site)
    site.fake.spoil.update(spoil)
    browser = site.browser()
    back = await _flow(site, browser, subject=_subject(), email=email)
    assert back.headers["location"] == "/sign-in?oauth=failed"
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == [reason]
    assert await _audit(site, "auth.identity_linked") == []


async def test_an_expiry_is_read_by_the_kernels_clock(site: Site) -> None:
    """The token's `exp` is now + 10 minutes by the fake's clock; the kernel
    reads it by its own, moved an hour on in between, so it's expired."""
    _, email = await _account(site)
    browser = site.browser()
    start = await browser.get(START, params={"next": "/"})
    seen = site.fake.saw_authorize(start.headers["location"])
    assert seen is not None
    site.fake.spoil["exp"] = int(clock.now().timestamp()) + 30
    clock.advance(60)
    back = site.fake.approve(seen.challenge, _subject(), email, True)
    assert back is not None
    assert (await browser.get(back)).headers["location"] == "/sign-in?oauth=failed"
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == ["id_token_exp"]


class _KeysOutOfReach(httpx2.AsyncBaseTransport):
    """The fake provider, but its published keys time out."""

    def __init__(self, through: httpx2.AsyncBaseTransport) -> None:
        self.through = through

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == JWKS:
            raise httpx2.ConnectTimeout("the keys are out of reach", request=request)
        return await self.through.handle_async_request(request)


async def test_the_providers_keys_out_of_reach_sign_no_one_in(site: Site) -> None:
    """The published keys timing out is the audited failure, not a 500: the
    state is used up by then, so the person starts again (Codex on #235)."""
    _, email = await _account(site)
    browser = site.browser()
    before = oauth.use_transport(_KeysOutOfReach(site.fake.transport))
    try:
        back = await _flow(site, browser, subject=_subject(), email=email)
    finally:
        oauth.use_transport(before)
    assert (back.status_code, back.headers["location"]) == (302, "/sign-in?oauth=failed")
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == ["keys_failed:ConnectTimeout"]


# --- the second factor ------------------------------------------------------------------------


async def test_a_known_identity_with_a_second_factor_gives_it(site: Site) -> None:
    user_id, email = await _account(site)
    subject = _subject()
    await _flow(site, site.browser(), subject=subject, email=email)  # links, signs in
    secret = pyotp.random_base32()
    async with site.db() as db:
        db.add(Totp(user_id=user_id, secret_sealed=crypto.seal(secret), confirmed_at=clock.now()))
        await db.commit()
    browser = site.browser()
    back = await _flow(site, browser, subject=subject, email=email, next_="/account")
    path, _, fragment = back.headers["location"].partition("#")
    assert path == "/sign-in?oauth=second_factor"
    held = parse_qs(fragment)
    assert held["methods"][0].split(",")[0] == "totp"
    assert held["next"] == ["/account"]
    assert await _who(browser) is None  # one factor isn't a sign-in
    finish = await browser.post(
        "/api/auth/sign-in/second-factor",
        json={"challenge": held["challenge"][0], "totp": pyotp.TOTP(secret).now()},
    )
    assert finish.json()["status"] == "signed_in", finish.text
    last = (await _audit(site, "auth.sign_in"))[-1]
    assert last.details["method"] == "oauth:test"
    assert last.details["second_factor"] is True


# --- linking on its own (14.3) and signing up --------------------------------------------------


async def test_a_verified_address_links_audited_and_mailed(site: Site) -> None:
    user_id, email = await _account(site)
    await _flow(site, site.browser(), subject=_subject(), email=email)
    [linked] = await _audit(site, "auth.identity_linked")
    assert linked.details == {"provider": "test", "how": "verified_address"}
    mailed = [message.subject for message in site.mail.to(email)]
    assert "Test provider was linked to your" in " ".join(mailed)
    assert len(await _identities(site, user_id)) == 1


async def test_an_unverified_provider_address_links_nothing(site: Site) -> None:
    user_id, email = await _account(site)
    back = await _flow(site, site.browser(), subject=_subject(), email=email, verified=False)
    assert back.headers["location"] == "/sign-in?link=test"
    assert await _identities(site, user_id) == []
    assert await _audit(site, "auth.identity_linked") == []


async def test_an_address_changed_meanwhile_links_nothing(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The account's address changing between the lookup and its lock (an
    email change confirmed or undone just then) links nothing: the account
    no longer has the provider's address (Codex on #235)."""
    user_id, email = await _account(site)
    looked_up = accounts.by_email

    async def then_changed(db: AsyncSession, address: str) -> User | None:
        found = await looked_up(db, address)
        async with site.db() as other:
            moved = _address()
            await other.execute(
                update(User)
                .where(User.id == user_id)
                .values(email=moved, email_normal=normal_email(moved))
            )
            await other.commit()
        return found

    monkeypatch.setattr(accounts, "by_email", then_changed)
    browser = site.browser()
    back = await _flow(site, browser, subject=_subject(), email=email)
    assert (back.status_code, back.headers["location"]) == (302, "/sign-in?oauth=failed")
    assert await _who(browser) is None
    assert await _identities(site, user_id) == []
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == ["address_changed"]


async def test_a_provider_sign_up_is_heard_made_and_verified(site: Site, heard: Heard) -> None:
    """The account a provider makes has its address verified, so both events
    go out: downloads joins a guest's purchases on `auth.user.verified`
    (CodeRabbit on #235)."""
    email = _address()
    await _flow(site, site.browser(), subject=_subject(), email=email)
    async with site.db() as db:
        made = await db.scalar(select(User.id).where(User.email_normal == normal_email(email)))
    assert made is not None
    assert await heard.drain() == [
        ("auth.user.created", {"user_id": str(made)}),
        ("auth.user.verified", {"user_id": str(made), "email": email}),
    ]


async def test_an_open_site_signs_up_a_member_verified_as_the_provider_says(site: Site) -> None:
    email = _address()
    browser = site.browser()
    back = await _flow(site, browser, subject=_subject(), email=email, name="Ada Lovelace")
    assert back.headers["location"] == "/account"
    who = await _who(browser)
    assert who is not None
    assert who["verified"] is True
    assert who["roles"] == ["member"]
    assert who["name"] == "Ada Lovelace"
    user = await _user(site, uuid.UUID(who["id"]))
    assert user.password_hash is None
    [signed_up] = await _audit(site, "auth.sign_up")
    assert signed_up.details == {"method": "oauth:test"}
    assert not any("/auth/verify?token=" in message.text for message in site.mail.to(email))


async def test_an_unverified_provider_address_makes_no_account(site: Site) -> None:
    """14.3's no pre-claiming: an account made for an address nobody proved,
    with a stranger's provider linked, would pass to whoever proves it later."""
    email = _address()
    browser = site.browser()
    back = await _flow(site, browser, subject=_subject(), email=email, verified=False)
    assert back.headers["location"] == "/sign-in?oauth=unverified"
    assert await _who(browser) is None
    async with site.db() as db:
        assert await db.scalar(select(User).where(User.email_normal == email)) is None
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == ["email_unverified"]


@pytest.mark.parametrize("mode", ["invite", "closed"])
async def test_an_invite_only_or_closed_site_makes_no_account(migrated_url: str, mode: str) -> None:
    async with _site(migrated_url, sign_up_mode=mode) as site:
        email = _address()
        back = await _flow(site, site.browser(), subject=_subject(), email=email)
        assert back.headers["location"] == "/sign-in?oauth=closed"
        async with site.db() as db:
            assert await db.scalar(select(User).where(User.email_normal == email)) is None


async def test_the_providers_name_is_kept_once(site: Site) -> None:
    subject, email = _subject(), _address()
    browser = site.browser()
    await _flow(site, browser, subject=subject, email=email, name="Ada")
    await _flow(site, site.browser(), subject=subject, email=email, name="Someone Else")
    who = await _who(browser)
    assert who is not None
    assert who["name"] == "Ada"


async def test_a_name_already_on_the_account_is_kept(site: Site) -> None:
    user_id, email = await _account(site, name="Grace")
    await _flow(site, site.browser(), subject=_subject(), email=email, name="Not Grace")
    assert (await _user(site, user_id)).display_name == "Grace"


async def test_a_suspended_account_isnt_signed_in(site: Site) -> None:
    user_id, email = await _account(site)
    subject = _subject()
    await _flow(site, site.browser(), subject=subject, email=email)
    async with site.db() as db:
        found = await db.get(User, user_id)
        assert found is not None
        found.status = "suspended"
        await db.commit()
    browser = site.browser()
    back = await _flow(site, browser, subject=subject, email=email)
    assert back.headers["location"] == "/sign-in?oauth=failed"
    assert await _who(browser) is None


# --- linking from the account page -------------------------------------------------------------


async def test_linking_needs_a_recent_sign_in_and_a_verified_address(site: Site) -> None:
    signed_out = await site.browser().get(START, params={"link": "1"})
    assert signed_out.status_code == 401
    _, email = await _account(site)
    browser = await _signed_in(site, email)
    clock.advance(11 * 60)
    stale = await browser.get(START, params={"link": "1"})
    assert (stale.status_code, stale.json()["code"]) == (403, "auth.step_up_required")
    _, unverified = await _account(site, verified=False)
    fresh = await _signed_in(site, unverified)
    refused = await fresh.get(START, params={"link": "1"})
    assert (refused.status_code, refused.json()["code"]) == (403, "auth.email_unverified")


async def test_a_link_attaches_any_identity_to_the_signed_in_account(site: Site) -> None:
    user_id, email = await _account(site)
    browser = await _signed_in(site, email)
    # Another address, unverified at the provider: a link asked for while
    # signed in is keyed by subject, not by address.
    back = await _flow(
        site, browser, subject=_subject(), email=_address(), verified=False, link=True
    )
    assert (back.status_code, back.headers["location"]) == (302, "/account")
    [identity] = await _identities(site, user_id)
    assert identity.email_verified is False
    [linked] = await _audit(site, "auth.identity_linked")
    assert linked.details == {"provider": "test", "how": "account_page"}
    listed = (await browser.get("/api/auth/identities")).json()["items"]
    assert [(item["id"], item["provider"]) for item in listed] == [(str(identity.id), "test")]


async def test_a_link_finished_by_another_account_links_nothing(site: Site) -> None:
    first_id, first = await _account(site)
    browser = await _signed_in(site, first)
    start = await browser.get(START, params={"link": "1", "next": "/account"})
    seen = site.fake.saw_authorize(start.headers["location"])
    assert seen is not None
    _, second = await _account(site)
    signed = await browser.post("/api/auth/sign-in", json={"email": second, "password": PASSWORD})
    assert signed.json()["status"] == "signed_in"
    back = site.fake.approve(seen.challenge, _subject(), first, True)
    assert back is not None
    landed = await browser.get(back)
    assert landed.headers["location"] == "/account?oauth=failed"
    assert await _identities(site, first_id) == []
    assert _failed_reasons(await _audit(site, "auth.sign_in")) == ["not_the_account"]


async def test_a_link_finished_signed_out_links_nothing(site: Site) -> None:
    user_id, email = await _account(site)
    browser = await _signed_in(site, email)
    start = await browser.get(START, params={"link": "1", "next": "/account"})
    seen = site.fake.saw_authorize(start.headers["location"])
    assert seen is not None
    assert (await browser.post("/api/auth/sign-out")).status_code == 204
    back = site.fake.approve(seen.challenge, _subject(), email, True)
    assert back is not None
    landed = await browser.get(back)
    assert landed.headers["location"] == "/account?oauth=failed"
    assert await _identities(site, user_id) == []


@pytest.mark.parametrize("fetch_site", ["cross-site", "same-site"])
async def test_a_link_started_from_another_site_is_refused(site: Site, fetch_site: str) -> None:
    _, email = await _account(site)
    browser = await _signed_in(site, email)
    response = await browser.get(
        START, params={"link": "1"}, headers={"Sec-Fetch-Site": fetch_site}
    )
    assert (response.status_code, response.json()["code"]) == (403, "kernel.cross_site_write")


async def test_a_link_is_refused_for_another_accounts_identity(site: Site) -> None:
    _, first = await _account(site)
    subject = _subject()
    await _flow(site, site.browser(), subject=subject, email=first)
    second_id, second = await _account(site)
    browser = await _signed_in(site, second)
    back = await _flow(site, browser, subject=subject, email=first, link=True)
    # A page to land on that says why, not JSON on a navigation (the owner, 2026-12-08).
    assert (back.status_code, back.headers["location"]) == (302, "/account?oauth=taken")
    assert await _identities(site, second_id) == []
    assert ("failure", {"provider": "test", "reason": "taken"}) in [
        (row.result, row.details) for row in await _audit(site, "auth.identity_linked")
    ]


# --- unlinking ---------------------------------------------------------------------------------


async def test_unlinking_the_last_way_in_is_refused(site: Site) -> None:
    email = _address()
    browser = site.browser()
    await _flow(site, browser, subject=_subject(), email=email)
    [item] = (await browser.get("/api/auth/identities")).json()["items"]
    refused = await browser.delete(f"/api/auth/identities/{item['id']}")
    assert (refused.status_code, refused.json()["code"]) == (409, "auth.last_sign_in_method")


async def test_unlinking_needs_a_recent_sign_in_and_is_audited_and_mailed(site: Site) -> None:
    user_id, email = await _account(site)
    await _flow(site, site.browser(), subject=_subject(), email=email)
    browser = await _signed_in(site, email)
    [item] = (await browser.get("/api/auth/identities")).json()["items"]
    clock.advance(11 * 60)
    stale = await browser.delete(f"/api/auth/identities/{item['id']}")
    assert (stale.status_code, stale.json()["code"]) == (403, "auth.step_up_required")
    clock.reset()
    site.mail.clear()
    gone = await browser.delete(f"/api/auth/identities/{item['id']}")
    assert gone.status_code == 204, gone.text
    assert await _identities(site, user_id) == []
    [unlinked] = await _audit(site, "auth.identity_unlinked")
    assert unlinked.details == {"provider": "test"}
    [mailed] = site.mail.to(email)
    assert mailed.subject.startswith("Test provider was unlinked from your")


async def test_another_accounts_identity_cant_be_unlinked(site: Site) -> None:
    _, first = await _account(site)
    await _flow(site, site.browser(), subject=_subject(), email=first)
    first_browser = await _signed_in(site, first)
    [item] = (await first_browser.get("/api/auth/identities")).json()["items"]
    _, second = await _account(site)
    other = await _signed_in(site, second)
    response = await other.delete(f"/api/auth/identities/{item['id']}")
    assert (response.status_code, response.json()["code"]) == (404, "auth.identity_not_found")


# --- the owner's page for the keys ---------------------------------------------------------


async def _staff(site: Site, role: str) -> httpx.AsyncClient:
    """A signed-in account of `role` with a confirmed TOTP, as the admin asks."""
    user_id, email = await _account(site, roles=(role,))
    async with site.db() as db:
        db.add(
            Totp(
                user_id=user_id,
                secret_sealed=crypto.seal(pyotp.random_base32()),
                confirmed_at=clock.now(),
            )
        )
        await db.commit()
    browser = site.browser()
    start = await browser.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})
    challenge = start.json()["challenge"]
    async with site.db() as db:
        secret = crypto.open(
            (await db.scalars(select(Totp.secret_sealed).where(Totp.user_id == user_id))).one()
        )
    finish = await browser.post(
        "/api/auth/sign-in/second-factor",
        json={"challenge": challenge, "totp": pyotp.TOTP(secret).now()},
    )
    assert finish.json()["status"] == "signed_in", finish.text
    return browser


def _card(page: httpx.Response, provider: str) -> dict[str, Any]:
    """A provider's card on the owner's page."""
    [found] = [each for each in page.json()["providers"] if each["id"] == provider]
    return found


_KEYS = {
    "client_id": "1234567890-abc.apps.googleusercontent.com",
    "client_secret": "GOCSPX-abcdefgh",
}


async def test_the_owner_saves_googles_keys_which_switch_it_on(site: Site) -> None:
    owner = await _staff(site, "owner")
    page = (await owner.get("/api/kernel/admin/oauth")).json()["providers"]
    assert page == [
        {
            "id": "google",
            "name": "Google",
            "source": "none",
            "client_id": "",
            "unreadable": False,
            "redirect_uri": f"{SITE}/api/auth/oauth/google/callback",
        },
        {
            "id": "discord",
            "name": "Discord",
            "source": "none",
            "client_id": "",
            "unreadable": False,
            "redirect_uri": f"{SITE}/api/auth/oauth/discord/callback",
        },
        {
            "id": "github",
            "name": "GitHub",
            "source": "none",
            "client_id": "",
            "unreadable": False,
            "redirect_uri": f"{SITE}/api/auth/oauth/github/callback",
        },
    ]
    saved = await owner.put("/api/kernel/admin/oauth/google", json=_KEYS)
    assert saved.status_code == 200, saved.text
    google = _card(saved, "google")
    assert (google["source"], google["client_id"]) == ("settings", _KEYS["client_id"])
    assert [each["source"] for each in saved.json()["providers"]] == ["settings", "none", "none"]
    assert _KEYS["client_secret"] not in saved.text
    listed = (await site.browser().get("/api/auth/oauth/providers")).json()["providers"]
    assert {"id": "google", "name": "Google"} in listed
    start = await site.browser().get("/api/auth/oauth/google/start")
    assert start.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    [kept] = await _audit(site, "auth.oauth_keys_saved")
    assert kept.details == {"provider": "google"}
    removed = await owner.delete("/api/kernel/admin/oauth/google")
    assert removed.status_code == 204
    after = (await owner.get("/api/kernel/admin/oauth")).json()["providers"][0]
    assert after["source"] == "none"


async def test_the_keys_need_a_recent_sign_in_and_are_the_owners_alone(site: Site) -> None:
    admin = await _staff(site, "admin")
    assert (await admin.get("/api/kernel/admin/oauth")).status_code == 403
    assert (await admin.put("/api/kernel/admin/oauth/google", json=_KEYS)).status_code == 403
    owner = await _staff(site, "owner")
    clock.advance(11 * 60)
    stale = await owner.put("/api/kernel/admin/oauth/google", json=_KEYS)
    assert (stale.status_code, stale.json()["code"]) == (403, "auth.step_up_required")


async def test_the_settings_form_cant_change_the_keys(site: Site) -> None:
    owner = await _staff(site, "owner")
    form = (await owner.get(f"/api/kernel/admin/settings/{oauth.SECTION}")).json()
    refused = await owner.put(
        f"/api/kernel/admin/settings/{oauth.SECTION}",
        json={"version": form["version"], "changes": {"google_client_id": _KEYS["client_id"]}},
    )
    assert refused.status_code == 422, refused.text


async def test_a_key_that_couldnt_be_one_is_refused_without_repeating_it(site: Site) -> None:
    owner = await _staff(site, "owner")
    sent = {"client_id": "has a space in it", "client_secret": "short"}
    refused = await owner.put("/api/kernel/admin/oauth/google", json=sent)
    assert (refused.status_code, sorted(refused.json()["errors"])) == (
        422,
        ["client_id", "client_secret"],
    )
    assert "has a space" not in refused.text
    assert 'short"' not in refused.text


async def test_an_unreadable_saved_pair_reports_the_hosts_in_its_place(
    migrated_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A saved secret that can't be opened (ENCRYPTION_KEYS changed) gives way
    to the host's pair: the page names the pair sign-in uses, with the
    warning (CodeRabbit on #235)."""
    host_id = "host-1234567890.apps.googleusercontent.com"
    async with _site(
        migrated_url,
        oauth_google_client_id=host_id,
        oauth_google_client_secret=SecretStr("GOCSPX-host-secret"),
    ) as site:
        owner = await _staff(site, "owner")
        await owner.put("/api/kernel/admin/oauth/google", json=_KEYS)

        async def unreadable(db: AsyncSession) -> None:
            return None

        monkeypatch.setattr(oauth, "_saved", unreadable)
        google = _card(await owner.get("/api/kernel/admin/oauth"), "google")
        assert (google["source"], google["client_id"], google["unreadable"]) == (
            "environment",
            host_id,
            True,
        )
        start = await site.browser().get("/api/auth/oauth/google/start")
        assert f"client_id={host_id}" in start.headers["location"]


async def test_the_hosts_keys_are_the_fallback_and_a_saved_pair_wins(migrated_url: str) -> None:
    async with _site(
        migrated_url,
        oauth_google_client_id="host-1234567890.apps.googleusercontent.com",
        oauth_google_client_secret=SecretStr("GOCSPX-host-secret"),
    ) as site:
        owner = await _staff(site, "owner")
        google = _card(await owner.get("/api/kernel/admin/oauth"), "google")
        assert (google["source"], google["client_id"]) == (
            "environment",
            "host-1234567890.apps.googleusercontent.com",
        )
        await owner.put("/api/kernel/admin/oauth/google", json=_KEYS)
        start = await site.browser().get("/api/auth/oauth/google/start")
        assert f"client_id={_KEYS['client_id']}" in start.headers["location"]


# --- Discord (decision 0112): no ID token; who signed in is read from /users/@me ------------


@asynccontextmanager
async def _discord_site(url: str, **config: Any) -> AsyncIterator[Site]:
    """Discord on by the host's keys, every call to it answered by the fake."""
    async with _site(
        url,
        fake=FakeDiscord(site_url=SITE),
        oauth_discord_client_id=CLIENT_ID,
        oauth_discord_client_secret=SecretStr(CLIENT_SECRET),
        **config,
    ) as made:
        yield made


@pytest_asyncio.fixture
async def discord(migrated_url: str) -> AsyncIterator[Site]:
    async with _discord_site(migrated_url) as made:
        yield made


def _snowflake() -> str:
    """A Discord id: digits."""
    return str(uuid.uuid4().int)[:18]


async def _discord(site: Site, browser: httpx.AsyncClient, **flow: Any) -> httpx.Response:
    return await _flow(site, browser, provider="discord", **flow)


async def test_discord_is_on_by_the_hosts_keys_and_listed(discord: Site) -> None:
    listed = (await discord.browser().get("/api/auth/oauth/providers")).json()["providers"]
    assert {"id": "discord", "name": "Discord"} in listed
    owner = await _staff(discord, "owner")
    card = _card(await owner.get("/api/kernel/admin/oauth"), "discord")
    assert (card["source"], card["client_id"], card["redirect_uri"]) == (
        "environment",
        CLIENT_ID,
        f"{SITE}/api/auth/oauth/discord/callback",
    )


async def test_discords_authorize_request_asks_identify_and_email_with_pkce(discord: Site) -> None:
    start = await discord.browser().get("/api/auth/oauth/discord/start")
    assert start.status_code == 302
    location = start.headers["location"]
    assert location.startswith("https://discord.com/oauth2/authorize?")
    query = {name: values[0] for name, values in parse_qs(urlsplit(location).query).items()}
    assert query["response_type"] == "code"
    assert query["client_id"] == CLIENT_ID
    assert query["redirect_uri"] == f"{SITE}/api/auth/oauth/discord/callback"
    assert query["scope"] == "identify email"
    assert query["code_challenge_method"] == "S256"
    assert len(query["state"]) == 43
    assert "nonce" not in query  # OAuth 2.0 alone: nothing would carry it back


async def test_a_discord_sign_in_reads_who_with_the_token_it_was_given_and_keeps_none(
    discord: Site,
) -> None:
    user_id, email = await _account(discord)
    subject = _snowflake()
    browser = discord.browser()
    back = await _discord(discord, browser, subject=subject, email=email)
    assert (back.status_code, back.headers["location"]) == (302, "/account")
    who = await _who(browser)
    assert who is not None
    assert who["id"] == str(user_id)
    [identity] = await _identities(discord, user_id)
    assert (identity.provider, identity.subject, identity.email, identity.email_verified) == (
        "discord",
        subject,
        email,
        True,
    )
    assert identity.access_token_sealed is None
    fake = discord.fake
    assert isinstance(fake, FakeDiscord)
    [token] = fake.given
    assert fake.bearers == [f"Bearer {token}"]
    assert f"GET {DISCORD_ME}" in fake.asked
    assert not any(JWKS in asked or "keys" in asked for asked in fake.asked)
    [linked] = await _audit(discord, "auth.identity_linked")
    assert linked.details == {"provider": "discord", "how": "verified_address"}
    methods = [event.details["method"] for event in await _audit(discord, "auth.sign_in")]
    assert methods == ["oauth:discord"]


async def test_a_known_discord_identity_signs_in_by_its_id_whatever_its_address(
    discord: Site,
) -> None:
    user_id, email = await _account(discord)
    subject = _snowflake()
    await _discord(discord, discord.browser(), subject=subject, email=email)
    browser = discord.browser()
    again = await _discord(
        discord, browser, subject=subject, email=_address(), verified=False, next_="/blog"
    )
    assert again.headers["location"] == "/blog"
    who = await _who(browser)
    assert who is not None
    assert who["id"] == str(user_id)


async def test_discords_unverified_address_links_nothing(discord: Site) -> None:
    user_id, email = await _account(discord)
    back = await _discord(
        discord, discord.browser(), subject=_snowflake(), email=email, verified=False
    )
    assert back.headers["location"] == "/sign-in?link=discord"
    assert await _identities(discord, user_id) == []
    assert await _audit(discord, "auth.identity_linked") == []


async def test_discords_unverified_address_makes_no_account(discord: Site) -> None:
    email = _address()
    browser = discord.browser()
    back = await _discord(discord, browser, subject=_snowflake(), email=email, verified=False)
    assert back.headers["location"] == "/sign-in?oauth=unverified"
    assert await _who(browser) is None
    async with discord.db() as db:
        assert await db.scalar(select(User).where(User.email_normal == email)) is None


@pytest.mark.parametrize("verified", ["missing", "true", 1, None])
async def test_only_discords_own_true_counts_as_verified(discord: Site, verified: Any) -> None:
    """`verified` must be JSON's true: missing, the word, a number or null
    are an unverified address, which links nothing."""
    user_id, email = await _account(discord)
    subject = _snowflake()
    user: dict[str, Any] = {"id": subject, "username": "ada", "email": email}
    if verified != "missing":
        user["verified"] = verified
    assert isinstance(discord.fake, FakeDiscord)
    discord.fake.user_answer = (200, user)
    back = await _discord(discord, discord.browser(), subject=subject, email=email)
    assert back.headers["location"] == "/sign-in?link=discord"
    assert await _identities(discord, user_id) == []


async def test_a_discord_account_with_no_address_signs_no_one_in(discord: Site) -> None:
    """A Discord account made with a phone number alone has no address."""
    browser = discord.browser()
    back = await _discord(discord, browser, subject=_snowflake(), email=None)
    assert back.headers["location"] == "/sign-in?oauth=failed"
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(discord, "auth.sign_in")) == ["no_email"]


async def test_an_open_site_signs_up_a_discord_member_by_their_display_name(
    discord: Site,
) -> None:
    email = _address()
    browser = discord.browser()
    back = await _discord(discord, browser, subject=_snowflake(), email=email, name="Ada Lovelace")
    assert back.headers["location"] == "/account"
    who = await _who(browser)
    assert who is not None
    assert (who["verified"], who["roles"], who["name"]) == (True, ["member"], "Ada Lovelace")
    [signed_up] = await _audit(discord, "auth.sign_up")
    assert signed_up.details == {"method": "oauth:discord"}


async def test_a_discord_member_without_a_display_name_is_named_by_their_username(
    discord: Site,
) -> None:
    browser = discord.browser()
    await _discord(discord, browser, subject=_snowflake(), email=_address(), name=None)
    who = await _who(browser)
    assert who is not None
    assert who["name"] == "ada_lovelace"


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ((401, {"message": "401: Unauthorized", "code": 0}), "user_refused"),
        ((500, {"message": "oops"}), "user_refused"),
        ((200, b"<!doctype html>not json"), "user_unreadable"),
        ((200, ["not", "an", "object"]), "user_unreadable"),
        ((200, {"username": "ada", "email": "a@b.test", "verified": True}), "user_id"),
        ((200, {"id": 1234567890, "email": "a@b.test", "verified": True}), "user_id"),
        ((200, {"id": "12ab", "email": "a@b.test", "verified": True}), "user_id"),
        ((200, {"id": "1" * 21, "email": "a@b.test", "verified": True}), "user_id"),
    ],
)
async def test_a_discord_answer_that_doesnt_hold_up_signs_no_one_in(
    discord: Site, answer: tuple[int, Any], reason: str
) -> None:
    assert isinstance(discord.fake, FakeDiscord)
    discord.fake.user_answer = answer
    browser = discord.browser()
    back = await _discord(discord, browser, subject=_snowflake(), email=_address())
    assert (back.status_code, back.headers["location"]) == (302, "/sign-in?oauth=failed")
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(discord, "auth.sign_in")) == [reason]


class _DiscordOutOfReach(httpx2.AsyncBaseTransport):
    """The fake Discord, but `/users/@me` times out."""

    def __init__(self, through: httpx2.AsyncBaseTransport) -> None:
        self.through = through

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == DISCORD_ME:
            raise httpx2.ConnectTimeout("Discord is out of reach", request=request)
        return await self.through.handle_async_request(request)


async def test_discord_out_of_reach_signs_no_one_in(discord: Site) -> None:
    browser = discord.browser()
    before = oauth.use_transport(_DiscordOutOfReach(discord.fake.transport))
    try:
        back = await _discord(discord, browser, subject=_snowflake(), email=_address())
    finally:
        oauth.use_transport(before)
    assert (back.status_code, back.headers["location"]) == (302, "/sign-in?oauth=failed")
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(discord, "auth.sign_in")) == ["user_failed:ConnectTimeout"]


_DISCORD_KEYS = {
    "client_id": "1350000000000000000",
    "client_secret": "x" * 32,
}


async def test_the_owner_saves_discords_keys_which_win_over_the_hosts(discord: Site) -> None:
    owner = await _staff(discord, "owner")
    saved = await owner.put("/api/kernel/admin/oauth/discord", json=_DISCORD_KEYS)
    assert saved.status_code == 200, saved.text
    card = _card(saved, "discord")
    assert (card["source"], card["client_id"]) == ("settings", _DISCORD_KEYS["client_id"])
    assert _DISCORD_KEYS["client_secret"] not in saved.text
    start = await discord.browser().get("/api/auth/oauth/discord/start")
    assert f"client_id={_DISCORD_KEYS['client_id']}" in start.headers["location"]
    [kept] = await _audit(discord, "auth.oauth_keys_saved")
    assert kept.details == {"provider": "discord"}


# --- GitHub (decision 0113): an OAuth app; who signed in is /user, the address /user/emails' --


@asynccontextmanager
async def _github_site(url: str, **config: Any) -> AsyncIterator[Site]:
    """GitHub on by the host's keys, every call to it answered by the fake."""
    async with _site(
        url,
        fake=FakeGitHub(site_url=SITE),
        oauth_github_client_id=CLIENT_ID,
        oauth_github_client_secret=SecretStr(CLIENT_SECRET),
        **config,
    ) as made:
        yield made


@pytest_asyncio.fixture
async def github(migrated_url: str) -> AsyncIterator[Site]:
    async with _github_site(migrated_url) as made:
        yield made


def _github_fake(site: Site) -> FakeGitHub:
    assert isinstance(site.fake, FakeGitHub)
    return site.fake


def _github_id() -> str:
    """A GitHub id: a positive number, written as digits in a grant."""
    return str(uuid.uuid4().int % 10**9 + 1)


async def _github_flow(site: Site, browser: httpx.AsyncClient, **flow: Any) -> httpx.Response:
    return await _flow(site, browser, provider="github", **flow)


async def test_github_is_on_by_the_hosts_keys_and_listed(github: Site) -> None:
    listed = (await github.browser().get("/api/auth/oauth/providers")).json()["providers"]
    assert {"id": "github", "name": "GitHub"} in listed
    owner = await _staff(github, "owner")
    card = _card(await owner.get("/api/kernel/admin/oauth"), "github")
    assert (card["source"], card["client_id"], card["redirect_uri"]) == (
        "environment",
        CLIENT_ID,
        f"{SITE}/api/auth/oauth/github/callback",
    )


async def test_githubs_authorize_request_asks_for_the_addresses_with_pkce(github: Site) -> None:
    start = await github.browser().get("/api/auth/oauth/github/start")
    assert start.status_code == 302
    location = start.headers["location"]
    assert location.startswith("https://github.com/login/oauth/authorize?")
    query = {name: values[0] for name, values in parse_qs(urlsplit(location).query).items()}
    assert query["response_type"] == "code"
    assert query["client_id"] == CLIENT_ID
    assert query["redirect_uri"] == f"{SITE}/api/auth/oauth/github/callback"
    assert query["scope"] == "user:email"
    assert query["code_challenge_method"] == "S256"
    assert len(query["state"]) == 43
    assert "nonce" not in query


async def test_a_github_sign_in_reads_the_account_and_its_addresses_and_keeps_no_token(
    github: Site,
) -> None:
    """The token is asked for with the client's keys in the form's body and as
    JSON (the fake refuses Basic and answers a form otherwise), then `/user`
    and `/user/emails` are read with it, as GitHub's REST API asks."""
    user_id, email = await _account(github)
    subject = _github_id()
    browser = github.browser()
    back = await _github_flow(github, browser, subject=subject, email=email)
    assert (back.status_code, back.headers["location"]) == (302, "/account")
    who = await _who(browser)
    assert who is not None
    assert who["id"] == str(user_id)
    [identity] = await _identities(github, user_id)
    assert (identity.provider, identity.subject, identity.email, identity.email_verified) == (
        "github",
        subject,
        email,
        True,
    )
    assert identity.access_token_sealed is None
    fake = _github_fake(github)
    [token] = fake.given
    assert f"POST {GITHUB_TOKEN}" in fake.asked
    assert [url for url, _ in fake.reads] == [GITHUB_USER, GITHUB_EMAILS]
    assert fake.emails_pages == [(1, 100)]
    for _, headers in fake.reads:
        assert headers["authorization"] == f"Bearer {token}"
        assert headers["accept"] == "application/vnd.github+json"
        assert headers["x-github-api-version"] == "2026-03-10"
    [linked] = await _audit(github, "auth.identity_linked")
    assert linked.details == {"provider": "github", "how": "verified_address"}


async def test_only_githubs_verified_primary_address_counts(github: Site) -> None:
    """A verified address that isn't the account's primary one doesn't link
    the account it belongs to: the primary one is who signs in (14.3)."""
    other_id, other_email = await _account(github)
    primary = _address()
    _github_fake(github).emails = [
        {"email": other_email, "primary": False, "verified": True, "visibility": None},
        {"email": primary, "primary": True, "verified": True, "visibility": "private"},
    ]
    browser = github.browser()
    back = await _github_flow(github, browser, subject=_github_id(), email=primary)
    assert back.headers["location"] == "/account"
    who = await _who(browser)
    assert who is not None
    assert who["id"] != str(other_id)
    assert who["email"] == primary
    assert await _identities(github, other_id) == []


async def test_githubs_unverified_primary_address_links_nothing(github: Site) -> None:
    user_id, email = await _account(github)
    back = await _github_flow(
        github, github.browser(), subject=_github_id(), email=email, verified=False
    )
    assert back.headers["location"] == "/sign-in?link=github"
    assert await _identities(github, user_id) == []


async def test_githubs_unverified_primary_address_makes_no_account(github: Site) -> None:
    email = _address()
    browser = github.browser()
    back = await _github_flow(github, browser, subject=_github_id(), email=email, verified=False)
    assert back.headers["location"] == "/sign-in?oauth=unverified"
    assert await _who(browser) is None
    async with github.db() as db:
        assert await db.scalar(select(User).where(User.email_normal == email)) is None


@pytest.mark.parametrize(
    "listed",
    [
        [],
        [{"email": "spare@site.test", "primary": False, "verified": True, "visibility": None}],
        [{"email": None, "primary": True, "verified": True, "visibility": None}],
        [{"email": "a@site.test", "primary": "true", "verified": True, "visibility": None}],
        ["a@site.test"],
    ],
    ids=["none", "no-primary", "primary-without-address", "primary-the-word", "not-objects"],
)
async def test_a_github_account_with_no_primary_address_signs_no_one_in(
    github: Site, listed: list[Any]
) -> None:
    _github_fake(github).emails = listed
    browser = github.browser()
    back = await _github_flow(github, browser, subject=_github_id(), email=_address())
    assert back.headers["location"] == "/sign-in?oauth=failed"
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(github, "auth.sign_in")) == ["no_email"]


async def test_a_github_primary_marked_verified_with_the_word_isnt(github: Site) -> None:
    user_id, email = await _account(github)
    subject = _github_id()
    _github_fake(github).emails = [
        {"email": email, "primary": True, "verified": "true", "visibility": None}
    ]
    back = await _github_flow(github, github.browser(), subject=subject, email=email)
    assert back.headers["location"] == "/sign-in?link=github"
    assert await _identities(github, user_id) == []


async def test_a_github_member_is_named_by_their_name_else_their_login(github: Site) -> None:
    named = github.browser()
    await _github_flow(github, named, subject=_github_id(), email=_address(), name="Ada Lovelace")
    who = await _who(named)
    assert who is not None
    assert who["name"] == "Ada Lovelace"
    unnamed = github.browser()
    await _github_flow(github, unnamed, subject=_github_id(), email=_address(), name=None)
    who = await _who(unnamed)
    assert who is not None
    assert who["name"] == "octocat"
    [first, second] = await _audit(github, "auth.sign_up")
    assert first.details == second.details == {"method": "oauth:github"}


@pytest.mark.parametrize(
    ("where", "answer", "reason"),
    [
        ("user", (401, {"message": "Bad credentials"}), "user_refused"),
        ("user", (200, b"<!doctype html>not json"), "user_unreadable"),
        ("user", (200, ["not", "an", "object"]), "user_unreadable"),
        ("user", (200, {"login": "octocat", "name": None}), "user_id"),
        ("user", (200, {"login": "octocat", "id": "583231"}), "user_id"),
        ("user", (200, {"login": "octocat", "id": True}), "user_id"),
        ("user", (200, {"login": "octocat", "id": 0}), "user_id"),
        ("user", (200, {"login": "octocat", "id": -5}), "user_id"),
        ("user", (200, {"login": "octocat", "id": 2**63}), "user_id"),
        ("emails", (403, {"message": "Resource not accessible by integration"}), "emails_refused"),
        ("emails", (200, b"not json"), "emails_unreadable"),
        ("emails", (200, {"email": "a@site.test"}), "emails_unreadable"),
    ],
)
async def test_a_github_answer_that_doesnt_hold_up_signs_no_one_in(
    github: Site, where: str, answer: tuple[int, Any], reason: str
) -> None:
    fake = _github_fake(github)
    if where == "user":
        fake.user_answer = answer
    else:
        fake.emails_answer = answer
    browser = github.browser()
    back = await _github_flow(github, browser, subject=_github_id(), email=_address())
    assert (back.status_code, back.headers["location"]) == (302, "/sign-in?oauth=failed")
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(github, "auth.sign_in")) == [reason]


async def test_a_github_code_used_twice_is_refused(github: Site) -> None:
    """A code that signed someone in, sent again with a fresh state, is
    refused: GitHub answers a spent code with 200 and an `error`, and that is
    still a refusal (Authlib reads the `error`)."""
    browser = github.browser()
    start = await browser.get("/api/auth/oauth/github/start")
    seen = github.fake.saw_authorize(start.headers["location"])
    assert seen is not None
    back = github.fake.approve(seen.challenge, _github_id(), _address(), True)
    assert back is not None
    assert (await browser.get(back)).headers["location"] == "/"
    assert await _who(browser) is not None
    code = parse_qs(urlsplit(back).query)["code"][0]
    again = github.browser()
    restart = await again.get("/api/auth/oauth/github/start")
    state = parse_qs(urlsplit(restart.headers["location"]).query)["state"][0]
    refused = await again.get(
        "/api/auth/oauth/github/callback", params={"code": code, "state": state}
    )
    assert refused.headers["location"] == "/sign-in?oauth=failed"
    assert await _who(again) is None
    assert _failed_reasons(await _audit(github, "auth.sign_in")) == ["code_refused"]


def _spares(count: int) -> list[dict[str, Any]]:
    return [
        {"email": f"spare{n}@site.test", "primary": False, "verified": True, "visibility": None}
        for n in range(count)
    ]


async def test_githubs_primary_address_is_found_on_a_later_page(github: Site) -> None:
    """`/user/emails` comes in pages: they're read, 100 at a time, until the
    primary address is found (Codex and cubic on #285)."""
    user_id, email = await _account(github)
    fake = _github_fake(github)
    fake.emails = [
        *_spares(150),
        {"email": email, "primary": True, "verified": True, "visibility": "private"},
    ]
    back = await _github_flow(github, github.browser(), subject=_github_id(), email=email)
    assert back.headers["location"] == "/account"
    [identity] = await _identities(github, user_id)
    assert (identity.email, identity.email_verified) == (email, True)
    assert fake.emails_pages == [(1, 100), (2, 100)]


async def test_githubs_pages_are_read_ten_at_most(github: Site) -> None:
    """A thousand addresses and still no primary is no address: the reading
    stops after ten pages."""
    fake = _github_fake(github)
    fake.emails = [
        *_spares(1000),
        {"email": _address(), "primary": True, "verified": True, "visibility": "private"},
    ]
    browser = github.browser()
    back = await _github_flow(github, browser, subject=_github_id(), email=_address())
    assert back.headers["location"] == "/sign-in?oauth=failed"
    assert fake.emails_pages == [(page, 100) for page in range(1, 11)]
    assert _failed_reasons(await _audit(github, "auth.sign_in")) == ["no_email"]


class _GitHubEmailsOutOfReach(httpx2.AsyncBaseTransport):
    """The fake GitHub, but `/user/emails` times out."""

    def __init__(self, through: httpx2.AsyncBaseTransport) -> None:
        self.through = through

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if str(request.url.copy_with(query=None)) == GITHUB_EMAILS:
            raise httpx2.ConnectTimeout("GitHub is out of reach", request=request)
        return await self.through.handle_async_request(request)


async def test_githubs_addresses_out_of_reach_sign_no_one_in(github: Site) -> None:
    browser = github.browser()
    before = oauth.use_transport(_GitHubEmailsOutOfReach(github.fake.transport))
    try:
        back = await _github_flow(github, browser, subject=_github_id(), email=_address())
    finally:
        oauth.use_transport(before)
    assert back.headers["location"] == "/sign-in?oauth=failed"
    assert await _who(browser) is None
    assert _failed_reasons(await _audit(github, "auth.sign_in")) == ["emails_failed:ConnectTimeout"]


_GITHUB_KEYS = {"client_id": "Ov23liAbCdEfGhIjKlMn", "client_secret": "0" * 40}


async def test_the_owner_saves_githubs_keys_which_win_over_the_hosts(github: Site) -> None:
    owner = await _staff(github, "owner")
    saved = await owner.put("/api/kernel/admin/oauth/github", json=_GITHUB_KEYS)
    assert saved.status_code == 200, saved.text
    card = _card(saved, "github")
    assert (card["source"], card["client_id"]) == ("settings", _GITHUB_KEYS["client_id"])
    assert _GITHUB_KEYS["client_secret"] not in saved.text
    start = await github.browser().get("/api/auth/oauth/github/start")
    assert f"client_id={_GITHUB_KEYS['client_id']}" in start.headers["location"]
