"""A picker's earlier saves and the trash (`swap_picker.revisions`, hook 15,
decision 0134): one brought back whole and what stays when it can't come, on the
site only by someone who may put it there and flagged for another look, and a
deleted picker back in its place, a draft with its choices' own ids."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from swap_picker import service
from swap_picker.models import Picker
from swap_picker.options import Place

from kernel import Problem, clock, revisions
from kernel.models import Revision, Trash

from .conftest import Pantry, make_image, make_person, make_role, some_options
from .test_service import OAT, RYE, again, body, dish

pytestmark = pytest.mark.db

TYPE = service.CONTENT_TYPE
#: What a save moves, so says nothing of what came back.
MOVES = {"version", "updated_at"}


@pytest.fixture(autouse=True)
async def _no_picker_left(db: AsyncSession) -> AsyncIterator[None]:
    """The admin's list is of every picker, and the contract tests read it on the
    same database, where a photo has no address."""
    yield
    await db.rollback()
    await db.execute(delete(Picker))
    await db.commit()


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Any:
    """`later(minutes)`: the clock that much on, past the ten minutes that make
    one person's saves one version."""
    ahead = timedelta(0)
    real = clock.now

    def move(minutes: float) -> None:
        nonlocal ahead
        ahead += timedelta(minutes=minutes)

    monkeypatch.setattr(clock, "now", lambda: real() + ahead)
    return move


async def _editor(db: AsyncSession) -> uuid.UUID:
    return await make_person(db, "Ana Editor", role=await make_role(db, service.MANAGE))


async def _publisher(db: AsyncSession) -> uuid.UUID:
    role = await make_role(db, service.MANAGE, service.PUBLISH)
    return await make_person(db, "Pat Publisher", role=role)


async def _save(
    db: AsyncSession, place: str, by: uuid.UUID, sent: dict[str, Any], *, publishes: bool = False
) -> Picker:
    picker = await service.save(db, place, sent, by=by, publishes=publishes)
    await db.commit()
    return picker


async def _publish(db: AsyncSession, picker: Picker, by: uuid.UUID) -> Picker:
    seen = {
        each["id"]: each["about"]["changed"]
        for each in (await service.one(db, picker))["choices"]
        if each["about"]
    }
    live = await service.publish(db, picker.place, picker.version, seen, by=by)
    await db.commit()
    return live


async def _version(db: AsyncSession, picker_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == picker_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, picker: Picker, number: int
) -> tuple[Picker, list[str]]:
    now = await service.get(db, picker.place)
    restored = await revisions.bring_back(
        db, by, await _version(db, picker.id, number), version=now.version
    )
    await db.commit()
    back = await service.get(db, picker.place)
    assert restored.version == back.version
    return back, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, picker: Picker) -> uuid.UUID:
    """Deletes the picker, and gives its row in the trash."""
    ident = picker.id
    await service.remove(db, picker.place, by=by)
    await db.commit()
    found = await db.scalar(select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == ident))
    assert found is not None
    return found


async def _uses(db: AsyncSession, picker_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        await db.scalars(
            text("SELECT image_id FROM media_use WHERE owner = :owner"),
            {"owner": service.owner(picker_id)},
        )
    )


async def _drop_image(db: AsyncSession, image: uuid.UUID) -> None:
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": image})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": image})
    await db.commit()


async def _read(db: AsyncSession, picker: Picker) -> dict[str, Any]:
    """The picker as the admin reads it, without what any save moves."""
    shown = await service.one(db, picker)
    return {key: value for key, value in shown.items() if key not in MOVES}


def _photo(image: uuid.UUID, blink: uuid.UUID | None = None) -> dict[str, str]:
    return {"image_id": str(image)} | ({"blink_image_id": str(blink)} if blink else {})


# --- an earlier save -------------------------------------------------------------------------


