"""swap-picker's hooks and public surface: the dashboard, `public.py`'s read
and words, the seed, and what its answers and bodies hold."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from swap_picker import public, service
from swap_picker.dashboard import ATTENTION
from swap_picker.models import Choice, Picker
from swap_picker.options import given
from swap_picker.schemas import ChoiceIn, PickerSave, SwapPictureIn
from swap_picker.seed import seed

from kernel import load_module, server_copy
from kernel import seed as seeding

from .conftest import SIGNED, Pantry, some_options
from .test_service import OAT, RYE, dish, draft, on_the_site

pytestmark = pytest.mark.db
HERE = Path(__file__).resolve().parents[2]


async def _empty(db: AsyncSession) -> None:
    """No pickers but this test's: rolled back with it, the tests' session never commits."""
    await db.execute(delete(Picker))


async def test_the_dashboard_asks_for_a_look_when_a_dish_has_changed(
    db: AsyncSession, pantry: Pantry
) -> None:
    await _empty(db)
    base, side = (each.key for each in given().places)
    tart, pie = pantry.dishes.add("Tart"), pantry.dishes.add("Pie")
    await on_the_site(db, base, {**OAT, "about": dish(tart)}, RYE)
    await draft(db, side, {**OAT, "about": dish(pie)}, RYE)
    assert await ATTENTION(db, None) == []
    pantry.dishes.touch(tart, SIGNED + timedelta(days=1))
    pantry.dishes.touch(pie, SIGNED + timedelta(days=1))  # a draft's flags nothing
    (look,) = await ATTENTION(db, None)
    assert (look.what, look.permission, look.to) == (
        "1 picker needs another look",
        "swap-picker.picker.publish",
        "/admin/swap-picker",
    )


async def test_the_dashboard_counts_them(db: AsyncSession, pantry: Pantry) -> None:
    await _empty(db)
    tart = pantry.dishes.add("Tart")
    for each in given().places:
        await on_the_site(db, each.key, {**OAT, "about": dish(tart)}, RYE)
    pantry.dishes.touch(tart, SIGNED + timedelta(days=1))
    (look,) = await ATTENTION(db, None)
    assert look.what == "2 pickers need another look"


async def test_the_words_hold_every_choice_with_its_own_allergen_line(
    db: AsyncSession, place: str
) -> None:
    assert await public.words(db, place) == []
    assert await public.picker(db, place) is None
    await on_the_site(db, place, OAT, {**RYE, "name": "Rye <b>"})
    (said,) = await public.words(db, place)
    assert isinstance(said, server_copy.Html)
    assert "<h2>Pick your base</h2>" in said
    assert "<p>The filling stays the same.</p>" in said
    assert "<h3>Oat base</h3><p>What changes: Oats in place of wheat.</p><p>Chewier.</p>" in said
    assert "<p>Allergens: Contains oats and sesame.</p>" in said
    assert "<h3>Rye &lt;b&gt;</h3><p>Contains rye.</p>" in said
    found = await public.picker(db, place)
    assert found is not None
    assert [each.name for each in found.choices] == ["Oat base", "Rye <b>"]


async def test_the_words_leave_out_a_lead_there_isnt(db: AsyncSession, place: str) -> None:
    await on_the_site(db, place, lead="")
    (said,) = await public.words(db, place)
    assert "<h2>Pick your base</h2><h3>Oat base</h3>" in said


class _Nobody:
    """No seeded person: a picker names none."""


def _context() -> seeding.Context:
    return seeding.Context("swap-picker", _Nobody(), {})  # type: ignore[arg-type]


async def test_the_seed_fills_the_first_place_once(
    db: AsyncSession, place: str, site_options: Any
) -> None:
    await _empty(db)
    places = given().places
    for nothing in (some_options(places=()), some_options(places=places, renders=())):
        site_options(nothing)
        await seed(db, _context())
    assert await db.scalar(select(func.count()).select_from(Picker)) == 0
    site_options(some_options(places=places))
    await seed(db, _context())
    await seed(db, _context())
    (picker,) = await db.scalars(select(Picker))
    assert (picker.place, picker.status, picker.published_at) == (place, "published", seeding.NOW)
    shown = await service.one(db, picker)
    assert (shown["missing"], shown["needs_look"], len(shown["choices"])) == ([], False, 2)


# --- what it can hold --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": " "},
        {"name": "Two\nlines"},
        {"name": "x" * 61},
        {"notes": [{"heading": "", "text": ""}]},
        {"notes": [{"heading": "", "text": "x"}] * 3},
        {"allergens": {"heading": "", "text": "x" * 501}},
        {"allergens": {"heading": "Two\nlines", "text": "x"}},
        {"allergens": {"heading": "", "text": "\x00"}},
        {"picture": {}},
        {"picture": {"render": ""}},
        {"picture": {"render": "oat", "image_id": "x"}},
        {"picture": {"render": "oat", "blink_image_id": "x"}},
        {"about": {"type": "dish", "id": "x"}},
        {"about": {"type": "pantry.dish", "id": ""}},
        {"color": ""},
        {"amount": "200 g"},
        {"ratio": 2},
        {"ingredients": []},
    ],
)
def test_a_choice_that_cant_be_one_is_refused(wrong: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ChoiceIn.model_validate({"name": "Oat base", **wrong})


def test_words_are_kept_on_their_lines_and_a_picker_holds_six() -> None:
    said = ChoiceIn.model_validate(
        {"name": " Oat ", "allergens": {"text": "Contains oats.\r\nMade near\u2028nuts. "}}
    )
    assert (said.name, said.allergens.text) == ("Oat", "Contains oats.\nMade near\nnuts.")
    assert SwapPictureIn.model_validate({"render": "oat"}).image_id is None
    choice = {"name": "Oat"}
    assert PickerSave.model_validate({"version": 0, "title": "", "choices": [choice] * 6})
    with pytest.raises(ValidationError):
        PickerSave.model_validate({"version": 0, "title": "", "choices": [choice] * 7})


def test_its_manifest_needs_the_media_library_and_no_dishes() -> None:
    module = load_module(HERE / "module.json")
    assert module.site_options is public.Options
    raw = json.loads((HERE / "module.json").read_text("utf-8"))
    assert list(raw["requires"]["modules"]) == ["media"]
    (kind,) = raw["content_types"]
    assert (kind["key"], kind["lifecycle"], kind["search"]) == ("swap-picker.picker", True, False)


def test_no_column_is_an_amount_or_a_ratio() -> None:
    assert set(Choice.__table__.columns.keys()) == {
        "id",
        "picker_id",
        "position",
        "name",
        "render",
        "image_id",
        "blink_image_id",
        "color",
        "notes",
        "allergens_heading",
        "allergens",
        "about_type",
        "about_id",
        "about_seen",
    }
