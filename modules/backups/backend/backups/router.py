"""backups' routes (`dev plans/contracts/backups.md` §2), mounted by the kernel
at /api/backups behind require_module("backups"). Staff see how the copies are
doing with `backups.backup.read`, and make or test one with
`backups.backup.manage`. There's no route to download a copy or to restore
one: either would hand the whole database to a stolen staff session."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from backups import service
from backups.schemas import Begun, Copies, Status
from kernel import get_db, require_permission

router = APIRouter()

_READ = Depends(require_permission(service.READ))
_MANAGE = Depends(require_permission(service.MANAGE))


@router.get("/admin/status", response_model=Status, dependencies=[_READ])
async def status(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """How the copies are doing: working, failing and why, not tested yet, or
    not set up and what's still to do."""
    return await service.status(db)


@router.get("/admin/copies", response_model=Copies, dependencies=[_READ])
async def copies(
    cursor: Annotated[str | None, Query(max_length=100)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The copies, newest first, 50 a page, the tries that failed among them."""
    return await service.copies(db, cursor=cursor)


@router.post("/admin/copies", response_model=Begun, status_code=202)
async def back_up_now(
    request: Request, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Begins a copy: 409 `backups.busy` while one is being made, and 409
    `backups.not_set_up` while there's nowhere to copy to."""
    row = await service.ask(db, user.id, request)
    await db.commit()
    return {"id": str(row.id)}


@router.post("/admin/copies/{copy_id}/test", response_model=Begun, status_code=202)
async def try_copy(
    copy_id: uuid.UUID, request: Request, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Begins a test of the copy: 404 `backups.copy_not_found`, 409
    `backups.no_copy` for one that failed, `backups.busy` while another is
    being tested, and `backups.not_set_up`."""
    row = await service.ask_test(db, copy_id, user.id, request)
    await db.commit()
    return {"id": str(row.id)}
