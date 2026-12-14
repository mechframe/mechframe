"""Deleting an account (SPEC.md 14.7; contract `dev plans/contracts/k2-lifecycle.md`;
decision 0096): what the contract suite can't see from outside, such as what
the request ends, the job's checks, races, the kernel's own erasure and the
mails. The contract suite's five cases are `kernel/tests/contract`'s."""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import httpx
import pyotp
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import Update, delete, func, insert, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from harness import probe
from kernel import clock, crypto, jobs, moderation, privacy, storage
from kernel.app import create_app
from kernel.auth import deletion, exports, roles, routes, sessions, tokens
from kernel.auth.accounts import normal_email
from kernel.auth.models import AuditEvent, Session, Token, Totp, User, UserRole
from kernel.email import Captured, CapturingMailer, LogMailer, is_address
from kernel.models import Export as ExportRow
from kernel.models import Job, ModerationCase, ModerationReport

from ..conftest import SITE, Client, Draining, Heard, make_config

PASSWORD = "quiet orbit lantern 4471 marsh"
FRESH = "amber walrus cello 5528 dune"
_SAME_ORIGIN = {"Origin": SITE, "Sec-Fetch-Site": "same-origin"}
#: Past the grace, by a minute.
PAST_DUE = deletion.GRACE.total_seconds() + 60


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
    audit_from: int = 0

    def db(self) -> AsyncSession:
        made: AsyncSession = self.app.state.database.sessions()
        return made

    def browser(self) -> httpx.AsyncClient:
        transport = Draining(app=self.app, raise_app_exceptions=False)
        return httpx.AsyncClient(transport=transport, base_url=SITE, headers=_SAME_ORIGIN)


@pytest_asyncio.fixture
async def site(migrated_url: str) -> AsyncIterator[Site]:
    mail = CapturingMailer()
    modules = [module for module in probe.MODULES if module.id == "probe"]
    config = make_config(database_url=migrated_url, sign_up_mode="open")
    app = create_app(modules=modules, config=config, mailer=mail)
    async with Client(app) as http:
        http.headers.update(_SAME_ORIGIN)
        made = Site(app, http, mail)
        async with made.db() as db:
            await (await db.connection()).run_sync(probe.TABLES.create_all)
            made.audit_from = await db.scalar(select(func.max(AuditEvent.id))) or 0
            await db.commit()
        yield made


class Bucket:
    """Private storage, in memory: a key's next delete can be made to fail."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.failing: set[str] = set()

    async def put(self, key: str, data: Any, **_: Any) -> None:
        self.files[key] = data if isinstance(data, bytes) else data.read()

    async def delete(self, key: str, **_: Any) -> None:
        if key in self.failing:
            self.failing.discard(key)
            raise OSError("the bucket can't be reached")
        self.files.pop(key, None)


@pytest.fixture
def bucket(monkeypatch: pytest.MonkeyPatch) -> Bucket:
    made = Bucket()
    monkeypatch.setattr(storage, "put", made.put)
    monkeypatch.setattr(storage, "delete", made.delete)
    monkeypatch.setattr(exports, "storage_missing", lambda config: False)
    return made


@dataclass
class Person:
    id: uuid.UUID
    email: str
    browser: httpx.AsyncClient


async def _person(
    site: Site,
    *,
    roles_held: tuple[str, ...] = ("member",),
    verified: bool = True,
    email: str | None = None,
) -> Person:
    """An account signed in a moment ago on a browser of its own."""
    email = email or f"Ash.{uuid.uuid4().hex[:10]}@Site.test"
    async with site.db() as db:
        user = User(
            email=email,
            email_normal=normal_email(email),
            password_hash=await site.app.state.passwords.hash(PASSWORD),
            email_verified_at=clock.now() if verified else None,
        )
        db.add(user)
        await db.flush()
        for role in roles_held:
            db.add(UserRole(user_id=user.id, role_id=role))
        user_id = user.id
        await db.commit()
    browser = site.browser()
    signed = await _sign_in(browser, email)
    assert signed.json()["status"] == "signed_in", signed.text
    return Person(user_id, email, browser)


async def _sign_in(http: httpx.AsyncClient, email: str) -> httpx.Response:
    return await http.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})


async def _ask(person: Person) -> httpx.Response:
    return await person.browser.post("/api/auth/account/delete")


async def _user(site: Site, user_id: uuid.UUID) -> User | None:
    async with site.db() as db:
        return await db.get(User, user_id)


async def _status(site: Site, user_id: uuid.UUID) -> str | None:
    user = await _user(site, user_id)
    return None if user is None else user.status


def _context(site: Site, job: Any) -> jobs.Context:
    return jobs.Context(uuid.uuid4(), job.name, 1, site.app.state.database, LogMailer())


async def _run(site: Site, job: Any) -> None:
    await job.run(_context(site, job), {})


async def _mails(site: Site, email: str) -> list[Captured]:
    """What the address was sent, once the queued mail has gone out."""
    await site.app.state.worker.run_due(wait=0)
    return site.mail.to(email)


async def _audit(site: Site, action: str, subject: uuid.UUID | None = None) -> list[AuditEvent]:
    async with site.db() as db:
        found = await db.scalars(
            select(AuditEvent)
            .where(AuditEvent.action == action, AuditEvent.id > site.audit_from)
            .where(*([AuditEvent.subject_id == subject] if subject else []))
            .order_by(AuditEvent.id)
        )
        return list(found)


def _code(response: httpx.Response) -> tuple[int, str | None]:
    return response.status_code, response.json().get("code") if response.content else None


async def _until_one_waits_on_a_lock(site: Site, *, seconds: float = 5.0) -> bool:
    """True once a query of this database waits on a lock; False if none has
    by the deadline (a mutant without the lock never waits)."""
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


@asynccontextmanager
async def _only_owners(site: Site, *keep: uuid.UUID) -> AsyncIterator[None]:
    """Only these own the site, for the test: the other owners' roles are put back after."""
    async with site.db() as db:
        others = list(
            await db.scalars(
                delete(UserRole)
                .where(UserRole.role_id == "owner", UserRole.user_id.not_in(keep))
                .returning(UserRole.user_id)
            )
        )
        await db.commit()
    try:
        yield
    finally:
        async with site.db() as db:
            await db.execute(
                delete(UserRole).where(UserRole.role_id == "owner", UserRole.user_id.in_(others))
            )
            if others:
                await db.execute(
                    insert(UserRole), [{"user_id": u, "role_id": "owner"} for u in others]
                )
            await db.commit()


