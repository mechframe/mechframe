"""shop's hook 11 `USES` (decision 0081): the module that owns a thing reads
"Used in" through `kernel.refs.uses`, so shop answers each thing a product is
about ("<product> in the shop") and each a variant delivers ("Sold as
<product>"), drafts too. CI's e2e met it through media's video page first: the
delivered things' query couldn't be built (#219)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from shop.models import Product, Variant
from shop.refs import USES

from kernel import Database, clock

pytestmark = pytest.mark.db

TYPE = "probe-delivery.file"


async def _product(database: Database, *, about: uuid.UUID, delivers: uuid.UUID) -> uuid.UUID:
    now = clock.now() - timedelta(minutes=1)
    product_id = uuid.uuid4()
    async with database.sessions() as db:
        db.add(
            Product(
                id=product_id,
                version=1,
                slug=f"night-drive-{uuid.uuid4().hex[:10]}",
                title="Night Drive",
                created_at=now,
                updated_at=now,
                status="draft",
                about_type=TYPE,
                about_id=about,
            )
        )
        await db.flush()
        db.add(
            Variant(
                id=uuid.uuid4(),
                product_id=product_id,
                label="Download",
                price=900,
                stock=None,
                held=0,
                ships=False,
                delivers=[{"type": TYPE, "id": str(delivers)}],
                position=0,
            )
        )
        await db.commit()
    return product_id


async def test_uses_names_what_a_product_is_about_and_what_it_delivers(
    database: Database, installed: None
) -> None:
    about, delivered, unused = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    product_id = await _product(database, about=about, delivers=delivered)
    (pointer,) = USES
    async with database.sessions() as db:
        found = await pointer.uses(db, TYPE, [about, delivered, unused])
    editor = f"/admin/shop/products/{product_id}"
    assert [(use.label, use.link) for use in found[about]] == [("Night Drive in the shop", editor)]
    assert [(use.label, use.link) for use in found[delivered]] == [("Sold as Night Drive", editor)]
    assert unused not in found


async def test_uses_of_another_type_finds_nothing(database: Database, installed: None) -> None:
    thing = uuid.uuid4()
    await _product(database, about=thing, delivers=thing)
    (pointer,) = USES
    async with database.sessions() as db:
        assert await pointer.uses(db, "media.video", [thing]) == {}
