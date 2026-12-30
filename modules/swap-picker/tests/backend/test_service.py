"""swap-picker's rules (`dev plans/contracts/swap-picker.md` §2, §7): what
going live takes, who changes a live picker, saves that never cross, a
choice's pictures, colour and dish, and the flag when that dish changes."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from swap_picker import service
from swap_picker.models import Picker
from swap_picker.options import Place, given

from kernel import Database, Problem

from .conftest import CAUTION, FILES, SIGNED, Pantry, make_image, make_person, some_options

pytestmark = pytest.mark.db

OAT: dict[str, Any] = {
    "name": "Oat base",
    "picture": {"render": "oat"},
    "color": "mint",
    "notes": [
        {"heading": "What changes", "text": "Oats in place of wheat."},
        {"heading": "", "text": "Chewier."},
    ],
    "allergens": {"heading": "Allergens", "text": "Contains oats and sesame."},
    "about": None,
}
RYE: dict[str, Any] = {
    "name": "Rye base",
    "picture": {"render": "rye"},
    "color": None,
    "notes": [],
    "allergens": {"heading": "", "text": "Contains rye."},
    "about": None,
}


def body(*choices: dict[str, Any], version: int = 0, **fields: Any) -> dict[str, Any]:
    return {
        "version": version,
        "title": "Pick your base",
        "lead": "The filling stays the same.",
        "choices": list(choices) or [OAT, RYE],
        **fields,
    }


def dish(ident: uuid.UUID, seen: str | None = SIGNED.isoformat()) -> dict[str, Any]:
    return {"type": "pantry.dish", "id": str(ident), "seen": seen}


async def draft(
    db: AsyncSession, place: str, *choices: dict[str, Any], **fields: Any
) -> tuple[Picker, uuid.UUID]:
    """The place's picker with all going live takes, unless `fields` say otherwise."""
    by = await make_person(db)
    return (
        await service.save(db, place, body(*choices, **fields), by=by, publishes=False),
        by,
    )


async def on_the_site(
    db: AsyncSession, place: str, *choices: dict[str, Any], **fields: Any
) -> tuple[Picker, uuid.UUID]:
    picker, by = await draft(db, place, *choices, **fields)
    seen = {
        each["id"]: each["about"]["changed"]
        for each in (await service.one(db, picker))["choices"]
        if each["about"]
    }
    return await service.publish(db, place, picker.version, seen, by=by), by


async def refused(doing: Awaitable[Any]) -> Problem:
    with pytest.raises(Problem) as caught:
        await doing
    return caught.value


async def again(db: AsyncSession, picker: Picker) -> list[dict[str, Any]]:
    """The picker's choices as an editor sends them back."""
    return [
        {
            "id": each["id"],
            "name": each["name"],
            "picture": (
                {key: value for key, value in each["held"].items() if value is not None}
                if each["held"]
                else None
            ),
            "color": each["color"],
            "notes": each["notes"],
            "allergens": each["allergens"],
            "about": (
                {
                    "type": each["about"]["type"],
                    "id": each["about"]["id"],
                    "seen": each["about"]["changed"],
                }
                if each["about"]
                else None
            ),
        }
        for each in (await service.one(db, picker))["choices"]
    ]


# --- going live --------------------------------------------------------------------------------


async def test_a_draft_is_nobodys_and_a_live_one_shows_every_choice(
    db: AsyncSession, place: str
) -> None:
    picker, by = await draft(db, place)
    assert await service.live(db, place) is None
    await service.publish(db, place, picker.version, {}, by=by)
    shown = await service.live(db, place)
    assert shown is not None
    assert (shown["place"], shown["title"], shown["lead"]) == (
        place,
        "Pick your base",
        "The filling stays the same.",
    )
    oat, rye = shown["choices"]
    assert (oat["name"], oat["color"], oat["about"]) == ("Oat base", "mint", None)
    assert oat["notes"] == OAT["notes"]
    assert oat["allergens"] == OAT["allergens"]
    assert oat["picture"] == {
        "kind": "render",
        "id": "oat",
        "url": "/renders/oat.webp",
        "srcset": "",
        "width": 1200,
        "height": 900,
        "alt": "An oat loaf",
        "decorative": False,
        "blink": {
            "url": "/renders/oat-blink.webp",
            "srcset": "",
            "width": 1200,
            "height": 900,
        },
    }
    assert (rye["picture"]["decorative"], rye["picture"]["blink"], rye["color"]) == (
        True,
        None,
        None,
    )
    await service.unpublish(db, place, by=by)
    assert await service.live(db, place) is None


