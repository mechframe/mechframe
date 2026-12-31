"""The pictures made for pages with none of their own (decision 0149). seo has no
public page: the kernel asks this for each of the site's others."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy
from seo import pictures, service


class _Made(server_copy.Pictures):
    async def picture(self, db: AsyncSession, path: str) -> server_copy.Picture | None:
        found = await service.picture_of(db, path)
        if found is None:
            return None
        return server_copy.Picture(found, pictures.WIDTH, pictures.HEIGHT)


PICTURES = _Made()
