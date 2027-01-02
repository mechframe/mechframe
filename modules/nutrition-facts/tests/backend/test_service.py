"""nutrition-facts' service (`dev plans/contracts/nutrition-facts.md` §2): one
panel for a thing, what it takes to go live, estimates, the flag when the
thing changes later, and that a visitor's read holds rounded amounts alone."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from nutrition_facts import service
from nutrition_facts.models import Panel
from nutrition_facts.options import Options
from nutrition_facts.schemas import PanelChange, PanelSourceBody
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem

from ..conftest import make_person
from .conftest import SIGNED, Pantry

pytestmark = pytest.mark.db

LAB = {"kind": "lab", "name": "Acme Labs, report 12", "url": None, "date": "2026-11-30"}
DATABASE = {"kind": "database", "name": "USDA FoodData Central", "url": None, "date": None}
VALUES: dict[str, Any] = {
    "calories": {"amount": 231.4, "estimated": False},
    "total_fat": {"amount": 12.345, "estimated": False},
    "saturated_fat": {"amount": 7.1, "estimated": True},
}
READY: dict[str, Any] = {"serving": "1 slice (100 g)", "sources": [LAB], "values": VALUES}


async def draft(
    db: AsyncSession, pantry: Pantry, *, about: uuid.UUID | None = None, **fields: Any
) -> tuple[Panel, uuid.UUID]:
    """A panel for a dish, holding `fields` over what going live takes; and who made it."""
    by = await make_person(db)
    ident = about or pantry.dishes.add(f"Tart {uuid.uuid4().hex[:8]}")
    panel = await service.create(db, {"type": "pantry.dish", "id": str(ident)}, by=by)
    panel = await service.change(
        db, panel.id, panel.version, {**READY, **fields}, by=by, publishes=True
    )
    return panel, by


async def on_the_site(
    db: AsyncSession, pantry: Pantry, *, about: uuid.UUID | None = None, **fields: Any
) -> tuple[Panel, uuid.UUID]:
    panel, by = await draft(db, pantry, about=about, **fields)
    changed = pantry.dishes.rows[panel.about_id].changed
    seen = changed.isoformat() if changed else None
    return await service.publish(db, panel.id, panel.version, seen, by=by), by


async def refused(waiting: Any) -> Problem:
    with pytest.raises(Problem) as caught:
        await waiting
    return caught.value


# --- adding one --------------------------------------------------------------------------------


async def test_a_new_panel_is_an_empty_draft_that_names_what_it_lacks(
    db: AsyncSession, pantry: Pantry
) -> None:
    by = await make_person(db)
    dish = pantry.dishes.add("Banana bread")
    panel = await service.create(db, {"type": "pantry.dish", "id": str(dish)}, by=by)
    shown = await service.one(db, panel)
    assert (shown["status"], shown["version"], shown["serving"]) == ("draft", 1, "")
    assert (shown["values"], shown["sources"], shown["rows"]) == ({}, [], [])
    assert shown["missing"] == ["serving", "source", "calories"]
    assert shown["about"] == {
        "type": "pantry.dish",
        "id": str(dish),
        "title": "Banana bread",
        "line": "A dish",
        "state": "live",
        "path": "/dishes/tart",
        "changed": SIGNED.isoformat(),
    }


async def test_a_thing_has_one_panel_at_most(db: AsyncSession, pantry: Pantry) -> None:
    panel, by = await draft(db, pantry)
    about = {"type": "pantry.dish", "id": str(panel.about_id)}
    again = await refused(service.create(db, about, by=by))
    assert (again.status, again.code) == (409, "nutrition-facts.exists")
    assert again.extra == {"panel": str(panel.id)}
    # A jar's panel is its own: another type, another thing.
    jar = pantry.jars.add("Jam")
    assert (await service.create(db, {"type": "pantry.jar", "id": str(jar)}, by=by)).id != panel.id


async def test_two_people_adding_the_same_panel_at_once_make_one(
    db: AsyncSession, pantry: Pantry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The constraint holds what the read before it can miss."""
    panel, by = await draft(db, pantry)
    real = db.scalar

    async def blind(statement: Any, *args: Any, **kwargs: Any) -> Any:
        found = await real(statement, *args, **kwargs)
        return None if found == panel.id else found

    monkeypatch.setattr(db, "scalar", blind)
    about = {"type": "pantry.dish", "id": str(panel.about_id)}
    assert (await refused(service.create(db, about, by=by))).code == "nutrition-facts.exists"


