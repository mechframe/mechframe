"""Where featured places other modules' things (decision 0081, hook 11's
`USES`): every placement, whatever its dates, one `Use` per player that holds
the thing, named for the player and linked to its tab."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from featured import service
from featured.refs import USES
from featured.schemas import PlacementIn
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, clock, refs

from ..conftest import key
from .conftest import Sources

pytestmark = pytest.mark.db
NOW = datetime(2026, 11, 15, 18, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


async def _player(db: AsyncSession, label: str, *items: PlacementIn) -> str:
    slot = await service.create_slot(
        db, key(), label, ["music.track", "music.album"], [], None, by=None
    )
    await service.save_placements(db, slot.key, slot.version, list(items), by=None)
    return slot.key


def _item(ident: uuid.UUID, kind: str = "music.track", **dates: str) -> PlacementIn:
    return PlacementIn.model_validate({"ref": {"type": kind, "id": str(ident)}, **dates})


async def test_every_player_that_places_a_thing_whatever_its_dates(
    db: AsyncSession, sources: Sources
) -> None:
    placed, ended, later, unplaced = (sources.tracks.add() for _ in range(4))
    album = sources.albums.add()
    yesterday = (NOW - timedelta(days=1)).isoformat()
    week_ago = (NOW - timedelta(days=7)).isoformat()
    tomorrow = (NOW + timedelta(days=1)).isoformat()
    spotlight = await _player(
        db,
        "Spotlight",
        _item(placed),
        _item(ended, starts_at=week_ago, ends_at=yesterday),
        _item(album, "music.album"),
    )
    # The same thing twice in one player is one place.
    videos = await _player(
        db, "Videos", _item(placed), _item(later, starts_at=tomorrow), _item(placed)
    )

    found = await USES[0].uses(db, "music.track", [placed, ended, later, unplaced])

    spot = refs.Use("Spotlight player", f"/admin/featured?slot={spotlight}")
    vids = refs.Use("Videos player", f"/admin/featured?slot={videos}")
    assert found == {placed: [spot, vids], ended: [spot], later: [vids]}
    # Another type's ids are none of this type's.
    assert await USES[0].uses(db, "music.album", [placed]) == {}
    assert await USES[0].uses(db, "music.album", [album]) == {album: [spot]}


async def test_a_thing_whose_module_is_off_is_still_placed(
    db: AsyncSession, sources: Sources
) -> None:
    ident = sources.tracks.add()
    slot = await _player(db, "Spotlight", _item(ident))
    sources.switches.off.add("music")
    assert await USES[0].uses(db, "music.track", [ident]) == {
        ident: [refs.Use("Spotlight player", f"/admin/featured?slot={slot}")]
    }


async def test_a_save_pins_each_thing_it_places_until_it_ends(
    db: AsyncSession, database: Database, sources: Sources
) -> None:
    # Decision 0092: a delete of the track waits for the save, then sees its use.
    track = sources.tracks.add()
    slot = await service.create_slot(db, key(), "Spotlight", ["music.track"], [], None, by=None)
    spot, version = slot.key, slot.version
    await db.commit()

    async def deletable() -> bool:
        async with database.sessions() as other:
            got = await other.scalar(
                text("SELECT pg_try_advisory_xact_lock(:kind, :key)"),
                {"kind": refs.LOCK_CLASS, "key": refs.lock_key("music.track", track)},
            )
            await other.rollback()
        return bool(got)

    await service.save_placements(db, spot, version, [_item(track)], by=None)
    assert not await deletable()
    await db.rollback()
    assert await deletable()
