"""shop's hook 11 `USES` (decision 0081): the module that owns a thing reads
"Used in" through `kernel.refs.uses`, so shop answers each thing a product is
about ("<product> in the shop") and each a variant delivers ("Sold as
<product>"), drafts too. CI's e2e met it through media's video page first: the
delivered things' query couldn't be built (#219)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from shop import service
from shop.models import Product, Variant
from shop.refs import USES
from sqlalchemy import text

from harness import probe_delivery
from kernel import Database, clock, refs

from ..conftest import make_person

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


async def _deletable(database: Database, thing: uuid.UUID) -> bool:
    """Whether a delete could lock the thing now (hook 11's lock, decision 0092): tried, then let go."""
    async with database.sessions() as other:
        got = await other.scalar(
            text("SELECT pg_try_advisory_xact_lock(:kind, :key)"),
            {"kind": refs.LOCK_CLASS, "key": refs.lock_key(TYPE, thing)},
        )
        await other.rollback()
    return bool(got)


async def test_a_save_pins_what_a_product_is_about_and_delivers_until_it_ends(
    database: Database, installed: None
) -> None:
    # Decision 0092: a delete of either waits for the save, then sees its use.
    about, delivered = uuid.uuid4(), uuid.uuid4()
    probe_delivery.FILES.update({about: "Cover", delivered: "Stems"})
    sent = {
        "title": "Stems pack",
        "about": {"type": TYPE, "id": str(about)},
        "variants": [
            {
                "label": "Stems",
                "price": 1500,
                "ships": False,
                "delivers": [{"type": TYPE, "id": str(delivered)}],
            }
        ],
    }
    try:
        async with database.sessions() as db:
            await service.create(db, sent, by=await make_person(db))
            assert not await _deletable(database, about)
            assert not await _deletable(database, delivered)
            await db.rollback()
        assert await _deletable(database, about)
        assert await _deletable(database, delivered)
    finally:
        for each in (about, delivered):
            probe_delivery.FILES.pop(each, None)