@pytest.mark.parametrize(
    ("fields", "choices", "lacks"),
    [
        ({"title": ""}, (OAT, RYE), {"title"}),
        ({}, (OAT,), {"choices"}),
        (
            {},
            (OAT, {**RYE, "allergens": {"heading": "Allergens", "text": ""}}),
            {"choices.1.allergens"},
        ),
        ({}, ({**OAT, "picture": None}, RYE), {"choices.0.picture"}),
        (
            {"title": ""},
            ({**OAT, "picture": None, "allergens": {"heading": "", "text": ""}},),
            {"title", "choices", "choices.0.picture", "choices.0.allergens"},
        ),
    ],
)
async def test_a_picker_that_lacks_something_never_goes_live(
    db: AsyncSession,
    place: str,
    fields: dict[str, Any],
    choices: tuple[dict[str, Any], ...],
    lacks: set[str],
) -> None:
    picker, by = await draft(db, place, *choices, **fields)
    refusal = await refused(service.publish(db, place, picker.version, {}, by=by))
    assert (refusal.status, refusal.code) == (422, "swap-picker.not_ready")
    assert set(refusal.errors or {}) == lacks
    assert len((await service.one(db, picker))["missing"]) == len(lacks)
    assert await service.live(db, place) is None


@pytest.mark.parametrize("lacks", ["allergens", "choices", "picture"])
async def test_a_live_one_is_held_to_the_same_on_every_save(
    db: AsyncSession, place: str, lacks: str
) -> None:
    picker, by = await on_the_site(db, place)
    first, second = await again(db, picker)
    sent = {
        "allergens": [{**first, "allergens": {"heading": "", "text": ""}}, second],
        "choices": [first],
        "picture": [{**first, "picture": None}, second],
    }[lacks]
    refusal = await refused(
        service.save(db, place, body(*sent, version=picker.version), by=by, publishes=True)
    )
    assert refusal.code == "swap-picker.not_ready"
    assert [each.split(".")[-1] for each in refusal.errors or {}] == [lacks]


async def test_a_picture_the_site_dropped_doesnt_hold_up_a_corrected_line(
    db: AsyncSession, place: str, site_options: Any
) -> None:
    picker, by = await on_the_site(db, place)
    choices = await again(db, picker)
    site_options(some_options(places=given().places, renders=(), colors=()))
    shown = await service.one(db, picker)
    assert [each["what"] for each in shown["missing"]] == ["picture", "picture"]
    assert shown["choices"][0]["held"]["render"] == "oat"
    live = await service.live(db, place)
    assert live is not None
    assert (live["choices"][0]["picture"], live["choices"][0]["color"]) == (None, None)
    choices[0]["allergens"] = {"heading": "", "text": "Contains oats, sesame and soy."}
    await service.save(db, place, body(*choices, version=picker.version), by=by, publishes=True)
    live = await service.live(db, place)
    assert live is not None
    assert live["choices"][0]["allergens"]["text"] == "Contains oats, sesame and soy."


async def test_only_someone_who_may_put_one_live_changes_a_live_one(
    db: AsyncSession, place: str
) -> None:
    picker, by = await on_the_site(db, place)
    choices = await again(db, picker)
    sent = body(*choices, version=picker.version, title="Pick one")
    refusal = await refused(service.save(db, place, sent, by=by, publishes=False))
    assert (refusal.status, refusal.code) == (403, "swap-picker.needs_publish")
    await service.save(db, place, sent, by=by, publishes=True)
    live = await service.live(db, place)
    assert live is not None
    assert live["title"] == "Pick one"


# --- two people at once ------------------------------------------------------------------------


async def test_a_stale_save_or_publish_changes_nothing(db: AsyncSession, place: str) -> None:
    picker, by = await draft(db, place)
    choices = await again(db, picker)
    read = picker.version
    await service.save(
        db, place, body(*choices, version=read, title="Pick one"), by=by, publishes=False
    )
    assert picker.version == read + 1
    for late in (
        service.save(db, place, body(*choices, version=read), by=by, publishes=True),
        service.save(db, place, body(), by=by, publishes=True),
        service.publish(db, place, read, {}, by=by),
    ):
        refusal = await refused(late)
        assert (refusal.status, refusal.code) == (409, "swap-picker.changed")
        assert refusal.extra is not None
        assert refusal.extra["picker"]["title"] == "Pick one"
    assert picker.status == "draft"


