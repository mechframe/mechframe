"""The checkout, tried with nothing kept (`kernel.rehearsal`, hook 18, decision 0165):
a thing on sale, bought just as a visitor buys it up to Stripe's page, which Stripe
closes again at once. So whoever watches the site hears when nobody can buy: a key
taken back, a tax or a shipping setting that doesn't fit, a save that fails.

The address of Stripe's page is thrown away unseen, so nobody can pay it in between.
If it isn't closed (Stripe stopped answering), it closes by itself in half an hour, and
payments drops Stripe's notice of a checkout it never kept."""

from __future__ import annotations

from typing import Final

from fastapi import Request
from payments import public as payments
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import lifecycle, rehearsal
from shop import service
from shop.models import Product, Variant

#: In the currency's smallest part. Stripe refuses a payment of a few cents, which isn't
#: a fault of the shop's: what's bought costs this or more, where anything does.
ENOUGH: Final = 500


async def _checkout(db: AsyncSession, request: Request) -> None:
    if not await payments.is_open(db):
        raise rehearsal.NotNow("The shop is closed.")
    variant = await db.scalar(
        select(Variant)
        .join(Product, Product.id == Variant.product_id)
        .where(
            lifecycle.visible(Product),
            or_(Variant.stock.is_(None), Variant.stock > Variant.held),
        )
        .order_by(Variant.price < ENOUGH, func.abs(Variant.price - ENOUGH), Variant.id)
        .limit(1)
    )
    if variant is None:
        raise rehearsal.NotNow("Nothing is in stock.")
    lines = [{"variant_id": str(variant.id), "quantity": 1}]
    found = await service.quote(db, lines, None, None)
    country = found["countries"][0] if found["ask_country"] else None
    # Orders are numbered by a sequence, which a rollback doesn't put back: a number of
    # its own, so the owner's orders have no gaps from this.
    _, key = await service.checkout(db, lines, country, user_id=None, user_email=None, number=0)
    await service.end_checkout(db, key)


REHEARSALS = (rehearsal.Rehearsal("shop.checkout", "The checkout", _checkout),)
