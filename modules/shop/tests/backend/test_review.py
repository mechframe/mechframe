"""CodeRabbit's look at #219, each finding held by a test seen failing first:
a delete waits for a checkout naming its variant and is then refused; two
rate saves at once keep one list; an erased buyer stays erased when a pending
checkout is paid after; the export holds pending orders too; and a refund's
restock stays within the stock's limit. Its second look: a limit set while
unlimited checkouts are under way holds what they buy, a refund gives back
only what its payment took, and a variant deleted as a checkout starts is
sold out."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
from payments import public as payments
from shop import privacy as shop_privacy
from shop import service
from shop.models import MAX_STOCK, Order, OrderLine, Product, Rate, Variant
from sqlalchemy import delete, select, update

from kernel import Database, Problem, clock, privacy
from kernel.models import Job as JobRow

from ..conftest import make_person
from .conftest import painting, pending_order

pytestmark = pytest.mark.db

BY = uuid.uuid4()


async def _editor(database: Database) -> uuid.UUID:
    """An account to save a product as: its versions name who saved it."""
    async with database.sessions() as db:
        return await make_person(db)


async def _product_of(database: Database, variant: uuid.UUID) -> uuid.UUID:
    async with database.sessions() as db:
        found = await db.scalar(select(Variant.product_id).where(Variant.id == variant))
        assert found is not None
        return found


async def test_a_delete_waits_for_a_checkout_naming_its_variant_then_is_refused(
    database: Database, installed: None
) -> None:
    variant = await painting(database, stock=None)
    product, by = await _product_of(database, variant), await _editor(database)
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
        waiting = asyncio.create_task(service.remove(editor, product, by=by))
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


async def test_two_rate_saves_from_one_read_keep_the_first(
    database: Database, installed: None
) -> None:
    # The second waits behind the first's lock, then finds the list changed since its
    # read: refused, not saved over it (CodeRabbit on #222).
    async with database.sessions() as db:
        opened = (await service.rates_read(db))["version"]
    async with database.sessions() as first, database.sessions() as second:
        await service.save_rates(first, [_rate("First", "US")], version=opened, by=BY)
        waiting = asyncio.create_task(
            service.save_rates(second, [_rate("Second", "CA")], version=opened, by=BY)
        )
        await asyncio.sleep(0.5)
        assert not waiting.done()  # behind the first's save
        await first.commit()
        with pytest.raises(Problem) as refused:
            await waiting
        assert refused.value.code == "shop.rates_changed"
        await second.rollback()
    async with database.sessions() as db:
        assert list(await db.scalars(select(Rate.label))) == ["First"]


async def test_a_rates_read_answers_the_version_of_the_rates_it_answers(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A save landing between reading the rates and reading their version mustn't pair the
    # old rates with the new version: a save from that read would undo it unseen
    # (CodeRabbit on #222).
    async with database.sessions() as db:
        opened = (await service.rates_read(db))["version"]
        await service.save_rates(db, [_rate("First", "US")], version=opened, by=BY)
        await db.commit()
    async with database.sessions() as db:
        saved = (await service.rates_read(db))["version"]
    read_rates = service.rates
    landed = False

    async def a_save_lands_meanwhile(db: Any) -> list[dict[str, Any]]:
        nonlocal landed
        found = await read_rates(db)
        if not landed:
            landed = True
            async with database.sessions() as other:
                await service.save_rates(other, [_rate("Second", "CA")], version=saved, by=BY)
                await other.commit()
        return found

    monkeypatch.setattr(service, "rates", a_save_lands_meanwhile)
    async with database.sessions() as db:
        read = await service.rates_read(db)
    monkeypatch.setattr(service, "rates", read_rates)
    assert landed
    assert [each["label"] for each in read["items"]] == ["First"]
    async with database.sessions() as db:
        with pytest.raises(Problem) as refused:
            await service.save_rates(db, [_rate("Third", "MX")], version=read["version"], by=BY)
        assert refused.value.code == "shop.rates_changed"
        await db.rollback()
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


# CodeRabbit's second look at #219: a limit set while unlimited checkouts are under
# way, a refund giving back only what its payment took, and a variant deleted while
# a checkout starts.


def _paid_stub(checkout_id: str) -> payments.Paid:
    return payments.Paid(
        id=checkout_id,
        purpose="shop.order:x",
        status="open",
        live=False,
        currency="usd",
        subtotal=None,
        shipping=None,
        tax=None,
        total=None,
        paid_at=None,
    )


def _starting(monkeypatch: pytest.MonkeyPatch, meanwhile: Any) -> None:
    """payments' start and read answered here, never Stripe; `meanwhile` runs in
    another session as the checkout starts, after its cart and holds are read."""

    async def start(db: Any, **kwargs: Any) -> payments.Checkout:
        await meanwhile()
        return payments.Checkout(
            id=str(uuid.uuid4()), url="https://checkout.example.test/pay", expires_at=clock.now()
        )

    async def checkout(db: Any, checkout_id: str) -> payments.Paid:
        return _paid_stub(checkout_id)

    monkeypatch.setattr(service.payments, "start", start)
    monkeypatch.setattr(service.payments, "checkout", checkout)


async def _limit(database: Database, variant: uuid.UUID, stock: int) -> None:
    """An editor's save giving the variant a limit, through `change`."""
    async with database.sessions() as db:
        row = await db.scalar(select(Variant).where(Variant.id == variant))
        assert row is not None
        product = await db.scalar(select(Product).where(Product.id == row.product_id))
        assert product is not None
        sent = {"id": str(row.id), "label": row.label, "price": row.price, "stock": stock}
        by = await make_person(db)
        await service.change(db, product.id, product.version, {"variants": [sent]}, by=by)
        await db.commit()


