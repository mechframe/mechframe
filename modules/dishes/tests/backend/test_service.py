"""dishes' service (`dev plans/contracts/dishes.md` §2, §7): a draft, its
sign-off, who may change what's showing, taking down and deleting, versions
that keep their ids, pictures of both kinds, and the order."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
from dishes import service
from dishes.models import Dish, Part, Version
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem
from kernel.models import SearchDocument

from .conftest import FILES, READY, make_image, make_person, new_dish, slug

pytestmark = pytest.mark.db


async def _save(db: AsyncSession, dish: Dish, *, signs: bool = True, **fields: Any) -> Dish:
    by = fields.pop("by", None) or await make_person(db)
    saved = await service.change(db, dish.id, dish.version, fields, by=by, signs=signs)
    await db.commit()
    return saved


async def _refused(work: Any) -> Problem:
    with pytest.raises(Problem) as caught:
        await work
    return caught.value


async def _uses(db: AsyncSession, dish: Dish) -> set[uuid.UUID]:
    rows = await db.scalars(
        text("SELECT image_id FROM media_use WHERE owner = :owner"),
        {"owner": service.owner(dish.id)},
    )
    return set(rows)


# --- a draft ---------------------------------------------------------------------------------


async def test_a_new_dish_is_a_draft_last_in_the_order(db: AsyncSession) -> None:
    by = await make_person(db)
    first = await service.create(db, "Mom's pie", None, by=by)
    second = await service.create(db, "Mom's pie", None, by=by)
    await db.commit()
    assert first.slug.startswith("moms-pie")
    assert second.slug != first.slug
    assert second.position == first.position + 1
    shown = await service.one(db, first)
    assert shown["status"] == "draft"
    assert shown["missing"] == ["summary", "picture", "allergens"]
    assert (shown["path"], shown["signed_off"], shown["slug_fixed"]) == (None, None, False)
    assert await service.live(db, first.slug) is None


async def test_a_name_with_no_letters_still_has_an_address(db: AsyncSession) -> None:
    dish = await service.create(db, "🍅", None, by=await make_person(db))
    assert dish.slug.startswith("dish")
    await db.rollback()


async def test_two_dishes_added_at_once_by_one_name_each_get_an_address(
    database: Database, db: AsyncSession
) -> None:
    by = await make_person(db)
    name = f"Tart {uuid.uuid4().hex[:8]}"
    async with database.sessions() as other:
        first = await service.create(db, name, None, by=by)
        waiting = asyncio.create_task(service.create(other, name, None, by=by))
        await asyncio.sleep(0.2)  # it queues behind the first, which hasn't committed
        await db.commit()
        second = await waiting
        await other.commit()
    assert second.slug == f"{first.slug}-2"
    assert second.position == first.position + 1


async def test_a_slug_another_dish_has_is_refused(db: AsyncSession) -> None:
    one, two = await new_dish(db, live=False), await new_dish(db, live=False)
    by = await make_person(db)
    assert (await _refused(service.create(db, "Pie", one.slug, by=by))).code == "dishes.slug_taken"
    problem = await _refused(
        service.change(db, two.id, two.version, {"slug": one.slug}, by=by, signs=True)
    )
    assert (problem.code, problem.status) == ("dishes.slug_taken", 409)


async def test_a_site_holds_so_many_dishes(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await new_dish(db, live=False)
    monkeypatch.setattr(service, "MAX_DISHES", 1)
    problem = await _refused(service.create(db, "One more", None, by=await make_person(db)))
    assert problem.code == "dishes.too_many"


# --- signing off -----------------------------------------------------------------------------


async def test_signing_off_publishes_it_and_keeps_who_and_when(db: AsyncSession) -> None:
    signer = await make_person(db, "Ana Ruiz")
    dish = await new_dish(db, live=False)
    assert await service.live(db, dish.slug) is None
    await service.sign_off(db, dish.id, dish.version, by=signer)
    await db.commit()
    shown = await service.one(db, dish)
    assert shown["status"] == "published"
    assert shown["signed_off"]["by"] == {"id": str(signer), "name": "Ana Ruiz"}
    assert shown["signed_off"]["at"] == dish.signed_off_at.isoformat()
    assert (shown["path"], shown["slug_fixed"]) == (f"/dishes/{dish.slug}", True)
    assert await service.live(db, dish.slug) is not None
    # A second tap changes nothing.
    before = dish.signed_off_at
    await service.sign_off(db, dish.id, dish.version, by=await make_person(db))
    assert (dish.signed_off_by, dish.signed_off_at) == (signer, before)


async def test_a_stale_sign_off_publishes_nothing(db: AsyncSession) -> None:
    dish = await new_dish(db, live=False)
    read = dish.version
    await _save(db, dish, allergens="Contains nuts.")
    problem = await _refused(service.sign_off(db, dish.id, read, by=await make_person(db)))
    assert (problem.code, problem.status) == ("dishes.changed", 409)
    assert problem.extra["dish"]["allergens"] == "Contains nuts."
    assert dish.status == "draft"


@pytest.mark.parametrize("lacks", ["summary", "allergens", "picture"])
async def test_a_dish_lacking_what_the_site_needs_isnt_signed_off(
    db: AsyncSession, lacks: str
) -> None:
    dish = await new_dish(db, live=False, **{lacks: None if lacks == "picture" else ""})
    assert (await service.one(db, dish))["missing"] == [lacks]
    problem = await _refused(service.sign_off(db, dish.id, dish.version, by=await make_person(db)))
    assert (problem.code, problem.status) == ("dishes.not_ready", 422)
    assert set(problem.errors or {}) == {lacks}
    assert dish.status == "draft"


async def test_the_table_itself_refuses_a_dish_nobody_signed_off(db: AsyncSession) -> None:
    dish = await new_dish(db, live=False)
    dish_id = dish.id
    for sets, name in (
        ("status = 'published', published_at = now()", "signed_off"),
        ("status = 'scheduled', publish_at = now()", "never_scheduled"),
        ("image_id = gen_random_uuid()", "one_picture"),
        ("blink_image_id = gen_random_uuid()", "blink_with_photo"),
    ):
        with pytest.raises(IntegrityError, match=name):
            await db.execute(
                text(f"UPDATE dishes_dish SET {sets} WHERE id = :id"),  # noqa: S608
                {"id": dish_id},
            )
        await db.rollback()


# --- a published dish ------------------------------------------------------------------------


async def test_changing_whats_showing_takes_a_signer_and_signs_it_off_again(
    db: AsyncSession,
) -> None:
    dish = await new_dish(db)
    first = dish.signed_off_at
    problem = await _refused(_save(db, dish, signs=False, allergens="Nothing."))
    assert (problem.code, problem.status) == ("dishes.signed_off", 403)
    await db.rollback()
    await db.refresh(dish)
    signer = await make_person(db)
    await _save(db, dish, by=signer, allergens="Contains wheat, milk and nuts.")
    assert dish.signed_off_by == signer
    assert dish.signed_off_at > first
    found = await db.get(SearchDocument, (service.CONTENT_TYPE, dish.id))
    assert found is not None
    assert "milk and nuts" in found.body


async def test_a_published_dish_never_loses_what_the_site_needs(db: AsyncSession) -> None:
    dish = await new_dish(db)
    for fields in ({"allergens": ""}, {"summary": ""}, {"picture": None}):
        assert (await _refused(_save(db, dish, **fields))).code == "dishes.not_ready"
        await db.rollback()
        await db.refresh(dish)


async def test_a_dropped_picture_doesnt_hold_up_a_published_dishs_allergen_line(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The site's code dropped the render since: the save doesn't touch the
    picture, and people rely on the line it corrects (cubic on #324)."""
    from dishes import options

    dish = await new_dish(db)
    monkeypatch.setattr(options, "site_options", lambda module_id: None)
    assert (await service.one(db, dish))["missing"] == ["picture"]
    await _save(db, dish, allergens="Contains wheat, milk and nuts.")
    assert (dish.status, dish.allergens) == ("published", "Contains wheat, milk and nuts.")
    assert (await _refused(_save(db, dish, picture=None))).code == "dishes.not_ready"


