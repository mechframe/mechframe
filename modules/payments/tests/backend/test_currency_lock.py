"""The currency stays the one every checkout was made in (CodeRabbit on #211):
a checkout being started holds payments' currency lock shared, from its read
of the currency to its caller's commit, and a currency change holds it alone
from its check for a checkout to its save. With the lock held the other way,
each waits: here until a short `lock_timeout` runs out, so no test calls
Stripe, and the fake stands in should a call get past the lock."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from payments import service, stripe_api
from payments.schemas import Line
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from harness.stripe_fake import FakeStripe
from kernel import Database

pytestmark = pytest.mark.db

WAIT = "SET LOCAL lock_timeout = '300ms'"


@pytest.fixture
def fake() -> Iterator[FakeStripe]:
    found = FakeStripe()
    before = stripe_api.use_transport(found.transport)
    yield found
    stripe_api.use_transport(before)


async def test_a_checkout_waits_for_a_currency_change(database: Database, fake: FakeStripe) -> None:
    async with database.sessions() as change, database.sessions() as buyer:
        await change.execute(
            text("SELECT pg_advisory_xact_lock(:class, :id)"), service.CURRENCY_LOCK
        )
        await buyer.execute(text(WAIT))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await service.start(
                buyer,
                purpose="probe-buyer.order:locked",
                lines=[Line("CD", 1500)],
                user_id=None,
                email=None,
                success_path="/paid",
                cancel_path="/cart",
            )
        await buyer.rollback()
        await change.rollback()
    assert fake.asked == []


async def test_a_currency_change_waits_for_a_checkout_being_started(
    database: Database, fake: FakeStripe
) -> None:
    async with database.sessions() as buyer, database.sessions() as change:
        await buyer.execute(
            text("SELECT pg_advisory_xact_lock_shared(:class, :id)"), service.CURRENCY_LOCK
        )
        await change.execute(text(WAIT))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await service.save_money(
                change, version=0, changes={"currency": "eur"}, by=uuid.uuid4()
            )
        await change.rollback()
        await buyer.rollback()
