"""A way out of the site's mail that always works (decision 0159; contract
`dev plans/contracts/ways-out.md`): a route and a page that answer while their
module is off, and the last look before an email goes."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, create_app, email, notifications, opt_out, server_copy
from kernel.access import public, undeclared
from kernel.auth.models import User
from kernel.db import Database
from kernel.email import Ended, MailError, Message, Template
from kernel.models import Job as JobRow
from kernel.models import NotificationPreference
from kernel.modules import InstalledModule
from kernel.server_copy import Page

from .conftest import (
    AppFactory,
    Client,
    FakePages,
    make_config,
    manifest,
    public_module,
    unique_id,
)

pytestmark = pytest.mark.db

STOP = Page("Stop these emails", "", server_copy.h1("Stop these emails"), noindex=True)
OTHER = Page("The news", "", server_copy.h1("The news"))


# --- the route ---------------------------------------------------------------------------


def _mails(module_id: str) -> InstalledModule:
    """A module with a way out, on its own router and on one inside it, and an open route."""
    router = APIRouter()
    inside = APIRouter(prefix="/webhooks", dependencies=[Depends(opt_out)])

    @router.post("/stop", dependencies=[Depends(opt_out)])
    async def stop(token: str = "") -> dict[str, str]:
        return {"stopped": token}

    @inside.post("/stop")
    async def one_click() -> dict[str, str]:
        return {"stopped": "one click"}

    @router.post("/subscribe", dependencies=[Depends(public)])
    async def subscribe() -> None: ...

    router.include_router(inside)
    return InstalledModule(manifest(module_id), router=router)


async def test_a_way_out_answers_while_its_module_is_off(app_factory: AppFactory) -> None:
    module_id = unique_id("mails")
    app = app_factory([_mails(module_id)])
    async with Client(app) as client:
        async with app.state.database.sessions() as db:
            await app.state.modules.set_enabled(db, module_id, False)
        stopped = await client.post(f"/api/{module_id}/stop?token=abc")
        one_click = await client.post(f"/api/{module_id}/webhooks/stop")
        closed = await client.post(f"/api/{module_id}/subscribe")
        nothing = await client.post(f"/api/{module_id}/start")
    assert (stopped.status_code, stopped.json()) == (200, {"stopped": "abc"})
    assert (one_click.status_code, one_click.json()) == (200, {"stopped": "one click"})
    assert (closed.status_code, closed.json()["code"]) == (404, "kernel.module_off")
    assert nothing.status_code == 404


async def test_a_way_out_answers_when_modules_leaves_its_module_out(
    app_factory: AppFactory,
) -> None:
    app = app_factory([_mails("mails"), InstalledModule(manifest("blog"))], modules="blog")
    async with Client(app) as client:
        assert (await client.post("/api/mails/stop")).status_code == 200
        assert (await client.post("/api/mails/subscribe")).status_code == 404


def test_the_audit_reads_a_way_out_as_public(app_factory: AppFactory) -> None:
    router = APIRouter()

    @router.post("/stop", dependencies=[Depends(opt_out)])
    async def stop() -> None: ...

    @router.post("/admin/stop", dependencies=[Depends(opt_out)])
    async def admin_stop() -> None: ...

    app = app_factory([InstalledModule(manifest("mails"), router=router)])
    assert undeclared(app) == ["POST /api/mails/admin/stop (an admin route can't be public)"]


# --- the page ----------------------------------------------------------------------------


def _with_pages(public_paths: list[str], while_off: list[str]) -> InstalledModule:
    module = public_module(
        "mails", public=public_paths, pages=FakePages({"/mails/stop": STOP, "/mails": OTHER})
    )
    module.manifest.raw["routes"]["while_off"] = while_off
    return module


async def test_a_way_out_s_page_opens_while_its_module_is_off(app_factory: AppFactory) -> None:
    mails = _with_pages(["/mails", "/mails/stop"], ["/mails/stop"])
    app = app_factory([mails, InstalledModule(manifest("blog"))], modules="blog")
    async with Client(app) as client:
        stop = await client.get("/mails/stop?token=abc")
        rest = await client.get("/mails")
        listed = await client.get("/sitemap.xml")
    assert (stop.status_code, "<h1>Stop these emails</h1>" in stop.text) == (200, True)
    assert rest.status_code == 404
    assert "/mails" not in listed.text


@pytest.mark.parametrize(
    ("while_off", "said"),
    [
        (["/mails/leave"], "isn't one of its public routes"),
        (["/mails/:token"], "a fixed address"),
        ("/mails/stop", "a list"),
        ([7], "isn't one of its public routes"),
    ],
)
def test_a_page_that_can_t_stay_open_is_refused_at_start(while_off: Any, said: str) -> None:
    with pytest.raises(ValueError, match=said):
        server_copy.build([_with_pages(["/mails/stop", "/mails/:token"], while_off)])


# --- the last look before an email goes --------------------------------------------------

NEWS = Template("News $number", "Read issue $number.\n", label="Newsletter")
NOTICE = Template("Someone replied", "Someone replied.\n")
KIND = "mails.news"


class Look:
    """A check that answers, raises or waits as it's told, and counts who it was asked about."""

    def __init__(self, answer: str | Exception | None = None) -> None:
        self.answer = answer
        self.asked: list[Message] = []
        self.hangs = False

    async def __call__(self, db: AsyncSession, message: Message) -> str | None:
        assert await db.scalar(text("SELECT 1")) == 1
        self.asked.append(message)
        if self.hangs:
            await asyncio.sleep(60)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class Mailer:
    def __init__(self, *raises: Exception) -> None:
        self.raises = list(raises)
        self.sent: list[str] = []

    async def send(self, to: str, subject: str, text: str, html: Any = None, *_: Any) -> str:
        if self.raises:
            raise self.raises.pop(0)
        self.sent.append(to)
        return "<1@site.test>"


