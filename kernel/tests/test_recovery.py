"""After a restore (decision 0126, hook 13; contract `dev plans/contracts/backups.md`):
what the contract suite can't see from outside. The start's checks, each part
of the kernel's own, the modules' order and failures, and what's left in
words. What a person sees is the contract suite's
(`kernel/tests/contract/test_hook_recovery.py`).

`settle` is about the whole database, so every test here leaves its
transaction uncommitted and the run's other tests keep theirs."""

from __future__ import annotations

import importlib.util
import logging
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from harness.probe import MODULES as PROBES
from kernel import clock, events, jobs, load_module, privacy, recovery, storage
from kernel.auth import deletion, second_factor, unverified
from kernel.auth.models import Session, Token, User, UserRole
from kernel.db import Database
from kernel.models import AuditEvent, Job
from kernel.models import Export as ExportRow
from kernel.modules import InstalledModule, Manifest

from .conftest import AppFactory

COPIED = datetime(2026, 1, 2, 8, 15, tzinfo=UTC)


def _module(module_id: str, settle: Any = None, **parts: Any) -> InstalledModule:
    manifest = Manifest.from_dict(
        {
            "id": module_id,
            "name": module_id.title(),
            "version": "0.1.0",
            "summary": "A module for the recovery tests",
            "category": "admin",
            **({"data_hooks": {"delete": True}} if "delete_user_data" in parts else {}),
        }
    )
    return InstalledModule(manifest, settle=settle, **parts)


def _says(log: list[Any], module_id: str, *lines: str) -> recovery.Settle:
    async def settle(db: AsyncSession, copied_at: datetime) -> Sequence[str] | None:
        log.append((module_id, copied_at))
        return lines or None

    return settle


@pytest.fixture(autouse=True)
def _restore(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test's installs are undone after it: a server built later keeps its own."""
    monkeypatch.setattr(recovery, "_parts", {})
    monkeypatch.setattr(privacy, "_hooks", {})


@pytest_asyncio.fixture
async def restored(database: Database) -> AsyncIterator[AsyncSession]:
    """A session whose work is thrown away: `settle` never commits."""
    async with database.sessions() as db:
        yield db
        await db.rollback()


async def _account(db: AsyncSession, **fields: Any) -> User:
    email = f"after-{uuid.uuid4().hex[:12]}@site.test"
    user = User(
        **{"email": email, "email_normal": email, "email_verified_at": clock.now(), **fields}
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id="member"))
    await db.flush()
    return user


async def _mail_waiting(db: AsyncSession) -> int:
    found = await db.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.name == "kernel.send_mail", Job.state == "queued")
    )
    return found or 0


# --- the start's checks ----------------------------------------------------------------------


def test_only_the_probe_takes_part() -> None:
    assert list(recovery.build(PROBES)) == ["probe"]


def test_a_settle_that_isnt_async_is_refused(app_factory: AppFactory) -> None:
    def settle(db: Any, copied_at: datetime) -> None:
        return None

    with pytest.raises(ValueError, match="photos's settle is `async def settle"):
        recovery.build([_module("photos", settle)])
    with pytest.raises(RuntimeError, match=r"Refusing to start: .*settle"):
        app_factory([_module(f"p{uuid.uuid4().hex[:8]}", settle)])


def test_a_module_s_recovery_py_is_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    module_id = f"after{uuid.uuid4().hex[:8]}"
    folder = tmp_path / "backend" / module_id
    folder.mkdir(parents=True)
    (folder / "__init__.py").write_text("", "utf-8")
    (folder / "recovery.py").write_text("async def settle(db, copied_at):\n    pass\n", "utf-8")
    manifest = tmp_path / "module.json"
    manifest.write_text(f'{{"id": "{module_id}", "name": "After", "version": "0.1.0"}}', "utf-8")
    monkeypatch.syspath_prepend(str(tmp_path / "backend"))
    assert list(recovery.build([load_module(manifest)])) == [module_id]