async def _add_totp(site: Site, person: Person) -> str:
    secret = pyotp.random_base32()
    async with site.db() as db:
        db.add(Totp(user_id=person.id, secret_sealed=crypto.seal(secret), confirmed_at=clock.now()))
        await db.commit()
    return secret


async def _probe_data(site: Site, person: Person) -> tuple[uuid.UUID, str]:
    """A note the person wrote, and the probe's ways in held for them by account and by address."""
    thing = f"del-{uuid.uuid4().hex[:10]}"
    async with site.db() as db:
        note = probe.ProbeNote(slug=thing, title="Mine", author_id=person.id)
        db.add_all(
            [
                note,
                probe.ProbeGrant(thing=thing, user_id=person.id),
                probe.ProbeGrant(thing=thing, email=person.email.lower()),
            ]
        )
        await db.commit()
        return note.id, thing


async def _grants(site: Site, thing: str) -> list[tuple[uuid.UUID | None, str | None]]:
    async with site.db() as db:
        found = await db.execute(
            select(probe.ProbeGrant.user_id, probe.ProbeGrant.email).where(
                probe.ProbeGrant.thing == thing
            )
        )
        return [(user_id, email) for user_id, email in found]


async def _copy(site: Site, person: Person, *, status: str = "queued") -> uuid.UUID:
    """A copy of the person's data: a queued one has its job, a ready one its key."""
    now = clock.now()
    async with site.db() as db:
        row = ExportRow(
            user_id=person.id, status=status, created_at=now, expires_at=now + exports.KEEP
        )
        db.add(row)
        await db.flush()
        if status == "ready":
            row.storage_key = exports.storage_key(row.id)
        else:
            await jobs.enqueue(db, exports.MAKE.name, {"export_id": str(row.id)}, key=str(row.id))
        await db.commit()
        return row.id


async def _copy_free(site: Site, copy: uuid.UUID) -> bool:
    """Whether another transaction can take the copy's row now."""
    async with site.db() as other:
        try:
            await other.execute(
                text("SELECT id FROM kernel_export WHERE id = :id FOR UPDATE NOWAIT"), {"id": copy}
            )
        except DBAPIError as held:
            if "lock" not in str(held):
                raise
            return False
        await other.rollback()
        return True


class _Written(moderation.Kind):
    """A thing the account wrote, as a module's kind describes it; `meanwhile`
    runs once it has been read, before its case is made."""

    name = "probe.note"

    def __init__(
        self, item: moderation.Item, meanwhile: Callable[[], Awaitable[None]] | None = None
    ) -> None:
        self.item = item
        self.meanwhile = meanwhile

    async def describe(self, db: AsyncSession, id: str) -> moderation.Item | None:
        if self.meanwhile is not None:
            await self.meanwhile()
        return self.item

    async def apply(self, db: AsyncSession, id: str, action: str) -> None:
        raise AssertionError("nothing is applied here")


