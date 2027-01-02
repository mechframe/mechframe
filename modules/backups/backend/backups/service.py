"""backups' logic (`dev plans/contracts/backups.md`, decision 0127): beginning a
copy, one at a time; what the page and the Dashboard say; and telling staff
once when copying starts failing and once when it works again. The work itself
is in `copying`, `files` and `testing`, run by the jobs."""

from __future__ import annotations

import os
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import and_, case, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backups import copying, store
from backups.models import DOUBTED, MAX_REASON, CopiedFile, Copy, Health
from backups.schemas import Settings
from kernel import Problem, attention, audit, clock, jobs, notifications
from kernel import copies as test_copy
from kernel import settings as kernel_settings
from kernel.config import get_config
from kernel.db import for_saving

READ = "backups.backup.read"
MANAGE = "backups.backup.manage"
PAGE = "/admin/backups"

#: When the nightly copy begins, UTC: past midnight across the Americas.
HOUR, MINUTE = 8, 15
COPY_JOB = "backups.copy"
FILES_JOB = "backups.files"
TEST_JOB = "backups.test"
ERASED_JOB = "backups.erased"

PAGE_SIZE = 50
#: Longer than any copy may run: one still `running` after it is no more.
STALE = timedelta(hours=7)
#: A site is failing when no copy has worked for this long.
TOO_LONG = timedelta(hours=36)
#: A test is due when the last one that worked is older than this.
TEST_EVERY = timedelta(days=7)
SUNDAY = 6

STOPPED = "The site stopped while this copy was being made."
TEST_STOPPED = "The site stopped while this copy was being tested."


def cut(words: str) -> str:
    """Words short enough for their column."""
    return words if len(words) <= MAX_REASON else words[: MAX_REASON - 1].rstrip() + "…"


async def settings(db: AsyncSession) -> Settings:
    return cast(Settings, await kernel_settings.for_module(db, "backups"))


def set_up() -> store.Place | None:
    """The second store, or None while it isn't set up. Never on a test copy of the
    site, whatever its variables say: the store has the live site's copies."""
    if test_copy.quiet():
        return None
    try:
        return store.place()
    except store.NotSetUp:
        return None


# --- one copy at a time -------------------------------------------------------------------------


async def end_stale(db: AsyncSession) -> None:
    """A copy still `running` past any time one may take isn't, nor a test."""
    now = clock.now()
    await db.execute(
        update(Copy)
        .where(Copy.state == "running", Copy.started_at < now - STALE)
        .values(state="failed", finished_at=now, reason=STOPPED)
    )
    await db.execute(
        update(Copy)
        .where(Copy.test_state == "running", Copy.tested_at < now - STALE)
        .values(
            test_state=case((Copy.test_reason.is_(None), "unable"), else_="failed"),
            test_reason=func.coalesce(Copy.test_reason, TEST_STOPPED),
            tested_at=now,
        )
    )


async def begin(db: AsyncSession, *, again_of: uuid.UUID | None = None) -> Copy | None:
    """A new copy's row, `running`, in the caller's transaction; None while
    another is being made. `again_of` is the first try's, for a try after it."""
    await end_stale(db)
    now = clock.now()
    ident = uuid.uuid4()
    added = await db.scalar(
        insert(Copy)
        .values(
            id=ident,
            again_of=again_of,
            name=f"{store.stamp(now)}-{ident.hex[:8]}",
            started_at=now,
            state="running",
        )
        .on_conflict_do_nothing(index_elements=[Copy.state], index_where=text("state = 'running'"))
        .returning(Copy.id)
    )
    return None if added is None else await db.get(Copy, added)


async def ask(db: AsyncSession, by: uuid.UUID, request: Any) -> Copy:
    """Back up now: 409 `backups.not_set_up`, or `backups.busy`."""
    _must_be_set_up()
    row = await begin(db)
    if row is None:
        raise Problem("backups.busy", 409, "A copy is being made already.")
    await jobs.enqueue(db, COPY_JOB, {"copy_id": str(row.id)})
    audit.record(
        db, "backups.copy.asked", actor=by, target=("backups.copy", row.id), request=request
    )
    return row


