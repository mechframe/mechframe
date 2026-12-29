"""dishes' routes (`dev plans/contracts/dishes.md` §2), mounted by the kernel
at /api/dishes behind require_module("dishes"). The published dishes are the
public's; everything under /admin is for someone holding `dishes.dish.manage`
or `dishes.dish.sign_off`, worked out by `who`: the first adds, edits, orders
and deletes, the second signs a dish off, and changing a published one takes both."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from dishes import service
from dishes.schemas import (
    AdminDish,
    AdminDishList,
    DishCards,
    DishChange,
    DishChoices,
    DishOrder,
    DishPreview,
    DishSignOff,
    LiveDish,
    NewDish,
)
from kernel import (
    OwnerOr,
    Problem,
    get_db,
    lifecycle,
    public,
    require_owner_or,
    require_permission,
)

router = APIRouter()

MANAGE = require_permission(service.MANAGE)
SIGN_OFF = require_permission(service.SIGN_OFF)
_MANAGER = require_owner_or(service.MANAGE)
_SIGNER = require_owner_or(service.SIGN_OFF)


@dataclass(frozen=True)
class Who:
    """The signed-in person, and which of dishes' two permissions they hold."""

    id: uuid.UUID
    manages: bool
    signs: bool


async def _holds(guard: OwnerOr) -> bool:
    """Whether the guard's permission is held: `check(None)` passes staff
    holding it alone, since no one owns nothing (portfolio's)."""
    try:
        await guard.check(None)
    except Problem:
        return False
    return True


async def who(manager: OwnerOr = Depends(_MANAGER), signer: OwnerOr = Depends(_SIGNER)) -> Who:
    """403 unless the person holds `dishes.dish.manage` or `dishes.dish.sign_off`."""
    manages, signs = await _holds(manager), await _holds(signer)
    if not (manages or signs):
        raise Problem("kernel.forbidden", 403, "You don't have permission to do that.")
    return Who(manager.user.id, manages, signs)


# --- the public's ----------------------------------------------------------------------------


@router.get("/dishes", response_model=DishCards, dependencies=[Depends(public)])
async def list_dishes(home: bool = False, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The published dishes in the site's order; with `home=true`, the ones
    with a place on the home page."""
    return {"items": await service.cards(db, await service.published(db, home=home))}


@router.get("/dishes/{slug}", response_model=LiveDish, dependencies=[Depends(public)])
async def read_dish(slug: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The published dish at /dishes/<slug>."""
    found = await service.live(db, slug)
    if found is None:
        raise Problem("dishes.dish_not_found", 404, "There's no dish at that address.")
    return await service.shown(db, found)


# --- the admin's -----------------------------------------------------------------------------


@router.get("/admin/dishes", response_model=AdminDishList, dependencies=[Depends(who)])
async def list_admin_dishes(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Every dish, drafts too, in the site's order."""
    return {"items": await service.every(db)}


@router.get("/admin/choices", response_model=DishChoices, dependencies=[Depends(who)])
async def list_choices() -> dict[str, Any]:
    """The renders, colours and home page places the site's code offers."""
    return service.choices()


@router.get("/admin/preview/{slug}", response_model=DishPreview, dependencies=[Depends(who)])
async def preview_dish(slug: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The dish at that address as its page would draw it, a draft too, so
    whoever signs it off reads the site's own page first. `draft` says the
    public can't open it."""
    found = await service.at(db, slug)
    if found is None:
        raise Problem("dishes.dish_not_found", 404, "There's no dish at that address.")
    draft = found.status != lifecycle.PUBLISHED
    return {**await service.shown(db, found), "draft": draft}


@router.post(
    "/admin/dishes", response_model=AdminDish, status_code=201, dependencies=[Depends(MANAGE)]
)
async def new_dish(
    body: NewDish, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A draft, last in the order; 409 `dishes.slug_taken` for a slug another dish has."""
    dish = await service.create(db, body.name, body.slug, by=person.id)
    shown = await service.one(db, dish)
    await db.commit()
    return shown


@router.put("/admin/order", response_model=AdminDishList, dependencies=[Depends(MANAGE)])
async def reorder(
    body: DishOrder, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Every dish at its place in `ids`; 422 `dishes.order_mismatch` unless
    it names each one once."""
    await service.reorder(db, body.ids, by=person.id)
    shown = await service.every(db)
    await db.commit()
    return {"items": shown}


@router.get("/admin/dishes/{dish_id}", response_model=AdminDish, dependencies=[Depends(who)])
async def read_one(dish_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One dish with its `version`, and what a sign-off still needs."""
    return await service.one(db, await service.get(db, dish_id))


@router.patch("/admin/dishes/{dish_id}", response_model=AdminDish, dependencies=[Depends(MANAGE)])
async def save_dish(
    dish_id: uuid.UUID,
    body: DishChange,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves it; 409 `dishes.changed` on a stale `version`, with the dish now.
    What a published dish shows changes at once, and only for someone who may
    sign off (403 `dishes.signed_off`), whose save signs it off again."""
    fields = body.model_dump(include=body.model_fields_set - {"version"})
    dish = await service.change(db, dish_id, body.version, fields, by=person.id, signs=person.signs)
    shown = await service.one(db, dish)
    await db.commit()
    return shown


@router.post(
    "/admin/dishes/{dish_id}/sign-off", response_model=AdminDish, dependencies=[Depends(SIGN_OFF)]
)
async def sign_off_dish(
    dish_id: uuid.UUID,
    body: DishSignOff,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Perfected: on the site from now, with who signed it off and when. 422
    `dishes.not_ready` names what it still needs."""
    dish = await service.sign_off(db, dish_id, body.version, by=person.id)
    shown = await service.one(db, dish)
    await db.commit()
    return shown


@router.post("/admin/dishes/{dish_id}/take-down", response_model=AdminDish)
async def take_dish_down(
    dish_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A draft again, for either permission: its address answers 404."""
    dish = await service.take_down(db, dish_id, by=person.id)
    shown = await service.one(db, dish)
    await db.commit()
    return shown


@router.delete("/admin/dishes/{dish_id}", status_code=204, dependencies=[Depends(MANAGE)])
async def delete_dish(
    dish_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> Response:
    """A draft gone; 409 `dishes.published` for one that's on the site."""
    await service.remove(db, dish_id, by=person.id)
    await db.commit()
    return Response(status_code=204)
