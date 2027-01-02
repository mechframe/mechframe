"""What became of each email (hook 14, decision 0128; `dev plans/contracts/mail-log.md`
§2): a module's `mail.py` gives a `Watch`, told as an email is asked for, ends, is
skipped on purpose or is spoken of later. It hears no subject and no word, and
nothing it does stops an email or sends one twice."""

from __future__ import annotations

import ast
import asyncio
import re
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, crypto, email, jobs
from kernel.app import create_app
from kernel.auth import codes, email_change, exports, factor_undo, invites, mails, resets, sign_up
from kernel.db import Database
from kernel.email import (
    CapturingMailer,
    Ended,
    LogMailer,
    MailError,
    Message,
    Outcome,
    Template,
    Watch,
)
from kernel.models import AuditEvent, Setting
from kernel.models import Job as JobRow
from kernel.modules import InstalledModule, load_module

from .conftest import make_config, manifest

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[2]
RECEIPT = Template("Order $number", "Your order $number: $link\n", label="Order receipt")
CODE = Template("Your code", "Your code is $code\n", lasts=timedelta(minutes=10))
SKIPS = {"already": "It was already on the list."}


class Hears(Watch):
    """A watch that remembers, and does what it's told to at one of its calls."""

    def __init__(self, breaks: str | None = None, how: str = "raise") -> None:
        self.breaks, self.how = breaks, how
        self.asked: list[Message] = []
        self.over: list[tuple[Message, Ended]] = []
        self.not_sent: list[tuple[str, str, str]] = []
        self.later: list[tuple[str, str]] = []

    async def _break(self, db: AsyncSession, where: str) -> None:
        if where != self.breaks:
            return
        if self.how == "sql":
            await db.execute(text("SELECT * FROM there_is_no_such_table"))
        if self.how == "hang":
            await asyncio.sleep(60)
        raise RuntimeError("reader@site.test has a broken log")

    async def queued(self, db: AsyncSession, message: Message) -> None:
        self.asked.append(message)
        await self._break(db, "queued")

    async def ended(self, db: AsyncSession, message: Message, ended: Ended) -> None:
        self.over.append((message, ended))
        await self._break(db, "ended")

    async def skipped(self, db: AsyncSession, kind: str, to: str, reason: str) -> None:
        self.not_sent.append((kind, to, reason))
        await self._break(db, "skipped")

    async def outcome(self, db: AsyncSession, message_id: str, state: Outcome) -> None:
        self.later.append((message_id, state))
        await self._break(db, "outcome")


class Answers:
    """A mailer that answers an id, or raises what it's given, and counts its sends."""

    def __init__(self, *answers: str | Exception | None) -> None:
        self.answers = list(answers)
        self.sent: list[str] = []

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> str | None:
        self.sent.append(to)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


Build = Callable[..., FastAPI]


@pytest_asyncio.fixture(loop_scope="session")
async def build(migrated_url: str) -> AsyncIterator[Build]:
    """Apps with a `shop` that mails and a `log` that watches, disposed after the test."""
    made: list[FastAPI] = []
    database = Database(migrated_url, pool_size=1, max_overflow=0)
    async with database.sessions() as db:
        # Mail that other tests queued and never sent would be this worker's too.
        await db.execute(text("DELETE FROM kernel_job WHERE name = 'kernel.send_mail'"))
        await db.commit()
    await database.dispose()

    def app(mailer: Any, watch: Any, **config: Any) -> FastAPI:
        shop = InstalledModule(
            manifest("shop"),
            emails={"shop.receipt": RECEIPT, "shop.code": CODE},
            email_skips=SKIPS,
        )
        watcher = InstalledModule(manifest("log"), mail_watch=watch)
        built = create_app(
            modules=[shop, watcher],
            config=make_config(database_url=migrated_url, modules_cache_seconds=0, **config),
            mailer=mailer,
        )
        made.append(built)
        return built

    yield app
    for built in made:
        async with built.state.database.sessions() as db:
            await db.execute(text("DELETE FROM kernel_module_state WHERE module_id = 'log'"))
            await db.commit()
        await built.state.database.dispose()


def _address() -> str:
    return f"reader.{uuid.uuid4().hex[:10]}@site.test"


