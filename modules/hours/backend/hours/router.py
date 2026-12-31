"""hours' routes (`dev plans/contracts/hours.md` §2), mounted by the kernel at /api/hours
behind require_module("hours"). Everything under /admin takes `hours.hours.manage`, and
answers the page as it then stands."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from hours import service
from hours.schemas import DayChange, DaySave, HoursAdmin, HoursSave, HoursView, TodaySave
from kernel import get_db, public, require_permission

router = APIRouter()

_MANAGE = Depends(require_permission(service.MANAGE))


@router.get("", response_model=HoursView, dependencies=[Depends(public)])
async def hours(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """When the place is open, for anyone: now, the week, the days coming up that
    aren't like it, and where it is."""
    return await service.shown(db)


@router.get("/admin/hours", response_model=HoursAdmin, dependencies=[_MANAGE])
async def admin(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """What staff change, and what everybody sees of it."""
    return await service.view(db)


@router.put("/admin/hours", response_model=HoursAdmin)
async def save(
    body: HoursSave, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Saves the parts that are sent, read at `version`: 422 `hours.not_usable`, by the
    day it's about (`week.4`), and 409 `kernel.settings_conflict` when someone else
    changed the same part first."""
    await service.save(db, body, by=user.id)
    await db.commit()
    return await service.view(db)


@router.put("/admin/today", response_model=HoursAdmin)
async def today(
    body: TodaySave, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Closes the place for the rest of its day, or opens it again: 409
    `hours.another_day` when `on` is over there, 409 `hours.not_set`."""
    await service.close_today(db, body.on, closed=body.closed, note=body.note, by=user.id)
    await db.commit()
    return await service.view(db)


@router.post("/admin/days", response_model=HoursAdmin, status_code=201)
async def add_day(
    body: DaySave, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Adds a day, or a run of them, that isn't like the week: 422 `hours.not_usable`,
    409 `hours.day_taken`, 409 `hours.not_set`."""
    await service.add_day(db, body, by=user.id)
    await db.commit()
    return await service.view(db)


@router.put("/admin/days/{day_id}", response_model=HoursAdmin)
async def change_day(
    day_id: uuid.UUID, body: DayChange, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Changes one, read at `version`: 404 `hours.day_not_found`, 409 `hours.changed`,
    409 `hours.day_taken`, 422 `hours.not_usable`."""
    await service.change_day(db, day_id, body, version=body.version, by=user.id)
    await db.commit()
    return await service.view(db)


@router.delete("/admin/days/{day_id}", response_model=HoursAdmin)
async def remove_day(
    day_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Takes one away: 404 `hours.day_not_found`."""
    await service.remove_day(db, day_id, by=user.id)
    await db.commit()
    return await service.view(db)