async def test_an_old_publish_cant_put_back_a_picker_that_was_taken_down(
    db: AsyncSession, place: str
) -> None:
    picker, by = await draft(db, place)
    choices = await again(db, picker)
    read = picker.version
    await service.publish(db, place, read, {}, by=by)
    assert picker.version == read + 1
    # A second tap changes nothing, and whoever read the draft can't save onto the site unseen.
    assert (await service.publish(db, place, read, {}, by=by)).version == read + 1
    late = service.save(db, place, body(*choices, version=read), by=by, publishes=True)
    assert (await refused(late)).code == "swap-picker.changed"
    await service.unpublish(db, place, by=by)
    assert (await service.unpublish(db, place, by=by)).version == read + 2
    assert (await refused(service.publish(db, place, read, {}, by=by))).code == (
        "swap-picker.changed"
    )
    assert picker.status == "draft"


async def test_two_first_saves_at_once_make_one_picker(database: Database, place: str) -> None:
    async with database.sessions() as one, database.sessions() as two:
        by = await make_person(one)
        await service.save(one, place, body(title="Mine"), by=by, publishes=False)
        other = asyncio.create_task(
            service.save(two, place, body(title="Yours"), by=by, publishes=False)
        )
        await asyncio.sleep(0.2)  # it waits on the first one's row
        await one.commit()
        refusal = await refused(other)
        assert refusal.code == "swap-picker.changed"
        assert refusal.extra is not None
        assert refusal.extra["picker"]["title"] == "Mine"


async def test_a_picker_deleted_meanwhile_is_said_to_be(db: AsyncSession, place: str) -> None:
    picker, by = await draft(db, place)
    await service.remove(db, place, by=by)
    refusal = await refused(
        service.save(db, place, body(version=picker.version), by=by, publishes=False)
    )
    assert (refusal.status, refusal.code, refusal.extra) == (
        409,
        "swap-picker.changed",
        {"picker": None},
    )
    assert (await refused(service.publish(db, place, 1, {}, by=by))).status == 404


# --- its choices -------------------------------------------------------------------------------


async def test_a_choice_keeps_its_id_as_its_changed_moved_and_removed(
    db: AsyncSession, place: str
) -> None:
    picker, by = await draft(db, place)
    oat, rye = await again(db, picker)
    third = {**RYE, "name": "Corn base"}
    sent = body({**rye, "name": "Dark rye"}, third, oat, version=picker.version)
    await service.save(db, place, sent, by=by, publishes=False)
    now = await again(db, picker)
    assert [each["name"] for each in now] == ["Dark rye", "Corn base", "Oat base"]
    assert (now[0]["id"], now[2]["id"]) == (rye["id"], oat["id"])
    await service.save(
        db, place, body(now[2], now[0], version=picker.version), by=by, publishes=False
    )
    assert [each["id"] for each in await again(db, picker)] == [oat["id"], rye["id"]]


async def test_a_choice_sent_has_to_be_this_pickers(db: AsyncSession, place: str) -> None:
    picker, by = await draft(db, place)
    oat, rye = await again(db, picker)
    for sent in ((oat, oat), ({**oat, "id": str(uuid.uuid4())}, rye)):
        refusal = await refused(
            service.save(db, place, body(*sent, version=picker.version), by=by, publishes=False)
        )
        assert (refusal.status, refusal.code) == (422, "swap-picker.unknown_choice")
    refusal = await refused(
        service.save(
            db, place, body({**oat, "id": "x"}, version=picker.version), by=by, publishes=False
        )
    )
    assert refusal.code == "kernel.invalid_request"


@pytest.mark.parametrize(
    ("fields", "code", "field"),
    [
        ({"picture": {"render": "nope"}}, "swap-picker.unknown_render", "choices.1.picture"),
        (
            {"picture": {"image_id": str(uuid.uuid4())}},
            "swap-picker.image_not_found",
            "choices.1.picture",
        ),
        ({"picture": {"image_id": "x"}}, "kernel.invalid_request", "choices.1.picture"),
        ({"color": "plum"}, "swap-picker.unknown_color", "choices.1.color"),
        ({"about": dish(uuid.uuid4())}, "swap-picker.about_not_found", "choices.1.about"),
        (
            {"about": {"type": "nobody.thing", "id": str(uuid.uuid4()), "seen": None}},
            "swap-picker.about_not_found",
            "choices.1.about",
        ),
        ({"about": dish(uuid.uuid4(), "noon")}, "kernel.invalid_request", "choices.1.about"),
        (
            {"about": dish(uuid.uuid4(), "2026-12-01T10:00:00")},
            "kernel.invalid_request",
            "choices.1.about",
        ),
    ],
)
async def test_what_the_site_doesnt_have_is_refused(
    db: AsyncSession, place: str, fields: dict[str, Any], code: str, field: str
) -> None:
    by = await make_person(db)
    refusal = await refused(
        service.save(db, place, body(OAT, {**RYE, **fields}), by=by, publishes=False)
    )
    assert (refusal.status, refusal.code) == (422, code)
    assert set(refusal.errors or {}) == {field}


