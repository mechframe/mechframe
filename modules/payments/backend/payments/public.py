"""What other modules may call (SPEC 7), when they list `payments` in `requires`
(`dev plans/contracts/marketplace.md` §2 A, decision 0086).

A seller prices each line from its own rows, calls `start` in the transaction
that holds its order, commits, and sends the buyer to the answer's `url`. It
hears `payments.checkout.completed`, `.expired` and `payments.refund.issued`
with the checkout's id and its own `purpose`, then reads the amounts with
`checkout` (Stripe's, never the browser's) and the buyer with `details` (read
from Stripe when asked). `refund` gives the whole payment back, once. `end`
ends an open checkout early (the buyer came back from Stripe's page, or
started another): True once Stripe has ended its page, and its `.expired`
emitted; False when it's paid or Stripe won't, so the seller keeps what it
holds (`dev plans/contracts/shop-stock-hold.md`).

    checkout = await payments.public.start(
        db,
        purpose=f"shop.order:{order.id}",
        lines=[payments.public.Line("Vinyl, black", 3200, 1)],
        user_id=user.id if user else None,
        email=None,
        success_path=f"/shop/thanks?key={key}",
        cancel_path="/shop/cart",
        shipping=payments.public.Shipping(("US",), (payments.public.Rate("Standard", 500, 3, 7),)),
    )
    await db.commit()

`start` refuses with 503 `payments.not_connected` or `payments.closed`, and 502
`payments.stripe_failed`: each a `kernel.Problem`, so the caller's transaction
rolls back and keeps nothing it made for the checkout.
"""

from __future__ import annotations

from payments.schemas import Buyer, Checkout, Line, Paid, Rate, Refund, Seller, Shipping
from payments.service import (
    checkout,
    connected,
    currency,
    details,
    end,
    is_open,
    refund,
    seller,
    start,
)

__all__ = [
    "Buyer",
    "Checkout",
    "Line",
    "Paid",
    "Rate",
    "Refund",
    "Seller",
    "Shipping",
    "checkout",
    "connected",
    "currency",
    "details",
    "end",
    "is_open",
    "refund",
    "seller",
    "start",
]
