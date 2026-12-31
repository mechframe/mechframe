"""Export and erase (hook 7, decision 0052): what chargebacks keeps of a person
is what an owner wrote about their payment, which may name them, and whose
payment it was, a guest's by the address they bought with. Export gives the
words with the dispute they're about; erase takes both and leaves the rest,
which names no one. What was put in Stripe is Stripe's."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from chargebacks import service
from kernel import privacy


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    return {
        "chargebacks": [
            {
                "amount": found.amount,
                "currency": found.currency,
                "test": not found.live,
                "reason": found.reason,
                "state": found.state,
                "opened_at": found.opened_at.isoformat(),
                "closed_at": found.closed_at.isoformat() if found.closed_at else None,
                "bought": case.sold if case else None,
                "written": case.words if case else "",
            }
            for found, case in await service.kept_of(db, subject)
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject)
