"""feeds' routes (`dev plans/contracts/feeds.md` §2), mounted by the kernel at
/api/feeds behind require_module("feeds"), for `feeds.feed.manage`. The feeds
themselves are `server_copy.py`'s."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from feeds import service
from feeds.schemas import FeedsSave, FeedsView
from kernel import get_db, require_permission

router = APIRouter()

_MANAGE = Depends(require_permission(service.MANAGE))


@router.get("/admin/feeds", response_model=FeedsView, dependencies=[_MANAGE])
async def feeds(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Each kind of thing the site publishes, whether it's in the feeds and its
    newest, and the choices."""
    return await service.view(db)


@router.put("/admin/feeds", response_model=FeedsView)
async def save(
    body: FeedsSave, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Saves the choices, read at `version`: 409 `kernel.settings_conflict` when
    someone else changed the same one first."""
    await service.save(db, body, by=user.id)
    await db.commit()
    return await service.view(db)
