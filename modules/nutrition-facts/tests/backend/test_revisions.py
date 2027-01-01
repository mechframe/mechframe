"""A panel's earlier saves and the trash (`nutrition_facts.revisions`, hook 15,
decision 0134): one brought back whole, on the site only by someone who may put
it there and flagged for another look, and a deleted panel back as it was, a
draft for the same thing."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from nutrition_facts import service
from nutrition_facts.models import Panel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions
from kernel.models import Revision, Trash

from ..conftest import make_person, make_role
from .conftest import SIGNED, Pantry
from .test_service import DATABASE, READY, VALUES

pytestmark = pytest.mark.db

TYPE = service.CONTENT_TYPE
#: What a save moves, so says nothing of what came back.
MOVES = {"version", "updated_at"}
LABEL = {
    "kind": "label",
    "name": "Oat flour, 2 lb",
    "url": "https://flour.example/oat",
    "date": None,
}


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


async def _draft(
    db: AsyncSession, dish: uuid.UUID, by: uuid.UUID, kind: str = "pantry.dish"
) -> Panel:
    """A panel holding all that going live takes."""
    panel = await service.create(db, {"type": kind, "id": str(dish)}, by=by)
    return await _save(db, panel, by, **READY)


async def _save(
    db: AsyncSession, panel: Panel, by: uuid.UUID, *, publishes: bool = True, **fields: Any
) -> Panel:
    saved = await service.change(db, panel.id, panel.version, fields, by=by, publishes=publishes)
    await db.commit()
    return saved


async def _publish(db: AsyncSession, panel: Panel, by: uuid.UUID) -> Panel:
    live = await service.publish(db, panel.id, panel.version, SIGNED.isoformat(), by=by)
    await db.commit()
    return live


async def _version(db: AsyncSession, panel_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == panel_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(db: AsyncSession, by: uuid.UUID, panel_id: uuid.UUID, number: int) -> Panel:
    now = await service.get(db, panel_id)
    restored = await revisions.bring_back(
        db, by, await _version(db, panel_id, number), version=now.version
    )
    await db.commit()
    panel = await service.get(db, panel_id)
    assert (restored.version, list(restored.left_out)) == (panel.version, [])
    return panel


async def _delete(db: AsyncSession, by: uuid.UUID, panel_id: uuid.UUID) -> uuid.UUID:
    """Deletes the panel, and gives its row in the trash."""
    await service.remove(db, panel_id, by=by)
    await db.commit()
    found = await db.scalar(select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == panel_id))
    assert found is not None
    return found


async def _read(db: AsyncSession, panel: Panel) -> dict[str, Any]:
    """The panel as the admin reads it, without what any save moves."""
    shown = await service.one(db, panel)
    return {key: value for key, value in shown.items() if key not in MOVES}


# --- an earlier save -------------------------------------------------------------------------


async def test_an_earlier_save_shows_what_changed_and_comes_back_whole(
    db: AsyncSession, pantry: Pantry, later: Any
) -> None:
    ana = await _editor(db)
    panel = await _draft(db, pantry.dishes.add("Oat tart"), ana)
    before = await _read(db, panel)
    later(11)
    await _save(
        db,
        panel,
        ana,
        serving="1 bar (40 g)",
        sources=[LABEL, DATABASE],
        values={"calories": {"amount": 230.0, "estimated": False}},
    )
    _, changes, _ = await revisions.shown(db, ana, await _version(db, panel.id, 1))
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Serving size", "1 slice (100 g)", "1 bar (40 g)"),
        (
            "Sources",
            "A lab's analysis: Acme Labs, report 12, November 30, 2026",
            "The product's label: Oat flour, 2 lb, https://flour.example/oat\n"
            "A food database: USDA FoodData Central",
        ),
        (
            "Amounts in one serving",
            "Calories: 231.4\nTotal Fat: 12.345 g\nSaturated Fat: 7.1 g, an estimate",
            "Calories: 230, an estimate",
        ),
    ]
    panel = await _bring_back(db, ana, panel.id, 1)
    # Each amount exactly as typed, and measured again: no database is a source now.
    assert await _read(db, panel) == before


async def test_a_source_nobody_has_said_the_kind_of_reads_as_that(
    db: AsyncSession, pantry: Pantry, later: Any
) -> None:
    ana = await _editor(db)
    panel = await _draft(db, pantry.dishes.add("Oat tart"), ana)
    await _save(db, panel, ana, sources=[{**LABEL, "kind": None, "url": None}])
    later(11)
    await _save(db, panel, ana, sources=[DATABASE])
    _, changes, _ = await revisions.shown(db, ana, await _version(db, panel.id, 1))
    assert (changes[0].label, changes[0].then) == (
        "Sources",
        "No kind picked: Oat flour, 2 lb",
    )


async def test_on_the_site_only_a_publisher_brings_one_back_and_it_waits_for_a_look(
    db: AsyncSession, pantry: Pantry, later: Any
) -> None:
    ana, pat = await _editor(db), await _publisher(db)
    panel = await _publish(db, await _draft(db, pantry.dishes.add("Oat tart"), ana), pat)
    ident = panel.id
    later(11)
    seen = SIGNED.isoformat()
    panel = await _save(db, panel, pat, values={**VALUES, "protein": VALUES["calories"]}, seen=seen)
    assert not (await service.one(db, panel))["needs_look"]

    with pytest.raises(Problem) as caught:
        await _bring_back(db, ana, ident, 1)
    assert caught.value.code == "nutrition-facts.needs_publish"
    await db.rollback()

    panel = await _bring_back(db, pat, ident, 1)
    assert panel.status == "published"
    now = await service.one(db, panel)
    assert "protein" not in now["values"]
    # The numbers of before were typed for the dish as it was then: somebody reads them again.
    assert now["needs_look"]
    panel = await service.still_right(db, ident, panel.version, seen, by=pat)
    assert not (await service.one(db, panel))["needs_look"]


async def test_a_version_that_cant_stand_on_the_site_is_refused_there(
    db: AsyncSession, pantry: Pantry, later: Any
) -> None:
    pat = await _publisher(db)
    dish = {"type": "pantry.dish", "id": str(pantry.dishes.add("Oat tart"))}
    panel = await service.create(db, dish, by=pat)
    panel = await _save(db, panel, pat, serving="1 slice")
    ident = panel.id
    later(11)
    await _publish(db, await _save(db, panel, pat, **READY), pat)
    with pytest.raises(Problem) as caught:
        await _bring_back(db, pat, ident, 1)
    assert caught.value.code == "nutrition-facts.not_ready"
    await db.rollback()
    await service.unpublish(db, ident, by=pat)
    await db.commit()
    panel = await _bring_back(db, pat, ident, 1)
    assert (panel.serving, panel.sources, panel.amounts) == ("1 slice", [], {})


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_panel_comes_back_a_draft_for_the_same_thing(
    db: AsyncSession, pantry: Pantry
) -> None:
    ana, pat = await _editor(db), await _publisher(db)
    panel = await _publish(db, await _draft(db, pantry.dishes.add("Oat tart"), ana), pat)
    ident = panel.id
    await service.unpublish(db, ident, by=pat)
    await db.commit()
    before, was = await _read(db, panel), panel.version
    held = await _delete(db, ana, ident)
    row, _source, restored = await revisions.restore(db, ana, held)
    await db.commit()
    assert (row.title, list(restored.left_out)) == ("Oat tart", [])
    back = await service.get(db, ident)
    assert back.version > was  # an editor left open on it is asked, never let over it
    assert back.status == "draft"
    assert await _read(db, back) == before
    assert (await _publish(db, back, pat)).status == "published"


async def test_a_thing_with_a_new_panel_keeps_it(db: AsyncSession, pantry: Pantry) -> None:
    ana = await _editor(db)
    dish = pantry.dishes.add("Oat tart")
    first = (await _draft(db, dish, ana)).id
    held = await _delete(db, ana, first)
    second = (await _draft(db, dish, ana)).id
    with pytest.raises(Problem) as caught:
        await revisions.restore(db, ana, held)
    refusal = caught.value
    assert (refusal.code, refusal.status) == ("nutrition-facts.exists", 409)
    assert refusal.detail == (
        "Oat tart has another panel now. Delete that one, then restore this one."
    )
    assert refusal.extra == {"panel": str(second)}
    await db.rollback()
    await _delete(db, ana, second)
    await revisions.restore(db, ana, held)
    await db.commit()
    assert (await service.get(db, first)).about_id == dish


async def test_it_comes_back_whatever_became_of_what_its_for(
    db: AsyncSession, pantry: Pantry
) -> None:
    """The dish may be in the trash itself, and come back later with its id."""
    ana = await _editor(db)
    dish, jar = pantry.dishes.add("Oat tart"), pantry.jars.add("Jam")
    tart = (await _draft(db, dish, ana)).id
    del pantry.dishes.rows[dish]
    held = await _delete(db, ana, tart)
    row, _source, restored = await revisions.restore(db, ana, held)
    await db.commit()
    assert (row.title, list(restored.left_out)) == ("Something that's been deleted", [])
    assert (await service.one(db, await service.get(db, tart)))["missing"] == ["about"]

    jam = (await _draft(db, jar, ana, "pantry.jar")).id
    pantry.off()
    row, _source, restored = await revisions.restore(db, ana, await _delete(db, ana, jam))
    await db.commit()
    assert (row.title, list(restored.left_out)) == ("Something from a feature that's off", [])
    assert (await service.get(db, jam)).about_id == jar


async def test_a_full_site_takes_none_back(
    db: AsyncSession, pantry: Pantry, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await _editor(db)
    held = await _delete(db, ana, (await _draft(db, pantry.dishes.add("Oat tart"), ana)).id)
    monkeypatch.setattr(service, "MAX_PANELS", 0)
    with pytest.raises(Problem) as caught:
        await revisions.restore(db, ana, held)
    assert caught.value.code == "nutrition-facts.too_many"
