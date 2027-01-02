"""The nightly job and what's said of it (contract §2 and §7): one copy at a
time, a failure told once and a recovery once, and each state of the page's
top line."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from backups import copying, dump, files, jobs, manifest, privacy, public, recovery, service, store
from backups import testing as weekly
from backups.models import CopiedFile, Copy, Erased, Health
from sqlalchemy import delete, func, select, update

from kernel import Database, Problem, clock, copies, storage
from kernel import jobs as kernel_jobs
from kernel.config import reset_config
from kernel.email import LogMailer
from kernel.models import Job
from kernel.privacy import Subject

from ..conftest import SECOND, SITE_S3, VERSION, names


@pytest_asyncio.fixture(loop_scope="session")
async def site(
    migrated_url: str,
    postgres_tools: None,
    database: Database,
    installed: None,
    buckets: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    reset_config()
    async with database.sessions() as db:
        await db.execute(delete(Job).where(Job.name.like("backups.%")))
        await db.commit()
    return buckets


def _context(database: Database, name: str, tried: int = 1) -> kernel_jobs.Context:
    return kernel_jobs.Context(uuid.uuid4(), name, tried, database, LogMailer())


async def _queued(database: Database, name: str) -> list[Job]:
    async with database.sessions() as db:
        return list(
            await db.scalars(select(Job).where(Job.name == name).order_by(Job.created_at, Job.id))
        )


def _said(job: Job) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(job.payload)
    return found


async def _copies(database: Database) -> list[Copy]:
    async with database.sessions() as db:
        return list(await db.scalars(select(Copy).order_by(Copy.started_at)))


async def _told(database: Database, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """What staff are told from here on, in the place of the kernel's notices."""
    told: list[tuple[str, str]] = []

    async def notify(db: Any, permission: str, kind: str, data: Any, *, link: str) -> None:
        assert (permission, link) == (service.MANAGE, service.PAGE)
        told.append((kind, data.get("why", "")))

    monkeypatch.setattr(service.notifications, "notify_holders", notify)
    return told


async def _night(database: Database) -> None:
    await jobs.nightly.run(_context(database, "backups.nightly"), {})


async def _copy(database: Database, tried: int = 1) -> None:
    *_, job = await _queued(database, service.COPY_JOB)
    await jobs.copy.run(_context(database, service.COPY_JOB, tried), _said(job))


async def _look(database: Database) -> service.Look:
    async with database.sessions() as db:
        return await service.look(db)


async def test_a_night_from_the_clock_to_a_tested_copy(site: Any, database: Database) -> None:
    await storage.put("media/one", b"words", content_type="text/plain")
    assert (await _look(database)).state == "not_tested"
    await _night(database)
    await _night(database)  # twice by mistake: one copy
    assert len(await _queued(database, service.COPY_JOB)) == 1
    await _copy(database)
    (row,) = await _copies(database)
    assert (row.state, row.reason, row.files_at) == ("done", None, None)
    assert row.bytes is not None
    assert row.finished_at is not None
    assert (await _look(database)).state == "not_tested"

    (job,) = await _queued(database, service.FILES_JOB)
    await jobs.copy_files.run(_context(database, job.name), _said(job))
    (job,) = await _queued(database, service.TEST_JOB)  # none had passed yet, so it's due
    await jobs.test.run(_context(database, job.name), _said(job))
    (row,) = await _copies(database)
    assert (row.test_state, row.test_reason, row.files_reason) == ("passed", None, None)
    assert row.files_at is not None
    now = await _look(database)
    assert (now.state, now.last_copy, now.last_test) == ("working", now.last_copy, now.last_test)
    assert now.last_copy is not None
    async with database.sessions() as db:
        assert await public.latest(db) == public.Latest(row.started_at, row.tested_at)
        said = await service.status(db)
    assert (said["files"], said["files_bytes"], said["copying"]) == (1, 5, False)
    assert said["last_copy"]["kept"] == ["daily", "weekly", "monthly"]