async def test_an_earlier_save_shows_what_changed_and_comes_back_whole(
    db: AsyncSession, place: str, pantry: Pantry, later: Any
) -> None:
    ana = await _editor(db)
    image, blink = await make_image(db), await make_image(db)
    tart = pantry.dishes.add("Oat tart")
    oat = {**OAT, "picture": _photo(image, blink), "about": dish(tart)}
    picker = await _save(db, place, ana, body(oat, RYE))
    before = await _read(db, picker)
    first, second = before["choices"]

    later(11)
    choices = await again(db, picker)
    changed = {
        **choices[1],
        "name": "Dark rye base",
        "allergens": {"heading": "Watch out", "text": "Contains rye and nuts."},
    }
    await _save(db, place, ana, body(changed, version=picker.version, lead="Another line."))
    assert await _uses(db, picker.id) == set()

    _, changes, _ = await revisions.shown(db, ana, await _version(db, picker.id, 1))
    then = {each.label: each.then for each in changes}
    assert set(then) == {"Line under it", "Choices"}
    assert then["Choices"] == (
        "Oat base\n"
        "Picture: A loaf (loaf.png), with a blink: A loaf (loaf.png)\n"
        "Color: Mint\n"
        "What changes: Oats in place of wheat.\n"
        "Note: Chewier.\n"
        "Allergens: Contains oats and sesame.\n"
        "On this site: Oat tart\n\n"
        "Rye base\n"
        "Picture: Rye\n"
        "Allergens: Contains rye."
    )

    picker, left = await _bring_back(db, ana, picker, 1)
    assert left == []
    now = await _read(db, picker)
    # The oat base was removed since: it's back with the id it had.
    assert [each["id"] for each in now["choices"]] == [first["id"], second["id"]]
    assert now == before
    assert await _uses(db, picker.id) == {image, blink}


async def test_on_the_site_only_a_publisher_brings_one_back_and_the_line_waits_for_a_look(
    db: AsyncSession, place: str, pantry: Pantry, later: Any
) -> None:
    ana, pat = await _editor(db), await _publisher(db)
    tart, pie = pantry.dishes.add("Oat tart"), pantry.dishes.add("Rye pie")
    picker = await _save(
        db, place, ana, body({**OAT, "about": dish(tart)}, {**RYE, "about": dish(pie)})
    )
    picker = await _publish(db, picker, pat)
    later(11)
    choices = await again(db, picker)
    choices[0]["allergens"] = {"heading": "", "text": "Contains oats and nuts."}
    picker = await _save(db, place, pat, body(*choices, version=picker.version), publishes=True)
    assert not (await service.one(db, picker))["needs_look"]

    with pytest.raises(Problem) as caught:
        await _bring_back(db, ana, picker, 1)
    assert caught.value.code == "swap-picker.needs_publish"
    await db.rollback()
    picker = await service.get(db, place)

    picker, left = await _bring_back(db, pat, picker, 1)
    assert (left, picker.status) == ([], "published")
    shown = await service.live(db, place)
    assert shown is not None
    assert shown["choices"][0]["allergens"]["text"] == "Contains oats and sesame."
    now = await service.one(db, picker)
    # The line of before was written for the dish as it was then: somebody reads it again.
    # The other choice came back as it stands, so its approval stands.
    assert [each["about"]["changed_since"] for each in now["choices"]] == [True, False]
    assert now["needs_look"]


