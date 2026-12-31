"""Accounts whose setup isn't finished (`kernel.auth.unfinished`): who the People
page's two notices count, and the reminder staff send to those without a second
factor, one press at a time and one a day each.

The database holds other tests' accounts too, so a count is what a test's own
accounts add to it."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
import pyotp
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, clock, crypto
from kernel.app import create_app
from kernel.auth import unfinished
from kernel.auth.accounts import normal_email
from kernel.auth.models import AuditEvent, Passkey, Role, RolePermission, Totp, User, UserRole
from kernel.email import CapturingMailer, LogMailer

from ..conftest import SITE, Client, Draining, make_config

PASSWORD = "quiet orbit lantern 4471 marsh"
UNFINISHED = "/api/auth/admin/unfinished"
REMIND = f"{UNFINISHED}/remind"
USERS = "/api/auth/admin/users"
_SAME_ORIGIN = {"Origin": SITE, "Sec-Fetch-Site": "same-origin"}


@pytest.fixture(autouse=True)
def _room(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test's own people are on the list however many other tests left theirs."""
    monkeypatch.setattr(unfinished, "MOST", 10_000)


@pytest.fixture(autouse=True)
def _clock() -> Iterator[None]:
    clock.reset()
    yield
    clock.reset()


@dataclass
class Site:
    app: FastAPI
    mail: CapturingMailer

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
    totp: str


@pytest_asyncio.fixture
async def site(migrated_url: str) -> AsyncIterator[Site]:
    mail = CapturingMailer()
    app = create_app(config=make_config(database_url=migrated_url), mailer=mail)
    async with Client(app):
        yield Site(app, mail)


async def _person(
    site: Site,
    *role_ids: str,
    factor: str | None = None,
    verified: bool = True,
    status: str = "active",
    name: str | None = None,
) -> Person:
    """An account; `factor` is `totp`, `unconfirmed` (one never finished) or `passkey`."""
    email = f"Ro.{uuid.uuid4().hex[:10]}@Site.test"
    secret = pyotp.random_base32()
    async with site.db() as db:
        user = User(
            email=email,
            email_normal=normal_email(email),
            password_hash=await site.app.state.passwords.hash(PASSWORD),
            email_verified_at=clock.now() if verified else None,
            display_name=name,
            status=status,
        )
        db.add(user)
        await db.flush()
        for role in role_ids or ("member",):
            db.add(UserRole(user_id=user.id, role_id=role))
        if factor in {"totp", "unconfirmed"}:
            confirmed = clock.now() if factor == "totp" else None
            db.add(Totp(user_id=user.id, secret_sealed=crypto.seal(secret), confirmed_at=confirmed))
        if factor == "passkey":
            db.add(
                Passkey(
                    user_id=user.id,
                    credential_id=uuid.uuid4().bytes,
                    public_key=b"key",
                    sign_count=0,
                    name="Laptop",
                )
            )
        await db.commit()
        return Person(user.id, email, secret)


async def _role(site: Site, *permissions: str) -> str:
    role_id = f"r-{uuid.uuid4().hex[:10]}"
    async with site.db() as db:
        db.add(Role(id=role_id, name="Helper"))
        await db.flush()
        for key in permissions:
            db.add(RolePermission(role_id=role_id, permission=key))
        await db.commit()
    return role_id


async def _staff(site: Site, *permissions: str) -> tuple[Person, httpx.AsyncClient]:
    """Staff holding `permissions`, signed in with their second factor."""
    person = await _person(site, "member", await _role(site, *permissions), factor="totp")
    browser = site.browser()
    signing = {"email": person.email, "password": PASSWORD}
    first = (await browser.post("/api/auth/sign-in", json=signing)).json()
    code = {"challenge": first["challenge"], "totp": pyotp.TOTP(person.totp).now()}
    done = (await browser.post("/api/auth/sign-in/second-factor", json=code)).json()
    assert done["status"] == "signed_in", done
    return person, browser


async def _manager(site: Site) -> tuple[Person, httpx.AsyncClient]:
    return await _staff(site, "auth.user.manage")


async def _read(browser: httpx.AsyncClient) -> dict[str, Any]:
    response = await browser.get(UNFINISHED)
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


async def _remind(browser: httpx.AsyncClient, *people: Person) -> int:
    response = await browser.post(REMIND, json={"people": [str(each.id) for each in people]})
    assert response.status_code == 200, response.text
    reminded: int = response.json()["reminded"]
    return reminded