async def ask_test(db: AsyncSession, copy_id: uuid.UUID, by: uuid.UUID, request: Any) -> Copy:
    """Test this copy: 404 `backups.copy_not_found`, 409 `backups.no_copy` for
    one that failed or isn't done, `backups.not_set_up`, or `backups.busy`."""
    _must_be_set_up()
    row = await db.get(Copy, copy_id, with_for_update=True)
    if row is None:
        raise Problem("backups.copy_not_found", 404, "There's no such copy.")
    if row.state != "done":
        raise Problem("backups.no_copy", 409, "Only a copy that worked can be tested.")
    if not await queue_test(db, row):
        raise Problem("backups.busy", 409, "A copy is being tested already.")
    audit.record(
        db, "backups.copy.test_asked", actor=by, target=("backups.copy", row.id), request=request
    )
    return row


def _must_be_set_up() -> None:
    if set_up() is None:
        raise Problem(
            "backups.not_set_up",
            409,
            "The second store isn't set up, so there's nowhere to copy to.",
        )


async def queue_test(db: AsyncSession, row: Copy) -> bool:
    """False while another test is waiting or running: one at a time. The copy
    reads as being tested from now on, whenever a worker gets to it."""
    if await jobs.enqueue(db, TEST_JOB, {"copy_id": str(row.id)}, key="test") is None:
        return False
    begin_test(row)
    return True


def begin_test(row: Copy) -> None:
    """The copy is being tested. One that failed its last test keeps why, so it's
    still failing until a test says otherwise (`Copy.doubted`)."""
    row.test_reason = row.test_reason if row.doubted else None
    row.test_state, row.tested_at = "running", clock.now()


async def test_due(db: AsyncSession, row: Copy) -> bool:
    """Whether the copy just made is one to test: Sunday's, and any made while
    the last test that worked is over a week old, or there's been none."""
    if row.started_at.weekday() == SUNDAY:
        return True
    last = await db.scalar(select(func.max(Copy.tested_at)).where(Copy.test_state == "passed"))
    return last is None or row.started_at - last > TEST_EVERY


# --- how it's going -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Look:
    """How the copies are doing now."""

    state: str
    since: datetime | None = None
    why: str | None = None
    last_copy: Copy | None = None
    last_test: Copy | None = None


async def _newest(db: AsyncSession, *where: Any, by: Any = Copy.started_at) -> Copy | None:
    return (await db.scalars(select(Copy).where(*where).order_by(by.desc()).limit(1))).first()


async def look(db: AsyncSession) -> Look:
    now = clock.now()
    good = await _newest(db, Copy.state == "done")
    tried = await _newest(db, Copy.state != "running")
    # What a test said of a copy the store has since lost says nothing now.
    tested = await _newest(
        db, Copy.state == "done", or_(Copy.test_state == "passed", DOUBTED), by=Copy.tested_at
    )
    last = await _newest(
        db,
        Copy.state == "done",
        Copy.test_state.in_(("passed", "failed", "unable")),
        by=Copy.tested_at,
    )

    def said(state: str, since: datetime | None = None, why: str | None = None) -> Look:
        return Look(state, since, why, good, tested)

    if set_up() is None:
        return said("not_set_up")
    failed = tried.reason if tried is not None and tried.state == "failed" else None
    if good is None and tried is not None:
        first = await db.scalar(select(func.min(Copy.started_at)).where(Copy.state == "failed"))
        return said("failing", first, failed)
    if good is not None and now - good.started_at > TOO_LONG:
        why = failed or "No copy has been made since: the site's worker may not be running."
        return said("failing", good.finished_at or good.started_at, why)
    if tested is not None and tested.doubted:
        return said("failing", tested.tested_at, tested.test_reason)
    if good is not None and good.files_reason is not None:
        files_at = await db.scalar(select(func.max(Copy.files_at)).where(Copy.state == "done"))
        first = await db.scalar(select(func.min(Copy.started_at)).where(Copy.state == "done"))
        since = files_at or first
        if since is not None and now - since > TOO_LONG:
            return said("failing", since, good.files_reason)
    if last is not None and last.test_state == "passed":
        return said("working")
    return said("not_tested", why=last.test_reason if last is not None else None)


async def tell(db: AsyncSession) -> None:
    """One notice to whoever manages backups when copying starts failing, and
    one when it works again, in the caller's transaction."""
    now = await look(db)
    row = await for_saving(db, Health, id=1)
    await db.refresh(row, with_for_update=True)
    if now.state == "failing" and row.failing_since is None:
        row.failing_since = now.since or clock.now()
        await notifications.notify_holders(
            db, MANAGE, "backups.failing", {"why": now.why or ""}, link=PAGE
        )
    elif now.state != "failing" and row.failing_since is not None:
        row.failing_since = None
        if now.state != "not_set_up":
            await notifications.notify_holders(db, MANAGE, "backups.working", {}, link=PAGE)