def test_the_module_template_s_settle_is_one_the_start_takes() -> None:
    path = (
        Path(__file__).resolve().parents[2]
        / "modules"
        / "_template"
        / "backend"
        / "my_module"
        / "recovery.py"
    )
    spec = importlib.util.spec_from_file_location(f"template_{uuid.uuid4().hex[:8]}", path)
    assert spec is not None
    assert spec.loader is not None
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    assert list(recovery.build([_module("my-module", loaded.settle)])) == ["my-module"]


# --- the kernel's part -------------------------------------------------------------------------


async def test_every_job_still_to_run_is_held_with_its_payload(restored: AsyncSession) -> None:
    owner = f"o{uuid.uuid4().hex[:8]}"
    now = clock.now()
    made = {
        state: Job(
            name=f"{owner}.send",
            module=owner,
            payload=f'{{"state": "{state}"}}',
            sealed=state == "running",
            state=state,
            key=state,
            run_at=now + timedelta(days=3),
            locked_until=now if state == "running" else None,
            finished_at=now if state in ("done", "dead") else None,
            last_error="TimeoutError" if state == "dead" else None,
        )
        for state in ("queued", "running", "done", "dead")
    }
    restored.add_all(made.values())
    await restored.flush()
    waiting = await restored.scalar(
        select(func.count()).select_from(Job).where(Job.state.in_(("queued", "running")))
    )
    settled = await recovery.settle(restored, COPIED)
    assert settled.jobs_held == waiting
    for job in made.values():
        await restored.refresh(job)
    for state in ("queued", "running"):
        held = made[state]
        assert (held.state, held.last_error, held.locked_until) == ("dead", jobs.HELD, None)
        assert held.payload == f'{{"state": "{state}"}}'
        assert held.finished_at is not None
    assert (made["done"].state, made["done"].last_error) == ("done", None)
    assert made["dead"].last_error == "TimeoutError"
    # Its key is free: the site's next run of the same work isn't blocked.
    assert await jobs.enqueue(restored, f"{owner}.send", {}, key="queued") is not None


async def test_no_session_link_or_code_is_left(restored: AsyncSession) -> None:
    user = await _account(restored)
    now = clock.now()
    restored.add(
        Session(
            user_id=user.id,
            token_hash=uuid.uuid4().hex * 2,
            epoch=user.session_epoch,
            role_version=user.role_version,
            started_at=now,
            last_seen_at=now,
            authenticated_at=now,
            expires_at=now + timedelta(days=1),
        )
    )
    # An undo link outlives a reset; nothing outlives a restore. An invite has no account.
    for purpose, owner in (("factor_undo", user.id), ("sign_in_code", user.id), ("invite", None)):
        restored.add(
            Token(
                purpose=purpose,
                token_hash=uuid.uuid4().hex * 2,
                user_id=owner,
                email_normal=user.email_normal,
                created_at=now,
                expires_at=now + timedelta(days=7),
            )
        )
    await restored.flush()
    epoch = user.session_epoch
    settled = await recovery.settle(restored, COPIED)
    assert settled.sessions_ended >= 1
    assert settled.links_ended >= 3
    assert await restored.scalar(select(func.count()).select_from(Session)) == 0
    live = select(func.count()).select_from(Token).where(Token.used_at.is_(None))
    assert await restored.scalar(live) == 0
    await restored.refresh(user)
    assert user.session_epoch == epoch + 1


async def test_a_second_factor_comes_back_with_its_recovery_codes(restored: AsyncSession) -> None:
    """Voided, they'd lock out whoever lost their phone, on the day it matters most: what
    a person is told instead is to make new ones."""
    user = await _account(restored)
    code, *_ = await second_factor.new_recovery_codes(restored, user.id)
    settled = await recovery.settle(restored, COPIED)
    assert "recovery code used since the copy works once more" in settled.left[0]
    assert await second_factor.use_recovery_code(restored, user.id, code) is True


