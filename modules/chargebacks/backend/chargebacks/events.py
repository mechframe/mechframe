"""What chargebacks hears (kernel.events, decision 0036): a buyer's bank that
asked, took a payment back or decided, from payments (decision 0153)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from chargebacks import service
from kernel import events, jobs


class _Dispute(BaseModel):
    """What this module reads of `payments.dispute.changed`."""

    model_config = ConfigDict(extra="ignore")

    dispute_id: str


@events.on("payments.dispute.changed", "chargebacks.heard")
async def heard(ctx: jobs.Context, event: events.Event) -> None:
    async with ctx.sessions() as db:
        await service.heard(db, event.parse(_Dispute).dispute_id)
        await db.commit()
