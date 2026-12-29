"""nutrition-facts' routes (`dev plans/contracts/nutrition-facts.md` §2),
mounted by the kernel at /api/nutrition-facts behind
require_module("nutrition-facts"). The live panels are the public's; everything
under /admin is for someone holding `nutrition-facts.panel.manage` or
`.publish`, worked out by `who` (dishes' pattern): the first adds, edits drafts
and deletes them, the second puts one live and changes a live one, and either
takes one down."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import (
    OwnerOr,
    Problem,
    get_db,
    public,
    refs,
    require_owner_or,
    require_permission,
)
from nutrition_facts import service
from nutrition_facts.schemas import (
    TYPE,
    AdminPanel,
    LivePanels,
    NewPanel,
    NutrientList,
    PanelChange,
    PanelChoices,
    PanelSeen,
    PanelSummaries,
)

router = APIRouter()

MANAGE = require_permission(service.MANAGE)
PUBLISH = require_permission(service.PUBLISH)
_MANAGER = require_owner_or(service.MANAGE)
_PUBLISHER = require_owner_or(service.PUBLISH)


@dataclass(frozen=True)
class Who:
    """The signed-in person, and which of the two permissions they hold."""

    id: uuid.UUID
    manages: bool
    publishes: bool


async def _holds(guard: OwnerOr) -> bool:
    """Whether the guard's permission is held: `check(None)` passes staff
    holding it alone, since no one owns nothing (portfolio's)."""
    try:
        await guard.check(None)
    except Problem:
        return False
    return True


async def who(
    manager: OwnerOr = Depends(_MANAGER), publisher: OwnerOr = Depends(_PUBLISHER)
) -> Who:
    """403 unless the person holds one of the two."""
    manages, publishes = await _holds(manager), await _holds(publisher)
    if not (manages or publishes):
        raise Problem("kernel.forbidden", 403, "You don't have permission to do that.")
    return Who(manager.user.id, manages, publishes)


# --- the public's ----------------------------------------------------------------------------


@router.get("/panels", response_model=LivePanels, dependencies=[Depends(public)])
async def list_panels(
    type: Annotated[str, Query(max_length=refs.MAX_TYPE, pattern=TYPE)],
    ids: Annotated[list[uuid.UUID], Query(min_length=1, max_length=service.MAX_ASKED)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The live panels for some things of one type, in the order asked: a
    dish's page asks once for all its versions. Rounded amounts only."""
    found = await service.live(db, type, ids)
    return {"items": [service.shown(panel) for panel, _title in found]}


# --- the admin's -----------------------------------------------------------------------------


@router.get("/admin/nutrients", response_model=NutrientList, dependencies=[Depends(who)])
async def list_nutrients() -> dict[str, Any]:
    """Every nutrient a panel may hold, in the label's order, each with its unit."""
    return {"items": service.nutrients()}


@router.get("/admin/panels", response_model=PanelSummaries, dependencies=[Depends(who)])
async def list_admin_panels(
    type: Annotated[str | None, Query(max_length=refs.MAX_TYPE, pattern=TYPE)] = None,
    q: Annotated[str | None, Query(max_length=refs.MAX_QUERY)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Every panel, drafts too, by the name of what it's for."""
    return {"items": await service.every(db, kind=type, q=q)}


@router.get("/admin/about", response_model=PanelChoices, dependencies=[Depends(MANAGE)])
async def list_about(
    type: Annotated[str | None, Query(max_length=refs.MAX_TYPE, pattern=TYPE)] = None,
    q: Annotated[str | None, Query(max_length=refs.MAX_QUERY)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The types a panel may be for and, with `type`, a page of its things,
    drafts too, matching `q`, each with the panel it has."""
    return await service.choices(db, type, q, cursor)


@router.post(
    "/admin/panels", response_model=AdminPanel, status_code=201, dependencies=[Depends(MANAGE)]
)
async def new_panel(
    body: NewPanel, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """An empty draft; 409 `nutrition-facts.exists` when the thing has one."""
    panel = await service.create(db, body.about.model_dump(), by=person.id)
    shown = await service.one(db, panel)
    await db.commit()
    return shown


@router.get("/admin/panels/{panel_id}", response_model=AdminPanel, dependencies=[Depends(who)])
async def read_panel(panel_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One panel, its amounts as typed, and its rows as visitors would see them."""
    return await service.one(db, await service.get(db, panel_id))


@router.patch("/admin/panels/{panel_id}", response_model=AdminPanel, dependencies=[Depends(MANAGE)])
async def save_panel(
    panel_id: uuid.UUID,
    body: PanelChange,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves it. A live one changes at once, for someone who may put one live
    (else 403 `nutrition-facts.needs_publish`); 409 `nutrition-facts.changed`
    on a stale `version`, with the panel now."""
    fields = body.model_dump(include=body.model_fields_set - {"version"})
    panel = await service.change(
        db, panel_id, body.version, fields, by=person.id, publishes=person.publishes
    )
    shown = await service.one(db, panel)
    await db.commit()
    return shown


@router.post(
    "/admin/panels/{panel_id}/publish", response_model=AdminPanel, dependencies=[Depends(PUBLISH)]
)
async def publish_panel(
    panel_id: uuid.UUID,
    body: PanelSeen,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Live now, as its publisher read it; 422 `nutrition-facts.not_ready`
    names what it still needs."""
    panel = await service.publish(db, panel_id, body.version, body.seen, by=person.id)
    shown = await service.one(db, panel)
    await db.commit()
    return shown


@router.post(
    "/admin/panels/{panel_id}/still-right",
    response_model=AdminPanel,
    dependencies=[Depends(PUBLISH)],
)
async def panel_still_right(
    panel_id: uuid.UUID,
    body: PanelSeen,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Its numbers are right for the thing as `seen`: the flag is cleared."""
    panel = await service.still_right(db, panel_id, body.version, body.seen, by=person.id)
    shown = await service.one(db, panel)
    await db.commit()
    return shown


@router.post("/admin/panels/{panel_id}/unpublish", response_model=AdminPanel)
async def unpublish_panel(
    panel_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Off the site, a draft again, for either permission."""
    panel = await service.unpublish(db, panel_id, by=person.id)
    shown = await service.one(db, panel)
    await db.commit()
    return shown


@router.delete("/admin/panels/{panel_id}", status_code=204, dependencies=[Depends(MANAGE)])
async def delete_panel(
    panel_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> Response:
    """A draft gone; 409 `nutrition-facts.live` for one that's on the site."""
    await service.remove(db, panel_id, by=person.id)
    await db.commit()
    return Response(status_code=204)
