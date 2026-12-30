"""A dish's earlier saves and the trash (`dishes.revisions`, hook 15, decision
0134): one brought back whole and what stays when it can't come, on the site
only by someone who may sign off, and a deleted dish back as it was, a draft
with its versions' own ids, which other modules point at."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from dishes import options, service
from dishes.models import Dish
from dishes.refs import REFS
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions
from kernel.models import Revision, Trash

from .conftest import make_image, make_person, make_role, new_dish, slug

pytestmark = pytest.mark.db

TYPE = service.CONTENT_TYPE
#: What a save moves, so says nothing of what came back.
MOVES = {"version", "updated_at"}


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
    return await make_person(db, "Ana Editor", role="editor")


async def _signer(db: AsyncSession) -> uuid.UUID:
    role = await make_role(db, service.MANAGE, service.SIGN_OFF)
    return await make_person(db, "Sam Signer", role=role)


async def _save(db: AsyncSession, dish: Dish, by: uuid.UUID, **fields: Any) -> Dish:
    saved = await service.change(db, dish.id, dish.version, fields, by=by, signs=True)
    await db.commit()
    return saved


async def _version(db: AsyncSession, dish_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == dish_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, dish_id: uuid.UUID, number: int
) -> tuple[Dish, list[str]]:
    now = await service.get(db, dish_id)
    restored = await revisions.bring_back(
        db, by, await _version(db, dish_id, number), version=now.version
    )
    await db.commit()
    dish = await service.get(db, dish_id)
    assert restored.version == dish.version
    return dish, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, dish_id: uuid.UUID) -> uuid.UUID:
    """Deletes the dish, and gives its row in the trash."""
    await service.remove(db, dish_id, by=by)
    await db.commit()
    found = await db.scalar(select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == dish_id))
    assert found is not None
    return found


async def _restore(db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID) -> tuple[Dish, list[str]]:
    row, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return await service.get(db, row.thing_id), list(restored.left_out)


async def _uses(db: AsyncSession, dish_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        await db.scalars(
            text("SELECT image_id FROM media_use WHERE owner = :owner"),
            {"owner": service.owner(dish_id)},
        )
    )


async def _read(db: AsyncSession, dish: Dish, *also: str) -> dict[str, Any]:
    """The dish as the admin reads it, without what any save moves."""
    shown = await service.one(db, dish)
    return {key: value for key, value in shown.items() if key not in MOVES | set(also)}


async def _drop_image(db: AsyncSession, image: uuid.UUID) -> None:
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": image})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": image})
    await db.commit()


def _photo(image: uuid.UUID, blink: uuid.UUID | None = None) -> dict[str, str]:
    return {"image_id": str(image)} | ({"blink_image_id": str(blink)} if blink else {})


# --- an earlier save -------------------------------------------------------------------------


async def test_an_earlier_save_shows_what_changed_and_comes_back_whole(
    db: AsyncSession, later: Any, said: list[tuple[str, Any]]
) -> None:
    ana = await _editor(db)
    first, blink = await make_image(db, "A whole tart"), await make_image(db, "The same, lit")
    old, new = slug(), slug()
    dish = await new_dish(
        db, live=False, by=ana, slug=old, picture=_photo(first, blink), home="wide"
    )
    was = await _read(db, dish)
    ids = [each["id"] for each in was["versions"]]
    later(11)
    await _save(
        db,
        dish,
        ana,
        name="Plum tart",
        slug=new,
        tagline="",
        summary="Another tart.",
        allergens="Contains wheat, milk and nuts.",
        parts=[{"name": "Plums", "job": "", "picture": None}],
        versions=[{"id": ids[1], "name": "Small plates", "change": ""}],
        picture={"render": "tart"},
        color=None,
        home=None,
    )
    _, changes, _ = await revisions.shown(db, ana, await _version(db, dish.id, 1))
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Name", "Tomato tart", "Plum tart"),
        ("Address", f"/dishes/{old}", f"/dishes/{new}"),
        ("Tagline", "Late summer, on a plate.", ""),
        ("Summary", "A crisp open tart.\n\nSlow-roasted tomatoes on top.", "Another tart."),
        ("Allergens", "Contains wheat and milk.", "Contains wheat, milk and nuts."),
        (
            "What's in it",
            "Roasted tomatoes: Bring the sweetness\nRye crust: Stays crisp (Rye crust)",
            "Plums",
        ),
        (
            "Versions",
            "Dairy-free: Almond cheese instead\nSmall plates: Made four to a tray",
            "Small plates",
        ),
        (
            "Picture",
            "A whole tart (dish.png), with a blink: The same, lit (dish.png)",
            "Tomato tart",
        ),
        ("Color", "Mint", ""),
        ("On the home page", "Wide tile", ""),
    ]
    back, left = await _bring_back(db, ana, dish.id, 1)
    assert left == []
    assert await _read(db, back) == was, "the version taken off has the id it had"
    assert await _uses(db, dish.id) == {first, blink}
    # Told that the version was gone, a module that points at it finds it again by its id.
    assert [(name, str(payload.id)) for name, payload in said] == [
        ("dishes.version.deleted", ids[0])
    ]
    found = await REFS[1].find(db, [uuid.UUID(ids[0])])
    assert [each.title for each in found.values()] == ["Tomato tart: Dairy-free"]


async def test_what_cant_come_stays_as_it_is_and_is_named(
    db: AsyncSession, later: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await _editor(db)
    photo, blink, crust = [await make_image(db, each) for each in ("One", "Two", "Three")]
    old, new = slug(), slug()
    dish = await new_dish(
        db,
        live=False,
        by=ana,
        slug=old,
        home="wide",
        picture=_photo(photo),
        parts=[
            {"name": "Crust", "job": "", "picture": _photo(crust)},
            {"name": "Plums", "job": "", "picture": _photo(crust, blink)},
            {"name": "Top", "job": "", "picture": {"render": "crust"}},
        ],
    )
    later(11)
    dish = await _save(
        db, dish, ana, slug=new, picture={"render": "tart"}, parts=[], color=None, home="small"
    )
    await new_dish(db, live=False, slug=old)
    await _drop_image(db, photo)
    await _drop_image(db, blink)
    tart = options.given().render("tart")
    assert tart is not None
    fewer = options.Options(renders=(tart,), home=options.given().home[1:])
    monkeypatch.setattr(options, "site_options", lambda module_id: fewer)

    _, changes, _ = await revisions.shown(db, ana, await _version(db, dish.id, 1))
    then = {each.label: each.then for each in changes}
    assert then["Picture"] == "A deleted picture"
    assert then["What's in it"] == (
        "Crust (Three (dish.png))\n"
        "Plums (Three (dish.png), with a blink: a deleted picture)\n"
        "Top (A deleted picture)"
    )
    assert then["Color"] == "A color the site no longer has"
    assert then["On the home page"] == "A place the site no longer has"
    back, left = await _bring_back(db, ana, dish.id, 1)
    assert left == [
        f"the address /dishes/{old}",
        "the color",
        "its place on the home page",
        "the picture of the dish",
        "the blink picture of Plums",
        "the picture of Top",
    ]
    now = await service.one(db, back)
    assert (now["slug"], now["color"], now["home"]) == (new, None, "small")
    assert now["choice"]["render"] == "tart"
    held = [each["choice"] and each["choice"]["image_id"] for each in now["parts"]]
    assert held == [str(crust), str(crust), None]


async def test_one_that_was_on_the_site_keeps_its_address(db: AsyncSession, later: Any) -> None:
    ana = await _editor(db)
    dish = await new_dish(db, live=False, by=ana, slug=(old := slug()))
    later(11)
    dish = await _save(db, dish, ana, slug=(new := slug()))
    await service.sign_off(db, dish.id, dish.version, by=await _signer(db))
    await service.take_down(db, dish.id, by=ana)
    await db.commit()
    back, left = await _bring_back(db, ana, dish.id, 1)
    assert (back.slug, left) == (new, [f"the address /dishes/{old}"])


async def test_on_the_site_only_a_signer_brings_one_back_and_it_is_their_sign_off(
    db: AsyncSession, later: Any
) -> None:
    ana, sam = await _editor(db), await _signer(db)
    dish = await new_dish(db, by=sam)
    later(11)
    dish = await _save(db, dish, sam, allergens="Contains wheat, milk and nuts.")
    dish_id, before = dish.id, dish.signed_off_at
    later(11)
    with pytest.raises(Problem) as refused:
        await _bring_back(db, ana, dish_id, 1)
    assert (refused.value.code, refused.value.status) == ("dishes.signed_off", 403)
    await db.rollback()
    back, left = await _bring_back(db, sam, dish_id, 1)
    assert (back.allergens, left) == ("Contains wheat and milk.", [])
    assert back.signed_off_by == sam
    assert before is not None
    assert back.signed_off_at is not None
    assert back.signed_off_at > before


async def test_on_the_site_one_that_lacks_what_it_needs_is_refused(
    db: AsyncSession, later: Any
) -> None:
    sam = await _signer(db)
    dish = await new_dish(db, live=False, by=sam, allergens="")
    later(11)
    dish = await _save(db, dish, sam, allergens="Contains milk.")
    await service.sign_off(db, dish.id, dish.version, by=sam)
    await db.commit()
    with pytest.raises(Problem) as refused:
        await _bring_back(db, sam, dish.id, 1)
    assert refused.value.code == "dishes.not_ready"
    assert list(refused.value.errors) == ["allergens"]


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_dish_comes_back_as_it_was_a_draft(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    ana, sam = await _editor(db), await _signer(db)
    photo, blink = await make_image(db), await make_image(db)
    dish = await new_dish(db, by=sam, picture=_photo(photo, blink), home="wide")
    address = dish.slug
    await service.take_down(db, dish.id, by=ana)
    await db.commit()
    was, place, version = await _read(db, dish), dish.position, dish.version
    ids = [uuid.UUID(each["id"]) for each in was["versions"]]
    trashed = await _delete(db, ana, dish.id)
    assert await _uses(db, dish.id) == {photo, blink}, "the library keeps its photos meanwhile"
    assert await revisions.trashed(db, "dishes.version", ids) == set(ids)
    assert not [name for name, _ in said if name.startswith("dishes.")]

    back, left = await _restore(db, ana, trashed)
    assert left == []
    assert await _read(db, back) == was
    assert was["slug_fixed"] is True, "it has been on the site, so its address stays"
    assert (back.slug, back.position, back.version) == (address, place, version + 1)
    assert (back.status, back.signed_off_by, back.signed_off_at) == ("draft", None, None)
    assert await _uses(db, back.id) == {photo, blink}


async def test_a_restored_dish_takes_the_next_address_and_goes_without_what_left(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await _editor(db)
    photo = await make_image(db)
    dish = await new_dish(
        db,
        live=False,
        by=ana,
        slug=(old := slug()),
        home="wide",
        picture=_photo(photo),
        parts=[{"name": "Top", "job": "", "picture": {"render": "crust"}}],
    )
    trashed = await _delete(db, ana, dish.id)
    await new_dish(db, live=False, slug=old)
    await _drop_image(db, photo)
    monkeypatch.setattr(options, "site_options", lambda module_id: options.Options())
    back, left = await _restore(db, ana, trashed)
    assert left == [
        f"the address /dishes/{old}",
        "the color",
        "its place on the home page",
        "the picture of the dish",
        "the picture of Top",
    ]
    now = await service.one(db, back)
    assert (now["slug"], now["choice"], now["color"], now["home"]) == (f"{old}-2", None, None, None)
    assert [(each["name"], each["choice"]) for each in now["parts"]] == [("Top", None)]


async def test_a_full_list_holds_a_restore_back(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dishes import revisions as ours

    ana = await _editor(db)
    trashed = await _delete(db, ana, (await new_dish(db, live=False, by=ana)).id)
    await new_dish(db, live=False)
    monkeypatch.setattr(ours, "MAX_DISHES", 1)
    with pytest.raises(Problem) as refused:
        await revisions.restore(db, ana, trashed)
    assert (refused.value.code, refused.value.status) == ("dishes.too_many", 409)
    await db.rollback()
    assert await db.scalar(select(Trash.id).where(Trash.id == trashed)) == trashed


async def test_let_go_its_photos_are_free_and_others_are_told(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    ana = await _editor(db)
    dish = await new_dish(db, live=False, by=ana, picture=_photo(await make_image(db)))
    ids = [uuid.UUID(each["id"]) for each in (await service.one(db, dish))["versions"]]
    trashed = await _delete(db, ana, dish.id)
    said.clear()
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await _uses(db, dish.id) == set()
    assert [(name, payload.id) for name, payload in said] == [
        *(("dishes.version.deleted", each) for each in ids),
        ("dishes.dish.deleted", dish.id),
    ]