# --- the page -----------------------------------------------------------------------------------


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def view(row: Copy, staying: dict[uuid.UUID, tuple[str, ...]]) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "started_at": _when(row.started_at),
        "finished_at": _when(row.finished_at),
        "state": row.state,
        "reason": row.reason,
        "bytes": row.bytes,
        "tested_at": _when(row.tested_at),
        "test_state": row.test_state,
        "test_reason": row.test_reason,
        "files_at": _when(row.files_at),
        "files_reason": row.files_reason,
        "kept": list(staying.get(row.id, ())),
    }


async def _staying(db: AsyncSession) -> dict[uuid.UUID, tuple[str, ...]]:
    rows = list(await db.scalars(select(Copy).where(Copy.state == "done")))
    return copying.stays(rows, await settings(db))


def _next(now: datetime) -> datetime:
    today = now.replace(hour=HOUR, minute=MINUTE, second=0, microsecond=0)
    return today if today > now else today + timedelta(days=1)


async def status(db: AsyncSession) -> dict[str, Any]:
    now = await look(db)
    staying = await _staying(db)
    counted = (
        await db.execute(
            select(func.count(), func.coalesce(func.sum(CopiedFile.size), 0)).where(
                CopiedFile.missing_since.is_(None)
            )
        )
    ).one()
    running = await db.scalar(select(func.count()).where(Copy.state == "running"))
    testing = await db.scalar(select(func.count()).where(Copy.test_state == "running"))
    place = set_up()
    return {
        "state": now.state,
        "since": _when(now.since),
        "why": now.why,
        "last_copy": view(now.last_copy, staying) if now.last_copy else None,
        "last_test": view(now.last_test, staying) if now.last_test else None,
        "copying": bool(running),
        "testing": bool(testing),
        "files": int(counted[0]),
        "files_bytes": int(counted[1]),
        "next_at": _when(_next(clock.now())),
        "missing": list(store.missing(os.environ)),
        "problems": list(store.problems(os.environ, get_config())),
        "test_copy": test_copy.known() is not None,
        "same_address": place is not None and store.same_address(place, get_config()),
    }


async def copies(db: AsyncSession, *, cursor: str | None) -> dict[str, Any]:
    """The copies, newest first, 50 a page."""
    query = select(Copy)
    if cursor:
        at, ident = _after(cursor)
        query = query.where(or_(Copy.started_at < at, and_(Copy.started_at == at, Copy.id > ident)))
    found: Sequence[Copy] = (
        await db.scalars(query.order_by(Copy.started_at.desc(), Copy.id).limit(PAGE_SIZE + 1))
    ).all()
    rows, staying = found[:PAGE_SIZE], await _staying(db)
    return {
        "items": [view(row, staying) for row in rows],
        "next_cursor": (
            f"{rows[-1].started_at.isoformat()}~{rows[-1].id}" if len(found) > PAGE_SIZE else None
        ),
    }


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, _, ident = cursor.partition("~")
    try:
        when = datetime.fromisoformat(at)
        if when.utcoffset() is None:
            raise ValueError
        return when, uuid.UUID(ident)
    except ValueError:
        words = "That isn't a page's cursor."
        raise Problem("kernel.invalid_request", 422, words, errors={"cursor": [words]}) from None


# --- the Dashboard ------------------------------------------------------------------------------


async def items(db: AsyncSession) -> list[attention.Item]:
    now = await look(db)
    found = []
    if now.state == "failing":
        found.append(
            attention.Item(
                key="backups.failing",
                tone="danger",
                what="The site's backups aren't working",
                why=now.why or "No copy has worked for a day and a half.",
                label="See the backups",
                to=PAGE,
                permission=READ,
            )
        )
    place = set_up()
    if place is not None and store.same_address(place, get_config()):
        found.append(
            attention.Item(
                key="backups.same_address",
                tone="warning",
                what="The copies are kept in the same place as the site's files",
                why=(
                    "They share one storage account, so losing it takes the files and their "
                    "copies together. Use a store with another company."
                ),
                label="See the backups",
                to=PAGE,
                permission=READ,
            )
        )
    return found