async def test_a_photo_answers_a_renders_shape_and_the_library_knows_its_use(
    db: AsyncSession, place: str
) -> None:
    image, blink, small = (
        await make_image(db),
        await make_image(db),
        await make_image(db, width=1199),
    )
    by = await make_person(db)
    wrong = {**OAT, "picture": {"image_id": str(image), "blink_image_id": str(small)}}
    refusal = await refused(service.save(db, place, body(wrong, RYE), by=by, publishes=False))
    assert refusal.code == "swap-picker.blink_size"
    await db.rollback()
    photo = {**OAT, "picture": {"image_id": str(image), "blink_image_id": str(blink)}}
    picker = await service.save(db, place, body(photo, RYE), by=by, publishes=False)
    shown = (await service.one(db, picker))["choices"]
    assert set(shown[0]["picture"]) == set(shown[1]["picture"])
    assert (shown[0]["picture"]["kind"], shown[0]["picture"]["alt"]) == ("photo", "A loaf")
    assert shown[0]["picture"]["url"].startswith(FILES)
    assert shown[0]["picture"]["blink"]["width"] == 1200

    async def used() -> set[uuid.UUID]:
        rows = await db.execute(
            text("SELECT image_id FROM media_use WHERE owner = :owner"),
            {"owner": service.owner(picker.id)},
        )
        return set(rows.scalars())

    assert await used() == {image, blink}
    choices = await again(db, picker)
    choices[0]["picture"] = {"image_id": str(image)}
    await service.save(db, place, body(*choices, version=picker.version), by=by, publishes=False)
    assert await used() == {image}
    await service.remove(db, place, by=by)
    assert await used() == {image}  # until it's gone from the trash (test_revisions.py)


# --- the dish a choice is ------------------------------------------------------------------------


async def test_a_dishs_own_line_is_answered_beside_the_choices(
    db: AsyncSession, place: str, pantry: Pantry
) -> None:
    tart, hidden = pantry.dishes.add("Tart"), pantry.dishes.add("Not yet", live=False)
    picker, _by = await on_the_site(
        db, place, {**OAT, "about": dish(tart)}, {**RYE, "about": dish(hidden)}
    )
    oat, rye = (await service.one(db, picker))["choices"]
    assert (oat["about"]["title"], oat["about"]["caution"], oat["about"]["state"]) == (
        "Tart",
        CAUTION,
        "live",
    )
    assert oat["allergens"]["text"] == "Contains oats and sesame."  # its own, untouched
    assert (rye["about"]["state"], rye["about"]["path"]) == ("hidden", None)
    shown = await service.live(db, place)
    assert shown is not None
    # Visitors get what the site shows, never the dish's line nor a draft's name.
    assert shown["choices"][0]["about"] == {
        "type": "pantry.dish",
        "id": str(tart),
        "title": "Tart",
        "path": "/dishes/tart",
    }
    assert shown["choices"][1]["about"] is None
    pantry.off()
    del pantry.dishes.rows[tart]
    assert (await service.one(db, picker))["choices"][0]["about"]["state"] == "hidden"
    pantry.switches.now.add("pantry")
    assert (await service.one(db, picker))["choices"][0]["about"]["state"] == "gone"


async def test_a_dish_that_changes_flags_the_live_picker_until_someone_looks(
    db: AsyncSession, place: str, pantry: Pantry
) -> None:
    tart = pantry.dishes.add("Tart")
    picker, by = await on_the_site(db, place, {**OAT, "about": dish(tart)}, RYE)

    async def flagged() -> bool:
        shown = await service.one(db, picker)
        assert shown["needs_look"] == shown["choices"][0]["about"]["changed_since"]
        return bool(shown["needs_look"])

    assert not await flagged()
    later = SIGNED + timedelta(days=1)
    pantry.dishes.touch(tart, later)
    assert await flagged()
    assert await service.live(db, place) is not None  # it stays up
    choice, _rye = (await service.one(db, picker))["choices"]
    # A change made while they were reading flags it again.
    pantry.dishes.touch(tart, later + timedelta(hours=1))
    seen = {choice["id"]: later.isoformat()}
    await service.still_right(db, place, picker.version, seen, by=by)
    assert await flagged()
    seen = {choice["id"]: (later + timedelta(hours=1)).isoformat()}
    await service.still_right(db, place, picker.version, seen, by=by)
    assert not await flagged()
    # Saving it clears it too, as does publishing it anew.
    pantry.dishes.touch(tart, later + timedelta(days=2))
    assert await flagged()
    choices = await again(db, picker)
    await service.save(db, place, body(*choices, version=picker.version), by=by, publishes=True)
    assert not await flagged()
    # A dish whose module says no time can't be told to have changed.
    pantry.dishes.touch(tart, None)
    assert not await flagged()


