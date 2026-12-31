"""What shop can show of an order when its buyer's bank asks (hook 16, decision
0153): what was bought, when it was paid and its receipt queued, and the parcel
with its address and tracking. Whether an email then went is the mail
provider's to say, so it isn't claimed. A buyer who was erased leaves the items and the
times alone."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import proof
from shop import service


async def _proof(db: AsyncSession, purpose: str) -> proof.Proof | None:
    order = await service.sold_order(db, purpose)
    if order is None:
        return None
    lines = (await service.lines_of(db, [order.id]))[order.id]
    delivered = [proof.Fact(f"Order {order.number} paid", order.paid_at)]
    if order.receipt_at is not None:
        delivered.append(proof.Fact("The receipt was queued to be emailed", order.receipt_at))
    ships = any(line.ships for line in lines)
    if order.shipped_at is not None:
        delivered.append(proof.Fact("The parcel was sent", order.shipped_at))
    return proof.Proof(
        sold=tuple(
            f"{line.quantity} x {line.product_title}, {line.variant_label}" for line in lines
        ),
        delivered=tuple(delivered),
        gaps=(
            ("The parcel hasn't been sent",)
            if ships and order.shipped_at is None and order.status == "paid"
            else ()
        ),
        tracking=order.tracking,
        shipped_at=order.shipped_at,
        address=dict(order.address) if ships and order.address else None,
        link=f"{service.ADMIN_ORDERS}/{order.id}",
        buyer=proof.Buyer(order.user_id, order.email),
    )


PROOF = _proof
