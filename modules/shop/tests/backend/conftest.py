"""shop's service tests: the harness's test app built once, so the modules'
emails, events, notifications and terms are installed for the process as a
site's are, then shop's service called on sessions of the migrated test
database. No test here calls Stripe: payments' two reads of it are replaced
where a test needs them (`paid_as`)."""

from __future__ import annotations

import os
import uuid
from datetime import timedelta
from typing import Any

import pytest
import pytest_asyncio
from payments import public as payments
from shop import service
from shop.models import Order, OrderLine, Product, Variant

from kernel import Database, clock


@pytest.fixture(scope="session")
def installed(migrated_url: str) -> None:
    from harness.testing import build_test_app
    from kernel.config import reset_config

    before = os.environ.get("HARNESS_TEST_SUPPORT")
    os.environ["HARNESS_TEST_SUPPORT"] = "1"
    reset_config()
    try:
        build_test_app(migrated_url)
    finally:
        if before is None:
            os.environ.pop("HARNESS_TEST_SUPPORT", None)
        else:
            os.environ["HARNESS_TEST_SUPPORT"] = before
        reset_config()


async def painting(
    database: Database, *, stock: int | None = 1, held: int = 0, ships: bool = True
) -> uuid.UUID:
    """A published product with one variant (that ships, unless not): its variant's id."""
    now = clock.now() - timedelta(minutes=1)
    variant = uuid.uuid4()
    async with database.sessions() as db:
        product = Product(
            id=uuid.uuid4(),
            version=1,
            slug=f"original-{uuid.uuid4().hex[:10]}",
            title="Original",
            created_at=now,
            updated_at=now,
            status="published",
            published_at=now,
        )
        db.add(product)
        await db.flush()
        db.add(
            Variant(
                id=variant,
                product_id=product.id,
                label="Canvas",
                price=90000,
                stock=stock,
                held=held,
                ships=ships,
                delivers=[],
                position=0,
            )
        )
        await db.commit()
    return variant


async def pending_order(
    database: Database, variant: uuid.UUID, quantity: int = 1, *, held: bool = True
) -> Order:
    """An order waiting on Stripe, its line naming `variant` (held by checkout, unless not)."""
    async with database.sessions() as db:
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
        db.add(order)
        await db.flush()
        db.add(
            OrderLine(
                id=uuid.uuid4(),
                order_id=order.id,
                variant_id=variant,
                product_title="Original",
                variant_label="Canvas",
                unit_price=90000,
                quantity=quantity,
                ships=True,
                held=held,
                delivers=[],
                position=0,
            )
        )
        await db.commit()
        return order


@pytest.fixture
def paid_as(monkeypatch: pytest.MonkeyPatch) -> Any:
    """payments' `checkout` and `details` answered as paid by `email`, never Stripe."""

    def setup(email: str) -> None:
        async def checkout(db: Any, checkout_id: str) -> payments.Paid:
            return payments.Paid(
                id=checkout_id,
                purpose="shop.order:x",
                status="paid",
                live=False,
                currency="usd",
                subtotal=90000,
                shipping=500,
                tax=0,
                total=90500,
                paid_at=clock.now(),
            )

        async def details(db: Any, checkout_id: str) -> payments.Buyer:
            return payments.Buyer(
                email=email,
                name="Ada Buyer",
                address={"line1": "1 Harbour Street", "city": "Boston", "country": "US"},
                rate_label="Standard",
                card_last4="4242",
            )

        monkeypatch.setattr(service.payments, "checkout", checkout)
        monkeypatch.setattr(service.payments, "details", details)

    return setup


@pytest_asyncio.fixture(loop_scope="session")
async def fresh_clock() -> Any:
    clock.reset()
    yield
    clock.reset()
