"""swap-picker's routes (`dev plans/contracts/swap-picker.md` §2), mounted by
the kernel at /api/swap-picker behind require_module("swap-picker"). A live
picker is the public's; everything under /admin is for someone holding
`swap-picker.picker.manage` or `.publish`, worked out by `who` (dishes'
pattern): the first edits drafts and deletes them, the second puts one live
and changes a live one, and either takes one down."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import (
    OwnerOr,
    Problem,
    answer,
    get_db,
    public,
    refs,
    require_owner_or,
    require_permission,
)
from swap_picker import options, service
from swap_picker.models import MAX_KEY
from swap_picker.options import KEY
from swap_picker.schemas import (
    TYPE,
    AdminPicker,
    AdminPickers,
    LivePicker,
    NoPicker,
    PickerSave,
    PickerSeen,
    SwapThings,
)

router = APIRouter()

MANAGE = require_permission(service.MANAGE)
PUBLISH = require_permission(service.PUBLISH)
_MANAGER = require_owner_or(service.MANAGE)
_PUBLISHER = require_owner_or(service.PUBLISH)
#: A page reads its picker at each visit; a minute old is fine.
CACHE = "public, max-age=60"

Place = Annotated[str, Path(max_length=MAX_KEY, pattern=f"^{KEY.pattern}$")]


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


@router.get(
    "/pickers/{place}", response_model=LivePicker | NoPicker, dependencies=[Depends(public)]
)
async def read_picker(place: Place, db: AsyncSession = Depends(get_db)) -> Response:
    """The place's picker with every choice, each with its own allergen line;
    `{empty}` while none is on the site, a draft included; 404 for a place the
    site's code doesn't name."""
    if options.given().place(place) is None:
        raise Problem("swap-picker.picker_not_found", 404, "There's no such picker.")
    found = await service.live(db, place)
    if found is None:
        # Not kept, so a picker shows from the moment it's put live.
        return answer(NoPicker, {"empty": True}, headers={"Cache-Control": "no-store"})
    return answer(LivePicker, found, headers={"Cache-Control": CACHE})


# --- the admin's -----------------------------------------------------------------------------


@router.get("/admin/pickers", response_model=AdminPickers, dependencies=[Depends(who)])
async def list_admin_pickers(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Every place a picker goes, with its picker or none, and what a choice may have."""
    return await service.every(db)


@router.get("/admin/about", response_model=SwapThings, dependencies=[Depends(MANAGE)])
async def list_things(
    type: Annotated[str | None, Query(max_length=refs.MAX_TYPE, pattern=TYPE)] = None,
    q: Annotated[str | None, Query(max_length=refs.MAX_QUERY)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The types a choice may be and, with `type`, a page of its things, drafts
    too, matching `q`, each with what to keep in sight: a dish's allergen line."""
    return await service.things(db, type, q, cursor)


@router.put("/admin/pickers/{place}", response_model=AdminPicker, dependencies=[Depends(MANAGE)])
async def save_picker(
    place: Place,
    body: PickerSave,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves the whole picker, made at its first save (`version` 0). A live one
    changes at once, for someone who may put one live (else 403
    `swap-picker.needs_publish`); 409 `swap-picker.changed` on a stale
    `version`, with the picker now."""
    picker = await service.save(
        db, place, body.model_dump(), by=person.id, publishes=person.publishes
    )
    shown = await service.one(db, picker)
    await db.commit()
    return shown


@router.post(
    "/admin/pickers/{place}/publish", response_model=AdminPicker, dependencies=[Depends(PUBLISH)]
)
async def publish_picker(
    place: Place,
    body: PickerSeen,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Live now, as its approver read it; 422 `swap-picker.not_ready` names
    what it still needs."""
    picker = await service.publish(db, place, body.version, body.seen, by=person.id)
    shown = await service.one(db, picker)
    await db.commit()
    return shown


@router.post(
    "/admin/pickers/{place}/still-right",
    response_model=AdminPicker,
    dependencies=[Depends(PUBLISH)],
)
async def picker_still_right(
    place: Place,
    body: PickerSeen,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Its choices are right for what they are as `seen`: the flag is cleared."""
    picker = await service.still_right(db, place, body.version, body.seen, by=person.id)
    shown = await service.one(db, picker)
    await db.commit()
    return shown


@router.post("/admin/pickers/{place}/unpublish", response_model=AdminPicker)
async def unpublish_picker(
    place: Place, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Off the site, a draft again, for either permission."""
    picker = await service.unpublish(db, place, by=person.id)
    shown = await service.one(db, picker)
    await db.commit()
    return shown


@router.delete("/admin/pickers/{place}", status_code=204, dependencies=[Depends(MANAGE)])
async def delete_picker(
    place: Place, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> Response:
    """A draft deleted, its place empty again; 409 `swap-picker.live` for one on the site."""
    await service.remove(db, place, by=person.id)
    await db.commit()
    return Response(status_code=204)
