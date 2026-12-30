"""licensing: what site search finds of it (kernel.search, hook 3, decision
0052): each beat for sale, by its title, tempo, key, genre, moods and makers,
at its page. The kernel indexes a beat as it's published and unpublished, and
an exclusive's sale unpublishes it; a save of one for sale indexes it again
(`service.change`), and a delete takes it out (`service.remove`)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import lifecycle, search
from licensing import service
from licensing.models import Work

#: The beats a reindex reads at a time.
PAGE = 200


class Beats(search.Source):
    content_type = service.CONTENT_TYPE

    async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
        work = await db.scalar(select(Work).where(Work.id == content_id, lifecycle.visible(Work)))
        if work is None or not service.for_sale(work):
            return None
        return (await service.documents(db, [work]))[0]

    async def documents(self, db: AsyncSession) -> AsyncIterator[search.Document]:
        """Every beat for sale, a page at a time by id."""
        after: uuid.UUID | None = None
        while True:
            statement = (
                select(Work)
                .where(lifecycle.visible(Work), Work.sold_exclusive_at.is_(None))
                .order_by(Work.id)
                .limit(PAGE)
            )
            if after is not None:
                statement = statement.where(Work.id > after)
            found = list(await db.scalars(statement))
            for document in await service.documents(db, found):
                yield document
            if len(found) < PAGE:
                return
            after = found[-1].id


SEARCH: tuple[search.Source, ...] = (Beats(),)
