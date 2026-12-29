"""What other modules may call (SPEC 7), when they list `episodes` in
`requires`, and what a site's own code may: published episodes for its server
copy, each as `GET /api/episodes/episodes` answers it, and `Options`, for its
`app/site/options.py` (hook 12)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from episodes import service
from episodes.options import Options
from episodes.schemas import LiveEpisode

__all__ = ["LiveEpisode", "Options", "episodes_about", "latest"]


async def episodes_about(
    db: AsyncSession, type: str, id: uuid.UUID, *, limit: int = service.PER_PAGE
) -> list[LiveEpisode]:
    """The published episodes about one thing, newest date first: a dish's, for its page."""
    found = await service.newest(db, about=(type, id), limit=limit)
    return [LiveEpisode.model_validate(each) for each in await service.shown(db, found)]


async def latest(db: AsyncSession, *, limit: int = 3) -> list[LiveEpisode]:
    """The published episodes with the newest dates."""
    found = await service.newest(db, limit=limit)
    return [LiveEpisode.model_validate(each) for each in await service.shown(db, found)]