async def test_an_account_erased_since_the_copy_is_erased_by_its_address(
    restored: AsyncSession,
) -> None:
    asked: list[privacy.Subject] = []

    async def delete_user_data(db: Any, subject: privacy.Subject) -> None:
        asked.append(subject)

    hooks = privacy.build([_module("notes", delete_user_data=delete_user_data)])
    privacy.install(hooks)
    confirmed, not_yet, kept = (
        await _account(restored),
        await _account(restored, email_verified_at=None),
        await _account(restored),
    )
    copy = ExportRow(
        user_id=confirmed.id,
        status="ready",
        storage_key=f"kernel/exports/{uuid.uuid4()}.zip",
        created_at=clock.now(),
        expires_at=clock.now() + timedelta(days=7),
    )
    restored.add(copy)
    await restored.flush()
    ids = {confirmed.id: confirmed.email, not_yet.id: not_yet.email, kept.id: kept.email}
    mails = await _mail_waiting(restored)
    settled = await recovery.settle(
        restored, COPIED, erased=[confirmed.id, not_yet.id, confirmed.id, uuid.uuid4()]
    )
    assert settled.accounts_erased == 2
    # As the deletion itself does: what's held under an unconfirmed address may be a guest's.
    assert {subject.user_id: subject.email for subject in asked} == {
        confirmed.id: ids[confirmed.id],
        not_yet.id: privacy.by_account(not_yet.id).email,
    }
    left = set(await restored.scalars(select(User.id).where(User.id.in_(ids))))
    assert left == {kept.id}
    entries = {
        entry.subject_id: entry.details
        for entry in await restored.scalars(
            select(AuditEvent).where(
                AuditEvent.action == deletion.ACTION, AuditEvent.subject_id.in_(ids)
            )
        )
    }
    assert entries == {
        confirmed.id: {"by": "address", "again": True},
        not_yet.id: {"by": "account", "again": True},
    }
    # No second mail, and its data's ZIP is due for the hourly prune.
    assert await _mail_waiting(restored) <= mails
    await restored.refresh(copy)
    assert copy.status == "failed"
    assert copy.expires_at <= clock.now()


async def test_the_modules_hear_an_account_erased_again(restored: AsyncSession) -> None:
    """Its event is emitted after the queue was held, so its listeners' jobs run."""

    @events.on("auth.user.deleted", "notes.forget")
    async def forget(ctx: Any, event: Any) -> None:
        return None

    before = events._catalog
    events.install(
        events.build(
            [
                ("kernel", events.KERNEL_PAYLOADS, (), None),
                ("notes", (), (forget,), {"listens": ["auth.user.deleted"]}),
            ],
            allowed=frozenset({"notes"}),
        )
    )
    try:
        user = await _account(restored)
        await recovery.settle(restored, COPIED, erased=[user.id])
        heard = await restored.scalars(select(Job.state).where(Job.name == "notes.forget"))
        assert list(heard) == ["queued"]
    finally:
        events.install(before)


async def test_nobody_loses_an_account_to_a_date_from_before_the_copy(
    restored: AsyncSession, app_factory: AppFactory
) -> None:
    app_factory()  # installs the mail templates
    long_ago = clock.now() - timedelta(days=30)
    leaving = await _account(restored, status="deleting", deletion_due_at=long_ago)
    unsure = await _account(
        restored, status="deleting", deletion_due_at=long_ago, email_verified_at=None
    )
    new = await _account(restored, email_verified_at=None, email_set_at=long_ago)
    settled = await recovery.settle(restored, COPIED)
    assert settled.deletions_restarted >= 2
    now = clock.now()
    for user in (leaving, unsure, new):
        await restored.refresh(user)
    for user in (leaving, unsure):
        assert user.deletion_due_at is not None
        assert timedelta(0) <= now + deletion.GRACE - user.deletion_due_at < timedelta(minutes=1)
    due = select(User.id).where(*unverified._removable(now - unverified.AGE))
    assert new.id not in set(await restored.scalars(due))
    # The date is mailed to a confirmed address only.
    assert await _mail_waiting(restored) == settled.deletions_restarted - await _unconfirmed(
        restored
    )