#: An order's number no time and no id can hold: 1001 turned up in a time's 510019 microseconds.
ORDER = "KZWQ"


async def _receipt(app: FastAPI, to: str) -> None:
    async with app.state.database.sessions() as db:
        await email.queue(db, "shop.receipt", to, {"number": ORDER, "link": "https://x.test/k"})
        await db.commit()


async def _job(app: FastAPI, message: Message) -> JobRow:
    async with app.state.database.sessions() as db:
        [row] = await db.scalars(select(JobRow).where(JobRow.key == str(message.id)))
        return row


async def _standing(app: FastAPI, message: Message) -> email.Standing | None:
    async with app.state.database.sessions() as db:
        return (await email.standing(db, [message.id])).get(message.id)


# --- what it hears -----------------------------------------------------------------------


async def test_it_hears_an_email_asked_for_and_sent(build: Build) -> None:
    hears = Hears()
    app = build(Answers("<1@site.test>"), hears)
    to, before = _address(), clock.now()
    await _receipt(app, to)
    [asked] = hears.asked
    assert (asked.kind, asked.to) == ("shop.receipt", to)
    assert before <= asked.asked_at <= clock.now()
    assert hears.over == []
    await app.state.worker.run_due()
    [(message, ended)] = hears.over
    assert message == asked
    assert (ended.state, ended.tries, ended.reason, ended.message_id) == (
        "sent",
        1,
        None,
        "<1@site.test>",
    )


async def test_it_hears_no_subject_and_no_word(build: Build) -> None:
    hears = Hears()
    app = build(Answers(MailError("no", retryable=False, reason="address_refused")), hears)
    await _receipt(app, _address())
    await app.state.worker.run_due()
    said = repr((hears.asked, hears.over))
    assert ORDER not in said
    assert "x.test/k" not in said


async def test_one_rolled_back_with_its_caller_was_never_asked_for(build: Build) -> None:
    class Writes(Hears):
        async def queued(self, db: AsyncSession, message: Message) -> None:
            db.add(Setting(module_id=f"watch.{message.id.hex[:20]}", values={}))
            await super().queued(db, message)

    hears = Writes()
    app = build(Answers(None), hears)
    async with app.state.database.sessions() as db:
        await email.queue(db, "shop.code", _address(), {"code": "1"})
        await db.rollback()
    [asked] = hears.asked
    async with app.state.database.sessions() as db:
        kept = select(Setting).where(Setting.module_id == f"watch.{asked.id.hex[:20]}")
        assert (await db.scalars(kept)).all() == []


@pytest.mark.parametrize(
    ("given", "kind"), [(None, "other"), ("campaigns.newsletter", "campaigns.newsletter")]
)
async def test_a_message_rendered_elsewhere_is_the_kind_its_caller_names(
    build: Build, given: str | None, kind: str
) -> None:
    hears = Hears()
    app = build(Answers(None), hears)
    async with app.state.database.sessions() as db:
        await email.queue_message(db, _address(), "News", "Words\n", kind=given)
        await db.commit()
    assert [message.kind for message in hears.asked] == [kind]


@pytest.mark.parametrize("kind", ["Newsletter", "campaigns", "campaigns.News", "a." + "b" * 130])
async def test_a_kind_that_isn_t_one_is_refused_before_anything_is_queued(
    build: Build, kind: str
) -> None:
    hears = Hears()
    app = build(Answers(None), hears)
    async with app.state.database.sessions() as db:
        with pytest.raises(ValueError, match="kind"):
            await email.queue_message(db, _address(), "News", "Words\n", kind=kind)
    assert hears.asked == []


async def test_a_refusal_ends_it_with_its_reason(build: Build) -> None:
    hears = Hears()
    app = build(Answers(MailError("no", retryable=False, reason="no_such_address")), hears)
    await _receipt(app, _address())
    await app.state.worker.run_due()
    [(_, ended)] = hears.over
    assert (ended.state, ended.tries, ended.reason) == ("failed", 1, "no_such_address")