async def test_still_right_is_for_a_live_picker_and_its_own_choices(
    db: AsyncSession, place: str
) -> None:
    picker, by = await draft(db, place)
    early = await refused(service.still_right(db, place, picker.version, {}, by=by))
    assert (early.status, early.code) == (409, "swap-picker.not_live")
    other = {str(uuid.uuid4()): None}
    wrong = await refused(service.publish(db, place, picker.version, other, by=by))
    assert (wrong.status, wrong.code) == (422, "swap-picker.unknown_choice")


async def test_a_page_of_things_a_choice_may_be_brings_each_ones_line(
    db: AsyncSession, pantry: Pantry
) -> None:
    tart = pantry.dishes.add("Tart")
    pantry.dishes.add("Pie", changed=None)
    first = await service.things(db, None, None, None)
    assert first == {
        "types": [{"type": "pantry.dish", "label": "Dishes"}],
        "items": [],
        "next_cursor": None,
    }
    (found,) = (await service.things(db, "pantry.dish", "tar", None))["items"]
    assert found == {
        "type": "pantry.dish",
        "id": str(tart),
        "title": "Tart",
        "line": "A dish",
        "live": True,
        "caution": CAUTION,
        "changed": SIGNED.isoformat(),
    }
    unknown = await refused(service.things(db, "nobody.thing", None, None))
    assert unknown.code == "swap-picker.about_not_found"
    lost = await refused(service.things(db, "pantry.dish", None, "x"))
    assert lost.code == "kernel.invalid_request"


# --- places ------------------------------------------------------------------------------------


async def test_the_sites_code_says_where_a_picker_goes(
    db: AsyncSession, place: str, site_options: Any
) -> None:
    picker, by = await on_the_site(db, place)
    base, side = (await service.every(db))["places"][:2]
    assert (base["place"], base["where"]) == (place, "the home page, under base")
    assert base["name"].startswith("Base ")
    assert base["picker"]["status"] == "published"
    assert side["picker"] is None
    unknown = await refused(service.save(db, "nowhere", body(), by=by, publishes=True))
    assert (unknown.status, unknown.code) == (422, "swap-picker.unknown_place")
    # The code drops the place: nobody sees it, and staff can still take it away.
    site_options(some_options(places=(Place("other", "the menu"),)))
    assert await service.live(db, place) is None
    left = next(each for each in (await service.every(db))["places"] if each["place"] == place)
    assert (left["where"], left["picker"]["title"]) == (None, "Pick your base")
    held = await refused(service.remove(db, place, by=by))
    assert (held.status, held.code) == (409, "swap-picker.live")
    await service.unpublish(db, place, by=by)
    assert (await refused(service.publish(db, place, picker.version, {}, by=by))).code == (
        "swap-picker.unknown_place"
    )
    await service.remove(db, place, by=by)
    assert place not in [each["place"] for each in (await service.every(db))["places"]]


# --- the tables --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "change", "rule"),
    [
        ("choice", "name = ' '", "named"),
        ("choice", "image_id = gen_random_uuid()", "one_picture"),
        ("choice", "blink_image_id = gen_random_uuid()", "blink_with_photo"),
        ("choice", "about_type = 'pantry.dish'", "about_whole"),
        ("choice", "allergens = repeat('x', 501)", "allergens_length"),
        ("picker", "status = 'scheduled', publish_at = now()", "never_scheduled"),
        ("picker", "version = 0", "version_positive"),
    ],
)
async def test_the_tables_hold_the_rules_themselves(
    db: AsyncSession, place: str, table: str, change: str, rule: str
) -> None:
    picker, _by = await draft(db, place)
    column = "picker_id" if table == "choice" else "id"
    with pytest.raises(IntegrityError, match=rule):
        await db.execute(
            text(f"UPDATE swap_picker_{table} SET {change} WHERE {column} = :id"),  # noqa: S608
            {"id": picker.id},
        )