async def _variant(database: Database, variant: uuid.UUID) -> tuple[int | None, int]:
    async with database.sessions() as db:
        row = (
            await db.execute(select(Variant.stock, Variant.held).where(Variant.id == variant))
        ).one()
        return row[0], row[1]


async def _line_held(database: Database, order_id: uuid.UUID) -> bool:
    async with database.sessions() as db:
        found = await db.scalar(select(OrderLine.held).where(OrderLine.order_id == order_id))
        assert found is not None
        return found


async def test_a_refund_gives_back_only_what_its_payment_took(
    database: Database, installed: None, paid_as: Any
) -> None:
    paid_as(f"took-{uuid.uuid4().hex[:8]}@example.test")
    variant = await painting(database, stock=None)
    order = await pending_order(database, variant, held=False)
    purpose = f"shop.order:{order.id}"
    async with database.sessions() as db:
        await service.paid(db, str(order.checkout_id), purpose)
        await db.commit()
    await _limit(database, variant, 1)  # after it was paid: it took none of this one
    async with database.sessions() as db:
        await service.refunded(db, str(order.checkout_id), purpose, full=True)
        await db.commit()
    assert await _variant(database, variant) == (1, 0)


async def test_a_limit_set_during_an_unlimited_checkout_holds_what_it_buys(
    database: Database, installed: None, paid_as: Any
) -> None:
    paid_as(f"limit-{uuid.uuid4().hex[:8]}@example.test")
    variant = await painting(database, stock=None)
    order = await pending_order(database, variant, held=False)
    await _limit(database, variant, 1)
    assert await _variant(database, variant) == (1, 1)  # none left for another cart
    assert await _line_held(database, order.id)
    purpose = f"shop.order:{order.id}"
    async with database.sessions() as db:
        await service.paid(db, str(order.checkout_id), purpose)
        await db.commit()
    assert await _variant(database, variant) == (0, 0)
    async with database.sessions() as db:
        await service.refunded(db, str(order.checkout_id), purpose, full=True)
        await db.commit()
    assert await _variant(database, variant) == (1, 0)


async def test_a_limit_below_what_unlimited_checkouts_buy_is_refused(
    database: Database, installed: None
) -> None:
    variant = await painting(database, stock=None)
    await pending_order(database, variant, 2, held=False)
    with pytest.raises(Problem) as refused:
        await _limit(database, variant, 1)
    assert refused.value.code == "shop.stock_held"
    assert await _variant(database, variant) == (None, 0)


async def test_a_limit_set_as_a_checkout_starts_is_held_by_it(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    variant = await painting(database, stock=None, ships=False)

    async def meanwhile() -> None:
        await _limit(database, variant, 1)

    _starting(monkeypatch, meanwhile)
    async with database.sessions() as db:
        await service.checkout(
            db, [{"variant_id": str(variant), "quantity": 1}], None, user_id=None, user_email=None
        )
        await db.commit()
    assert await _variant(database, variant) == (1, 1)
    async with database.sessions() as db:
        held = list(await db.scalars(select(OrderLine.held).where(OrderLine.variant_id == variant)))
    assert held == [True]


async def test_a_limit_of_none_set_as_a_checkout_starts_sells_it_out(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    variant = await painting(database, stock=None, ships=False)

    async def meanwhile() -> None:
        await _limit(database, variant, 0)

    _starting(monkeypatch, meanwhile)
    async with database.sessions() as db:
        with pytest.raises(Problem) as refused:
            await service.checkout(
                db,
                [{"variant_id": str(variant), "quantity": 1}],
                None,
                user_id=None,
                user_email=None,
            )
        await db.rollback()
    assert refused.value.code == "shop.sold_out"
    assert refused.value.extra == {"variants": [str(variant)]}
    assert await _variant(database, variant) == (0, 0)


async def test_a_variant_deleted_as_a_checkout_starts_is_sold_out(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    variant = await painting(database, stock=None, ships=False)

    async def meanwhile() -> None:
        async with database.sessions() as other:
            await other.execute(delete(Variant).where(Variant.id == variant))
            await other.commit()

    _starting(monkeypatch, meanwhile)
    async with database.sessions() as db:
        with pytest.raises(Problem) as refused:
            await service.checkout(
                db,
                [{"variant_id": str(variant), "quantity": 1}],
                None,
                user_id=None,
                user_email=None,
            )
        await db.rollback()
    assert refused.value.code == "shop.sold_out"
    assert refused.value.extra == {"variants": [str(variant)]}


async def test_a_payment_racing_a_limit_gives_back_the_hold_the_limit_made(
    database: Database, installed: None, paid_as: Any
) -> None:
    paid_as(f"race-{uuid.uuid4().hex[:8]}@example.test")
    variant = await painting(database, stock=None)
    order = await pending_order(database, variant, held=False)
    by = await _editor(database)
    async with database.sessions() as editor, database.sessions() as payment:
        row = await editor.scalar(select(Variant).where(Variant.id == variant))
        assert row is not None
        product = await editor.scalar(select(Product).where(Product.id == row.product_id))
        assert product is not None
        sent = {"id": str(row.id), "label": row.label, "price": row.price, "stock": 1}
        await service.change(editor, product.id, product.version, {"variants": [sent]}, by=by)
        # The limit is set and the line made a hold, not committed: the payment reads
        # its line unheld, then waits on the variant.
        paying = asyncio.create_task(
            service.paid(payment, str(order.checkout_id), f"shop.order:{order.id}")
        )
        await asyncio.sleep(0.5)
        assert not paying.done()
        await editor.commit()
        await paying
        await payment.commit()
    assert await _variant(database, variant) == (0, 0)
