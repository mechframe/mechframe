"""`shop.public`'s reads for a site's own server copy (`dev plans/contracts/shop-public-reads.md`,
VM Website's SP10 and SP11): every live product's card with when it changed,
and the categories with something live in them."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest
from shop import public, service
from shop.models import Product, Variant
from sqlalchemy import select

from kernel import Database, clock, taxonomy

pytestmark = pytest.mark.db


async def _product(
    database: Database, *, minutes_ago: int, category: str | None = None, live: bool = True
) -> uuid.UUID:
    """A product published `minutes_ago` (or a draft), in `category`, with $20 and $40 variants."""
    at = clock.now() - timedelta(minutes=minutes_ago)
    product_id = uuid.uuid4()
    async with database.sessions() as db:
        db.add(
            Product(
                id=product_id,
                version=1,
                slug=f"p-{uuid.uuid4().hex[:12]}",
                title="Print",
                created_at=at,
                updated_at=at,
                status="published" if live else "draft",
                published_at=at if live else None,
            )
        )
        await db.flush()
        for position, price in enumerate((4000, 2000)):
            db.add(
                Variant(
                    id=uuid.uuid4(),
                    product_id=product_id,
                    position=position,
                    label=f"Size {position}",
                    price=price,
                    stock=3,
                    held=0,
                    preorder=False,
                    ships=True,
                    delivers=[],
                )
            )
        if category:
            await taxonomy.tag(db, service.CONTENT_TYPE, product_id, service.CATEGORY, [category])
        await db.commit()
    return product_id


async def test_products_gives_every_live_card_newest_first_with_when_it_changed(
    database: Database, installed: None
) -> None:
    category = f"c-{uuid.uuid4().hex[:10]}"
    older = await _product(database, minutes_ago=3, category=category)
    newer = await _product(database, minutes_ago=2)
    draft = await _product(database, minutes_ago=1, category=category, live=False)
    mine = {str(older), str(newer), str(draft)}

    async with database.sessions() as db:
        every = [card for card in await public.products(db) if card["id"] in mine]
        kept = [card for card in await public.products(db, category=category) if card["id"] in mine]
        unknown = await public.products(db, category=f"c-{uuid.uuid4().hex[:10]}")
        ids = [older, newer, draft]
        rows = {row.id: row for row in await db.scalars(select(Product).where(Product.id.in_(ids)))}

    assert [card["id"] for card in every] == [str(newer), str(older)]
    for card in every:
        assert isinstance(card["updated_at"], datetime)
        assert card["updated_at"] == rows[uuid.UUID(card["id"])].updated_at
        assert (card["price"], card["price_varies"]) == (2000, True)
    assert [card["id"] for card in kept] == [str(older)]
    assert kept[0]["category"] == {"slug": category, "label": taxonomy.label_of(category)}
    assert unknown == []


async def test_categories_names_only_those_with_a_live_product(
    database: Database, installed: None
) -> None:
    live = f"c-{uuid.uuid4().hex[:10]}"
    drafted = f"c-{uuid.uuid4().hex[:10]}"
    await _product(database, minutes_ago=1, category=live)
    await _product(database, minutes_ago=1, category=drafted, live=False)

    async with database.sessions() as db:
        found = [each for each in await public.categories(db) if each["slug"] in {live, drafted}]

    assert found == [{"slug": live, "label": taxonomy.label_of(live)}]
