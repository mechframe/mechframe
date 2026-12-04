"""shop: what site search finds of it (kernel.search, hook 3, decision 0052):
each live product, by its title, its line, its words, its category and its
tags, at its page. The kernel indexes a product as it's published and
unpublished; a save of a live one indexes it again (`service.change`), and a
delete takes it out (`service.remove`)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import lifecycle, search
from shop import service
from shop.models import Product

#: The products a reindex reads at a time.
PAGE = 200


class Products(search.Source):
    content_type = service.CONTENT_TYPE

    async def document(self, db: AsyncSession, content_id: uuid.UUID) -> search.Document | None:
        product = await db.scalar(
            select(Product).where(Product.id == content_id, lifecycle.visible(Product))
        )
        return None if product is None else await service.document(db, product)

    async def documents(self, db: AsyncSession) -> AsyncIterator[search.Document]:
        """Every live product, a page at a time by id."""
        after: uuid.UUID | None = None
        while True:
            statement = (
                select(Product).where(lifecycle.visible(Product)).order_by(Product.id).limit(PAGE)
            )
            if after is not None:
                statement = statement.where(Product.id > after)
            found = list(await db.scalars(statement))
            for product in found:
                yield await service.document(db, product)
            if len(found) < PAGE:
                return
            after = found[-1].id


SEARCH: tuple[search.Source, ...] = (Products(),)