class Hears(email.Watch):
    def __init__(self) -> None:
        self.over: list[tuple[Message, Ended]] = []

    async def ended(self, db: AsyncSession, message: Message, ended: Ended) -> None:
        self.over.append((message, ended))


Build = Callable[..., FastAPI]


def _module(look: Any, kind: str = KIND, **more: Any) -> InstalledModule:
    mails = manifest("mails")
    mails.raw["notifications"] = [
        {"key": "mails.reply", "description": "Replies", "default": "email"}
    ]
    return InstalledModule(
        mails,
        emails={KIND: NEWS, "mails.reply": NOTICE},
        email_skips={"stopped": "They stopped these emails."},
        email_checks={kind: look},
        **more,
    )


@pytest_asyncio.fixture(loop_scope="session")
async def build(migrated_url: str) -> AsyncIterator[Build]:
    made: list[FastAPI] = []
    database = Database(migrated_url, pool_size=1, max_overflow=0)
    async with database.sessions() as db:
        await db.execute(text("DELETE FROM kernel_job WHERE name = 'kernel.send_mail'"))
        await db.commit()
    await database.dispose()

    def app(look: Any, mailer: Any, hears: Any = None, **config: Any) -> FastAPI:
        watching = InstalledModule(manifest("log"), mail_watch=hears or Hears())
        built = create_app(
            modules=[_module(look), watching],
            config=make_config(database_url=migrated_url, modules_cache_seconds=0, **config),
            mailer=mailer,
        )
        made.append(built)
        return built

    yield app
    for built in made:
        await built.state.database.dispose()


async def _news(app: FastAPI) -> str:
    to = f"reader.{uuid.uuid4().hex[:10]}@site.test"
    async with app.state.database.sessions() as db:
        await email.queue(db, KIND, to, {"number": 7})
        await db.commit()
    return to


async def _due_now(app: FastAPI) -> None:
    async with app.state.database.sessions() as db:
        waiting = update(JobRow).where(JobRow.name == "kernel.send_mail", JobRow.state == "queued")
        await db.execute(waiting.values(run_at=clock.now()))
        await db.commit()
    await app.state.worker.run_due()


async def _job(app: FastAPI, message: Message) -> tuple[JobRow, email.Standing]:
    async with app.state.database.sessions() as db:
        [row] = await db.scalars(select(JobRow).where(JobRow.key == str(message.id)))
        return row, (await email.standing(db, [message.id]))[message.id]