async def test_a_panel_is_only_for_something_a_site_offers(
    db: AsyncSession, pantry: Pantry, site_options: Any
) -> None:
    by = await make_person(db)
    jar = str(pantry.jars.add("Jam"))
    gone = await refused(service.create(db, {"type": "pantry.jar", "id": str(uuid.uuid4())}, by=by))
    assert gone.code == "nutrition-facts.about_not_found"
    mistyped = await refused(service.create(db, {"type": "pantry.jar", "id": "jam"}, by=by))
    assert mistyped.status == 422
    unknown = await refused(service.create(db, {"type": "pantry.tin", "id": jar}, by=by))
    assert unknown.code == "nutrition-facts.about_not_allowed"
    site_options(Options(about=("pantry.dish",)))
    assert await service.kinds(db) == {"pantry.dish": "Dishes"}
    named = await refused(service.create(db, {"type": "pantry.jar", "id": jar}, by=by))
    assert named.code == "nutrition-facts.about_not_allowed"


async def test_a_site_holds_so_many_panels(
    db: AsyncSession, pantry: Pantry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MAX_PANELS", 0)
    by = await make_person(db)
    about = {"type": "pantry.dish", "id": str(pantry.dishes.add("Pie"))}
    assert (await refused(service.create(db, about, by=by))).code == "nutrition-facts.too_many"


async def test_the_picker_says_which_things_have_a_panel(db: AsyncSession, pantry: Pantry) -> None:
    panel, _by = await draft(db, pantry)
    word = uuid.uuid4().hex[:8]
    bare = pantry.dishes.add(f"{word} bread", live=False)
    page = await service.choices(db, "pantry.dish", None, None)
    assert {each["type"] for each in page["types"]} == {"pantry.dish", "pantry.jar"}
    have = {each["id"]: (each["panel"], each["live"]) for each in page["items"]}
    assert have == {str(panel.about_id): (str(panel.id), True), str(bare): (None, False)}
    assert [
        each["id"] for each in (await service.choices(db, "pantry.dish", word, None))["items"]
    ] == [str(bare)]
    assert (await service.choices(db, None, None, None))["items"] == []
    assert (await refused(service.choices(db, "pantry.tin", None, None))).status == 422
    assert (await refused(service.choices(db, "pantry.dish", None, "x"))).status == 422


# --- saving ------------------------------------------------------------------------------------


async def test_a_save_changes_only_what_it_sends_and_a_stale_one_gets_the_panel_now(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await draft(db, pantry)
    before = panel.version
    await service.change(db, panel.id, before, {"serving": "1 cup"}, by=by, publishes=False)
    assert (panel.serving, len(panel.sources), len(panel.amounts)) == ("1 cup", 1, 3)
    stale = await refused(
        service.change(db, panel.id, before, {"serving": "2"}, by=by, publishes=False)
    )
    assert (stale.status, stale.code) == (409, "nutrition-facts.changed")
    assert stale.extra is not None
    assert stale.extra["panel"]["serving"] == "1 cup"


async def test_values_are_sent_whole_and_zero_is_not_the_same_as_left_out(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await draft(db, pantry)
    values = {
        "calories": {"amount": 90.0, "estimated": True},
        "trans_fat": {"amount": 0.0, "estimated": True},
    }
    await service.change(db, panel.id, panel.version, {"values": values}, by=by, publishes=False)
    assert [(row["key"], row["amount"]) for row in service.rows_of(panel)] == [
        ("calories", "90"),
        ("trans_fat", "0 g"),
    ]


@pytest.mark.parametrize(
    ("part", "whole"),
    [
        ("saturated_fat", "total_fat"),
        ("trans_fat", "total_fat"),
        ("dietary_fiber", "total_carbohydrate"),
        ("soluble_fiber", "dietary_fiber"),
        ("total_sugars", "total_carbohydrate"),
        ("added_sugars", "total_sugars"),
    ],
)
async def test_a_part_is_never_more_than_its_whole(
    db: AsyncSession, pantry: Pantry, part: str, whole: str
) -> None:
    panel, by = await draft(db, pantry)

    def values(amount: float) -> dict[str, Any]:
        return {
            whole: {"amount": 5.0, "estimated": True},
            part: {"amount": amount, "estimated": True},
        }

    more = await refused(
        service.change(
            db, panel.id, panel.version, {"values": values(5.001)}, by=by, publishes=False
        )
    )
    assert (more.status, more.code) == (422, "nutrition-facts.doesnt_add_up")
    assert more.errors is not None
    assert set(more.errors) == {part, whole}
    await service.change(db, panel.id, panel.version, {"values": values(5)}, by=by, publishes=False)
    # A part with no whole entered is fine: the panel says only what it knows.
    alone = {part: {"amount": 900.0, "estimated": True}}
    await service.change(db, panel.id, panel.version, {"values": alone}, by=by, publishes=False)


async def test_a_nutrient_the_label_doesnt_have_is_refused(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await draft(db, pantry)
    values = {"flour": {"amount": 250.0, "estimated": True}}
    refusal = await refused(
        service.change(db, panel.id, panel.version, {"values": values}, by=by, publishes=False)
    )
    assert (refusal.status, refusal.code) == (422, "nutrition-facts.unknown_nutrient")


@pytest.mark.parametrize(
    "body",
    [
        {"ingredients": ["flour"]},
        {"yield": "12"},
        {"notes": "Rest it overnight."},
        {"sources": [{"kind": "lab", "name": "A lab", "recipe": "x"}]},
        {"values": {"calories": {"amount": 1, "of": "flour"}}},
        {"values": {"calories": {"amount": -1}}},
        {"values": {"calories": {"amount": 1.2345}}},
        {"values": {"calories": {"amount": "12"}}},
        {"values": {"calories": {"amount": float("inf")}}},
        {"serving": "1 slice\n2 cups flour"},
        {"serving": "x" * 81},
        {"sources": [{"kind": "guess", "name": "x"}]},
        {"sources": [{"kind": "lab", "name": "x"}] * 3},
        {"sources": [{"kind": "lab", "name": "x", "url": "http://lab.test"}]},
        {"sources": [{"kind": "lab", "name": "x", "url": "javascript:alert(1)"}]},
        {"sources": [{"kind": "lab", "name": "x", "url": "https://me:pw@lab.test"}]},
        {"sources": [{"kind": "lab", "name": "x", "url": "https://[lab"}]},
        {"sources": [{"kind": "lab", "name": "x", "date": "2026-13-40"}]},
        {"sources": [{"kind": "lab", "name": "x", "date": "0026-11-30"}]},
        {"sources": [{"kind": "lab", "name": "x", "date": "20261130"}]},
    ],
)
def test_a_body_takes_nothing_but_a_panels_own_fields(body: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PanelChange.model_validate({"version": 1, **body})


def test_a_source_may_leave_its_link_and_day_out() -> None:
    body = PanelSourceBody.model_validate({"kind": "label", "name": " Oat flour ", "url": " "})
    assert (body.name, body.url, body.date) == ("Oat flour", None, None)
    assert PanelSourceBody.model_validate({"kind": "label", "date": ""}).date is None
    # A draft's may say nothing of its kind yet, which no default fills in.
    assert PanelSourceBody.model_validate({"name": "Acme Labs"}).kind is None
    linked = PanelSourceBody.model_validate({"kind": "database", "url": "https://fdc.test/x?y=1"})
    assert linked.url == "https://fdc.test/x?y=1"


# --- estimates ---------------------------------------------------------------------------------


async def test_a_value_is_an_estimate_unless_someone_says_it_isnt(
    db: AsyncSession, pantry: Pantry
) -> None:
    sent = PanelChange.model_validate({"version": 1, "values": {"calories": {"amount": 90}}})
    assert sent.values is not None
    assert sent.values["calories"].estimated is True
    panel, _by = await draft(db, pantry)
    assert [(row["key"], row["estimated"]) for row in service.rows_of(panel)] == [
        ("calories", False),
        ("total_fat", False),
        ("saturated_fat", True),
    ]


async def test_a_food_database_makes_every_value_an_estimate(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await draft(db, pantry, sources=[LAB, DATABASE])
    assert all(row["estimated"] for row in service.rows_of(panel))
    assert all(held["estimated"] for held in panel.amounts.values())
    # A body that says otherwise changes nothing while the database is there.
    await service.change(db, panel.id, panel.version, {"values": VALUES}, by=by, publishes=False)
    assert all(row["estimated"] for row in service.rows_of(panel))
    assert (await service.one(db, panel))["all_estimated"] is True
    # Taken away, the values stay estimates until someone says one isn't.
    await service.change(db, panel.id, panel.version, {"sources": [LAB]}, by=by, publishes=False)
    assert all(row["estimated"] for row in service.rows_of(panel))
    assert (await service.one(db, panel))["all_estimated"] is False


async def test_a_draft_keeps_a_source_nobody_has_said_the_kind_of(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, _by = await draft(db, pantry, sources=[{**LAB, "kind": None}])
    shown = await service.one(db, panel)
    assert [(each["kind"], each["words"]) for each in shown["sources"]] == [(None, None)]
    assert (shown["missing"], shown["all_estimated"]) == (["source"], False)


# --- going live --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "lacks"),
    [
        ({"serving": ""}, "serving"),
        ({"sources": []}, "source"),
        ({"sources": [{**LAB, "name": ""}]}, "source"),
        # Named, with nobody having said what it is (decision 0164's fault 4).
        ({"sources": [{**LAB, "kind": None}]}, "source"),
        ({"sources": [LAB, {**DATABASE, "kind": None}]}, "source"),
        ({"values": {"sodium": {"amount": 1.0, "estimated": True}}}, "calories"),
    ],
)
async def test_a_panel_goes_live_only_with_all_it_needs(
    db: AsyncSession, pantry: Pantry, fields: dict[str, Any], lacks: str
) -> None:
    panel, by = await draft(db, pantry, **fields)
    refusal = await refused(service.publish(db, panel.id, panel.version, None, by=by))
    assert (refusal.status, refusal.code) == (422, "nutrition-facts.not_ready")
    assert refusal.errors is not None
    assert set(refusal.errors) == {lacks}
    assert (await service.one(db, panel))["missing"] == [lacks]
    # And a live one can't be saved into the same state.
    live, by = await on_the_site(db, pantry)
    left = await refused(service.change(db, live.id, live.version, fields, by=by, publishes=True))
    assert left.code == "nutrition-facts.not_ready"


async def test_a_panel_for_something_deleted_cant_go_live(db: AsyncSession, pantry: Pantry) -> None:
    panel, by = await draft(db, pantry)
    del pantry.dishes.rows[panel.about_id]
    refusal = await refused(service.publish(db, panel.id, panel.version, None, by=by))
    assert refusal.errors is not None
    assert set(refusal.errors) == {"about"}
    shown = await service.one(db, panel)
    assert (shown["about"]["state"], shown["about"]["title"]) == ("gone", None)


async def test_a_visitor_reads_rounded_amounts_and_never_the_exact_ones(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, _by = await on_the_site(db, pantry)
    ((live, title),) = await service.live(db, "pantry.dish", [panel.about_id])
    shown = service.shown(live)
    assert title == pantry.dishes.rows[panel.about_id].title
    assert [(row["name"], row["amount"], row["percent"]) for row in shown["rows"]] == [
        ("Calories", "230", None),
        ("Total Fat", "12 g", 15),
        ("Saturated Fat", "7 g", 35),
    ]
    assert shown["any_estimated"] is True
    said = json.dumps(shown)
    for exact in ("231.4", "12.345", "7.1"):
        assert exact not in said


async def test_a_panel_shows_only_while_it_and_its_thing_do_in_the_order_asked(
    db: AsyncSession, pantry: Pantry
) -> None:
    first, _by = await on_the_site(db, pantry)
    second, by = await on_the_site(db, pantry)
    hidden, _by = await on_the_site(db, pantry, about=pantry.dishes.add("Not yet", live=False))
    unfinished, _by = await draft(db, pantry)
    asked = [second.about_id, uuid.uuid4(), hidden.about_id, unfinished.about_id, first.about_id]

    async def answered() -> list[uuid.UUID]:
        return [panel.id for panel, _ in await service.live(db, "pantry.dish", asked)]

    assert await answered() == [second.id, first.id]
    assert await service.live(db, "pantry.jar", asked) == []
    assert await service.live(db, "nobody.thing", asked) == []
    await service.unpublish(db, second.id, by=by)
    assert await answered() == [first.id]
    pantry.off()
    assert await answered() == []


async def test_a_live_panel_is_changed_only_by_someone_who_may_put_one_live(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await on_the_site(db, pantry)
    refusal = await refused(
        service.change(db, panel.id, panel.version, {"serving": "x"}, by=by, publishes=False)
    )
    assert (refusal.status, refusal.code) == (403, "nutrition-facts.needs_publish")
    await service.change(db, panel.id, panel.version, {"serving": "1 cup"}, by=by, publishes=True)
    assert panel.serving == "1 cup"


async def test_an_old_publish_cant_put_back_a_panel_that_was_taken_down(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await draft(db, pantry)
    read = panel.version
    live = await service.publish(db, panel.id, read, None, by=by)
    assert live.version == read + 1
    # A second tap changes nothing.
    assert (await service.publish(db, panel.id, read, None, by=by)).version == read + 1
    # Whoever read the draft can't save onto the site unseen.
    late = service.change(db, panel.id, read, {"serving": "x"}, by=by, publishes=True)
    assert (await refused(late)).code == "nutrition-facts.changed"
    await service.unpublish(db, panel.id, by=by)
    again = await refused(service.publish(db, panel.id, read, None, by=by))
    assert again.code == "nutrition-facts.changed"
    assert panel.status == "draft"


async def test_a_live_save_is_held_only_to_what_it_changes(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await on_the_site(db, pantry)
    del pantry.dishes.rows[panel.about_id]
    await service.change(db, panel.id, panel.version, {"serving": "1 cup"}, by=by, publishes=True)
    assert panel.serving == "1 cup"
    empty = service.change(db, panel.id, panel.version, {"values": {}}, by=by, publishes=True)
    refusal = await refused(empty)
    assert refusal.errors is not None
    assert set(refusal.errors) == {"calories"}


async def test_a_live_panel_is_taken_down_before_it_can_go(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await on_the_site(db, pantry)
    assert (await refused(service.remove(db, panel.id, by=by))).code == "nutrition-facts.live"
    await service.unpublish(db, panel.id, by=by)
    await service.unpublish(db, panel.id, by=by)  # twice is once
    await service.remove(db, panel.id, by=by)
    assert (await refused(service.get(db, panel.id))).code == "nutrition-facts.panel_not_found"
    rows = await db.execute(
        text("SELECT action FROM kernel_audit_event WHERE target_id = :id"),
        {"id": str(panel.id)},
    )
    assert {row.action for row in rows} - {"kernel.trash.added"} == {
        f"nutrition-facts.panel.{each}"
        for each in ("created", "changed", "published", "unpublished", "deleted")
    }


# --- when the thing changes later --------------------------------------------------------------


async def test_a_thing_that_changes_flags_its_live_panel_which_stays_up(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await on_the_site(db, pantry)
    assert (await service.one(db, panel))["needs_look"] is False
    later = SIGNED + timedelta(days=3)
    pantry.dishes.touch(panel.about_id, later)
    assert (await service.one(db, panel))["needs_look"] is True
    assert len(await service.live(db, "pantry.dish", [panel.about_id])) == 1
    cleared = await service.still_right(db, panel.id, panel.version, later.isoformat(), by=by)
    assert (await service.one(db, cleared))["needs_look"] is False


async def test_a_change_made_while_someone_was_looking_stays_flagged(
    db: AsyncSession, pantry: Pantry
) -> None:
    """The flag is cleared for the thing as it was on their screen, not as it is now."""
    panel, by = await on_the_site(db, pantry)
    looked = SIGNED + timedelta(days=1)
    pantry.dishes.touch(panel.about_id, looked + timedelta(minutes=5))
    await service.still_right(db, panel.id, panel.version, looked.isoformat(), by=by)
    assert (await service.one(db, panel))["needs_look"] is True


async def test_a_live_save_clears_the_flag_only_when_it_says_what_was_seen(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, by = await on_the_site(db, pantry)
    later = SIGNED + timedelta(days=1)
    pantry.dishes.touch(panel.about_id, later)
    await service.change(db, panel.id, panel.version, {"serving": "a"}, by=by, publishes=True)
    assert (await service.one(db, panel))["needs_look"] is True
    fields = {"serving": "b", "seen": later.isoformat()}
    await service.change(db, panel.id, panel.version, fields, by=by, publishes=True)
    assert (await service.one(db, panel))["needs_look"] is False


async def test_only_a_live_panel_whose_thing_says_when_it_changed_is_flagged(
    db: AsyncSession, pantry: Pantry
) -> None:
    unfinished, _by = await draft(db, pantry)
    pantry.dishes.touch(unfinished.about_id, SIGNED + timedelta(days=1))
    assert (await service.one(db, unfinished))["needs_look"] is False
    silent, _by = await on_the_site(db, pantry, about=pantry.dishes.add("Pie", changed=None))
    assert (await service.one(db, silent))["needs_look"] is False
    # A module that starts saying when a thing changed asks for a first look.
    pantry.dishes.touch(silent.about_id, SIGNED)
    assert (await service.one(db, silent))["needs_look"] is True
    # And one whose thing stopped saying it, its dish taken down, isn't flagged.
    pantry.dishes.touch(silent.about_id, None)
    assert (await service.one(db, silent))["needs_look"] is False


@pytest.mark.parametrize("seen", ["yesterday", datetime(2026, 12, 1).isoformat()])
async def test_what_was_seen_is_a_time_with_its_zone(
    db: AsyncSession, pantry: Pantry, seen: str
) -> None:
    panel, by = await draft(db, pantry)
    refusal = await refused(service.publish(db, panel.id, panel.version, seen, by=by))
    assert (refusal.status, refusal.errors is not None) == (422, True)


async def test_saying_a_draft_is_still_right_is_refused(db: AsyncSession, pantry: Pantry) -> None:
    panel, by = await draft(db, pantry)
    refusal = await refused(service.still_right(db, panel.id, panel.version, None, by=by))
    assert (refusal.status, refusal.code) == (409, "nutrition-facts.not_live")


# --- the list ----------------------------------------------------------------------------------


async def test_every_panel_is_listed_by_its_things_name(db: AsyncSession, pantry: Pantry) -> None:
    word = uuid.uuid4().hex[:8]
    made = [
        (await draft(db, pantry, about=pantry.dishes.add(f"{title} {word}")))[0]
        for title in ("walnut", "Apple", "Gone")
    ]
    del pantry.dishes.rows[made[2].about_id]
    ours = {str(panel.id) for panel in made}
    listed = [each for each in await service.every(db) if each["id"] in ours]
    assert [each["about"]["title"] for each in listed] == [f"Apple {word}", f"walnut {word}", None]
    found = await service.every(db, kind="pantry.dish", q=f"WALNUT {word}")
    assert [each["id"] for each in found] == [str(made[0].id)]
    assert await service.every(db, kind="pantry.jar", q=word) == []
    pantry.off()
    states = {each["about"]["state"] for each in await service.every(db) if each["id"] in ours}
    assert states == {"hidden"}
