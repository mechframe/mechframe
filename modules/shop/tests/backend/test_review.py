"""CodeRabbit's look at #219, each finding held by a test seen failing first:
a delete waits for a checkout naming its variant and is then refused; two
rate saves at once keep one list; an erased buyer stays erased when a pending
checkout is paid after; the export holds pending orders too; and a refund's
restock stays within the stock's limit."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
from shop import privacy as shop_privacy
from shop import service
from shop.models import MAX_STOCK, Order, OrderLine, Rate, Variant
from sqlalchemy import select, update

from kernel import Database, Problem, clock, privacy
from kernel.models import Job as JobRow

from .conftest import painting, pending_order

pytestmark = pytest.mark.db

BY = uuid.uuid4()


async def _product_of(database: Database, variant: uuid.UUID) -> uuid.UUID:
    async with database.sessions() as db:
        found = await db.scalar(select(Variant.product_id).where(Variant.id == variant))
        assert found is not None
        return found


async def test_a_delete_waits_for_a_checkout_naming_its_variant_then_is_refused(
    database: Database, installed: None
) -> None:
    variant = await painting(database, stock=None)
    product = await _product_of(database, variant)
    async with database.sessions() as checkout, database.sessions() as editor:
        order = Order(
            id=uuid.uuid4(),
            view_hash=uuid.uuid4().hex * 2,
            status="pending",
            fulfilment="none",
            checkout_id=uuid.uuid4(),
            live=False,
            currency="usd",
            created_at=clock.now(),
        )
        checkout.add(order)
        await checkout.flush()
        checkout.add(
            OrderLine(
                id=uuid.uuid4(),
                order_id=order.id,
                variant_id=variant,
                product_title="Original",
                variant_label="Canvas",
                unit_price=90000,
                quantity=1,
                ships=True,
                delivers=[],
                position=0,
            )
        )
        await checkout.flush()  # the line is in, not committed: the editor's check sees none
        waiting = asyncio.create_task(service.remove(editor, product, by=BY))
        await asyncio.sleep(0.5)
        assert not waiting.done()  # on the checkout's line
        await checkout.commit()
        with pytest.raises(Problem) as refused:
            await waiting
        assert refused.value.code == "shop.in_use"
        await editor.rollback()
    async with database.sessions() as db:
        line = await db.scalar(select(OrderLine).where(OrderLine.order_id == order.id))
        assert line is not None
        assert line.variant_id == variant


def _rate(label: str, country: str) -> dict[str, Any]:
    return {"label": label, "amount": 500, "countries": [country], "min_days": 2, "max_days": 5}


async def test_two_rate_saves_at_once_keep_one_list(database: Database, installed: None) -> None:
    async with database.sessions() as first, database.sessions() as second:
        await service.save_rates(first, [_rate("First", "US")], by=BY)
        waiting = asyncio.create_task(service.save_rates(second, [_rate("Second", "CA")], by=BY))
        await asyncio.sleep(0.5)
        assert not waiting.done()  # behind the first's save
        await first.commit()
        await waiting
        await second.commit()
    async with database.sessions() as db:
        assert list(await db.scalars(select(Rate.label))) == ["Second"]


async def test_an_erased_buyer_stays_erased_when_their_pending_checkout_is_paid(
    database: Database, installed: None, paid_as: Any
) -> None:
    email = f"late-{uuid.uuid4().hex[:8]}@example.test"
    paid_as(email)
    variant = await painting(database, stock=3, held=1)
    order = await pending_order(database, variant)
    async with database.sessions() as db:
        await db.execute(update(Order).where(Order.id == order.id).values(email=email))
        await db.commit()
    async with database.sessions() as db:
        await shop_privacy.delete_user_data(db, privacy.Subject(uuid.uuid4(), email))
        await db.commit()
    async with database.sessions() as db:
        await service.paid(db, str(order.checkout_id), f"shop.order:{order.id}")
        await db.commit()
    async with database.sessions() as db:
        found = await db.scalar(select(Order).where(Order.id == order.id))
        assert found is not None
        assert found.status == "paid"
        assert (found.email, found.name, found.address, found.card_last4) == (None,) * 4
        sent = list(
            await db.scalars(
                select(JobRow.payload).where(
                    JobRow.name == "probe-delivery.paid", JobRow.payload.contains(str(order.id))
                )
            )
        )
    assert len(sent) == 1
    assert email not in str(sent[0])
    assert "Ada Buyer" not in str(sent[0])


async def test_the_export_holds_a_pending_order_too(database: Database, installed: None) -> None:
    email = f"pending-{uuid.uuid4().hex[:8]}@example.test"
    variant = await painting(database, stock=3, held=1)
    order = await pending_order(database, variant)
    async with database.sessions() as db:
        await db.execute(update(Order).where(Order.id == order.id).values(email=email))
        await db.commit()
    async with database.sessions() as db:
        exported = await shop_privacy.export_user_data(db, privacy.Subject(uuid.uuid4(), email))
    assert [each["status"] for each in exported["shop_orders"]] == ["pending"]


async def test_a_refund_s_restock_stays_within_the_stock_limit(
    database: Database, installed: None, paid_as: Any
) -> None:
    paid_as(f"full-{uuid.uuid4().hex[:8]}@example.test")
    variant = await painting(database, stock=3, held=1)
    order = await pending_order(database, variant)
    purpose = f"shop.order:{order.id}"
    async with database.sessions() as db:
        await service.paid(db, str(order.checkout_id), purpose)
        await db.commit()
    async with database.sessions() as db:
        await db.execute(update(Variant).where(Variant.id == variant).values(stock=MAX_STOCK))
        await db.commit()
    async with database.sessions() as db:
        await service.refunded(db, str(order.checkout_id), purpose, full=True)
        await db.commit()
    async with database.sessions() as db:
        found = await db.scalar(select(Variant.stock).where(Variant.id == variant))
        status = await db.scalar(select(Order.status).where(Order.id == order.id))
    assert (found, status) == (MAX_STOCK, "refunded")