def _listed(found: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {each["id"]: each for each in found["second_factor"]["people"]}


async def _entries(site: Site, person: Person) -> list[AuditEvent]:
    async with site.db() as db:
        return list(
            await db.scalars(
                select(AuditEvent).where(
                    AuditEvent.subject_id == person.id, AuditEvent.action == unfinished.REMINDED
                )
            )
        )


# --- who is counted ---------------------------------------------------------------------


async def test_staff_without_a_second_factor_are_counted_and_named(site: Site) -> None:
    _, browser = await _manager(site)
    before = (await _read(browser))["second_factor"]["count"]
    bare = await _person(site, "member", "editor", name="Ro Vance")
    begun = await _person(site, "editor", factor="unconfirmed")
    unconfirmed = await _person(site, "editor", verified=False)
    others = [
        await _person(site, "editor", factor="totp"),
        await _person(site, "editor", factor="passkey"),
        await _person(site, "member"),
        await _person(site, "editor", status="suspended"),
        await _person(site, "editor", status="deleting"),
    ]
    found = await _read(browser)
    listed = _listed(found)
    assert found["second_factor"]["count"] == before + 3
    assert listed[str(bare.id)] == {
        "id": str(bare.id),
        "email": bare.email,
        "name": "Ro Vance",
        "reminded_at": None,
        "due": True,
    }
    # An authenticator app never confirmed opens nothing (14.4).
    assert {str(begun.id), str(unconfirmed.id)} <= listed.keys()
    assert not listed.keys() & {str(each.id) for each in others}


async def test_active_accounts_that_never_confirmed_are_counted_and_listed(site: Site) -> None:
    _, browser = await _manager(site)
    before = (await _read(browser))["unconfirmed"]
    member = await _person(site, "member", verified=False)
    staff = await _person(site, "editor", verified=False)
    hidden = [
        await _person(site, "member"),
        await _person(site, "member", verified=False, status="suspended"),
        await _person(site, "member", verified=False, status="deleting"),
    ]
    assert (await _read(browser))["unconfirmed"] == {
        "count": before["count"] + 2,
        "removed_after_days": 7,
    }
    # "See who" is the People list, asked for those alone.
    page = (await browser.get(USERS, params={"unconfirmed": "true", "limit": "2"})).json()
    assert [each["id"] for each in page["items"]] == [str(staff.id), str(member.id)]
    everyone = (await browser.get(USERS, params={"limit": "5"})).json()["items"]
    assert {str(each.id) for each in hidden} <= {each["id"] for each in everyone}
    one = {"unconfirmed": "true", "q": member.email}
    found = (await browser.get(USERS, params=one)).json()["items"]
    assert [each["id"] for each in found] == [str(member.id)]


async def test_people_are_kept_by_standing_and_by_role(site: Site) -> None:
    _, browser = await _manager(site)
    role = await _role(site)
    helper = await _person(site, "member", role, verified=False)
    editor = await _person(site, "editor")
    member = await _person(site, "member", verified=False)
    gone = await _person(site, "member", role, status="deleted")

    async def listed(**asked: str) -> list[str]:
        response = await browser.get(USERS, params={"limit": "100", **asked})
        assert response.status_code == 200, response.text
        return [each["id"] for each in response.json()["items"]]

    # Staff is any role but `member`, as the admin's door has it, the site's own included.
    staff = await listed(staff="true", limit="2")
    assert staff == [str(editor.id), str(helper.id)]
    assert (await listed(staff="false", limit="1")) == [str(member.id)]
    assert await listed(role=role) == [str(helper.id)]
    assert str(gone.id) not in await listed(role=role)
    # Together with each other, with the search and with "See who".
    assert await listed(role=role, staff="false") == []
    assert await listed(staff="true", unconfirmed="true", limit="1") == [str(helper.id)]
    assert await listed(staff="false", q=helper.email) == []
    assert await listed(staff="true", q=helper.email) == [str(helper.id)]
    # A role deleted meanwhile has no one.
    assert await listed(role="r-never-was") == []


async def test_a_filtered_list_goes_on_where_it_left_off(site: Site) -> None:
    _, browser = await _manager(site)
    role = await _role(site)
    held = [await _person(site, "member", role) for _ in range(3)]
    asked = {"role": role, "limit": "2"}
    first = (await browser.get(USERS, params=asked)).json()
    rest = (await browser.get(USERS, params={**asked, "cursor": first["next_cursor"]})).json()
    assert [each["id"] for each in first["items"] + rest["items"]] == [
        str(each.id) for each in reversed(held)
    ]
    assert rest["next_cursor"] is None


async def test_a_long_list_names_the_ones_to_remind_first(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, browser = await _manager(site)
    first, second, third = [await _person(site, "editor") for _ in range(3)]
    await _remind(browser, third)
    monkeypatch.setattr(unfinished, "MOST", 2)
    found = await _read(browser)
    assert list(_listed(found)) == [str(second.id), str(first.id)]
    assert found["second_factor"]["count"] >= 3


# --- the reminder -----------------------------------------------------------------------


async def test_a_reminder_goes_to_those_named_and_no_one_else(site: Site) -> None:
    actor, browser = await _manager(site)
    named = await _person(site, "editor", name="Ro Vance")
    left = await _person(site, "editor")
    await _read(browser)
    assert site.mail.to(named.email) == []  # reading the notices sends nothing
    assert await _remind(browser, named) == 1
    (mail,) = site.mail.to(named.email)
    assert mail.subject == "Set up a second factor for your MechFrame site account"
    assert f"{SITE}/account?needs=second-factor" in mail.text
    assert actor.email not in mail.text
    assert site.mail.to(left.email) == []
    (entry,) = await _entries(site, named)
    assert (entry.actor_id, entry.result, entry.details) == (actor.id, "success", {})
    listed = _listed(await _read(browser))
    assert listed[str(named.id)]["reminded_at"] is not None
    assert (listed[str(named.id)]["due"], listed[str(left.id)]["due"]) == (False, True)


async def test_one_reminder_a_day_each(site: Site) -> None:
    _, browser = await _manager(site)
    person, other = await _person(site, "editor"), await _person(site, "editor")
    assert await _remind(browser, person) == 1
    assert await _remind(browser, person, other) == 1
    assert len(site.mail.to(person.email)) == 1
    async with site.db() as db:  # a day later, as the log has it
        late = clock.now() + unfinished.AGAIN + timedelta(minutes=1)
        again = await unfinished.to_remind(db, [person.id], now=late)
    assert [each.id for each in again] == [person.id]


async def test_a_press_waits_for_one_under_way_and_sees_what_it_sent(site: Site) -> None:
    actor, browser = await _manager(site)
    person = await _person(site, "editor")
    async with site.db() as first:
        found = await unfinished.to_remind(first, [person.id], now=clock.now())
        assert [each.id for each in found] == [person.id]
        second = asyncio.create_task(_remind(browser, person))
        await asyncio.sleep(0.3)
        assert not second.done()
        audit.record(first, unfinished.REMINDED, actor=actor.id, subject=person.id)
        await first.commit()
    assert await second == 0
    assert site.mail.to(person.email) == []


async def test_someone_who_needs_none_by_then_gets_none(site: Site) -> None:
    _, browser = await _manager(site)
    done = await _person(site, "editor", factor="totp")
    member = await _person(site, "member")
    suspended = await _person(site, "editor", status="suspended")
    nobody = Person(uuid.uuid4(), "nobody@site.test", "")
    assert await _remind(browser, done, member, suspended, nobody) == 0
    for each in (done, member, suspended):
        assert site.mail.to(each.email) == []


async def test_reading_and_reminding_need_the_people_permission(site: Site) -> None:
    person = await _person(site, "editor")
    _, helper = await _staff(site, "auth.audit.read")
    for answer in (
        await helper.get(UNFINISHED),
        await helper.post(REMIND, json={"people": [str(person.id)]}),
        await site.browser().get(UNFINISHED),
    ):
        assert answer.status_code in {401, 403}
    assert site.mail.to(person.email) == []


@pytest.mark.parametrize(
    "body",
    [{}, {"people": []}, {"people": ["me"]}, {"people": [str(uuid.uuid4())] * 51}, {"all": True}],
)
async def test_a_reminder_names_who_it_is_for(site: Site, body: dict[str, Any]) -> None:
    """There's no way to ask for everyone: whoever presses has seen the names."""
    _, browser = await _manager(site)
    answer = await browser.post(REMIND, json=body)
    assert (answer.status_code, answer.json()["code"]) == (422, "kernel.invalid_request")


async def test_a_site_that_sends_no_mail_says_so(site: Site) -> None:
    _, browser = await _manager(site)
    person = await _person(site, "editor")
    site.app.state.mailer = LogMailer()
    site.app.state.config = site.app.state.config.model_copy(update={"debug": False})
    answer = await browser.post(REMIND, json={"people": [str(person.id)]})
    assert (answer.status_code, answer.json()["code"]) == (503, "kernel.mail_off")
    assert await _entries(site, person) == []


async def test_the_count_follows_the_factor(site: Site) -> None:
    _, browser = await _manager(site)
    person = await _person(site, "editor", factor="unconfirmed")
    assert str(person.id) in _listed(await _read(browser))
    async with site.db() as db:
        now = clock.now()
        await db.execute(update(Totp).where(Totp.user_id == person.id).values(confirmed_at=now))
        await db.commit()
    assert str(person.id) not in _listed(await _read(browser))
