"""backups' jobs (kernel.jobs, decision 0035; contract §2).

- `backups.nightly`, 08:15 UTC: begins the night's copy.
- `backups.copy`: one copy of the database. A failed one is tried again twice,
  half an hour apart, each try a row of its own.
- `backups.files`: the files that are new or changed since, at most 50 minutes
  at a time, then again until it's through them all; then what's past its keep
  goes.
- `backups.test`: puts a copy back in a database of its own and compares.
- `backups.erased`: tells the store an account was erased.
- `backups.watch`, hourly: notices a night when nothing ran at all, and tells
  staff once when copying starts failing and once when it works again.

Each is safe to run twice, and all of them do nothing while the second store
isn't set up. A failure is written on the copy, in words for the page.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from sqlalchemy import or_, update

from backups import copying, dump, files, service, testing
from backups.models import Copy
from backups.store import Place, Store, StoreFailed
from kernel import audit, clock, jobs, storage
from kernel.config import get_config

log = logging.getLogger(__name__)

COPY_TRIES = 3
COPY_AGAIN = 30 * 60.0
#: A copy may take this long; the job a little more, so it can say so.
COPY_SECONDS = 5.5 * 3600
JOB_SECONDS = 6 * 3600
#: A run over the files stops after this, once the file in hand is through.
RUN_SECONDS = 50 * 60.0
#: Runs of 50 minutes for the first night's files: three days and more.
FILE_RUNS = 100


@jobs.scheduled(f"{service.MINUTE} {service.HOUR} * * *", "backups.nightly")
async def nightly(ctx: jobs.Context) -> None:
    if service.set_up() is None:
        return
    async with ctx.sessions() as db:
        row = await service.begin(db)
        if row is not None:
            await jobs.enqueue(db, service.COPY_JOB, {"copy_id": str(row.id)})
        await db.commit()


@jobs.handler(service.COPY_JOB, tries=COPY_TRIES, timeout=JOB_SECONDS)
async def copy(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    first = uuid.UUID(str(payload["copy_id"]))
    async with ctx.sessions() as db:
        if ctx.try_number > 1:
            # A try before this one that's still `running` died with its worker. Only this
            # job's own: someone may have pressed Back up now in between.
            await db.execute(
                update(Copy)
                .where(Copy.state == "running", or_(Copy.id == first, Copy.again_of == first))
                .values(state="failed", reason=service.STOPPED, finished_at=clock.now())
            )
            row = await service.begin(db, again_of=first)
        else:
            row = await db.get(Copy, first)
        await db.commit()
        if row is None or row.state != "running":
            return
        ident, name = row.id, row.name
    place = service.set_up()
    reason = await _made(ctx, place, ident, name)
    async with ctx.sessions() as db:
        await service.tell(db)
        await db.commit()
    if reason is not None and place is not None and ctx.try_number < COPY_TRIES:
        raise jobs.Retry(COPY_AGAIN)


async def _made(ctx: jobs.Context, place: Place | None, ident: uuid.UUID, name: str) -> str | None:
    """Makes the copy and writes down how it went: why it failed, or None."""
    try:
        if place is None:
            raise StoreFailed("The second store isn't set up any more.")
        store = Store(place)
        async with ctx.sessions() as db:
            await copying.match(db, store)
            await db.commit()
        async with asyncio.timeout(COPY_SECONDS):
            made = await copying.make(ctx.sessions, store, name)
    except Exception as error:
        reason = _words(error)
        async with ctx.sessions() as db:
            await db.execute(
                update(Copy)
                .where(Copy.id == ident)
                .values(state="failed", finished_at=clock.now(), reason=service.cut(reason))
            )
            await db.commit()
        return reason
    async with ctx.sessions() as db:
        row = await db.get_one(Copy, ident)
        row.state, row.finished_at, row.bytes = "done", clock.now(), made.bytes
        await jobs.enqueue(db, service.FILES_JOB, key="files")
        if await service.test_due(db, row):
            await service.queue_test(db, row)
        await db.commit()
    return None


def _words(error: Exception) -> str:
    """Why a copy failed, for the page. What an error says is only shown when
    this module wrote it; anything else is named by its type, and logged so."""
    if isinstance(error, StoreFailed | dump.DumpFailed):
        return str(error)
    if isinstance(error, TimeoutError):
        return "The copy took longer than five and a half hours."
    log.error("A copy failed.", extra={"error": type(error).__name__})
    return f"Something went wrong on the site's side ({type(error).__name__})."


@jobs.handler(service.FILES_JOB, tries=FILE_RUNS, timeout=JOB_SECONDS)
async def copy_files(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    place = service.set_up()
    if place is None:
        return
    store, begun = Store(place), clock.now()
    until = time.monotonic() + RUN_SECONDS
    try:
        await files.forget_lost(ctx.sessions, store)
        went = await files.copy_new(ctx.sessions, store, until=until)
        if not went.finished:
            raise jobs.Retry(1)
        reason = None
        if went.failed:
            some = "1 file wasn't" if went.failed == 1 else f"{went.failed:,} files weren't"
            reason = f"{some} copied. {went.reason}"
    except StoreFailed as error:
        reason = f"The files weren't all copied. {error}"
    except storage.StorageError:
        reason = "The files weren't all copied: the site's own storage didn't answer."
    async with ctx.sessions() as db:
        # Every copy made before this run began has its files in the store by now.
        await db.execute(
            update(Copy)
            .where(Copy.state == "done", Copy.files_at.is_(None), Copy.finished_at <= begun)
            .values(
                files_at=None if reason else clock.now(),
                files_reason=service.cut(reason) if reason else None,
            )
        )
        cfg = await service.settings(db)
        await db.commit()
    try:
        await copying.note_erased(ctx.sessions, store)
        await copying.clear(ctx.sessions, store, cfg)
        await files.tidy(store, days=cfg.files_days)
        await files.forget_gone(ctx.sessions, days=cfg.files_days)
    except StoreFailed:
        log.warning("Old copies weren't cleared: the second store didn't answer.")
    async with ctx.sessions() as db:
        await service.tell(db)
        await db.commit()


@jobs.handler(service.TEST_JOB, tries=2, timeout=JOB_SECONDS)
async def test(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    ident = uuid.UUID(str(payload["copy_id"]))
    place = service.set_up()
    async with ctx.sessions() as db:
        row = await db.get(Copy, ident)
        if row is None or row.state != "done" or place is None:
            return
        name = row.name
        service.begin_test(row)
        failed = row.test_reason
        cfg = await service.settings(db)
        await db.commit()
    try:
        async with asyncio.timeout(COPY_SECONDS):
            wrong = await testing.test(
                ctx.sessions,
                Store(place),
                get_config().database_url,
                name,
                max_mb=cfg.test_max_mb,
            )
        state, reason = ("passed", None) if wrong is None else ("failed", wrong)
    except testing.Unable as error:
        state, reason = "unable", str(error)
    except Exception as error:
        log.error("A test of a copy stopped.", extra={"error": type(error).__name__})
        state, reason = "unable", f"The test stopped on the site's side ({type(error).__name__})."
    if state == "unable" and failed is not None:
        state, reason = "failed", failed  # what the test before this one said still stands
    async with ctx.sessions() as db:
        await db.execute(
            update(Copy)
            .where(Copy.id == ident)
            .values(
                test_state=state,
                test_reason=service.cut(reason) if reason else None,
                tested_at=clock.now(),
            )
        )
        audit.record(
            db,
            "backups.copy.tested",
            actor=None,
            target=("backups.copy", ident),
            result="success" if state == "passed" else "failed",
            details={"test": state},
        )
        await service.tell(db)
        await db.commit()


@jobs.handler(service.ERASED_JOB, tries=10, timeout=300)
async def erased(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    place = service.set_up()
    if place is not None:
        await copying.note_erased(ctx.sessions, Store(place))


@jobs.scheduled("37 * * * *", "backups.watch")
async def watch(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        await service.end_stale(db)
        await service.tell(db)
        await db.commit()
