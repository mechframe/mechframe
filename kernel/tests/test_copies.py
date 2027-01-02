"""A test copy knows what it is, and nothing leaves it (decision 0168; contract
`dev plans/contracts/test-copy.md` §2): the mark read and remembered, mail dropped, the live
site's buckets only read, and every page out of search."""

from __future__ import annotations

import asyncio
import io
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import APIRouter, Depends
from moto import mock_aws
from sqlalchemy import delete, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import copies, email, server_copy, storage
from kernel.access import public
from kernel.config import get_config, reset_config
from kernel.db import Database
from kernel.email import CapturingMailer, Checked, MailError
from kernel.errors import Problem
from kernel.models import CopyMark
from kernel.modules import InstalledModule
from kernel.worker import create_worker

from .conftest import AppFactory, Client, make_config, manifest, unique_id

MADE = datetime(2027, 1, 2, 18, 30, tzinfo=UTC)
ENDPOINT = "https://r2.mechframe.test"
LIVES, ITS_OWN = "live-private", "copy-private"


@pytest.fixture(autouse=True)
def _forget(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(copies, "_state", copies._State())
    yield
    copies.use_sessions(None)


@asynccontextmanager
async def marked(database: Database, *buckets: str) -> AsyncIterator[None]:
    """The test database as a test copy's, while the block runs."""
    async with database.sessions() as db:
        db.add(
            CopyMark(
                of="studio.test",
                made_at=MADE,
                buckets=[copies.bucket(ENDPOINT, b) for b in buckets],
            )
        )
        await db.commit()
    try:
        yield
    finally:
        async with database.sessions() as db:
            await db.execute(delete(CopyMark))
            await db.commit()


# --- the mark --------------------------------------------------------------------------------


@pytest.mark.db
async def test_a_copy_knows_it_is_one_for_good(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [100.0]
    monkeypatch.setattr(copies.time, "monotonic", lambda: now[0])
    await copies.refresh(database.sessions)
    assert copies.known() is None
    assert not copies.quiet()
    async with marked(database, LIVES):
        await copies.refresh(database.sessions)
        assert copies.known() is None  # asked a moment ago
        now[0] += copies.AGAIN
        await copies.refresh(database.sessions)
        assert copies.known() == copies.Mark(
            "studio.test", MADE, frozenset({copies.bucket(ENDPOINT, LIVES)})
        )
        assert copies.quiet()
    now[0] += copies.AGAIN
    await copies.refresh(database.sessions)
    assert copies.quiet()  # a copy stays one until its process ends


@pytest.mark.db
async def test_one_row_is_all_it_holds(database: Database) -> None:
    from sqlalchemy.exc import IntegrityError

    async with marked(database), database.sessions() as db:
        db.add(CopyMark(of="other.test", made_at=MADE, buckets=[]))
        with pytest.raises(IntegrityError):
            await db.commit()


@pytest.mark.db
async def test_a_database_without_the_table_is_no_copy(empty_database_url: str) -> None:
    old = Database(empty_database_url, pool_size=1, max_overflow=0)
    try:
        await copies.refresh(old.sessions)
        assert copies.known() is None
        assert not copies.quiet()
    finally:
        await old.dispose()


@pytest.mark.db
async def test_while_nobody_can_say_nothing_leaves(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [100.0]
    monkeypatch.setattr(copies.time, "monotonic", lambda: now[0])
    down = [True]

    @asynccontextmanager
    async def sessions() -> AsyncIterator[AsyncSession]:
        if down[0]:
            raise OperationalError("SELECT", {}, Exception("down"))
        async with database.sessions() as db:
            yield db

    await copies.refresh(sessions)
    assert copies.known() is None
    assert copies.quiet()
    capture = CapturingMailer()
    with pytest.raises(MailError) as caught:
        await Checked(capture).send("rosa@mail.test", "Hi", "Hello")
    assert caught.value.retryable
    assert not capture.to("rosa@mail.test")

    down[0] = False
    await copies.refresh(sessions)
    assert copies.quiet()  # it's left alone for a moment
    now[0] += copies.AFTER_A_MISS
    await copies.refresh(sessions)
    assert not copies.quiet()

    # Once it has said no, a database that's down for a minute changes nothing.
    down[0] = True
    now[0] += copies.AGAIN
    await copies.refresh(sessions)
    assert not copies.quiet()


@pytest.mark.db
async def test_each_asks_its_own_database_and_never_the_last_ones(database: Database) -> None:
    """A worker that starts where an app has closed opens nothing on that app's pool."""
    closed: list[str] = []

    @asynccontextmanager
    async def gone() -> AsyncIterator[AsyncSession]:
        closed.append("asked")
        raise OperationalError("SELECT", {}, Exception("closed"))
        yield

    copies.use_sessions(gone)
    await copies.refresh(database.sessions)
    assert closed == []
    assert not copies.quiet()


@pytest.mark.db
async def test_jobs_that_start_together_all_wait_for_the_first_answer(database: Database) -> None:
    """Codex's finding on #390: a worker's first jobs start at once, and one that didn't
    wait for the mark went on as a live site's."""
    asked: list[str] = []
    answer = asyncio.Event()

    @asynccontextmanager
    async def slow() -> AsyncIterator[AsyncSession]:
        asked.append("asked")
        await answer.wait()
        async with database.sessions() as db:
            yield db

    async def job() -> bool:
        await copies.refresh(slow)
        return copies.quiet()

    async with marked(database):
        jobs = [asyncio.create_task(job()) for _ in range(4)]
        _, going_on = await asyncio.wait(jobs, timeout=0.05)
        assert len(going_on) == 4
        answer.set()
        assert await asyncio.gather(*jobs) == [True] * 4
    assert asked == ["asked"]


@pytest.mark.db
async def test_one_that_gives_up_waiting_leaves_the_asking_to_the_next(database: Database) -> None:
    """A visitor who leaves while the first answer is on its way decides nothing."""
    started, held = asyncio.Event(), [True]

    @asynccontextmanager
    async def sessions() -> AsyncIterator[AsyncSession]:
        started.set()
        if held[0]:
            await asyncio.Event().wait()
        async with database.sessions() as db:
            yield db

    async with marked(database):
        first = asyncio.create_task(copies.refresh(sessions))
        await started.wait()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        held[0] = False
        await copies.refresh(sessions)
        assert copies.quiet()


def test_a_process_with_no_database_is_no_copy() -> None:
    assert copies.known() is None
    assert not copies.quiet()


# --- what doesn't leave ----------------------------------------------------------------------


def _is_a_copy(monkeypatch: pytest.MonkeyPatch, *buckets: str) -> None:
    mark = copies.Mark("studio.test", MADE, frozenset(copies.bucket(ENDPOINT, b) for b in buckets))
    monkeypatch.setattr(copies, "_state", copies._State(mark=mark, asked=True))


async def test_mail_is_dropped_whatever_mailer_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = CapturingMailer()
    mailer = Checked(capture)
    assert email.sends(mailer)
    _is_a_copy(monkeypatch)
    assert await mailer.send("rosa@mail.test", "Hi", "Hello") is None
    assert not email.sends(mailer)
    assert not capture.to("rosa@mail.test")
    with pytest.raises(ValueError, match="bare email address"):
        await mailer.send("not an address", "Hi", "Hello")  # the caller's bug is still said


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """The live site's bucket with a file in it, and one of the copy's own."""
    for name, value in {
        "STORAGE_ENDPOINT_URL": ENDPOINT,
        "STORAGE_ACCESS_KEY_ID": "copies-key-id-AKIA0000",
        "STORAGE_SECRET_ACCESS_KEY": "copies-secret-do-not-print",
        "STORAGE_BUCKET": LIVES,
    }.items():
        monkeypatch.setenv(name, value)
    reset_config()
    storage._client.cache_clear()
    with mock_aws():
        client = storage._client(
            ENDPOINT, "auto", "copies-key-id-AKIA0000", "copies-secret-do-not-print"
        )
        for bucket in (LIVES, ITS_OWN):
            client.create_bucket(
                Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "auto"}
            )
        client.put_object(Bucket=LIVES, Key="media/a.txt", Body=b"live")
        yield client
    monkeypatch.undo()
    reset_config()
    storage._client.cache_clear()


async def _every_write(key: str) -> dict[str, Any]:
    part = storage.StoredPart(1, 4, "etag")
    found: dict[str, Any] = {}
    for name, call in {
        "put": lambda: storage.put(key, b"new", content_type="text/plain"),
        "signed_put": lambda: storage.signed_put(key, content_type="text/plain", size=3),
        "begin_parts": lambda: storage.begin_parts(key, content_type="text/plain"),
        "signed_part": lambda: storage.signed_part(key, "id", 1, size=3),
        "join_parts": lambda: storage.join_parts(key, "id", [part]),
        "copy": lambda: storage.copy("media/a.txt", key),
        "put_back": lambda: storage.put_back(
            storage.StoredFile(key, 3, "text/plain", False), io.BytesIO(b"new")
        ),
    }.items():
        try:
            found[name] = await call()
        except storage.StorageError as error:
            found[name] = error
    return found


async def test_the_live_sites_files_are_read_and_never_written(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _is_a_copy(monkeypatch, LIVES)
    for name, answer in (await _every_write("media/new.txt")).items():
        assert isinstance(answer, storage.CopyOnlyReads), name
        assert isinstance(answer, Problem)
        assert answer.code == "kernel.copy_only_reads"
    await storage.delete("media/a.txt")
    await storage.drop_parts("media/a.txt", "id")
    there = await storage.get("media/a.txt")
    assert there is not None
    assert there.data == b"live"
    assert [each["Key"] for each in store.list_objects_v2(Bucket=LIVES)["Contents"]] == [
        "media/a.txt"
    ]


async def test_a_copy_with_buckets_of_its_own_uses_them(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _is_a_copy(monkeypatch, LIVES)
    monkeypatch.setenv("STORAGE_BUCKET", ITS_OWN)
    reset_config()
    await storage.put("media/new.txt", b"new", content_type="text/plain")
    there = await storage.get("media/new.txt")
    assert there is not None
    assert there.data == b"new"
    await storage.delete("media/new.txt")
    assert await storage.get("media/new.txt") is None


async def test_nothing_is_written_while_nobody_can_say(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(copies, "_state", copies._State(unsure=True))
    for call in (
        storage.put("media/new.txt", b"new", content_type="text/plain"),
        storage.delete("media/a.txt"),
    ):
        with pytest.raises(storage.StorageError, match="hasn't said"):
            await call
    assert await storage.get("media/a.txt") is not None


def test_a_mark_never_says_what_a_bucket_is_called(store: Any) -> None:
    kept = copies.buckets(get_config())
    assert kept == {copies.bucket(ENDPOINT, LIVES)}
    assert all(LIVES not in each and len(each) == 64 for each in kept)
    # The same bucket, however its address is written.
    assert copies.bucket(f"{ENDPOINT}/", f" {LIVES} ") == copies.bucket(ENDPOINT.upper(), LIVES)
    assert copies.buckets(make_config(storage_endpoint_url="")) == frozenset()


# --- a running site --------------------------------------------------------------------------


@pytest.mark.db
async def test_every_page_says_so_and_stays_out_of_search(
    app_factory: AppFactory, database: Database
) -> None:
    router = APIRouter(dependencies=[Depends(public)])

    @router.get("/try")
    async def try_one() -> None:
        raise storage.CopyOnlyReads

    module = unique_id("uploads")
    app = app_factory([InstalledModule(manifest(module), router=router)])
    async with marked(database), Client(app, drain=False) as client:
        answer = await client.get("/api/kernel/site")
        assert answer.json()["test_copy"] == {"of": "studio.test", "made_at": MADE.isoformat()}
        assert answer.headers["X-Robots-Tag"] == "noindex"
        assert server_copy.hidden()
        tried = await client.get(f"/api/{module}/try")
        assert tried.status_code == 409
        assert tried.json()["code"] == "kernel.copy_only_reads"
        assert "test copy" in tried.json()["detail"]


@pytest.mark.db
async def test_a_live_site_says_nothing_of_it(app_factory: AppFactory) -> None:
    async with Client(app_factory([]), drain=False) as client:
        answer = await client.get("/api/kernel/site")
        assert answer.json()["test_copy"] is None
        assert "X-Robots-Tag" not in answer.headers


@pytest.mark.db
async def test_a_worker_of_its_own_asks_before_each_job(
    database: Database, migrated_url: str
) -> None:
    capture = CapturingMailer()
    worker = create_worker(
        config=make_config(database_url=migrated_url), mailer=capture, database=database
    )
    async with marked(database):
        async with database.sessions() as db:
            await email.queue_message(db, "rosa@mail.test", "Hi", "Hello")
            await db.commit()
        await worker.run_due()
        assert copies.known() is not None
    assert not capture.to("rosa@mail.test")
    async with database.sessions() as db:
        waiting = await db.scalar(
            text(
                "SELECT count(*) FROM kernel_job WHERE name = 'kernel.send_mail' AND state = 'queued'"
            )
        )
    assert waiting == 0