async def test_what_cant_come_back_leaves_the_choice_as_it_is_now(
    db: AsyncSession, place: str, pantry: Pantry, later: Any, site_options: Any
) -> None:
    ana = await _editor(db)
    image, blink, narrow = (
        await make_image(db),
        await make_image(db),
        await make_image(db, width=640),
    )
    tart, pie = pantry.dishes.add("Oat tart"), pantry.dishes.add("Rye pie")
    corn = {**RYE, "name": "Corn base", "picture": _photo(narrow), "color": "mint"}
    picker = await _save(
        db,
        place,
        ana,
        body(
            {**OAT, "picture": _photo(image, blink), "about": dish(tart)},
            {**RYE, "picture": {"render": "rye"}},
            corn,
        ),
    )
    later(11)
    first, second, _third = await again(db, picker)
    first |= {"picture": {"render": "oat"}, "color": None, "about": dish(pie)}
    second |= {"picture": {"render": "oat"}}
    picker = await _save(db, place, ana, body(first, second, version=picker.version))

    await _drop_image(db, blink)
    await _drop_image(db, narrow)
    del pantry.dishes.rows[tart]
    kept = some_options(places=(Place(place, "the home page"),), colors=())
    site_options(some_options(places=kept.places, colors=(), renders=kept.renders[:1]))

    _, changes, _ = await revisions.shown(db, ana, await _version(db, picker.id, 1))
    assert {each.label: each.then for each in changes}["Choices"] == (
        "Oat base\n"
        "Picture: A loaf (loaf.png), with a blink: a deleted picture\n"
        "Color: one the site no longer has\n"
        "What changes: Oats in place of wheat.\n"
        "Note: Chewier.\n"
        "Allergens: Contains oats and sesame.\n"
        "On this site: something deleted\n\n"
        "Rye base\n"
        "Picture: a deleted picture\n"
        "Allergens: Contains rye.\n\n"
        "Corn base\n"
        "Picture: a deleted picture\n"
        "Color: one the site no longer has\n"
        "Allergens: Contains rye."
    )

    picker, left = await _bring_back(db, ana, picker, 1)
    assert left == [
        "the blink picture of Oat base",
        "the color of Oat base",
        "what Oat base is on this site",
        "the picture of Rye base",
        "the picture of Corn base",
        "the color of Corn base",
    ]
    oat, rye, back = (await service.one(db, picker))["choices"]
    assert (oat["held"]["image_id"], oat["held"]["blink_image_id"]) == (str(image), None)
    assert (oat["color"], oat["about"]["title"]) == (None, "Rye pie")
    assert rye["held"]["render"] == "oat"  # today's, since its own is gone from the site's code
    assert (back["name"], back["held"], back["color"]) == ("Corn base", None, None)


async def test_a_picker_that_needs_a_picture_stays_as_it_is_on_the_site(
    db: AsyncSession, place: str, later: Any
) -> None:
    """A version that can't stand on the site is refused whole, as a save is."""
    pat = await _publisher(db)
    image = await make_image(db)
    corn = {**RYE, "name": "Corn base", "picture": _photo(image)}
    picker = await _save(db, place, pat, body(OAT, RYE, corn))
    picker = await _publish(db, picker, pat)
    later(11)
    first, second, _third = await again(db, picker)
    picker = await _save(
        db, place, pat, body(first, second, version=picker.version), publishes=True
    )
    await _drop_image(db, image)
    with pytest.raises(Problem) as caught:
        await _bring_back(db, pat, picker, 1)
    assert caught.value.code == "swap-picker.not_ready"
    await db.rollback()
    shown = await service.live(db, place)
    assert shown is not None
    assert [each["name"] for each in shown["choices"]] == ["Oat base", "Rye base"]


