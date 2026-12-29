"""nutrition-facts' hooks and public surface: the dashboard, `public.py`'s
reads and words, the site's options and the seed."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from nutrition_facts import public, service
from nutrition_facts.dashboard import ATTENTION
from nutrition_facts.models import Panel
from nutrition_facts.options import Options, given
from nutrition_facts.seed import seed
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import load_module, server_copy
from kernel import seed as seeding

from .conftest import SIGNED, Pantry
from .test_service import DATABASE, draft, on_the_site

pytestmark = pytest.mark.db


async def _empty(db: AsyncSession) -> None:
    """No panels but this test's: rolled back with it, the tests' session never commits."""
    await db.execute(delete(Panel))


# --- the dashboard (hook 8) --------------------------------------------------------------------


async def test_the_dashboard_asks_for_a_look_when_a_dish_has_changed_or_gone(
    db: AsyncSession, pantry: Pantry
) -> None:
    await _empty(db)
    changed, _by = await on_the_site(db, pantry)
    gone, _by = await on_the_site(db, pantry)
    await draft(db, pantry)
    assert await ATTENTION(db, None) == []
    pantry.dishes.touch(changed.about_id, SIGNED + timedelta(days=1))
    del pantry.dishes.rows[gone.about_id]
    look, missing = await ATTENTION(db, None)
    assert (look.what, look.permission) == (
        "1 nutrition panel needs another look",
        "nutrition-facts.panel.publish",
    )
    assert (missing.what, missing.permission) == (
        "1 nutrition panel is for something that's been deleted",
        "nutrition-facts.panel.manage",
    )
    also, _by = await on_the_site(db, pantry)
    pantry.dishes.touch(also.about_id, SIGNED + timedelta(days=1))
    assert (await ATTENTION(db, None))[0].what == "2 nutrition panels need another look"


# --- public.py ---------------------------------------------------------------------------------


async def test_another_module_or_a_site_reads_the_live_panels(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, _by = await on_the_site(db, pantry)
    unfinished, _by = await draft(db, pantry)
    (found,) = await public.panels(db, "pantry.dish", [unfinished.about_id, panel.about_id])
    assert found.about.id == str(panel.about_id)
    assert found.rows[0].amount == "230"


async def test_the_words_say_the_panel_as_the_page_does(db: AsyncSession, pantry: Pantry) -> None:
    values: dict[str, Any] = {
        "calories": {"amount": 231.4, "estimated": True},
        "total_sugars": {"amount": 12.0, "estimated": True},
        "added_sugars": {"amount": 8.2, "estimated": True},
        "omega_3": {"amount": 118.0, "estimated": True},
    }
    source = {**DATABASE, "url": "https://fdc.nal.usda.gov/"}
    panel, _by = await on_the_site(
        db,
        pantry,
        about=pantry.dishes.add("Nut & seed loaf"),
        serving="1 slice (55 g) <b>",
        sources=[source],
        values=values,
    )
    (said,) = await public.words(db, "pantry.dish", [panel.about_id])
    assert isinstance(said, server_copy.Html)
    assert "<h2>Nutrition Facts: Nut &amp; seed loaf</h2>" in said
    assert "1 slice (55 g) &lt;b&gt;" in said
    assert "<li>Calories 230 est.</li>" in said
    assert "<li>Includes 8 g Added Sugars est., 16% Daily Value</li>" in said
    assert "<li>Omega-3 120 mg est.</li>" in said
    assert "2,000 calories a day" in said
    assert public.ESTIMATE in said
    assert re.search(
        r'<a href="https://fdc\.nal\.usda\.gov/"[^>]*>A food database: USDA FoodData Central</a>',
        said,
    )
    assert "231.4" not in said


async def test_words_with_no_percent_and_no_estimate_explain_neither(
    db: AsyncSession, pantry: Pantry
) -> None:
    panel, _by = await on_the_site(
        db, pantry, values={"calories": {"amount": 90.0, "estimated": False}}
    )
    (said,) = await public.words(db, "pantry.dish", [panel.about_id])
    assert "Daily Value" not in said
    assert "est." not in said
    assert "A lab&#x27;s analysis: Acme Labs" in said


def test_the_page_and_the_server_copy_explain_a_panel_in_the_same_words() -> None:
    web = (Path(__file__).resolve().parents[2] / "web" / "words.ts").read_text("utf-8")
    assert public.ESTIMATE in web
    assert public.DAILY_VALUE in web


# --- the site's options (hook 12) --------------------------------------------------------------


def test_a_site_names_the_types_a_panel_may_be_for(site_options: Any) -> None:
    assert given() == Options()
    site_options(Options(about=("dishes.version",)))
    assert given().about == ("dishes.version",)
    for wrong in (("dishes",), ("dishes.version", "dishes.version"), ()):
        with pytest.raises(ValueError, match="nutrition-facts' about"):
            Options(about=wrong)


# --- the seed (hook 4) -------------------------------------------------------------------------


class _Nobody:
    """No seeded person: a panel names none."""


def _context() -> seeding.Context:
    return seeding.Context("nutrition-facts", _Nobody(), {})  # type: ignore[arg-type]


async def test_the_seed_gives_one_live_thing_a_panel_and_no_second(
    db: AsyncSession, pantry: Pantry
) -> None:
    await _empty(db)
    await seed(db, _context())
    assert await db.scalar(select(func.count()).select_from(Panel)) == 0  # nothing to be for
    pantry.dishes.add("Not yet", live=False)
    tart = pantry.dishes.add("Tart")
    await seed(db, _context())
    await seed(db, _context())
    (panel,) = await db.scalars(select(Panel))
    assert (panel.about_id, panel.status, panel.published_at) == (tart, "published", seeding.NOW)
    shown = await service.one(db, panel)
    assert (shown["missing"], shown["needs_look"], shown["all_estimated"]) == ([], False, True)


# --- its manifest ------------------------------------------------------------------------------


def test_the_kernel_takes_its_options_and_no_other_module_is_needed() -> None:
    module = load_module(Path(__file__).resolve().parents[2] / "module.json")
    assert module.site_options is Options
    raw = json.loads((Path(__file__).resolve().parents[2] / "module.json").read_text("utf-8"))
    assert raw["requires"]["modules"] == {}
    (kind,) = raw["content_types"]
    assert (kind["key"], kind["lifecycle"], kind["search"]) == (
        "nutrition-facts.panel",
        True,
        False,
    )


def test_no_column_or_field_is_named_for_a_recipes_parts() -> None:
    """Nothing here can hold an ingredient, an amount of one, a yield or a method."""
    columns = set(Panel.__table__.columns.keys())
    assert columns == {
        "id",
        "version",
        "about_type",
        "about_id",
        "about_seen",
        "serving",
        "sources",
        "amounts",
        "status",
        "publish_at",
        "published_at",
        "created_at",
        "updated_at",
    }