# --- the job -------------------------------------------------------------------------------


def test_it_runs_hourly_as_a_kernel_job() -> None:
    assert deletion.DELETE.name == "kernel.delete_accounts"
    assert deletion.DELETE.schedule is not None
    assert deletion.DELETE.schedule.line == "41 * * * *"
    assert timedelta(days=14) == deletion.GRACE


# --- asking --------------------------------------------------------------------------------


async def test_asking_schedules_the_deletion_and_signs_every_device_out(site: Site) -> None:
    person = await _person(site)
    other = site.browser()
    assert (await _sign_in(other, person.email)).status_code == 200
    before = clock.now()
    asked = await _ask(person)
    assert asked.status_code == 202, asked.text
    body = asked.json()
    at = datetime.fromisoformat(body["at"])
    assert body["status"] == "deletion_scheduled"
    assert before + deletion.GRACE <= at <= clock.now() + deletion.GRACE
    cleared = [
        header
        for header in asked.headers.get_list("set-cookie")
        if header.startswith(f"{sessions.SESSION_COOKIE}=")
    ]
    assert cleared
    assert "Max-Age=0" in cleared[0]
    for browser in (person.browser, other):
        assert (await browser.get("/api/auth/session")).json()["user"] is None
    user = await _user(site, person.id)
    assert user is not None
    assert (user.status, user.deletion_due_at) == ("deleting", at)
    async with site.db() as db:
        live = await db.scalar(
            select(func.count()).select_from(Session).where(Session.user_id == person.id)
        )
    assert live == 0
    [entry] = await _audit(site, "auth.deletion_scheduled")
    assert (entry.actor_id, entry.subject_id, entry.result) == (person.id, person.id, "success")
    [mail] = [m for m in await _mails(site, person.email) if "deleted" in m.subject]
    assert mail.subject.endswith("will be deleted")
    assert f"{at:%B} {at.day}, {at.year} at {at:%H:%M} UTC" in mail.text


async def test_asking_voids_the_live_codes_and_links_but_not_an_undo_link(site: Site) -> None:
    person = await _person(site)
    address = normal_email(person.email)
    async with site.db() as db:
        for purpose in ("sign_in_code", "magic_link", "reset_password", "second_factor"):
            await tokens.issue(db, purpose, person.id, address, lifetime=timedelta(hours=1))
        await tokens.issue(db, "factor_undo", person.id, address, lifetime=timedelta(days=7))
        changing = {"kind": "confirm", "email": "new@site.test", "epoch": 0}
        await tokens.issue(
            db, "email_change", person.id, "new@site.test", lifetime=timedelta(1), data=changing
        )
        await tokens.issue(
            db, "email_change", person.id, address, lifetime=timedelta(7), data={"kind": "undo"}
        )
        await db.commit()
    assert (await _ask(person)).status_code == 202
    async with site.db() as db:
        rows = await db.execute(
            select(Token.purpose, Token.data["kind"].astext).where(
                Token.user_id == person.id, Token.used_at.is_(None)
            )
        )
        live = sorted((purpose, kind or "") for purpose, kind in rows)
    assert live == [("email_change", "undo"), ("factor_undo", "")]


async def test_an_address_not_yet_confirmed_cant_ask(site: Site) -> None:
    person = await _person(site, verified=False)
    assert _code(await _ask(person)) == (403, "auth.email_unverified")
    assert await _status(site, person.id) == "active"
    assert await _audit(site, "auth.deletion_scheduled", person.id) == []