async def test_one_tried_again_ends_once_when_its_tries_run_out(build: Build) -> None:
    hears = Hears()
    down = MailError("down", retryable=True, retry_after=0, reason="unreachable")
    slow = MailError("slow", retryable=True, retry_after=600, reason="too_many")
    mailer = Answers(slow, down)
    app = build(mailer, hears)
    await _receipt(app, _address())
    await app.state.worker.run_due()
    [asked] = hears.asked
    assert hears.over == []  # it isn't over: it goes again in ten minutes
    waits = await _standing(app, asked)
    assert waits is not None
    assert (waits.state, waits.tries, waits.reason) == ("waiting", 1, None)
    assert waits.next_at is not None
    assert waits.next_at > clock.now() + timedelta(minutes=9)
    async with app.state.database.sessions() as db:
        now = update(JobRow).where(JobRow.key == str(asked.id)).values(run_at=clock.now())
        await db.execute(now)
        await db.commit()
    await app.state.worker.run_due()
    assert len(mailer.sent) == 5
    [(_, ended)] = hears.over
    assert (ended.state, ended.tries, ended.reason) == ("failed", 5, "unreachable")


async def test_an_error_nobody_named_is_unknown(build: Build) -> None:
    assert MailError("no", retryable=False).reason == "unknown"
    assert MailError("no", retryable=False, reason="Ana said no").reason == "unknown"
    assert email._why(TimeoutError()) == "timed_out"
    assert email._why(jobs.Retry(1)) == "unknown"
    assert email._why(None) == "unknown"


async def test_a_site_with_no_mail_set_up_says_so(build: Build) -> None:
    hears = Hears()
    app = build(LogMailer(), hears)
    await _receipt(app, _address())
    await app.state.worker.run_due()
    [(message, ended)] = hears.over
    assert (ended.state, ended.message_id) == ("unset", None)
    waits = await _standing(app, message)
    assert waits is not None
    assert waits.state == "unset"
    assert not email.sends()  # and a module can ask before anything was sent
    build(CapturingMailer(), hears)
    assert email.sends()


@pytest.mark.parametrize("answer", [None, "", "two\nlines", "x" * 301, 7])
async def test_an_answer_that_is_no_id_reads_as_none(build: Build, answer: Any) -> None:
    hears = Hears()
    app = build(Answers(answer), hears)
    await _receipt(app, _address())
    await app.state.worker.run_due()
    assert [ended.message_id for _, ended in hears.over] == [None]


async def test_send_which_doesn_t_queue_is_heard_too(build: Build) -> None:
    hears = Hears()
    build(Answers("one", MailError("no", retryable=True, reason="too_many")), hears)
    to = _address()
    await email.send("shop.code", to, {"code": "1"})
    with pytest.raises(MailError):
        await email.send("shop.code", to, {"code": "2"})
    with pytest.raises(ValueError, match="address"):
        await email.send("shop.code", "nobody", {"code": "3"})
    assert [message.kind for message in hears.asked] == ["shop.code"] * 2
    assert [(e.state, e.reason, e.message_id) for _, e in hears.over] == [
        ("sent", None, "one"),
        ("failed", "too_many", None),
    ]


async def test_a_module_that_is_off_hears_nothing(build: Build) -> None:
    hears = Hears()
    app = build(Answers(None), hears)
    async with app.state.database.sessions() as db:
        await app.state.modules.set_enabled(db, "log", False)
    await _receipt(app, _address())
    await app.state.worker.run_due()
    assert (hears.asked, hears.over) == ([], [])


# --- what was never sent, and what's said later ------------------------------------------


async def test_a_module_says_it_chose_to_send_nothing(build: Build) -> None:
    hears = Hears()
    app = build(Answers(None), hears)
    to = _address()
    async with app.state.database.sessions() as db:
        await email.skipped(db, "shop.receipt", to, "already")
        with pytest.raises(ValueError, match="EMAIL_SKIPS"):
            await email.skipped(db, "shop.receipt", to, "because Ana asked")
        with pytest.raises(ValueError, match="EMAIL_SKIPS"):
            await email.skipped(db, "blog.digest", to, "already")
        with pytest.raises(ValueError, match="address"):
            await email.skipped(db, "shop.receipt", "nobody", "already")
        await db.commit()
    assert hears.not_sent == [("shop.receipt", to, "already")]
    assert email.skip_words("shop.receipt", "already") == "It was already on the list."
    assert email.skip_words("shop.receipt", "gone_since") is None
    assert email.skip_words("blog.digest", "already") is None


