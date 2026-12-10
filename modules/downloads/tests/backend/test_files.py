"""downloads' private files, as staff list them (Codex on #221): a page at a
time, so a library past `kernel.refs`' 200 ids a look-up still lists, each
file once, newest first."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from downloads import service
from downloads.models import File
from sqlalchemy import insert, select, text

from kernel import Database, Problem, clock, refs

from .conftest import a_file, an_account, paid

pytestmark = pytest.mark.db


async def test_two_hundred_and_one_files_list_a_page_at_a_time_each_once(
    database: Database, installed: None
) -> None:
    now = clock.now() - timedelta(hours=1)
    made = [uuid.uuid4() for _ in range(201)]
    async with database.sessions() as db:
        await db.execute(
            insert(File),
            [
                {
                    "id": ident,
                    "key": f"downloads/{ident}/{uuid.uuid4().hex}",
                    "title": f"Track {at:03d}",
                    "filename": f"track-{at:03d}.wav",
                    "content_type": "audio/wav",
                    "bytes": 2048,
                    "version": 1,
                    # Some share a moment, so the cursor's tie on the id is crossed too.
                    "created_at": now - timedelta(seconds=at // 3),
                    "updated_at": now,
                }
                for at, ident in enumerate(made)
            ],
        )
        await db.commit()

    seen: list[str] = []
    cursor: str | None = None
    pages = 0
    async with database.sessions() as db:
        while True:
            # The first page is asked with no cursor, as the route asks it.
            page = await (service.files(db, cursor=cursor) if cursor else service.files(db))
            assert len(page["items"]) <= service.PAGE_SIZE
            seen += [each["id"] for each in page["items"]]
            pages += 1
            cursor = page["next_cursor"]
            if cursor is None:
                break
    assert len(seen) == len(set(seen))
    assert {str(ident) for ident in made} <= set(seen)
    assert pages >= 5
    # Newest first, a moment's ties by id, as the cursor walks them.
    when = {ident: now - timedelta(seconds=at // 3) for at, ident in enumerate(made)}
    expected = sorted(made, key=lambda ident: (-when[ident].timestamp(), ident))
    ours = [ident for ident in seen if uuid.UUID(ident) in when]
    assert ours == [str(ident) for ident in expected]


async def test_a_file_bought_once_is_held_by_its_grant_alone(
    database: Database, installed: None
) -> None:
    # CodeRabbit on #221: no product sells it, so only the grant holds it.
    staff = await an_account(database, f"staff-{uuid.uuid4().hex[:8]}@example.test")
    file_id = await a_file(database)
    spare = await a_file(database, "Spare")
    async with database.sessions() as db:
        await service.deliver(db, paid(file_id))
        await db.commit()
    async with database.sessions() as db:
        with pytest.raises(Problem) as held:
            await service.delete_file(db, file_id, by=staff)
        assert (held.value.code, held.value.status) == ("downloads.in_use", 409)
        assert held.value.extra == {"uses": [], "grants": 1}
        await service.delete_file(db, spare, by=staff)
        await db.commit()
    async with database.sessions() as db:
        left = set((await db.scalars(select(File.id).where(File.id.in_([file_id, spare])))).all())
    assert left == {file_id}


async def _pinnable(database: Database, file_id: uuid.UUID) -> bool:
    """Whether a save could pin the file now (hook 11's lock, decision 0092): tried, then let go."""
    async with database.sessions() as other:
        got = await other.scalar(
            text("SELECT pg_try_advisory_xact_lock_shared(:kind, :key)"),
            {"kind": refs.LOCK_CLASS, "key": refs.lock_key(service.TYPE, file_id)},
        )
        await other.rollback()
    return bool(got)


async def test_a_delete_holds_off_a_save_that_would_sell_the_file_until_it_ends(
    database: Database, installed: None
) -> None:
    # Decision 0092: shop's save waits for it, then finds the file gone.
    staff = await an_account(database, f"staff-{uuid.uuid4().hex[:8]}@example.test")
    file_id = await a_file(database, "Doomed")
    async with database.sessions() as db:
        await service.delete_file(db, file_id, by=staff)
        assert not await _pinnable(database, file_id)
        await db.rollback()
    assert await _pinnable(database, file_id)
