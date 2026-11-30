"""Players the site names (featured 0.2.0, `dev plans/contracts/video-and-players.md`
§2 G, hook 12): `Players` and `Player` refuse a bad value as it's made; Players'
reads and saves make each named player's missing row and bring its `accepts`,
`kinds` and `shows_on` from the code, its name and Dashboard mark staying the
owner's; the live read of one with no row is empty and writes nothing; and
while the site names any, there's no new player, and a named one's `accepts`,
`kinds` and removal are the code's."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from featured import dashboard, service
from featured.models import Placement, Slot
from featured.public import Player, Players
from featured.schemas import KindIn, PlacementIn
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem
from kernel.options import install

from ..conftest import key
from .conftest import Sources

pytestmark = pytest.mark.db

VIDEOS = (("music-video", "Music video"), ("rap-battle", "Rap battle"), ("poetry", "Poetry"))


@pytest_asyncio.fixture(loop_scope="session")
async def naming(db: AsyncSession) -> AsyncIterator[Any]:
    """`name(*players)`: the site's code names these, as its `app/site/options.py`
    would. The rows they made go at the end, through the test's own session (its
    locks are its own), so no other test reads a row the code stopped naming."""
    keys: set[str] = set()

    def name(*players: Player) -> Players:
        given = Players(players)
        keys.update(each.key for each in players)
        install({"featured": given})
        return given

    yield name
    install({})
    await db.rollback()
    await db.execute(delete(Slot).where(Slot.key.in_(keys)))
    await db.commit()


def spotlight(slot_key: str, **more: Any) -> Player:
    return Player(
        slot_key,
        more.pop("label", "Spotlight"),
        more.pop("accepts", ("music.track",)),
        more.pop("shows_on", "the homepage, in the Spotlight bar"),
        **more,
    )


async def _row(db: AsyncSession, slot_key: str) -> Slot | None:
    return await db.scalar(
        select(Slot).where(Slot.key == slot_key).execution_options(populate_existing=True)
    )


def _item(ident: uuid.UUID) -> PlacementIn:
    return PlacementIn.model_validate({"ref": {"type": "music.track", "id": str(ident)}})


async def _refused(code: str, act: Any) -> Problem:
    with pytest.raises(Problem) as raised:
        await act
    assert raised.value.code == code, raised.value.detail
    return raised.value


# --- the code's value ------------------------------------------------------------------------


def test_featured_takes_players_as_its_site_options() -> None:
    import featured

    assert featured.SITE_OPTIONS is Players


@pytest.mark.parametrize(
    ("given", "words"),
    [
        ({"slot_key": "Spot Light"}, "key"),
        ({"slot_key": "s" * 41}, "key"),
        ({"slot_key": "spot", "accepts": ()}, "takes"),
        ({"slot_key": "spot", "accepts": ("music.track", "music.track")}, "twice"),
        ({"slot_key": "spot", "accepts": ("",)}, "type"),
        ({"slot_key": "spot", "label": " "}, "name"),
        ({"slot_key": "spot", "label": "L" * 61}, "name"),
        ({"slot_key": "spot", "shows_on": ""}, "shows"),
        ({"slot_key": "spot", "shows_on": "w" * 121}, "shows"),
        ({"slot_key": "spot", "kinds": (("Music Video", "Music video"),)}, "kind"),
        ({"slot_key": "spot", "kinds": (("poetry", "Poetry"), ("poetry", "Poems"))}, "kind"),
        ({"slot_key": "spot", "kinds": (("poetry", ""),)}, "kind"),
        ({"slot_key": "spot", "kinds": tuple((f"k{n}", f"K{n}") for n in range(13))}, "kinds"),
    ],
)
def test_a_player_refuses_a_bad_value_as_its_made(given: dict[str, Any], words: str) -> None:
    with pytest.raises(ValueError, match=words):
        spotlight(given.pop("slot_key"), **given)


def test_players_refuse_a_repeated_key_and_keep_their_order() -> None:
    with pytest.raises(ValueError, match=r"spotlight.*twice"):
        Players((spotlight("spotlight"), spotlight("spotlight", label="Again")))
    named = Players([spotlight("videos"), spotlight("spotlight")])
    assert [each.key for each in named.items] == ["videos", "spotlight"]
    assert isinstance(named.items, tuple)
    assert named.get("spotlight") is named.items[1]
    assert named.get("releases") is None


def test_a_players_words_are_trimmed_and_its_lists_frozen() -> None:
    made = spotlight(
        "spot", label="  Spotlight ", shows_on=" the homepage ", accepts=["music.track"]
    )
    assert (made.label, made.shows_on, made.accepts) == (
        "Spotlight",
        "the homepage",
        ("music.track",),
    )


# --- rows from the code ----------------------------------------------------------------------


async def test_named_players_are_made_at_the_first_read_with_no_seed(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    spot, rel, vid = key(), key(), key()
    naming(
        spotlight(spot, on_dashboard=True),
        Player(rel, "Releases", ("music.album",), "the homepage, in the Releases deck"),
        Player(
            vid,
            "Videos",
            ("youtube", "media.video"),
            "the homepage's Videos player and the Videos page",
            kinds=VIDEOS,
        ),
    )
    assert await _row(db, spot) is None
    listed = await service.every_slot(db)
    await db.commit()
    assert listed["site_names"] is True
    shown = {each["key"]: each for each in listed["items"]}
    assert shown[spot]["shows_on"] == "the homepage, in the Spotlight bar"
    assert (shown[spot]["on_dashboard"], shown[rel]["on_dashboard"]) == (True, False)
    assert shown[vid]["accepts"] == ["youtube", "media.video"]
    assert shown[vid]["kinds"] == [{"key": k, "label": label} for k, label in VIDEOS]
    order = [each["key"] for each in listed["items"] if each["key"] in (spot, rel, vid)]
    assert order == [spot, rel, vid]
    made = await _row(db, vid)
    assert made is not None
    assert (made.label, made.version, made.shows_on) == ("Videos", 1, shown[vid]["shows_on"])


async def test_a_second_read_writes_nothing(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    spot = key()
    naming(spotlight(spot))
    await service.every_slot(db)
    await db.commit()
    first = await _row(db, spot)
    assert first is not None
    version, updated = first.version, first.updated_at
    assert await service.name_players(db) is False
    await service.full_slot(db, await service.get_slot(db, spot))
    again = await _row(db, spot)
    assert again is not None
    assert (again.version, again.updated_at) == (version, updated)


async def test_a_live_read_of_a_named_player_with_no_row_is_empty_and_writes_nothing(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    vid = key()
    naming(Player(vid, "Videos", ("youtube",), "the Videos page", kinds=VIDEOS))
    found = await service.live_slot(db, vid)
    assert found == {
        "key": vid,
        "label": "Videos",
        "kinds": [{"key": k, "label": label} for k, label in VIDEOS],
        "items": [],
    }
    assert await _row(db, vid) is None
    assert not db.new
    assert await service.live_slot(db, key()) is None


async def test_an_existing_slot_with_the_same_key_keeps_its_list_name_and_mark(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    spot = key()
    slot = await service.create_slot(db, spot, "Our pick", ["music.track"], [], False, by=None)
    track = sources.tracks.add("Catalyst")
    await service.save_placements(db, spot, slot.version, [_item(track)], by=None)
    await db.commit()
    naming(
        spotlight(
            spot,
            label="Spotlight",
            accepts=("music.track", "music.album"),
            on_dashboard=True,
        )
    )
    full = await service.full_slot(db, await service.get_slot(db, spot))
    await db.commit()
    assert full["label"] == "Our pick"
    assert full["on_dashboard"] is False
    assert full["accepts"] == ["music.track", "music.album"]
    assert full["shows_on"] == "the homepage, in the Spotlight bar"
    assert [each["ref"]["title"] for each in full["items"]] == ["Catalyst"]
    assert full["version"] == 3  # made, saved, then brought to the code's


async def test_the_codes_changes_reach_a_named_row_but_never_its_name(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    spot = key()
    naming(spotlight(spot))
    await service.every_slot(db)
    slot = await service.get_slot(db, spot)
    await service.change_slot(
        db, spot, slot.version, {"label": "Front page", "on_dashboard": True}, by=None
    )
    await db.commit()
    naming(spotlight(spot, label="Spotlight", shows_on="the homepage's top bar", kinds=VIDEOS[:1]))
    full = await service.full_slot(db, await service.get_slot(db, spot))
    assert (full["label"], full["on_dashboard"]) == ("Front page", True)
    assert full["shows_on"] == "the homepage's top bar"
    assert full["kinds"] == [{"key": "music-video", "label": "Music video"}]


async def test_a_row_the_code_stops_naming_loses_its_place_and_can_be_removed(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    spot, other = key(), key()
    naming(spotlight(spot), spotlight(other))
    await service.every_slot(db)
    await db.commit()
    naming(spotlight(other))
    listed = await service.every_slot(db)
    await db.commit()
    shown = {each["key"]: each for each in listed["items"]}
    assert shown[spot]["shows_on"] is None
    await service.remove_slot(db, spot, by=None)
    await db.commit()
    assert await _row(db, spot) is None


# --- what the code keeps for itself ----------------------------------------------------------


async def test_no_new_player_while_the_site_names_any(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    naming(spotlight(key()))
    problem = await _refused(
        "featured.site_names_players",
        service.create_slot(db, key(), "Another", ["music.track"], [], None, by=None),
    )
    assert problem.status == 409
    install({"featured": Players(())})
    made = await service.create_slot(db, key(), "Another", ["music.track"], [], None, by=None)
    assert made.shows_on is None


async def test_a_named_players_takes_and_removal_are_the_codes(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    spot = key()
    leftover = await service.create_slot(db, key(), "Old", ["music.track"], [], False, by=None)
    await db.commit()
    naming(spotlight(spot, accepts=("youtube",), kinds=VIDEOS))
    await service.every_slot(db)
    slot = await service.get_slot(db, spot)
    for fields in (
        {"accepts": ["youtube", "music.track"]},
        {"kinds": [KindIn(key="poetry", label="Poetry").model_dump()]},
    ):
        problem = await _refused(
            "featured.site_named", service.change_slot(db, spot, slot.version, fields, by=None)
        )
        assert problem.status == 409
    await _refused("featured.site_named", service.remove_slot(db, spot, by=None))
    changed = await service.change_slot(
        db, spot, slot.version, {"label": "Front", "on_dashboard": True}, by=None
    )
    assert (changed.label, changed.on_dashboard) == ("Front", True)
    # A player the code doesn't name stays the owner's to change and remove.
    await service.change_slot(
        db, leftover.key, leftover.version, {"accepts": ["music.album"]}, by=None
    )
    await service.remove_slot(db, leftover.key, by=None)
    await db.commit()
    assert (
        await db.scalar(
            select(func.count()).select_from(Placement).where(Placement.slot_key == spot)
        )
        == 0
    )


async def test_setup_isnt_done_while_a_named_player_has_no_row(
    db: AsyncSession, sources: Sources, naming: Any
) -> None:
    await db.execute(delete(Slot))  # rolled back at the end: only this test's slots
    (step,) = dashboard.SETUP
    filled = await service.create_slot(db, key(), "Releases", ["music.track"], [], None, by=None)
    await service.save_placements(
        db, filled.key, filled.version, [_item(sources.tracks.add())], by=None
    )
    assert await step.done(db) is True
    spot = key()
    naming(spotlight(spot))
    assert await step.done(db) is False
    assert await _row(db, spot) is None