async def test_nothing_runs_while_the_second_store_isn_t_set_up(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(store.SEAL_KEY, "")
    await _night(database)
    assert await _copies(database) == []
    await jobs.copy_files.run(_context(database, service.FILES_JOB), {})
    await jobs.erased.run(_context(database, service.ERASED_JOB), {})
    assert names(site) == []
    async with database.sessions() as db:
        said = await service.status(db)
        assert (said["state"], said["missing"]) == ("not_set_up", [store.SEAL_KEY])
        assert await service.items(db) == []


async def test_a_test_copy_of_the_site_leaves_the_second_store_alone(
    site: Any, database: Database
) -> None:
    """Decision 0168: a copy started with every one of the live site's variables."""
    with copies.pretend("studio.test", clock.now()):
        await _night(database)
        await jobs.copy_files.run(_context(database, service.FILES_JOB), {})
        await jobs.erased.run(_context(database, service.ERASED_JOB), {})
        async with database.sessions() as db:
            said = await service.status(db)
            with pytest.raises(Problem, match="isn't set up"):
                await service.ask(db, uuid.uuid4(), None)
    assert (said["state"], said["test_copy"], said["problems"]) == ("not_set_up", True, [])
    assert names(site) == []
    assert await _copies(database) == []


async def test_a_copy_that_fails_is_tried_again_twice_and_staff_hear_once(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    told = await _told(database, monkeypatch)

    async def broken(*args: Any, **kwargs: Any) -> None:
        raise dump.DumpFailed("pg_dump stopped before the end (exit code 1).")

    with monkeypatch.context() as patched:
        patched.setattr(copying, "make", broken)
        await _night(database)
        for tried in (1, 2):
            with pytest.raises(kernel_jobs.Retry) as again:
                await _copy(database, tried)
            assert again.value.after == jobs.COPY_AGAIN
        await _copy(database, 3)
        rows = await _copies(database)
        assert [row.state for row in rows] == ["failed"] * 3
        assert {row.reason for row in rows} == {"pg_dump stopped before the end (exit code 1)."}
        # Nobody has a copy at all, so it's failing from the first try.
        assert told == [("backups.failing", "pg_dump stopped before the end (exit code 1).")]
        await jobs.watch.run(_context(database, "backups.watch"), {})
        assert len(told) == 1
        async with database.sessions() as db:
            (item,) = await service.items(db)
            assert (item.key, item.tone, item.why) == ("backups.failing", "danger", told[0][1])
    await _night(database)
    await _copy(database)
    await jobs.watch.run(_context(database, "backups.watch"), {})
    assert [kind for kind, _ in told] == ["backups.failing", "backups.working"]
    async with database.sessions() as db:
        assert (await db.scalars(select(Health.failing_since))).one() is None


async def test_one_failed_night_is_no_alarm_and_a_day_and_a_half_is(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    told = await _told(database, monkeypatch)
    now = clock.now()
    async with database.sessions() as db:
        good = Copy(
            name="a",
            started_at=now - timedelta(hours=25),
            finished_at=now - timedelta(hours=24),
            state="done",
            test_state="passed",
            tested_at=now - timedelta(hours=24),
        )
        bad = Copy(name="b", started_at=now, state="failed", reason="The store was full.")
        db.add_all([good, bad])
        await db.commit()
    assert (await _look(database)).state == "working"
    clock.advance(12 * 3600)
    await jobs.watch.run(_context(database, "backups.watch"), {})
    assert told == [("backups.failing", "The store was full.")]
    failing = await _look(database)
    assert (failing.state, failing.since) == ("failing", now - timedelta(hours=24))
    async with database.sessions() as db:  # the worker stopped: nothing was even tried
        await db.execute(delete(Copy).where(Copy.name == "b"))
        await db.commit()
    said = await _look(database)
    assert said.why == "No copy has been made since: the site's worker may not be running."


async def test_a_worker_that_died_with_a_copy_doesn_t_hold_up_the_next(
    site: Any, database: Database
) -> None:
    await _night(database)
    (row,) = await _copies(database)
    async with database.sessions() as db:
        with pytest.raises(service.Problem, match="A copy is being made already"):
            await service.ask(db, uuid.uuid4(), None)
        await db.rollback()
    # The job's own next try: its first is over, and it begins another.
    await _copy(database, 2)
    rows = await _copies(database)
    assert [(each.state, each.reason) for each in rows] == [
        ("failed", service.STOPPED),
        ("done", None),
    ]
    async with database.sessions() as db:
        await db.execute(delete(Copy))
        db.add(Copy(name="lost", started_at=clock.now() - timedelta(hours=8), state="running"))
        await db.commit()
    await jobs.watch.run(_context(database, "backups.watch"), {})
    (row,) = await _copies(database)
    assert (row.state, row.reason) == ("failed", service.STOPPED)


async def test_a_worker_that_died_on_the_second_try_leaves_the_third(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each try's row is its own: the third must end the second's, not the first's."""
    await _told(database, monkeypatch)
    ends: list[BaseException] = [store.StoreFailed("Down."), asyncio.CancelledError()]

    async def make(*args: Any, **kwargs: Any) -> None:
        raise ends.pop(0)

    with monkeypatch.context() as patched:
        patched.setattr(copying, "make", make)
        await _night(database)
        with pytest.raises(kernel_jobs.Retry):
            await _copy(database)
        with pytest.raises(asyncio.CancelledError):
            await _copy(database, 2)
    assert [each.state for each in await _copies(database)] == ["failed", "running"]
    await _copy(database, 3)
    assert [(each.state, each.reason) for each in await _copies(database)] == [
        ("failed", "Down."),
        ("failed", service.STOPPED),
        ("done", None),
    ]


async def test_a_copy_asked_for_meanwhile_isn_t_ended_by_the_nights_next_try(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _told(database, monkeypatch)

    async def down(*args: Any, **kwargs: Any) -> None:
        raise store.StoreFailed("Down.")

    await _night(database)
    *_, night = await _queued(database, service.COPY_JOB)
    with monkeypatch.context() as patched:
        patched.setattr(copying, "make", down)
        with pytest.raises(kernel_jobs.Retry):
            await _copy(database)
    async with database.sessions() as db:
        await service.ask(db, uuid.uuid4(), None)
        await db.commit()
    await jobs.copy.run(_context(database, service.COPY_JOB, 2), _said(night))
    assert [each.state for each in await _copies(database)] == ["failed", "running"]


async def test_a_worker_that_died_with_a_test_doesn_t_leave_it_running(
    site: Any, database: Database
) -> None:
    """The page would say a copy is being tested for good, and offer no other test."""
    long_ago = clock.now() - service.STALE - timedelta(minutes=1)
    async with database.sessions() as db:
        gone = Copy(name="gone", started_at=long_ago, state="done", tested_at=long_ago)
        now = Copy(name="now", started_at=clock.now(), state="done", tested_at=clock.now())
        again = Copy(name="again", started_at=long_ago, state="done", tested_at=long_ago)
        again.test_reason = "Too few rows came back."  # it failed, and was tested again
        gone.test_state = now.test_state = again.test_state = "running"
        db.add_all([gone, now, again])
        await db.commit()
    await jobs.watch.run(_context(database, "backups.watch"), {})
    found = {row.name: row for row in await _copies(database)}
    ended, going, still = found["gone"], found["now"], found["again"]
    assert (still.test_state, still.test_reason) == ("failed", "Too few rows came back.")
    assert (ended.test_state, ended.test_reason) == ("unable", service.TEST_STOPPED)
    assert (going.test_state, going.test_reason) == ("running", None)


async def test_an_error_that_isn_t_ours_is_named_and_never_quoted(
    site: Any,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await _told(database, monkeypatch)

    async def broken(*args: Any, **kwargs: Any) -> None:
        raise ValueError("ana.private@site.test")

    monkeypatch.setattr(copying, "make", broken)
    await _night(database)
    await _copy(database, 3)
    *_, row = await _copies(database)
    assert row.reason == "Something went wrong on the site's side (ValueError)."
    assert "ana.private" not in caplog.text

    async def slow(*args: Any, **kwargs: Any) -> None:
        await asyncio.sleep(60)

    monkeypatch.setattr(copying, "make", slow)
    monkeypatch.setattr(jobs, "COPY_SECONDS", 0.05)
    await _night(database)
    await _copy(database, 3)
    *_, row = await _copies(database)
    assert row.reason == "The copy took longer than five and a half hours."


async def test_a_copy_whose_store_was_taken_away_meanwhile_says_so(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _told(database, monkeypatch)
    await _night(database)
    monkeypatch.setenv(store.BUCKET, "")
    await _copy(database)  # no Retry: trying again won't set it up
    (row,) = await _copies(database)
    assert row.reason == "The second store isn't set up any more."


async def test_files_that_weren_t_copied_are_said_and_only_then_an_alarm(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    told = await _told(database, monkeypatch)
    for number in range(3):
        await storage.put(f"media/{number}", b"words", content_type="text/plain")
    await _night(database)
    await _copy(database)
    real = storage.read_range

    async def read(key: str, *args: Any, **kwargs: Any) -> bytes | None:
        if key != "media/0":
            raise storage.StorageError("no")
        return await real(key, *args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(storage, "read_range", read)
        await jobs.copy_files.run(_context(database, service.FILES_JOB), {})
    (row,) = await _copies(database)
    assert row.files_at is None
    assert row.files_reason == (
        "2 files weren't copied. The site's own storage wouldn't give a file."
    )
    assert (await _look(database)).state == "not_tested"
    async with database.sessions() as db:
        await db.execute(update(Copy).values(started_at=clock.now() - timedelta(hours=30)))
        db.add(
            Copy(
                name="older",
                started_at=clock.now() - timedelta(hours=54),
                finished_at=clock.now() - timedelta(hours=53),
                state="done",
            )
        )
        await db.commit()
    await jobs.watch.run(_context(database, "backups.watch"), {})
    assert told == [("backups.failing", row.files_reason)]

    async def unanswered(*args: Any, **kwargs: Any) -> None:
        raise storage.StorageError("no")

    with monkeypatch.context() as patched:
        patched.setattr(files, "copy_new", unanswered)
        await jobs.copy_files.run(_context(database, service.FILES_JOB), {})
    *_, row = await _copies(database)
    assert row.files_reason == "The files weren't all copied: the site's own storage didn't answer."
    await jobs.copy_files.run(_context(database, service.FILES_JOB), {})
    *_, row = await _copies(database)
    assert row.files_reason is None
    assert row.files_at is not None
    assert [kind for kind, _ in told] == ["backups.failing", "backups.working"]


async def test_a_run_over_the_files_that_isn_t_through_goes_on(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(6):
        await storage.put(f"media/{number}", b"words", content_type="text/plain")
    monkeypatch.setattr(jobs, "RUN_SECONDS", -1.0)
    with pytest.raises(kernel_jobs.Retry) as again:
        await jobs.copy_files.run(_context(database, service.FILES_JOB), {})
    assert again.value.after == 1
    await jobs.copy_files.run(_context(database, service.FILES_JOB, 2), {})
    async with database.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(CopiedFile)) == 6


async def test_a_test_that_fails_is_an_alarm_and_one_that_can_t_be_run_isn_t(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    told = await _told(database, monkeypatch)
    await _night(database)
    await _copy(database)
    (row,) = await _copies(database)
    payload = {"copy_id": str(row.id)}

    async def wrong(*args: Any, **kwargs: Any) -> str:
        return "The rows that came back aren't as many as were copied: public.blog_post."

    async def unable(*args: Any, **kwargs: Any) -> None:
        raise weekly.Unable("The database is over 1 MB.")

    async def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("ana.private@site.test")

    async def test(function: Any) -> service.Look:
        with monkeypatch.context() as patched:
            patched.setattr(weekly, "test", function)
            await jobs.test.run(_context(database, service.TEST_JOB), payload)
        return await _look(database)

    said = await test(unable)
    assert (said.state, said.why, told) == ("not_tested", "The database is over 1 MB.", [])
    said = await test(broken)
    assert said.why == "The test stopped on the site's side (RuntimeError)."
    said = await test(wrong)
    assert (said.state, said.why) == ("failing", await wrong())
    assert told == [("backups.failing", await wrong())]
    # A copy that failed its test and can't be tested again is still one that failed.
    async with database.sessions() as db:
        assert copying.stays(await _copies(database), await service.settings(db)) == {row.id: ()}


async def test_a_copy_that_failed_its_test_isn_t_cleared_by_testing_it_again(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While it's tested again nobody hears that backups work again, and a second
    test that can't be run takes nothing back."""
    told = await _told(database, monkeypatch)
    said: list[Any] = ["Too few rows came back.", weekly.Unable("No room."), None]

    async def result(*args: Any, **kwargs: Any) -> str | None:
        this = said.pop(0)
        if isinstance(this, Exception):
            raise this
        return this if this is None else str(this)

    monkeypatch.setattr(weekly, "test", result)
    await _night(database)
    await _copy(database)
    states = []
    for _ in range(3):
        async with database.sessions() as db:
            (row,) = await db.scalars(select(Copy))
            await db.execute(delete(Job).where(Job.name == service.TEST_JOB))
            assert await service.queue_test(db, row)
            await db.commit()
        await jobs.watch.run(_context(database, "backups.watch"), {})
        *_, job = await _queued(database, service.TEST_JOB)
        await jobs.test.run(_context(database, service.TEST_JOB), _said(job))
        (row,) = await _copies(database)
        states.append((row.test_state, row.test_reason))
    failed = ("failed", "Too few rows came back.")
    assert states == [failed, failed, ("passed", None)]
    assert told == [("backups.failing", "Too few rows came back."), ("backups.working", "")]


async def test_a_test_is_due_on_sundays_and_when_a_week_has_gone_by(
    site: Any, database: Database
) -> None:
    sunday = datetime(2029, 12, 30, 8, 15, tzinfo=UTC)
    async with database.sessions() as db:
        passed = Copy(
            name="a",
            started_at=sunday - timedelta(days=7),
            state="done",
            test_state="passed",
            tested_at=sunday - timedelta(days=7) + timedelta(hours=1),
        )
        db.add(passed)
        await db.flush()

        async def due(at: datetime) -> bool:
            return await service.test_due(db, Copy(name="b", started_at=at, state="done"))

        assert [await due(sunday + timedelta(days=days)) for days in range(-2, 3)] == [
            False,
            False,
            True,
            True,
            True,
        ]
        await db.rollback()


async def test_the_same_address_as_the_site_s_files_is_a_warning(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(store.ENDPOINT, SITE_S3)
    async with database.sessions() as db:
        (item,) = await service.items(db)
        assert (item.key, item.tone) == ("backups.same_address", "warning")
        assert (await service.status(db))["same_address"] is True


async def test_the_list_goes_50_at_a_time(site: Any, database: Database) -> None:
    now = clock.now()
    async with database.sessions() as db:
        db.add_all(
            Copy(name=f"c{number}", started_at=now - timedelta(days=number // 2), state="failed")
            for number in range(53)
        )
        await db.commit()
        first = await service.copies(db, cursor=None)
        rest = await service.copies(db, cursor=first["next_cursor"])
        assert (len(first["items"]), len(rest["items"]), rest["next_cursor"]) == (50, 3, None)
        seen = [each["id"] for each in first["items"] + rest["items"]]
        assert len(set(seen)) == 53
        for cursor in ("x", "2029-01-01T00:00:00~" + str(uuid.uuid4()), "2029-01-01T00:00:00Z~x"):
            with pytest.raises(service.Problem, match="That isn't a page's cursor"):
                await service.copies(db, cursor=cursor)


# --- the hooks ----------------------------------------------------------------------------------


async def test_an_erased_account_is_noted_by_its_id_alone(site: Any, database: Database) -> None:
    ident = uuid.uuid4()
    subject = Subject(ident, "ana.private@site.test")
    async with database.sessions() as db:
        await privacy.delete_user_data(db, subject)
        await privacy.delete_user_data(db, subject)  # told twice
        await db.commit()
    assert await _queued(database, service.ERASED_JOB)
    await jobs.erased.run(_context(database, service.ERASED_JOB), {})
    (key,) = names(site)
    assert str(ident) not in key
    assert str(ident).encode() not in site.get_object(Bucket=SECOND, Key=key)["Body"].read()
    held = store.Store(store.place())
    assert await copying.erased_since(held, clock.now() - timedelta(days=1)) == {ident}


async def test_a_site_that_never_had_a_copy_notes_nothing(
    site: Any, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(store.BUCKET, "")
    async with database.sessions() as db:
        await privacy.delete_user_data(db, Subject(uuid.uuid4(), "a@site.test"))
        assert await db.scalar(select(func.count()).select_from(Erased)) == 0
        db.add(Copy(name="a", started_at=clock.now(), state="done"))
        await db.flush()
        # It had one once: the note waits for the store to be set up again.
        await privacy.delete_user_data(db, Subject(uuid.uuid4(), "a@site.test"))
        assert await db.scalar(select(func.count()).select_from(Erased)) == 1
        await db.rollback()
    assert await _queued(database, service.ERASED_JOB) == []


async def test_after_a_restore_nothing_is_being_made_and_every_file_is_copied_again(
    site: Any, database: Database
) -> None:
    await storage.put("media/one", b"words", content_type="text/plain")
    held = store.Store(store.place())
    await files.copy_new(database.sessions, held, until=float("inf"))
    async with database.sessions() as db:
        row = await service.begin(db)
        assert row is not None
        tested = Copy(name="t", started_at=clock.now(), state="done", test_state="running")
        tested.tested_at = clock.now()
        db.add(tested)
        db.add(Health(id=1, failing_since=clock.now()))
        await db.flush()
        (left,) = await recovery.settle(db, clock.now()) or []
        assert "copies every file again" in left
        await db.refresh(row)
        assert (row.state, row.reason) == ("failed", recovery.RESTORED)
        await db.refresh(tested)
        assert (tested.test_state, tested.tested_at) == (None, None)
        assert await db.scalar(select(func.count()).where(Copy.test_state == "running")) == 0
        assert await db.scalar(select(func.count()).select_from(CopiedFile)) == 0
        assert await db.scalar(select(func.count()).select_from(Health)) == 0
        assert await recovery.settle(db, clock.now()) is None
        await db.rollback()


def test_the_versions_are_the_modules_beside_this_one(tmp_path: Any) -> None:
    here = copying.module_versions()
    assert here["backups"] == VERSION
    assert "_template" not in here
    package = tmp_path / "modules" / "backups"  # as a site has it
    package.mkdir(parents=True)
    (package / "module.json").write_text('{"id": "backups", "version": "9.9.9"}')
    (tmp_path / "modules" / "blog").mkdir()
    (tmp_path / "modules" / "blog" / "module.json").write_text('{"id": "blog", "version": "1.2.3"}')
    assert copying.module_versions(package / "copying.py") == {"backups": "9.9.9", "blog": "1.2.3"}
    assert manifest.COPIES == "copies/"
