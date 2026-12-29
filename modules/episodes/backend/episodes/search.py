"""episodes: what site search finds of it (kernel.search, hook 3, decision
0052): each published episode, by its title and its summary. The kernel
indexes an episode as it's published and unpublished; a save of a live one
indexes it again (`service.change`), and a delete takes it out
(`service.remove`)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from episodes import service
from episodes.models import Episode
from kernel import lifecycle, search

#: The episodes a reindex reads at a time.
PAGE = 200


class Episodes(search.Source):
    content_type = service.CONTENT_TYPE

    async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
        episode = await db.scalar(
            select(Episode).where(Episode.id == content_id, lifecycle.visible(Episode))
        )
        return None if episode is None else service.document(episode)

    async def documents(self, db: AsyncSession) -> AsyncIterator[search.Document]:
        """Every published episode, a page at a time by id, so a long run isn't read whole."""
        statement = select(Episode).where(lifecycle.visible(Episode)).order_by(Episode.id)
        after: uuid.UUID | None = None
        while True:
            page = statement if after is None else statement.where(Episode.id > after)
            found = list(await db.scalars(page.limit(PAGE)))
            for episode in found:
                yield service.document(episode)
            if len(found) < PAGE:
                return
            after = found[-1].id


SEARCH: tuple[search.Source, ...] = (Episodes(),)