async def test_its_order_and_home_page_place_leave_the_sign_off_alone(db: AsyncSession) -> None:
    dish = await new_dish(db)
    signed = (dish.signed_off_by, dish.signed_off_at)
    await _save(db, dish, signs=False, home="wide")
    ids = [str(each) for each in await db.scalars(select(Dish.id).order_by(Dish.position))]
    await service.reorder(db, list(reversed(ids)), by=await make_person(db))
    await db.commit()
    await db.refresh(dish)
    assert dish.home == "wide"
    assert (dish.signed_off_by, dish.signed_off_at) == signed


async def test_a_save_that_changes_nothing_signs_nothing(db: AsyncSession) -> None:
    dish = await new_dish(db)
    version, signed = dish.version, dish.signed_off_at
    now = await service.one(db, dish)
    same = {
        "name": now["name"],
        "summary": now["summary"],
        "slug": None,
        "color": now["color"],
        "picture": {"render": "tart"},
        "parts": [
            {"name": each["name"], "job": each["job"], "picture": each["choice"]}
            for each in now["parts"]
        ],
        "versions": now["versions"],
    }
    await _save(db, dish, signs=False, **same)
    assert (dish.version, dish.signed_off_at) == (version, signed)


async def test_its_address_stays_once_it_has_been_on_the_site(db: AsyncSession) -> None:
    dish = await new_dish(db)
    assert (await _refused(_save(db, dish, slug=slug()))).code == "dishes.slug_fixed"
    await db.rollback()
    await db.refresh(dish)
    await service.take_down(db, dish.id, by=await make_person(db))
    await db.commit()
    assert (await _refused(_save(db, dish, slug=slug()))).code == "dishes.slug_fixed"


