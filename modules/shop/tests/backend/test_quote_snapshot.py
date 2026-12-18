"""The quote reads what the buyer's own checkout holds and what every checkout
holds at one moment (`dev plans/contracts/shop-stock-hold.md`; CodeRabbit on
#274). Read in two statements, a checkout of theirs that ended between them,
both prints then taken by others, reads as one free and one held: at no moment
were they so."""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from shop import service
from shop.models import Order, OrderLine, Variant
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database

from .conftest import painting, pending_order

pytestmark = pytest.mark.db


def _after_order_lines(db: AsyncSession, then: Callable[[], Awaitable[None]]) -> None:
    """`then` run once, just after the first statement of `db`'s that reads order lines."""
    done = False
    for name in ("execute", "scalars", "scalar"):
        original = getattr(db, name)

        async def wrapped(
            statement: Any, *args: Any, _original: Any = original, **kwargs: Any
        ) -> Any:
            nonlocal done
            result = await _original(statement, *args, **kwargs)
            if not done and "shop_order_line" in str(statement):
                done = True
                await then()
            return result

        setattr(db, name, wrapped)


async def test_the_quote_reads_the_buyer_s_hold_and_everyone_s_at_one_moment(
    database: Database, installed: None
) -> None:
    variant = await painting(database, stock=2, held=1)
    order = await pending_order(database, variant)  # the buyer's checkout holds one of two
    key = secrets.token_urlsafe(24)
    async with database.sessions() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(view_hash=service._key_hash(key))
        )
        await db.commit()

    async def taken_meanwhile() -> None:
        """The buyer's checkout lapses, and two strangers' take both."""
        async with database.sessions() as other:
            await other.execute(
                update(OrderLine).where(OrderLine.order_id == order.id).values(held=False)
            )
            await other.execute(update(Order).where(Order.id == order.id).values(status="expired"))
            await other.execute(update(Variant).where(Variant.id == variant).values(held=2))
            await other.commit()

    async with database.sessions() as db:
        _after_order_lines(db, taken_meanwhile)
        quote = await service.quote(
            db, [{"variant_id": str(variant), "quantity": 1}], None, replaces=key
        )

    line = quote["lines"][0]
    # Before: theirs and one free (2, none held by others); after: none, both held.
    assert (line["available"], line["held"]) in ((2, 0), (0, 2))