async def test_an_email_still_wanted_goes(build: Build) -> None:
    look, mailer, hears = Look(), Mailer(), Hears()
    app = build(look, mailer, hears)
    to = await _news(app)
    await app.state.worker.run_due()
    assert [(message.kind, message.to) for message in look.asked] == [(KIND, to)]
    assert mailer.sent == [to]
    assert [ended.state for _, ended in hears.over] == ["sent"]


async def test_one_no_longer_wanted_never_goes_and_isn_t_a_failure(build: Build) -> None:
    look, mailer, hears = Look("stopped"), Mailer(), Hears()
    app = build(look, mailer, hears)
    await _news(app)
    await app.state.worker.run_due()
    assert mailer.sent == []
    [(message, ended)] = hears.over
    assert (ended.state, ended.reason, ended.tries, ended.message_id) == (
        "skipped",
        "stopped",
        0,
        None,
    )
    assert email.skip_words(message.kind, "stopped") == "They stopped these emails."
    row, stands = await _job(app, message)
    assert (row.state, row.payload) == ("done", None)
    assert (stands.state, stands.reason, stands.tries) == ("skipped", "stopped", 0)


async def test_it_s_asked_again_before_every_try(build: Build) -> None:
    """The provider was down for the first; the person left before the second."""
    look, hears = Look(), Hears()
    mailer = Mailer(MailError("down", retryable=True, retry_after=600, reason="unreachable"))
    app = build(look, mailer, hears)
    await _news(app)
    await app.state.worker.run_due()
    look.answer = "stopped"
    await _due_now(app)
    assert (len(look.asked), mailer.sent) == (2, [])
    [(_, ended)] = hears.over
    assert (ended.state, ended.tries) == ("skipped", 1)


async def test_a_failed_one_staff_try_again_is_looked_at_too(build: Build) -> None:
    look, hears = Look(), Hears()
    mailer = Mailer(MailError("no", retryable=False, reason="sign_in_refused"))
    app = build(look, mailer, hears)
    await _news(app)
    await app.state.worker.run_due()
    [(message, _)] = hears.over
    look.answer = "stopped"
    async with app.state.database.sessions() as db:
        assert await email.retry(db, message.id, by=uuid.uuid4())
        await db.commit()
    await app.state.worker.run_due()
    assert mailer.sent == []
    assert [ended.state for _, ended in hears.over] == ["failed", "skipped"]


