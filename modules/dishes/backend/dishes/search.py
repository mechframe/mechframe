"""dishes: what site search finds of it (kernel.search, hook 3, decision
0052): each published dish, by its name and every word on its page. The
kernel indexes a dish as it's published and taken down; a save of a
published one indexes it again (`service.change`), and a delete takes it out
(`service.remove`)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from dishes import service
from dishes.models import Dish
from kernel import lifecycle, search


class Dishes(search.Source):
    content_type = service.CONTENT_TYPE

    async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
        dish = await db.scalar(select(Dish).where(Dish.id == content_id, lifecycle.visible(Dish)))
        return None if dish is None else await service.document(db, dish)

    async def documents(self, db: AsyncSession) -> AsyncIterator[search.Document]:
        """Every published dish, in one read: a site holds 200 at most."""
        for document in await service.documents(db, await service.published(db)):
            yield document


SEARCH: tuple[search.Source, ...] = (Dishes(),)