async def _unconfirmed(db: AsyncSession) -> int:
    found = await db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.status == "deleting", User.email_verified_at.is_(None))
    )
    return found or 0


# --- the modules' parts --------------------------------------------------------------------------


async def test_every_module_s_part_runs_in_id_order_and_says_what_is_left(
    restored: AsyncSession,
) -> None:
    log: list[Any] = []
    recovery.install(
        recovery.build(
            [
                _module("shop", _says(log, "shop", "Look at the orders.")),
                _module("quiet"),
                _module("blog", _says(log, "blog")),
            ]
        )
    )
    settled = await recovery.settle(restored, COPIED)
    assert log == [("blog", COPIED), ("shop", COPIED)]
    assert settled.modules == ("blog", "shop")
    assert settled.left[-1] == "Look at the orders."
    assert settled.copied_at == COPIED


@pytest.mark.parametrize("answer", ["one string", [""], [3], {"a": 1}])
async def test_an_answer_that_isn_t_sentences_is_refused(
    restored: AsyncSession, answer: Any
) -> None:
    async def settle(db: Any, copied_at: datetime) -> Any:
        return answer

    recovery.install(recovery.build([_module("shop", settle)]))
    with pytest.raises(recovery.SettleFailed) as failed:
        await recovery.settle(restored, COPIED)
    assert "list of sentences" in str(failed.value.__cause__)


async def test_a_module_that_raises_is_named_and_its_cause_never_logged(
    restored: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    async def settle(db: Any, copied_at: datetime) -> None:
        raise LookupError("person@site.test")

    recovery.install(recovery.build([_module("shop", settle)]))
    with caplog.at_level(logging.DEBUG), pytest.raises(recovery.SettleFailed) as failed:
        await recovery.settle(restored, COPIED)
    assert failed.value.module == "shop"
    assert "person@site.test" not in str(failed.value)
    assert "person@site.test" not in caplog.text


# --- what it refuses, and what it says -----------------------------------------------------------


async def test_a_copy_s_time_has_a_zone_and_has_been(restored: AsyncSession) -> None:
    with pytest.raises(ValueError, match="zone"):
        await recovery.settle(restored, COPIED.replace(tzinfo=None))
    with pytest.raises(ValueError, match="past"):
        await recovery.settle(restored, clock.now() + timedelta(minutes=1))


def test_what_is_left_counts_in_words() -> None:
    one, two = recovery._left(1, 1), recovery._left(2, 2)
    assert any(line.startswith("1 job was waiting") for line in one)
    assert any(line.startswith("1 account was waiting") for line in one)
    assert any(line.startswith("2 jobs were waiting") for line in two)
    assert any(line.startswith("2 accounts were waiting") for line in two)
    assert len(recovery._left(0, 0)) == 2
    assert not any("@" in line for line in two)


async def test_it_is_in_the_audit_log_as_the_kernel_s(restored: AsyncSession) -> None:
    settled = await recovery.settle(restored, COPIED)
    entry = await restored.scalar(
        select(AuditEvent)
        .where(AuditEvent.action == recovery.ACTION)
        .order_by(AuditEvent.id.desc())
        .limit(1)
    )
    assert entry is not None
    assert (entry.actor_id, entry.result) == (None, "success")
    assert entry.details == {
        "copied_at": COPIED.isoformat(),
        "jobs_held": settled.jobs_held,
        "sessions_ended": settled.sessions_ended,
        "links_ended": settled.links_ended,
        "accounts_erased": 0,
        "deletions_restarted": settled.deletions_restarted,
    }


def test_the_kernel_exports_recovery() -> None:
    import kernel

    assert "recovery" in kernel.__all__
    assert storage.list_files is kernel.storage.list_files
