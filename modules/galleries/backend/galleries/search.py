"""galleries: what site search finds of it (kernel.search, hook 3, decision
0052): each published album, by its title, its place, its words and its
photos' captions. The kernel indexes an album as it's published and
unpublished; a save of a live one, or a change to its captions, indexes it
again (`galleries.service`), and a delete takes it out."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from galleries import service
from galleries.models import Album
from kernel import lifecycle, search

#: The albums a reindex reads at a time.
PAGE = 200


class Albums(search.Source):
    content_type = service.CONTENT_TYPE

    async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
        album = await db.scalar(
            select(Album).where(Album.id == content_id, lifecycle.visible(Album))
        )
        return None if album is None else await service.document(db, album)

    async def documents(self, db: AsyncSession) -> AsyncIterator[search.Document]:
        """Every published album, a page at a time by id, so a long run isn't read whole."""
        statement = select(Album).where(lifecycle.visible(Album)).order_by(Album.id)
        after: uuid.UUID | None = None
        while True:
            page = statement if after is None else statement.where(Album.id > after)
            found = list(await db.scalars(page.limit(PAGE)))
            for album in found:
                yield await service.document(db, album)
            if len(found) < PAGE:
                return
            after = found[-1].id


SEARCH: tuple[search.Source, ...] = (Albums(),)
