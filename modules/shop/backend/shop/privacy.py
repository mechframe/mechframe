"""Export and erase (hook 7, decision 0052). shop keeps a buyer's name, address,
email and card's last four on their orders. Export lists a person's orders,
found by their account or by their confirmed address (a guest's purchase);
erase keeps each order's amounts and lines, which are the site's accounts,
and forgets who it was (`dev plans/contracts/marketplace.md` §2 B)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import made_up, privacy
from shop import service

#: What a test copy makes of each column (hook 21): what was bought stays, and not who
#: bought it or where it went. Every key that opens an order works on the live site.
MADE_UP: made_up.MadeUp = {
    "shop_order": {
        "view_hash": made_up.CODE,
        "email": made_up.EMAIL,
        "name": made_up.name_by("user_id", "email"),
        "address": made_up.fixed(
            "address",
            {
                "line1": "1 Example Street",
                "line2": None,
                "city": "Springfield",
                "state": "IL",
                "postal_code": "62701",
                "country": "US",
            },
        ),
        "card_last4": made_up.fixed("card", "0000"),
        "tracking": made_up.NOTHING,
        **made_up.kept("status", "fulfilment", "rate_label", "country", "currency"),
    },
    "shop_order_key": {"key_hash": made_up.CODE},
    "shop_order_line": made_up.kept("product_title", "variant_label", "delivers"),
    "shop_product": made_up.kept(
        "slug", "title", "line", "description_md", "description_html", "about_type", "status"
    ),
    "shop_product_image": {},
    "shop_variant": made_up.kept("label", "delivers"),
    "shop_rate": made_up.kept("label", "countries"),
}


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