async def test_a_save_that_didnt_happen_leaves_no_version(db: AsyncSession, place: str) -> None:
    ana = await _editor(db)
    picker = await _save(db, place, ana, body())
    held = picker.version
    with pytest.raises(Problem) as caught:
        await service.save(
            db, place, body(version=held + 1, title="Stale"), by=ana, publishes=False
        )
    assert caught.value.code == "swap-picker.changed"
    await db.rollback()
    picker = await service.get(db, place)
    listed = await revisions.listed(db, ana, TYPE, picker.id, cursor=None, limit=20)
    assert [each.number for each in listed.rows] == [1]


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_picker_comes_back_to_its_place_with_its_choices_ids(
    db: AsyncSession, place: str, pantry: Pantry
) -> None:
    ana, pat = await _editor(db), await _publisher(db)
    image = await make_image(db)
    tart = pantry.dishes.add("Oat tart")
    picker = await _save(
        db, place, ana, body({**OAT, "picture": _photo(image), "about": dish(tart)}, RYE)
    )
    picker = await _publish(db, picker, pat)
    await service.unpublish(db, place, by=pat)
    await db.commit()
    before = await _read(db, picker)
    ident, was = picker.id, picker.version

    held = await _delete(db, ana, picker)
    assert await service.at(db, place) is None
    assert await _uses(db, ident) == {image}

    row, _source, restored = await revisions.restore(db, ana, held)
    await db.commit()
    assert (row.thing_id, row.title, list(restored.left_out)) == (
        ident,
        service.name_of(place),
        [],
    )
    back = await service.get(db, place)
    assert (back.id, back.status) == (ident, "draft")
    assert back.version > was  # an editor left open on it is asked, never let over it
    assert await _read(db, back) == before
    assert await _uses(db, ident) == {image}
    again_live = await _publish(db, back, pat)
    assert again_live.status == "published"


async def test_a_place_with_a_new_picker_keeps_it(db: AsyncSession, place: str) -> None:
    ana = await _editor(db)
    first = await _save(db, place, ana, body(title="The first"))
    held = await _delete(db, ana, first)
    second = await _save(db, place, ana, body(title="The second"))
    with pytest.raises(Problem) as caught:
        await revisions.restore(db, ana, held)
    assert (caught.value.code, caught.value.status) == ("swap-picker.place_taken", 409)
    await db.rollback()
    picker = await service.get(db, place)
    assert picker.title == "The second"
    await _delete(db, ana, picker)
    assert second.place == place
    await revisions.restore(db, ana, held)
    await db.commit()
    assert (await service.get(db, place)).title == "The first"


async def test_restored_without_what_the_site_no_longer_has(
    db: AsyncSession, place: str, pantry: Pantry
) -> None:
    ana = await _editor(db)
    image = await make_image(db)
    tart = pantry.dishes.add("Oat tart")
    picker = await _save(
        db, place, ana, body({**OAT, "picture": _photo(image), "about": dish(tart)}, RYE)
    )
    held = await _delete(db, ana, picker)
    await _drop_image(db, image)
    del pantry.dishes.rows[tart]
    _row, _source, restored = await revisions.restore(db, ana, held)
    await db.commit()
    assert list(restored.left_out) == [
        "the picture of Oat base",
        "what Oat base is on this site",
    ]
    oat, _rye = (await service.one(db, await service.get(db, place)))["choices"]
    assert (oat["held"], oat["about"]) == (None, None)


async def test_restored_while_its_dishs_module_is_off_it_keeps_the_dish(
    db: AsyncSession, place: str, pantry: Pantry
) -> None:
    ana = await _editor(db)
    tart = pantry.dishes.add("Oat tart")
    picker = await _save(db, place, ana, body({**OAT, "about": dish(tart)}, RYE))
    held = await _delete(db, ana, picker)
    pantry.off()
    _row, _source, restored = await revisions.restore(db, ana, held)
    await db.commit()
    assert list(restored.left_out) == []
    oat, _rye = (await service.one(db, await service.get(db, place)))["choices"]
    assert (oat["about"]["id"], oat["about"]["title"]) == (str(tart), None)


async def test_deleted_forever_its_photos_are_free(db: AsyncSession, place: str) -> None:
    ana = await _editor(db)
    image = await make_image(db)
    picker = await _save(db, place, ana, body({**OAT, "picture": _photo(image)}, RYE))
    ident = picker.id
    held = await _delete(db, ana, picker)
    assert await _uses(db, ident) == {image}
    await revisions.delete_forever(db, ana, held)
    await db.commit()
    assert await _uses(db, ident) == set()