async def test_a_provider_s_later_word_reaches_it(build: Build) -> None:
    hears = Hears()
    app = build(Answers(None), hears)
    async with app.state.database.sessions() as db:
        await email.outcome(db, " <1@site.test> ", "bounced")
        await email.outcome(db, "two\nlines", "bounced")
        await email.outcome(db, "", "delivered")
        with pytest.raises(ValueError, match="outcome"):
            await email.outcome(db, "<1@site.test>", "opened")  # type: ignore[arg-type]
        await db.commit()
    assert hears.later == [("<1@site.test>", "bounced")]


# --- it can't stop or repeat an email ----------------------------------------------------


@pytest.mark.parametrize("how", ["raise", "sql"])
@pytest.mark.parametrize("breaks", ["queued", "ended", "skipped", "outcome"])
async def test_a_broken_watch_never_touches_the_email_or_the_caller(
    build: Build, breaks: str, how: str, caplog: pytest.LogCaptureFixture
) -> None:
    mailer, hears = Answers("<1@site.test>"), Hears(breaks, how)
    app = build(mailer, hears)
    to, mine = _address(), f"mine.{uuid.uuid4().hex[:12]}"
    async with app.state.database.sessions() as db:
        db.add(Setting(module_id=mine, values={"kept": True}))
        await email.queue(db, "shop.code", to, {"code": "1"})
        await email.skipped(db, "shop.receipt", to, "already")
        await email.outcome(db, "<0@site.test>", "bounced")
        await db.commit()
    for _ in range(3):
        await app.state.worker.run_due()
    assert mailer.sent == [to]
    async with app.state.database.sessions() as db:
        kept = await db.scalar(select(Setting).where(Setting.module_id == mine))
        assert kept is not None
        assert kept.values == {"kept": True}
    assert (await _job(app, hears.asked[0])).state == "done"
    [said] = [each for each in caplog.records if "email watch failed" in each.getMessage()]
    assert "reader@site.test" not in said.getMessage()
    assert f"log's email watch failed at {breaks}" in said.getMessage()