async def test_an_address_unconfirmed_while_the_request_waits_cant_ask(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An email change's undo committed between the check and the account's
    lock puts back an address never confirmed: the request is refused under
    the lock too."""
    person = await _person(site)
    held = deletion.accounts.held

    async def undone_meanwhile(db: Any, user_id: uuid.UUID, session_id: uuid.UUID) -> User:
        user = await held(db, user_id, session_id)
        user.email_verified_at = None
        return user

    monkeypatch.setattr(deletion.accounts, "held", undone_meanwhile)
    assert _code(await _ask(person)) == (403, "auth.email_unverified")
    monkeypatch.undo()
    assert await _status(site, person.id) == "active"
    assert await _audit(site, "auth.deletion_scheduled", person.id) == []


async def test_a_request_from_another_site_is_refused(site: Site) -> None:
    person = await _person(site)
    asked = await person.browser.post(
        "/api/auth/account/delete",
        headers={"Origin": "https://elsewhere.test", "Sec-Fetch-Site": "cross-site"},
    )
    assert _code(asked) == (403, "kernel.cross_site_write")
    assert await _status(site, person.id) == "active"


async def test_the_last_owner_cant_ask_and_a_second_owners_request_is_taken(site: Site) -> None:
    first = await _person(site, roles_held=("owner",))
    async with _only_owners(site, first.id):
        assert _code(await _ask(first)) == (409, "auth.last_owner")
        assert await _status(site, first.id) == "active"
        await _person(site, roles_held=("owner",))
        assert (await _ask(first)).status_code == 202


async def test_two_owners_asking_at_once_leave_one(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each asks for their own account, so their account locks never meet:
    only `owner`'s role row, locked for update, makes the second count after
    the first (CodeRabbit on #239)."""
    a, b = await _person(site, roles_held=("owner",)), await _person(site, roles_held=("owner",))
    async with _only_owners(site, a.id, b.id):
        counted, go = asyncio.Event(), asyncio.Event()
        original = roles._others_active_owners

        async def paused(db: AsyncSession, user_id: uuid.UUID) -> int:
            found = await original(db, user_id)
            if not counted.is_set():
                counted.set()
                await go.wait()
            return found

        monkeypatch.setattr(roles, "_others_active_owners", paused)
        first = asyncio.create_task(_ask(a))
        await asyncio.wait_for(counted.wait(), 10)
        second = asyncio.create_task(_ask(b))
        await _until_one_waits_on_a_lock(site)
        go.set()
        answers = [await first, await second]
        assert [_code(r) for r in answers] == [(202, None), (409, "auth.last_owner")]
        assert (await _status(site, a.id), await _status(site, b.id)) == ("deleting", "active")


# --- cancelling ----------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["password", "code", "link"])
async def test_each_way_of_signing_in_cancels_a_deletion(site: Site, way: str) -> None:
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    browser = site.browser()
    if way == "password":
        signed = await _sign_in(browser, person.email)
    else:
        assert (
            await browser.post("/api/auth/code", json={"email": person.email})
        ).status_code == 202
        [message] = [m for m in await _mails(site, person.email) if "sign-in code" in m.subject]
        if way == "code":
            found = re.search(r" is (\d{6})", message.text)
            assert found is not None
            signed = await browser.post(
                "/api/auth/code/verify", json={"email": person.email, "code": found.group(1)}
            )
        else:
            found = re.search(r"token=([\w-]+)", message.text)
            assert found is not None
            signed = await browser.post("/api/auth/link/confirm", json={"token": found.group(1)})
    assert signed.json()["status"] == "signed_in", signed.text
    user = await _user(site, person.id)
    assert user is not None
    assert (user.status, user.deletion_due_at) == ("active", None)
    [entry] = await _audit(site, "auth.deletion_cancelled")
    assert (entry.actor_id, entry.subject_id, entry.result) == (person.id, person.id, "success")
    subjects = [m.subject for m in await _mails(site, person.email)]
    assert any(subject.endswith("is no longer being deleted") for subject in subjects)


async def test_an_account_cancelled_after_the_job_found_it_stays(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The job reads its batch before it locks each account: a sign-in in
    between cancels, and the job, checking again under the lock, leaves it."""
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    clock.advance(PAST_DUE)
    delete_one = deletion._delete_one

    async def signed_in_meanwhile(ctx: jobs.Context, user_id: uuid.UUID) -> None:
        assert (await _sign_in(site.browser(), person.email)).status_code == 200
        await delete_one(ctx, user_id)

    monkeypatch.setattr(deletion, "_delete_one", signed_in_meanwhile)
    await _run(site, deletion.DELETE)
    assert await _status(site, person.id) == "active"
    assert await _audit(site, deletion.ACTION, person.id) == []


async def test_a_sign_in_stopped_at_the_second_factor_cancels_nothing(site: Site) -> None:
    person = await _person(site)
    secret = await _add_totp(site, person)
    assert (await _ask(person)).status_code == 202
    browser = site.browser()
    started = await _sign_in(browser, person.email)
    assert started.json()["status"] == "second_factor", started.text
    assert await _status(site, person.id) == "deleting"
    assert await _audit(site, "auth.deletion_cancelled") == []
    finished = await browser.post(
        "/api/auth/sign-in/second-factor",
        json={"challenge": started.json()["challenge"], "totp": pyotp.TOTP(secret).now()},
    )
    assert finished.json()["status"] == "signed_in", finished.text
    assert await _status(site, person.id) == "active"
    assert len(await _audit(site, "auth.deletion_cancelled")) == 1


# --- completing ----------------------------------------------------------------------------


async def test_after_14_days_every_hook_runs_and_the_account_goes(site: Site, heard: Heard) -> None:
    person = await _person(site)
    await _add_totp(site, person)
    note, thing = await _probe_data(site, person)
    assert (await _ask(person)).status_code == 202
    clock.advance(deletion.GRACE.total_seconds() - 60)
    await _run(site, deletion.DELETE)
    assert await _status(site, person.id) == "deleting"  # a minute early
    clock.advance(120)
    await _run(site, deletion.DELETE)
    assert await _user(site, person.id) is None
    assert str(person.id) in probe.DELETED
    async with site.db() as db:
        factors = await db.scalar(
            select(func.count()).select_from(Totp).where(Totp.user_id == person.id)
        )
        written = await db.get(probe.ProbeNote, note)
    assert factors == 0
    assert written is not None
    assert written.author_id is None
    assert await _grants(site, thing) == []
    [entry] = await _audit(site, "auth.user.deleted", person.id)
    assert (entry.actor_id, entry.result, entry.details) == (None, "success", {"by": "address"})
    heard_for = [
        name for name, payload in await heard.drain() if payload.get("user_id") == str(person.id)
    ]
    assert heard_for == ["auth.user.deleted"]
    gone = [m for m in await _mails(site, person.email) if m.subject.endswith("has been deleted")]
    assert len(gone) == 1
    again = await site.browser().post(
        "/api/auth/sign-up", json={"email": person.email, "password": FRESH}
    )
    assert again.status_code == 202, again.text
    async with site.db() as db:
        newcomer = await db.scalar(
            select(User.id).where(User.email_normal == normal_email(person.email))
        )
    assert newcomer is not None
    assert newcomer != person.id


async def test_a_hook_that_raises_holds_back_that_account_alone(
    site: Site, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    bad, good = await _person(site), await _person(site)
    for person in (bad, good):
        assert (await _ask(person)).status_code == 202

    async def failing(db: AsyncSession, subject: privacy.Subject) -> None:
        if subject.user_id == bad.id:
            raise RuntimeError(f"nothing to remove for {subject.email}")

    hooks = {**privacy._hooks, "zz-boom": privacy.Hooks(delete=failing)}
    monkeypatch.setattr(privacy, "_hooks", hooks)
    clock.advance(PAST_DUE)
    with caplog.at_level(logging.INFO):
        await _run(site, deletion.DELETE)
    assert await _status(site, bad.id) == "deleting"
    assert await _user(site, good.id) is None
    assert str(bad.id) not in probe.DELETED  # the probe's erasure rolled back with it
    failed = [
        record.getMessage() for record in caplog.records if str(bad.id) in record.getMessage()
    ]
    assert failed
    assert "zz-boom" in failed[0]
    assert bad.email.lower() not in caplog.text.lower()


async def test_an_address_unconfirmed_by_the_due_date_is_erased_by_its_account_alone(
    site: Site,
) -> None:
    """An email change's undo can put back an address never confirmed: what a
    module holds under it may be a guest's, so it stays, while the account's
    own data goes by its id (Codex and CodeRabbit on #239)."""
    person = await _person(site)
    note, thing = await _probe_data(site, person)
    # A guest's row at the address an account alone was once found at, which
    # the forms took before this: it stays too (CodeRabbit on #241).
    older = f"{person.id}@account.invalid"
    async with site.db() as db:
        db.add(probe.ProbeGrant(thing=thing, email=older))
        await db.commit()
    assert (await _ask(person)).status_code == 202
    async with site.db() as db:
        await db.execute(update(User).where(User.id == person.id).values(email_verified_at=None))
        await db.commit()
    clock.advance(PAST_DUE)
    await _run(site, deletion.DELETE)
    assert await _user(site, person.id) is None
    async with site.db() as db:
        written = await db.get(probe.ProbeNote, note)
    assert written is not None
    assert written.author_id is None
    assert set(await _grants(site, thing)) == {(None, older), (None, person.email.lower())}
    [entry] = await _audit(site, "auth.user.deleted", person.id)
    assert entry.details == {"by": "account"}
    gone = [m for m in await _mails(site, person.email) if m.subject.endswith("has been deleted")]
    assert gone == []  # the address may not be theirs


def test_an_account_alone_is_found_at_an_address_that_is_no_ones() -> None:
    user_id = uuid.uuid4()
    subject = privacy.by_account(user_id)
    assert subject == privacy.Subject(user_id, f"<{user_id}>@account.invalid")
    # No form has ever taken it, so no row held by address can be at it (CodeRabbit on #241).
    assert not is_address(subject.email)


async def test_an_account_made_later_at_the_freed_address_inherits_nothing(site: Site) -> None:
    person = await _person(site)
    _, thing = await _probe_data(site, person)
    old_device = person.browser.cookies.get(sessions.DEVICE_COOKIE)
    assert old_device
    assert (await _ask(person)).status_code == 202
    clock.advance(PAST_DUE)
    await _run(site, deletion.DELETE)
    newcomer = await _person(site, email=person.email)
    assert await _grants(site, thing) == []
    user = await _user(site, newcomer.id)
    assert user is not None
    assert not sessions.knows_device(old_device, user)


# --- races ---------------------------------------------------------------------------------


async def test_a_sign_in_waiting_while_the_row_is_deleted_answers_401(site: Site) -> None:
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    async with site.db() as job_side:
        await job_side.execute(select(User.id).where(User.id == person.id).with_for_update())
        signing = asyncio.create_task(_sign_in(site.browser(), person.email))
        assert await _until_one_waits_on_a_lock(site)
        await job_side.execute(delete(User).where(User.id == person.id))
        await job_side.commit()
    assert _code(await signing) == (401, "auth.invalid_credentials")


async def test_a_step_up_waiting_while_the_row_is_deleted_answers_401(site: Site) -> None:
    person = await _person(site)
    async with site.db() as job_side:
        await job_side.execute(select(User.id).where(User.id == person.id).with_for_update())
        stepping = asyncio.create_task(
            person.browser.post("/api/auth/step-up", json={"password": PASSWORD})
        )
        assert await _until_one_waits_on_a_lock(site)
        await job_side.execute(delete(User).where(User.id == person.id))
        await job_side.commit()
    assert _code(await stepping) == (401, "kernel.not_signed_in")


# --- the copies (hook 7) -------------------------------------------------------------------


async def test_a_copy_queued_before_the_deletion_is_made_of_nothing_after_it(
    site: Site, bucket: Bucket
) -> None:
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    copy = await _copy(site, person)
    clock.advance(PAST_DUE)
    await _run(site, deletion.DELETE)
    await exports._made(_context(site, exports.MAKE), copy)
    assert bucket.files == {}
    assert not [m for m in await _mails(site, person.email) if " data" in m.subject]


async def test_a_zip_stored_after_the_deletion_goes_once_its_job_has_ended(
    site: Site, bucket: Bucket, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A try collecting while the deletion runs stores its ZIP after it, and
    its own delete fails: the prune that runs meanwhile leaves the row while
    the job lives, and the one after the job ends takes the file (CodeRabbit
    on #239, twice)."""
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    copy = await _copy(site, person)
    clock.advance(PAST_DUE)
    original = privacy.export
    kept_while_live: list[bool] = []

    async def collecting(db: AsyncSession, subject: privacy.Subject) -> Any:
        await _run(site, deletion.DELETE)
        await _run(site, exports.PRUNE)
        async with site.db() as other:
            kept_while_live.append(await other.get(ExportRow, copy) is not None)
        return await original(db, subject)

    monkeypatch.setattr(privacy, "export", collecting)
    bucket.failing.add(exports.storage_key(copy))
    with pytest.raises(OSError, match="can't be reached"):
        await exports._made(_context(site, exports.MAKE), copy)
    assert kept_while_live == [True]
    assert list(bucket.files) == [exports.storage_key(copy)]
    async with site.db() as db:
        await db.execute(
            update(Job)
            .where(Job.name == exports.MAKE.name, Job.key == str(copy))
            .values(state="done")
        )
        await db.commit()
    await _run(site, exports.PRUNE)
    assert bucket.files == {}
    async with site.db() as db:
        assert await db.get(ExportRow, copy) is None


@pytest.mark.parametrize("delete_fails", [False, True])
async def test_a_zip_landing_after_its_try_ran_out_of_time_goes(
    site: Site, bucket: Bucket, monkeypatch: pytest.MonkeyPatch, delete_fails: bool
) -> None:
    """An upload's thread can't be stopped: a try whose time runs out while
    it stores, once the deletion and the prune have taken its row, still
    deletes the ZIP when it lands; if that delete fails, a row is put back
    for the prune to try again (CodeRabbit on #241, twice)."""
    person = await _person(site)
    copy = await _copy(site, person)
    uploading, landing = asyncio.Event(), asyncio.Event()
    writes: list[asyncio.Task[None]] = []

    async def write(key: str, data: Any, **kwargs: Any) -> None:
        await landing.wait()
        await bucket.put(key, data, **kwargs)

    async def put(key: str, data: Any, **kwargs: Any) -> None:
        # Like the store's thread, the write goes on when its caller stops waiting.
        writes.append(asyncio.ensure_future(write(key, data, **kwargs)))
        uploading.set()
        await asyncio.shield(writes[-1])

    monkeypatch.setattr(storage, "put", put)
    trying = asyncio.create_task(exports._made(_context(site, exports.MAKE), copy))
    await asyncio.wait_for(uploading.wait(), 5)
    async with site.db() as db:
        await exports.forget(db, person.id)
        await db.execute(
            update(Job)
            .where(Job.name == exports.MAKE.name, Job.key == str(copy))
            .values(state="dead")
        )
        await db.commit()
    await _run(site, exports.PRUNE)
    async with site.db() as db:
        assert await db.get(ExportRow, copy) is None
    deleted = asyncio.Event()

    async def delete(key: str, **kwargs: Any) -> None:
        try:
            await bucket.delete(key, **kwargs)
        finally:
            deleted.set()

    monkeypatch.setattr(storage, "delete", delete)
    if delete_fails:
        bucket.failing.add(exports.storage_key(copy))
    trying.cancel()  # its time ran out
    with pytest.raises(asyncio.CancelledError):
        await trying
    landing.set()
    await asyncio.gather(*writes)
    await asyncio.wait_for(deleted.wait(), 5)
    # Its session closed too, before the loop goes.
    await asyncio.gather(*exports._storing, return_exceptions=True)
    if delete_fails:
        assert list(bucket.files) == [exports.storage_key(copy)]
        async with site.db() as db:
            row = await db.get(ExportRow, copy)
        assert row is not None
        assert (row.status, row.user_id) == ("failed", None)
        assert row.expires_at <= clock.now()
        await _run(site, exports.PRUNE)
        async with site.db() as db:
            assert await db.get(ExportRow, copy) is None
    assert bucket.files == {}


async def test_every_copy_is_held_before_the_ready_ones_are_named(site: Site) -> None:
    """A copy its job made ready between reading the ready ones and failing
    them all would miss `drop_files`, its file left for the prune: `forget`
    holds every copy first (CodeRabbit on #241)."""
    person = await _person(site)
    queued = await _copy(site, person)
    free: list[bool] = []

    class Watched:
        """The deletion's session, asking whether the copy is free just
        before the copies are failed."""

        def __init__(self, db: AsyncSession) -> None:
            self.db = db

        async def scalars(self, *args: Any, **kwargs: Any) -> Any:
            return await self.db.scalars(*args, **kwargs)

        async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
            if isinstance(statement, Update):
                free.append(await _copy_free(site, queued))
            return await self.db.execute(statement, *args, **kwargs)

    async with site.db() as db:
        assert await exports.forget(cast(AsyncSession, Watched(db)), person.id) == []
        await db.rollback()
    assert free == [False]


# --- moderation -----------------------------------------------------------------------------


async def test_a_report_read_before_the_deletion_keeps_no_words_after_it(site: Site) -> None:
    """A report reads what the account wrote, and the deletion commits before
    its case is made: the case keeps no excerpt (CodeRabbit on #241)."""
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    clock.advance(PAST_DUE)

    async def deleted_meanwhile() -> None:
        await _run(site, deletion.DELETE)

    written = _Written(moderation.Item(person.id, "what I wrote"), deleted_meanwhile)
    async with site.db() as db:
        case_id = await moderation._open_case(db, written, uuid.uuid4().hex, "report")
        await db.commit()
    assert await _user(site, person.id) is None
    async with site.db() as db:
        case = await db.get(ModerationCase, case_id)
    assert case is not None
    assert (case.excerpt, case.author_name, case.author_id) == ("", None, person.id)


async def test_a_report_being_made_holds_its_authors_deletion_back_an_hour(site: Site) -> None:
    """The report holds the author's row until its case is made, so the job
    leaves the account for its next run, which takes the words out (CodeRabbit
    on #241)."""
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    clock.advance(PAST_DUE)
    written = _Written(moderation.Item(person.id, "what I wrote"))
    async with site.db() as db:
        case_id = await moderation._open_case(db, written, uuid.uuid4().hex, "report")
        await _run(site, deletion.DELETE)
        assert await _status(site, person.id) == "deleting"
        await db.commit()
    await _run(site, deletion.DELETE)
    assert await _user(site, person.id) is None
    async with site.db() as db:
        case = await db.get(ModerationCase, case_id)
    assert case is not None
    assert (case.excerpt, case.author_id) == ("", person.id)


# --- the kernel's own data -----------------------------------------------------------------


async def test_the_kernels_own_data_goes_with_the_account(site: Site, bucket: Bucket) -> None:
    person = await _person(site)
    assert (await _ask(person)).status_code == 202
    ready = await _copy(site, person, status="ready")
    bucket.files[exports.storage_key(ready)] = b"the copy"
    now = clock.now()
    theirs = ModerationCase(
        target_type="probe.note",
        target_id=uuid.uuid4().hex,
        source="report",
        author_id=person.id,
        excerpt="what I wrote",
        author_name="Ash",
        what="A note",
        opened_at=now,
        last_report_at=now,
    )
    someone_elses = ModerationCase(
        target_type="probe.note",
        target_id=uuid.uuid4().hex,
        source="report",
        author_id=uuid.uuid4(),
        excerpt="what someone else wrote",
        opened_at=now,
        last_report_at=now,
    )
    async with site.db() as db:
        db.add_all([theirs, someone_elses])
        await db.flush()
        db.add(
            ModerationReport(
                case_id=someone_elses.id,
                reporter_id=person.id,
                reason="spam",
                note="I saw this spam",
                at=now,
            )
        )
        await db.commit()
    [asked] = await _audit(site, "auth.deletion_scheduled", person.id)
    clock.advance(PAST_DUE)
    await _run(site, deletion.DELETE)
    assert bucket.files == {}  # the ready copy's file, at once
    async with site.db() as db:
        row = await db.get(ExportRow, ready)
        assert row is not None
        assert (row.status, row.user_id) == ("failed", None)
        assert row.expires_at <= clock.now()
        case = await db.get(ModerationCase, theirs.id)
        assert case is not None
        assert (case.excerpt, case.author_name, case.author_id, case.what) == (
            "",
            None,
            person.id,
            "A note",
        )
        other = await db.get(ModerationCase, someone_elses.id)
        assert other is not None
        assert other.excerpt == "what someone else wrote"
        report = await db.scalar(
            select(ModerationReport).where(ModerationReport.case_id == someone_elses.id)
        )
        assert report is not None
        assert (report.reason, report.note, report.reporter_id) == ("spam", None, person.id)
        kept = await db.get(AuditEvent, asked.id)
    assert kept is not None
    assert (kept.ip, kept.user_agent) == (asked.ip, asked.user_agent)  # §8, 3 (a)


# --- the mails -----------------------------------------------------------------------------


AT = datetime(2026, 3, 5, 9, 7, tzinfo=UTC)


def _worded() -> None:
    config = make_config(site_name="Vibe Site", site_url="https://vibe.test")
    create_app(config=config, mailer=CapturingMailer())


def test_the_scheduled_mail_says_when_and_how_to_keep_the_account() -> None:
    _worded()
    assert deletion.scheduled_mail(AT) == (
        "Your Vibe Site account will be deleted",
        "You asked to delete your Vibe Site account. It will be deleted on "
        "March 5, 2026 at 09:07 UTC, and every device has been signed out.\n\n"
        "To keep your account, sign in before then at https://vibe.test/sign-in: "
        "signing in cancels the deletion.\n\n"
        "Signing in cancels it, so if you want a copy of your data first, sign in, ask "
        "for the copy on your account page, and ask to delete your account again once "
        "it has arrived.\n\n"
        "If you didn't ask, sign in now to keep your account, then change your password: "
        "someone else may know it.\n",
        None,
    )


def test_the_cancelled_mail_says_the_account_stays() -> None:
    _worded()
    assert routes.cancelled_mail(AT) == (
        "Your Vibe Site account is no longer being deleted",
        "Someone signed in to your Vibe Site account on March 5, 2026 at 09:07 UTC, so "
        "the deletion you asked for is cancelled and the account stays.\n\n"
        "If that was you, there's nothing to do. To delete your account after all, ask "
        "again on your account page.\n\n"
        "If it wasn't you, reset your password now at https://vibe.test/sign-in: that "
        "signs every device out.\n",
        None,
    )


def test_the_deleted_mail_is_the_last_word() -> None:
    _worded()
    assert deletion.deleted_mail() == (
        "Your Vibe Site account has been deleted",
        "Your Vibe Site account has been deleted, as you asked 14 days ago, and what the "
        "site held about you has been removed or made anonymous.\n\n"
        "This is the last message about it. The address is free again: if the site "
        "takes new accounts, you can make one with it at https://vibe.test/sign-up.\n",
        None,
    )
