"""error-desk's routes (`dev plans/contracts/error-desk.md` §4), mounted by the kernel at
/api/error-desk behind require_module("error-desk"). All are staff's, and take
`error-desk.error.manage`; what visitors' browsers send comes through the kernel."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from error_desk import service
from error_desk.schemas import FaultMove, FaultOpened, Faults, FaultState, FaultsText
from kernel import get_db, require_permission

router = APIRouter()

_MANAGE = Depends(require_permission(service.MANAGE))


@router.get("/admin/errors", response_model=Faults, dependencies=[_MANAGE])
async def errors(
    state: FaultState = "open",
    cursor: Annotated[str | None, Query(max_length=100)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The ones that stand so, the last seen first, 50 at a time, with how many there are of
    each."""
    return await service.page(db, state=state, cursor=cursor)


@router.get("/admin/errors/{error_id}", response_model=FaultOpened, dependencies=[_MANAGE])
async def error(error_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """All of one: 404 `error-desk.error_not_found`."""
    return await service.one(db, error_id)


@router.put("/admin/errors/{error_id}", response_model=FaultOpened)
async def move(
    error_id: uuid.UUID,
    body: FaultMove,
    user: Any = _MANAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Says it's fixed, or to be ignored, or open after all: 404 `error-desk.error_not_found`."""
    await service.move(db, error_id, body.state, by=user.id)
    await db.commit()
    return await service.one(db, error_id)


@router.get("/admin/text", response_model=FaultsText, dependencies=[_MANAGE])
async def as_text(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The open ones in words, 50 at most, for a person or an agent who fixes them."""
    return await service.as_text(db)
