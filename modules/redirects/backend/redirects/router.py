"""redirects' routes (`dev plans/contracts/redirects.md` §2), mounted by the kernel at
/api/redirects behind require_module("redirects"). All of it takes
`redirects.redirect.manage`. The visits themselves come through `server_copy.py`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import get_db, require_permission
from redirects import service
from redirects.schemas import (
    Leave,
    MissedList,
    Pasted,
    PastedList,
    RedirectChange,
    Redirects,
    RedirectSave,
    RedirectView,
)

router = APIRouter()

_MANAGE = Depends(require_permission(service.MANAGE))


@router.get("/admin/redirects", response_model=Redirects, dependencies=[_MANAGE])
async def redirects(
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=100)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The old addresses and where each goes, newest first, 50 a page. `q` is part
    of either."""
    return await service.page(db, q=q, cursor=cursor)


@router.post("/admin/redirects", response_model=RedirectView, status_code=201)
async def add(
    body: RedirectSave, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Adds one: 422 `redirects.not_usable`, which says of `old` or `to` why not."""
    made = await service.add(
        db, old=body.old, to=body.to, under=body.under, rest=body.rest, by=user.id
    )
    await db.commit()
    return await service.view(db, made)


@router.put("/admin/redirects/{redirect_id}", response_model=RedirectView)
async def change(
    redirect_id: uuid.UUID,
    body: RedirectChange,
    user: Any = _MANAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Changes one, read at `version`: 404 `redirects.redirect_not_found`, 409
    `redirects.changed`, 422 `redirects.not_usable`."""
    row = await service.change(
        db,
        redirect_id,
        old=body.old,
        to=body.to,
        under=body.under,
        rest=body.rest,
        version=body.version,
        by=user.id,
    )
    await db.commit()
    return await service.view(db, row)


@router.delete("/admin/redirects/{redirect_id}", status_code=204)
async def remove(
    redirect_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> None:
    """Takes one away: 404 `redirects.redirect_not_found`, 409 `redirects.needed`
    when another would go round in a circle without it."""
    await service.remove(db, redirect_id, by=user.id)
    await db.commit()


@router.post("/admin/list", response_model=PastedList)
async def many(
    body: Pasted, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Reads a pasted list, a line each, and adds its good lines when `save`: 422
    `redirects.list_too_long` past 1,000 lines."""
    found = await service.many(db, body.text, save=body.save, by=user.id)
    await db.commit()
    return found


@router.get("/admin/missed", response_model=MissedList, dependencies=[_MANAGE])
async def missed(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """What people and search engines asked for that isn't here, the most asked first."""
    return await service.missed(db)


@router.post("/admin/missed/leave", status_code=204, dependencies=[_MANAGE])
async def leave(body: Leave, db: AsyncSession = Depends(get_db)) -> None:
    """Leaves one off that list from now on."""
    await service.leave(db, body.path)
    await db.commit()
