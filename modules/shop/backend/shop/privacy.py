"""Export and erase (hook 7, decision 0052). shop keeps a buyer's name, address,
email and card's last four on their orders. Export lists a person's orders,
found by their account or by their confirmed address (a guest's purchase);
erase keeps each order's amounts and lines, which are the site's accounts,
and forgets who it was (`dev plans/contracts/marketplace.md` §2 B)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import privacy
from shop import service


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    orders = await service.theirs(db, subject.user_id, subject.email)
    lines = await service.lines_of(db, [order.id for order in orders])
    return {
        "shop_orders": [
            {
                "number": order.number,
                "status": order.status,
                "fulfilment": order.fulfilment,
                "name": order.name,
                "email": order.email,
                "address": order.address,
                "currency": order.currency,
                "total": order.total,
                "tracking": order.tracking,
                "bought": [
                    f"{line.quantity} x {line.product_title}, {line.variant_label}"
                    for line in lines[order.id]
                ],
                "paid_at": order.paid_at.isoformat() if order.paid_at else None,
                "held_by_the_bank": order.held_at is not None,
                "test": not order.live,
            }
            for order in orders
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.user_id, subject.email)
