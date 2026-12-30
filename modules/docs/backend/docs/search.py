"""docs: what site search finds of it (kernel.search, hook 3, decision 0052):
each guide, by its title and its words. A guide has no lifecycle, so the job
`docs.sync` indexes it (`service.sync`); the kernel's reindex reads it here."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docs import options, service
from docs.models import DocsPage
from kernel import search


class Guides(search.Source):
    content_type = service.CONTENT_TYPE

    async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
        row = await db.get(DocsPage, content_id)
        kept = None if row is None else options.given().guides.get(row.address)
        return None if row is None or kept is None else service.document(row, kept)

    async def documents(self, db: AsyncSession) -> AsyncIterator[search.Document]:
        guides = options.given().guides
        for row in list(await db.scalars(select(DocsPage).order_by(DocsPage.address))):
            if (kept := guides.get(row.address)) is not None:
                yield service.document(row, kept)


SEARCH: tuple[search.Source, ...] = (Guides(),)
