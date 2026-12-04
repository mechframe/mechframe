"""Export and erase (hook 7, decision 0052). payments keeps who checked out by
their account and who refunded, never a name, an address or a card: those are
Stripe's, and the seller's (shop keeps its orders' own). Export lists a
person's checkouts with their amounts; erase forgets whose they were and keeps
them, which are the site's accounts."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import privacy
from payments import service
from payments.models import Checkout


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await db.scalars(
        select(Checkout).where(Checkout.user_id == subject.user_id).order_by(Checkout.created_at)
    )
    return {
        "payments_checkouts": [
            {
                "for": row.purpose,
                "status": row.status,
                "currency": row.currency,
                "total": row.total,
                "test": not row.live,
                "started_at": row.created_at.isoformat(),
                "paid_at": row.paid_at.isoformat() if row.paid_at else None,
            }
            for row in rows
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.user_id)
