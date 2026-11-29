"""roster's routes (`dev plans/contracts/roster.md` §2), mounted by the kernel
at /api/roster behind require_module("roster"). The shown members and their
disciplines are the public's; everything under /admin is for someone holding
`roster.profile.edit` (their own profile) or `roster.profile.manage` (every
profile), worked out by `who`."""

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
    require_owner_or,
    require_permission,
    settings,
    taxonomy,
)
from roster import service
from roster.models import Profile
from roster.schemas import (
    AccountList,
    AdminMemberDisciplineList,
    AdminProfile,
    AdminProfileList,
    CollectivePage,
    Member,
    MemberCards,
    MemberDisciplineList,
    MemberMoved,
    NewProfile,
    Order,
    ProfileChange,
    Settings,
    WorkChoices,
    WorkKindList,
)

router = APIRouter()

MANAGE = require_permission(service.MANAGE)
_MANAGER = require_owner_or(service.MANAGE)
_EDITOR = require_owner_or(service.EDIT)
_SLUG = f"^{taxonomy.SLUG.pattern}$"


@dataclass(frozen=True)
class Who:
    """The signed-in person, and which of roster's two permissions they hold."""

    id: uuid.UUID
    manages: bool
    edits: bool


async def _holds(guard: OwnerOr) -> bool:
    """Whether the guard's permission is held: `check(None)` passes staff
    holding it alone, since no one owns nothing (portfolio's)."""
    try:
        await guard.check(None)
    except Problem:
        return False
    return True


async def who(manager: OwnerOr = Depends(_MANAGER), editor: OwnerOr = Depends(_EDITOR)) -> Who:
    """403 unless the person holds `roster.profile.edit` or `roster.profile.manage`."""
    manages, edits = await _holds(manager), await _holds(editor)
    if not (manages or edits):
        raise Problem("kernel.forbidden", 403, "You don't have permission to do that.")
    return Who(manager.user.id, manages, edits)


async def _settings(db: AsyncSession) -> Settings:
    found = await settings.for_module(db, "roster")
    return found if isinstance(found, Settings) else Settings()


# --- the public's ----------------------------------------------------------------------------


@router.get("/profiles", response_model=MemberCards, dependencies=[Depends(public)])
async def list_profiles(
    discipline: Annotated[str | None, Query(max_length=80, pattern=_SLUG)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The shown members in staff's order; of one discipline when it's named,
    404 for one that isn't."""
    found = await service.shown_profiles(db, discipline=discipline)
    return {"items": await service.cards(db, found)}


@router.get("/profiles/{slug}", response_model=Member | MemberMoved, dependencies=[Depends(public)])
async def read_profile(slug: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The shown member at /collective/<slug>, or `{moved_to}` for a slug one left."""
    found = await service.shown_at(db, slug)
    if found is None:
        raise Problem("roster.profile_not_found", 404, "There's no member at that address.")
    if isinstance(found, Profile):
        return await service.member(db, found, (await _settings(db)).tab_names)
    return {"moved_to": await service.moved_to(db, found)}


@router.get("/page", response_model=CollectivePage, dependencies=[Depends(public)])
async def collective_page(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The Collective page's title and lead, and the members' booking link, from the settings."""
    found = await _settings(db)
    return {"title": found.title, "lead": found.lead, "booking_link": found.booking_link}


@router.get("/disciplines", response_model=MemberDisciplineList, dependencies=[Depends(public)])
async def list_disciplines(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The disciplines with a shown member, in the order staff set."""
    return {"items": await service.shown_disciplines(db)}


# --- the admin's -----------------------------------------------------------------------------


@router.get("/admin/profiles", response_model=AdminProfileList)
async def list_admin_profiles(
    person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Every profile in order for `manage`, else the one linked to you."""
    return await service.every(db, mine=None if person.manages else person.id)


@router.post(
    "/admin/profiles", response_model=AdminProfile, status_code=201, dependencies=[Depends(MANAGE)]
)
async def new_profile(
    body: NewProfile, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A hidden profile, last in the order; 409 `roster.slug_taken` for a slug another has."""
    profile = await service.create(db, body.model_dump(exclude_unset=True), by=person.id)
    shown = await service.one(db, profile)
    await db.commit()
    return shown


@router.get("/admin/profiles/{profile_id}", response_model=AdminProfile)
async def read_one(
    profile_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """One profile with its `version`, for its member or `manage`."""
    profile = await service.get(db, profile_id)
    service.may_change(profile, by=person.id, manages=person.manages, edits=person.edits)
    return await service.one(db, profile)


@router.patch("/admin/profiles/{profile_id}", response_model=AdminProfile)
async def save_profile(
    profile_id: uuid.UUID,
    body: ProfileChange,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves it, and a shown profile changes on the site at once; 409
    `roster.changed` on a stale `version`, with the profile now."""
    fields = body.model_dump(include=body.model_fields_set - {"version"})
    profile = await service.change(
        db,
        profile_id,
        body.version,
        fields,
        by=person.id,
        manages=person.manages,
        edits=person.edits,
    )
    shown = await service.one(db, profile)
    await db.commit()
    return shown


@router.put("/admin/order", response_model=AdminProfileList, dependencies=[Depends(MANAGE)])
async def reorder(
    body: Order, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Every profile at its place in `ids`; 422 `roster.order_mismatch` unless
    it names each one once."""
    await service.reorder(db, body.ids, by=person.id)
    shown = await service.every(db, mine=None)
    await db.commit()
    return shown


@router.delete("/admin/profiles/{profile_id}", status_code=204, dependencies=[Depends(MANAGE)])
async def delete_profile(
    profile_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> Response:
    """Gone, with its work, its moves, its disciplines, its photo's use and its search document."""
    await service.remove(db, profile_id, by=person.id)
    await db.commit()
    return Response(status_code=204)


@router.get("/admin/accounts", response_model=AccountList, dependencies=[Depends(MANAGE)])
async def list_accounts(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Who a profile may be linked to: every active account that may edit a profile."""
    return {"items": await service.accounts(db)}


@router.get("/admin/disciplines", response_model=AdminMemberDisciplineList)
async def list_admin_disciplines(
    _: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Every discipline with its id and all its members, for the editor and the Disciplines dialog."""
    found = await service.counted(db, shown=False)
    return {
        "items": [
            {
                "id": each["id"],
                "slug": each["slug"],
                "label": each["label"],
                "position": each["position"],
                "members": each["members"],
            }
            for each in found
        ]
    }


@router.get("/admin/kinds", response_model=WorkKindList)
async def list_kinds(_: Who = Depends(who), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The kinds of thing a profile may point at."""
    return {"items": await service.kinds(db)}


@router.get("/admin/pick", response_model=WorkChoices)
async def pick(
    type: Annotated[str, Query(min_length=3, max_length=80)],
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    _: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A page of `type`'s live things to add, newest edit first."""
    return await service.choices(db, type, q, cursor)
