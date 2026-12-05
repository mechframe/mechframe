"""What downloads hears of shop's events (SPEC.md section 11;
`dev plans/contracts/marketplace.md` §2 C, decision 0088). It emits none.

- `shop.order.paid`: a grant for each `downloads.file` a line delivers, once
  per file and order (`service.deliver`), and the links mailed.
- `shop.order.refunded`: the order's grants revoked, and the refund kept, so a
  delivery heard after it makes none (`service.refunded`).

Each delivery is a job of its own, at least once and in any order, so both are
safe to run twice. downloads doesn't import shop: it reads its own view of
each payload, and a site without shop simply never sends them.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict

from kernel import events, jobs


class OrderPaid(BaseModel):
    """downloads' view of shop's `shop.order.paid` v1."""

    model_config = ConfigDict(extra="ignore")

    order_id: uuid.UUID
    number: int
    user_id: uuid.UUID | None
    email: str
    name: str
    #: `[{line_id, title, quantity, delivers: [{type, id}]}]`.
    lines: list[dict[str, Any]]


class OrderRefunded(BaseModel):
    """downloads' view of shop's `shop.order.refunded` v1."""

    model_config = ConfigDict(extra="ignore")

    order_id: uuid.UUID


async def _paid(ctx: jobs.Context, event: events.Event) -> None:
    from downloads import service

    heard = event.parse(OrderPaid)
    async with ctx.sessions() as db:
        await service.deliver(db, heard)
        await db.commit()


async def _refunded(ctx: jobs.Context, event: events.Event) -> None:
    from downloads import service

    heard = event.parse(OrderRefunded)
    async with ctx.sessions() as db:
        await service.refunded(db, service.order_source(heard.order_id))
        await db.commit()


PAID = events.on("shop.order.paid", "downloads.deliver")(_paid)
REFUNDED = events.on("shop.order.refunded", "downloads.revoke")(_refunded)