@pytest.mark.parametrize("how", ["raises", "hangs", "answers a word it never gave"])
async def test_a_check_that_can_t_say_holds_the_email(
    build: Build, how: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(email, "_LOOKED_WITHIN", 0.1)
    look, mailer, hears = Look(), Mailer(), Hears()
    look.hangs = how == "hangs"
    if how == "raises":
        look.answer = RuntimeError("reader@site.test has a broken row")
    if how == "answers a word it never gave":
        look.answer = "because Ana asked"
    app = build(look, mailer, hears)
    to = await _news(app)
    await app.state.worker.run_due()
    assert (mailer.sent, hears.over) == ([], [])  # not sent, and not over
    assert "reader@site.test" not in caplog.text
    assert "Ana" not in caplog.text
    look.answer, look.hangs = None, False
    await _due_now(app)
    assert mailer.sent == [to]


async def test_it_s_asked_while_its_module_is_off(build: Build) -> None:
    look, mailer = Look("stopped"), Mailer()
    app = build(look, mailer, modules="log")
    await _news(app)
    await app.state.worker.run_due()
    assert (len(look.asked), mailer.sent) == (1, [])


async def _person(app: FastAPI) -> tuple[uuid.UUID, str]:
    to = f"member.{uuid.uuid4().hex[:10]}@site.test"
    async with app.state.database.sessions() as db:
        person = User(email=to, email_normal=to, status="active", email_verified_at=clock.now())
        db.add(person)
        await db.commit()
        return person.id, to


@pytest.mark.parametrize("left", [True, False])
async def test_a_notice_turned_off_while_it_waits_never_goes(build: Build, left: bool) -> None:
    mailer, hears = Mailer(), Hears()
    app = build(Look(), mailer, hears)
    person, to = await _person(app)
    async with app.state.database.sessions() as db:
        await notifications.notify(db, person, "mails.reply", {})
        await db.commit()
    if left:
        async with app.state.database.sessions() as db:
            token = notifications.unsubscribe_token(person, "mails.reply")
            await notifications.unsubscribe(db, token)
            chosen = await db.get(NotificationPreference, (person, "mails.reply"))
            assert chosen is not None
            assert not chosen.email
    await app.state.worker.run_due()
    assert mailer.sent == ([] if left else [to])
    [(message, ended)] = hears.over
    assert (ended.state, ended.reason) == (("skipped", "turned_off") if left else ("sent", None))
    if left:
        said = email.skip_words(message.kind, "turned_off")
        assert said == "They turned these emails off after this one was asked for."


@pytest.mark.parametrize("left", [True, False])
async def test_a_waiting_notice_asks_its_own_account_after_the_address_changes_hands(
    build: Build, left: bool
) -> None:
    """The choice is the account's, not the address's: by the time the notice goes, the
    person may have another address, and somebody else may have theirs."""
    mailer, hears = Mailer(), Hears()
    app = build(Look(), mailer, hears)
    person, to = await _person(app)
    async with app.state.database.sessions() as db:
        await notifications.notify(db, person, "mails.reply", {})
        await db.commit()
        anew = f"moved.{uuid.uuid4().hex[:10]}@site.test"
        await db.execute(
            update(User).where(User.id == person).values(email=anew, email_normal=anew)
        )
        await db.commit()
        next_one = User(email=to, email_normal=to, status="active", email_verified_at=clock.now())
        db.add(next_one)
        await db.commit()
        off = person if left else next_one.id
        await notifications.unsubscribe(db, notifications.unsubscribe_token(off, "mails.reply"))
    await app.state.worker.run_due()
    assert mailer.sent == ([] if left else [to])
    [(message, ended)] = hears.over
    assert ended.state == ("skipped" if left else "sent")
    assert type(message) is Message  # a watch never hears whose account it is


async def test_a_notice_queued_before_this_build_is_asked_by_its_address(build: Build) -> None:
    mailer = Mailer()
    app = build(Look(), mailer)
    person, to = await _person(app)
    async with app.state.database.sessions() as db:
        await email.queue_message(db, to, "A reply", "Somebody replied.", kind="mails.reply")
        await db.commit()
        await notifications.unsubscribe(db, notifications.unsubscribe_token(person, "mails.reply"))
    await app.state.worker.run_due()
    assert mailer.sent == []


@pytest.mark.parametrize(
    ("kind", "look", "said"),
    [
        ("blog.news", Look(), "mails may only check its own"),
        ("mails.News", Look(), "mails may only check its own"),
        ("mails.reply", Look(), "the person's own choice"),
        (KIND, "stopped", "isn't an async function"),
        (KIND, lambda db, message: None, "isn't an async function"),
    ],
)
async def test_a_check_the_site_can_t_ask_is_refused_at_start(
    kind: str, look: Any, said: str
) -> None:
    with pytest.raises(RuntimeError, match=f"Refusing to start: .*{said}"):
        create_app(modules=[_module(look, kind)], config=make_config())


async def test_a_module_s_checks_are_read_from_its_emails_py(tmp_path: Path) -> None:
    import json
    import sys

    from kernel.modules import load_module

    name = f"mails{uuid.uuid4().hex[:8]}"
    package = tmp_path / name
    package.mkdir()
    (package / "__init__.py").write_text("", "utf-8")
    (package / "emails.py").write_text(
        f"async def look(db, message): ...\nEMAILS = {{}}\nEMAIL_CHECKS = {{'{name}.news': look}}\n",
        "utf-8",
    )
    found = tmp_path / "module.json"
    found.write_text(json.dumps(manifest(name).raw), "utf-8")
    sys.path.insert(0, str(tmp_path))
    try:
        assert list(load_module(found).email_checks) == [f"{name}.news"]
    finally:
        sys.path.remove(str(tmp_path))