async def test_a_watch_that_hangs_is_left_and_the_email_isn_t_sent_again(
    build: Build, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(email, "_TOLD_WITHIN", 0.1)
    mailer, hears = Answers(None), Hears("ended", "hang")
    app = build(mailer, hears)
    to = _address()
    await _receipt(app, to)
    await app.state.worker.run_due()
    await app.state.worker.run_due()
    assert mailer.sent == [to]
    assert (await _job(app, hears.asked[0])).state == "done"


async def test_an_error_in_the_caller_s_own_rows_stays_the_caller_s(build: Build) -> None:
    app = build(Answers(None), Hears())
    async with app.state.database.sessions() as db:
        db.add(Setting(module_id=None, values={}))
        with pytest.raises(Exception, match="module_id"):
            await email.skipped(db, "shop.receipt", _address(), "already")


# --- trying a failed one again -----------------------------------------------------------


async def test_a_failed_email_is_held_sealed_and_can_be_sent_again(build: Build) -> None:
    hears = Hears()
    mailer = Answers(MailError("no", retryable=False, reason="sign_in_refused"), "<2@site.test>")
    app = build(mailer, hears)
    to = _address()
    await _receipt(app, to)
    await app.state.worker.run_due()
    [asked] = hears.asked
    row = await _job(app, asked)
    assert (row.state, row.last_error) == ("dead", "Abandon")
    assert to not in (row.payload or "")
    assert to in crypto.open(row.payload or "")
    failed = await _standing(app, asked)
    assert failed is not None
    assert (failed.state, failed.held) == ("failed", True)

    by = uuid.uuid4()
    async with app.state.database.sessions() as db:
        assert await email.retry(db, asked.id, by=by) is True
        assert await email.retry(db, asked.id, by=by) is False  # it's waiting already
        await db.commit()
        audited = select(AuditEvent).where(AuditEvent.actor_id == by)
        [entry] = await db.scalars(audited)
        assert (entry.action, entry.target_id) == ("kernel.job.retried", str(row.id))
    waits = await _standing(app, asked)
    assert waits is not None
    assert (waits.state, waits.tries) == ("waiting", 0)
    await app.state.worker.run_due()
    assert mailer.sent == [to, to]
    # The same message, so the log keeps one row for it.
    assert [(message, ended.state) for message, ended in hears.over] == [
        (asked, "failed"),
        (asked, "sent"),
    ]
    assert (await _job(app, asked)).payload is None
    async with app.state.database.sessions() as db:
        assert await email.retry(db, asked.id, by=by) is False  # sent: its words are gone
        assert await email.retry(db, uuid.uuid4(), by=by) is False


async def test_nobody_watching_nothing_is_held(build: Build) -> None:
    hears = Hears()
    app = build(Answers(MailError("no", retryable=False)), hears)
    async with app.state.database.sessions() as db:
        await app.state.modules.set_enabled(db, "log", False)
    before = clock.now()
    await _receipt(app, _address())
    await app.state.worker.run_due()
    async with app.state.database.sessions() as db:
        [row] = await db.scalars(
            select(JobRow).where(JobRow.name == email.SEND_MAIL.name, JobRow.created_at >= before)
        )
    assert (row.state, row.payload) == ("dead", None)


async def test_what_is_held_can_be_let_go(build: Build) -> None:
    hears = Hears()
    app = build(Answers(MailError("no", retryable=False)), hears)
    await _receipt(app, _address())
    await _receipt(app, _address())
    await app.state.worker.run_due()
    first, second = hears.asked
    async with app.state.database.sessions() as db:
        await email.forget(db, [first.id])
        await email.forget(db, [])
        await db.commit()
    assert (await _job(app, first)).payload is None
    assert (await _job(app, second)).payload is not None
    gone = await _standing(app, first)
    assert gone is not None
    assert gone.held is False
    async with app.state.database.sessions() as db:
        assert await email.retry(db, first.id, by=uuid.uuid4()) is False


async def test_where_a_message_stands_when_its_worker_never_said(build: Build) -> None:
    hears = Hears()
    app = build(Answers(None), hears)
    for _ in range(4):
        await _receipt(app, _address())
    sent, lost, held, gone = hears.asked
    async with app.state.database.sessions() as db:
        now = clock.now()
        for message, state, error in (
            (sent, "done", None),
            (lost, "dead", "WorkerLost"),
            (held, "dead", jobs.HELD),
        ):
            await db.execute(
                update(JobRow)
                .where(JobRow.key == str(message.id))
                .values(state=state, last_error=error, finished_at=now)
            )
        await db.execute(text("DELETE FROM kernel_job WHERE key = :key"), {"key": str(gone.id)})
        await db.commit()
        found = await email.standing(db, [each.id for each in hears.asked])
        assert await email.standing(db, []) == {}
    assert (found[sent.id].state, found[sent.id].ended_at) == ("sent", now)
    assert (found[lost.id].state, found[lost.id].reason) == ("failed", "lost")
    assert (found[held.id].state, found[held.id].reason) == ("failed", "restored")
    assert gone.id not in found


# --- the start, and what staff see -------------------------------------------------------


@pytest.mark.parametrize("watch", [object(), Hears, "log"])
def test_a_watch_that_isn_t_one_is_refused(watch: Any) -> None:
    module = InstalledModule(manifest("log"), mail_watch=watch)
    with pytest.raises(RuntimeError, match=r"log's mail\.py gives a WATCH"):
        create_app(modules=[module], config=make_config(), mailer=LogMailer())


@pytest.mark.parametrize(
    "skips",
    [{"Already": "Words"}, {"a b": "Words"}, {"already": ""}, {"already": "two\nlines"}, {1: "x"}],
)
def test_skips_that_can_t_be_shown_are_refused(skips: Any) -> None:
    module = InstalledModule(manifest("log"), email_skips=skips)
    with pytest.raises(RuntimeError, match="log's EMAIL_SKIPS"):
        create_app(modules=[module], config=make_config(), mailer=LogMailer())


@pytest.mark.parametrize(
    "template",
    [
        Template("S", "T", label=" "),
        Template("S", "T", label="two\nlines"),
        Template("S", "T", label="x" * 81),
        Template("S", "T", lasts=timedelta(0)),
    ],
)
def test_a_label_or_a_lifetime_that_can_t_be_is_refused(template: Template) -> None:
    module = InstalledModule(manifest("shop"), emails={"shop.receipt": template})
    with pytest.raises(RuntimeError, match=r"shop\.receipt"):
        create_app(modules=[module], config=make_config(), mailer=LogMailer())


def test_a_kind_says_what_it_is(migrated_url: str) -> None:
    module = InstalledModule(manifest("shop"), emails={"shop.receipt": RECEIPT, "shop.code": CODE})
    reworded = {
        "shop.receipt": Template("Bought!", "Thanks for $number"),
        "shop.code": Template("Code", "$code", label="Pickup code", lasts=timedelta(days=9)),
    }
    config = make_config(database_url=migrated_url)
    create_app(modules=[module], config=config, mailer=LogMailer(), emails=reworded)
    assert email.about("shop.receipt") == email.About("Order receipt", None)
    # The words are the site's to change; how long the code works isn't.
    assert email.about("shop.code") == email.About("Pickup code", timedelta(minutes=10))
    assert email.about("shop.gift_card") == email.About("Gift card", None)
    assert email.about("other") == email.About("Other", None)


def test_every_kernel_email_has_a_name_staff_know() -> None:
    create_app(config=make_config(), mailer=CapturingMailer())
    assert email._postbox is not None
    named = {
        name: template.label
        for name, template in email._postbox.templates.items()
        if name != "kernel.notification_footer"
    }
    assert [name for name, label in named.items() if label is None] == []
    assert len(set(named.values())) == len(named), "two of the kernel's emails share a name"


def test_a_kernel_link_lasts_as_long_as_its_route_says() -> None:
    day = timedelta(hours=sign_up.VERIFY_LIFETIME_HOURS)
    lasts = {
        "kernel.sign_in_code": codes.LIFETIME,
        "kernel.verify_email": day,
        "kernel.verify_email_news": day,
        "kernel.verify_email_again": day,
        "kernel.verify_email_again_news": day,
        "kernel.invite": invites.LIFETIME,
        "kernel.password_reset": resets.LIFETIME,
        "kernel.email_change_confirm": email_change.CHANGE_LIFETIME,
        "kernel.email_change_undo": email_change.UNDO_LIFETIME,
        "kernel.passkey_added": factor_undo.UNDO_LIFETIME,
        "kernel.totp_added": factor_undo.UNDO_LIFETIME,
        "kernel.data_export_ready": exports.KEEP,
    }
    assert {name: t.lasts for name, t in mails.TEMPLATES.items() if t.lasts} == lasts
    # Nothing that carries a link of its own is left out.
    linked = {n for n, t in mails.TEMPLATES.items() if re.search(r"\$(undo_)?link\b", t.text)}
    assert linked == lasts.keys()


# --- every email has a kind --------------------------------------------------------------


def _calls(path: Path) -> list[ast.Call]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = node.func
            name = called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")
            if name == "queue_message":
                found.append(node)
    return found


def _sources() -> list[Path]:
    kernel = (ROOT / "kernel" / "backend").rglob("*.py")
    modules = (ROOT / "modules").glob("*/backend/**/*.py")
    return sorted([*kernel, *modules])


def test_every_message_rendered_outside_a_template_names_its_kind() -> None:
    """`queue` takes its kind from the template, so only `queue_message` can go
    in as `other`: a new call without `kind=` fails here."""
    calls = [(path, call) for path in _sources() for call in _calls(path)]
    assert len(calls) >= 7
    for path, call in calls:
        where = f"{path.relative_to(ROOT)}:{call.lineno}"
        assert "kind" in {each.arg for each in call.keywords}, f"{where} names no kind"


def test_a_module_s_watch_and_skips_are_found_by_their_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = f"mail_{uuid.uuid4().hex[:8]}"
    folder = tmp_path / package
    folder.mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    (folder / "mail.py").write_text(
        "from kernel import email\n\n\nclass Log(email.Watch):\n    pass\n\n\nWATCH = Log()\n",
        encoding="utf-8",
    )
    (folder / "emails.py").write_text('EMAIL_SKIPS = {"already": "Words"}\n', encoding="utf-8")
    listed = tmp_path / "module.json"
    listed.write_text(
        f'{{"id": "{package.replace("_", "-")}", "name": "Mail", "version": "0.1.0"}}',
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    module = load_module(listed)
    assert isinstance(module.mail_watch, Watch)
    assert module.email_skips == {"already": "Words"}