async def test_taking_it_down_ends_the_sign_off(db: AsyncSession) -> None:
    dish = await new_dish(db)
    by = await make_person(db)
    await service.take_down(db, dish.id, by=by)
    await db.commit()
    assert (dish.status, dish.signed_off_by, dish.signed_off_at) == ("draft", None, None)
    assert await service.live(db, dish.slug) is None
    assert await db.get(SearchDocument, (service.CONTENT_TYPE, dish.id)) is None
    await service.take_down(db, dish.id, by=by)  # again, and nothing happens
    await service.sign_off(db, dish.id, dish.version, by=by)
    await db.commit()
    assert dish.signed_off_by == by


# --- saves -----------------------------------------------------------------------------------


async def test_a_stale_save_gives_the_dish_as_it_is_now(db: AsyncSession) -> None:
    dish = await new_dish(db, live=False)
    read = dish.version
    await _save(db, dish, tagline="Newer words.")
    problem = await _refused(
        service.change(db, dish.id, read, {"tagline": "Mine"}, by=uuid.uuid4(), signs=True)
    )
    assert problem.code == "dishes.changed"
    assert problem.extra["dish"]["tagline"] == "Newer words."


async def test_a_version_keeps_its_id_through_renames_edits_and_moves(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    dish = await new_dish(db)
    one, two = (await service.one(db, dish))["versions"]
    await _save(
        db,
        dish,
        versions=[
            {"id": two["id"], "name": "Party tray", "change": two["change"]},
            {"name": "Nut-free", "change": "Seeds instead"},
            {"id": one["id"], "name": one["name"], "change": "Oat cheese instead"},
        ],
    )
    now = (await service.one(db, dish))["versions"]
    assert [each["name"] for each in now] == ["Party tray", "Nut-free", "Dairy-free"]
    assert (now[0]["id"], now[2]["id"]) == (two["id"], one["id"])
    assert now[2]["change"] == "Oat cheese instead"
    assert [name for name, _ in said if name.startswith("dishes.")] == []
    # One left out is gone, and says so; an id that isn't this dish's, or one named twice, is 422.
    await _save(db, dish, versions=[now[0]])
    assert {str(payload.id) for name, payload in said if name == "dishes.version.deleted"} == {
        now[1]["id"],
        now[2]["id"],
    }
    for wrong in (
        [{"id": str(uuid.uuid4()), "name": "x", "change": ""}],
        [now[0], now[0]],
        [{"id": "nope", "name": "x", "change": ""}],
    ):
        assert (await _refused(_save(db, dish, versions=wrong))).status == 422
        await db.rollback()
        await db.refresh(dish)


async def test_parts_are_kept_whole_and_in_order(db: AsyncSession) -> None:
    dish = await new_dish(db, live=False)
    await _save(
        db,
        dish,
        parts=[
            {"name": "Herbed cheese", "job": "Keeps it soft", "picture": None},
            READY["parts"][1],
            READY["parts"][0],
        ],
    )
    shown = await service.shown(db, dish)
    assert [each["name"] for each in shown["parts"]] == [
        "Herbed cheese",
        "Rye crust",
        "Roasted tomatoes",
    ]
    assert shown["parts"][1]["picture"]["url"] == "/renders/crust.webp"
    await _save(db, dish, parts=[])
    assert (await service.shown(db, dish))["parts"] == []


async def test_a_key_the_site_doesnt_name_is_refused_and_a_dropped_one_isnt_shown(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    dish = await new_dish(db, home="wide")
    for field, value, code in (
        ("color", "plum", "dishes.unknown_color"),
        ("home", "tall", "dishes.unknown_home"),
        ("picture", {"render": "pie"}, "dishes.unknown_render"),
    ):
        problem = await _refused(_save(db, dish, **{field: value}))
        assert (problem.code, problem.status) == (code, 422)
        await db.rollback()
        await db.refresh(dish)
    assert [each.id for each in await service.published(db, home=True)].count(dish.id) == 1
    from dishes import options

    monkeypatch.setattr(options, "site_options", lambda module_id: None)
    shown = await service.shown(db, dish)
    assert (shown["color"], shown["home"], shown["picture"]) == (None, None, None)
    assert await service.published(db, home=True) == []
    # The editor still sees what it keeps, and a save that doesn't touch it goes through.
    editor = await service.one(db, dish)
    assert (editor["color"], editor["choice"]["render"]) == ("mint", "tart")


# --- pictures --------------------------------------------------------------------------------


async def test_a_render_and_a_photo_answer_one_shape(db: AsyncSession) -> None:
    image, blink = await make_image(db), await make_image(db)
    drawn = await new_dish(db)
    photo = await new_dish(
        db, picture={"image_id": str(image), "blink_image_id": str(blink)}, parts=[]
    )
    plain = await new_dish(db, picture={"image_id": str(image)}, parts=[])
    first, second, third = [
        each["picture"] for each in await service.cards(db, [drawn, photo, plain])
    ]
    assert first.keys() == second.keys() == third.keys()
    assert first["blink"].keys() == second["blink"].keys()
    assert third["blink"] is None
    assert (first["kind"], first["id"], first["srcset"]) == ("render", "tart", "")
    assert (second["kind"], second["id"], second["alt"]) == ("photo", str(image), "A dish")
    assert second["url"].startswith(FILES)
    assert (second["blink"]["width"], second["blink"]["height"]) == (1200, 900)


async def test_a_second_frame_is_exactly_the_pictures_size(db: AsyncSession) -> None:
    dish = await new_dish(db, live=False)
    image, small = await make_image(db), await make_image(db, width=1199)
    for sent, code in (
        ({"image_id": str(image), "blink_image_id": str(small)}, "dishes.blink_size"),
        ({"image_id": str(uuid.uuid4())}, "dishes.image_not_found"),
        ({"image_id": "nope"}, "kernel.invalid_request"),
    ):
        assert (await _refused(_save(db, dish, picture=sent))).code == code
        await db.rollback()
        await db.refresh(dish)


async def test_the_library_knows_where_each_photo_is_used(db: AsyncSession) -> None:
    whole, part, other = [await make_image(db) for _ in range(3)]
    dish = await new_dish(
        db,
        live=False,
        picture={"image_id": str(whole)},
        parts=[{"name": "Crust", "job": "", "picture": {"image_id": str(part)}}],
    )
    assert await _uses(db, dish) == {whole, part}
    await _save(db, dish, picture={"image_id": str(other)})
    assert await _uses(db, dish) == {other, part}
    await _save(db, dish, parts=[], picture={"render": "tart"})
    assert await _uses(db, dish) == set()


# --- the order, and deleting -----------------------------------------------------------------


async def test_an_order_names_every_dish_once(db: AsyncSession) -> None:
    one, two = await new_dish(db, live=False), await new_dish(db, live=False)
    by = await make_person(db)
    first, second = str(two.id), str(one.id)
    ids = [str(each) for each in await db.scalars(select(Dish.id).order_by(Dish.position))]
    for wrong in (ids[:-1], [*ids, ids[0]], [*ids[:-1], str(uuid.uuid4())]):
        assert (await _refused(service.reorder(db, wrong, by=by))).code == "dishes.order_mismatch"
        await db.rollback()
    swapped = [first, second, *[each for each in ids if each not in (first, second)]]
    await service.reorder(db, swapped, by=by)
    await db.commit()
    assert [each["id"] for each in await service.every(db)][:2] == swapped[:2]


async def test_a_published_dish_isnt_deleted_and_a_draft_leaves_nothing(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    dish = await new_dish(db, picture={"image_id": str(await make_image(db))})
    by = await make_person(db)
    assert (await _refused(service.remove(db, dish.id, by=by))).code == "dishes.published"
    await db.rollback()
    await db.refresh(dish)
    dish_id, versions = dish.id, (await service.one(db, dish))["versions"]
    await service.take_down(db, dish_id, by=by)
    await service.remove(db, dish_id, by=by)
    await db.commit()
    for model in (Part, Version):
        count = select(func.count()).select_from(model).where(model.dish_id == dish_id)
        assert await db.scalar(count) == 0
    assert (
        await db.scalar(
            text("SELECT count(*) FROM media_use WHERE owner = :owner"),
            {"owner": service.owner(dish_id)},
        )
        == 0
    )
    assert [name for name, _ in said].count("dishes.version.deleted") == len(versions)
    assert ("dishes.dish.deleted", dish_id) in [(name, payload.id) for name, payload in said]
    actions = await db.scalars(
        text(
            "SELECT action FROM kernel_audit_event WHERE target_id = :id AND action LIKE 'dishes.%' "
            "ORDER BY id"
        ),
        {"id": str(dish_id)},
    )
    assert list(actions)[-1] == "dishes.dish.deleted"
    assert (await _refused(service.get(db, dish_id))).status == 404
