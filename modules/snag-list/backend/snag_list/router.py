"""snag-list's routes (`dev plans/contracts/snag-list.md` §2), mounted by the kernel at
/api/snag-list behind require_module("snag-list"). All of it takes
`snag-list.snag.manage`, on the site's own pages as in the admin."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import device_label, get_db, require_permission
from snag_list import service
from snag_list.models import MAX_PATH
from snag_list.schemas import AsText, Here, SnagChange, SnagNew, Snags, SnagView, State

router = APIRouter()

_MANAGE = Depends(require_permission(service.MANAGE))


@router.get("/admin/snags", response_model=Snags, dependencies=[_MANAGE])
async def snags(
    state: State = "fix",
    cursor: Annotated[str | None, Query(max_length=100)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """One state's, newest first, 50 a page, with how many there are in each."""
    return await service.page(db, state=state, cursor=cursor)


@router.post("/admin/snags", response_model=SnagView, status_code=201)
async def add(
    body: SnagNew, request: Request, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Adds one, to fix: 409 `snag-list.full` with 1,000 open."""
    device = device_label(request.headers.get("user-agent", ""))
    made = await service.add(db, body, device=device, by=user.id)
    await db.commit()
    return await service.view(db, made)


@router.get("/admin/snags/{snag_id}", response_model=SnagView, dependencies=[_MANAGE])
async def snag(snag_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One as it stands now: 404 `snag-list.snag_not_found`."""
    return await service.one(db, snag_id)


@router.put("/admin/snags/{snag_id}", response_model=SnagView)
async def change(
    snag_id: uuid.UUID,
    body: SnagChange,
    user: Any = _MANAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Changes what's said of one or how it stands, read at `version`: 404
    `snag-list.snag_not_found`, 409 `snag-list.changed`, 409 `snag-list.full` opening a done
    one again with 1,000 open."""
    row = await service.change(db, snag_id, body, by=user.id)
    await db.commit()
    return await service.view(db, row)


@router.delete("/admin/snags/{snag_id}", status_code=204)
async def remove(
    snag_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> None:
    """Takes one off the list for good: 404 `snag-list.snag_not_found`."""
    await service.remove(db, snag_id, by=user.id)
    await db.commit()


@router.get("/admin/here", response_model=Here, dependencies=[_MANAGE])
async def here(
    path: Annotated[str, Query(max_length=MAX_PATH)], db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """What's open on one page, whatever followed its `?`, the oldest first."""
    return await service.here(db, path)


@router.get("/admin/text", response_model=AsText, dependencies=[_MANAGE])
async def as_text(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """What's to fix in words, page by page, for a person or an agent who fixes it."""
    return await service.as_text(db)
