"""What other modules may call (SPEC 7), when they list `galleries` in
`requires`, and what a site's own code may: published albums for its server
copy, each as `GET /api/galleries/albums` answers it."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from galleries import service
from galleries.schemas import LiveAlbum

__all__ = ["LiveAlbum", "latest"]


async def latest(db: AsyncSession, *, limit: int = 3) -> list[LiveAlbum]:
    """The published albums with the newest dates."""
    found = await service.newest(db, limit=limit)
    return [LiveAlbum.model_validate(each) for each in await service.shown(db, found)]
