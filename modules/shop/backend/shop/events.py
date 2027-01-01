"""shop's events, and what it hears of payments' (SPEC.md section 11;
`dev plans/contracts/marketplace.md` §2 B, decision 0087).

**Emitted** in the transaction that changes the order:

- `shop.order.paid` v1 `{order_id, number, user_id, email, name, lines: [{line_id,
  title, quantity, delivers}]}`: for the modules that deliver (downloads' files),
  each line's `delivers` the things it was sold with;
- `shop.order.refunded` v1 `{order_id, line_ids}`: the whole order was refunded,
  so what its lines delivered stops;
- `shop.order.held` v2 `{order_id, held, lost}`: the buyer's bank took the
  payment back, so what its lines delivered waits, or that's over and it opens
  again (decision 0153). `lost` is for a page's words: it's held still, and the
  bank has given the buyer the money (decision 0164). It's said again when that
  alone changes. The newest by its event's `emitted_at` stands.

**Heard**, each a job of its own, at least once and in any order: payments emits
completed before refunded, but each delivery retries alone. So each listener
locks the order and does nothing it finds done, and a refund heard before its
payment settles the payment first (`service.refunded`). `payments.dispute.changed`
only says to look: `service.held` asks payments how it stands now.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict

from kernel import events, jobs


@events.payload("shop.order.paid", v=1)
class OrderPaid(events.Payload):
    order_id: uuid.UUID
    number: int
    user_id: uuid.UUID | None
    email: str
    name: str
    #: `[{line_id, title, quantity, delivers: [{type, id}]}]`.
    lines: list[dict[str, Any]]


@events.payload("shop.order.refunded", v=1)
class OrderRefunded(events.Payload):
    order_id: uuid.UUID
    line_ids: list[uuid.UUID]


@events.payload("shop.order.held", v=2)
class OrderHeld(events.Payload):
    order_id: uuid.UUID
    held: bool
    #: Held, and nothing is left for a bank to decide: the money is the buyer's.
    lost: bool


class _Checkout(BaseModel):
    """What shop reads of payments' checkout events."""

    model_config = ConfigDict(extra="ignore")

    checkout_id: str
    purpose: str


class _Refund(_Checkout):
    full: bool


@events.on("payments.checkout.completed", "shop.paid")
async def paid(ctx: jobs.Context, event: events.Event) -> None:
    from shop import service

    heard = event.parse(_Checkout)
    async with ctx.sessions() as db:
        await service.paid(db, heard.checkout_id, heard.purpose)
        await db.commit()


@events.on("payments.checkout.expired", "shop.lapsed")
async def lapsed(ctx: jobs.Context, event: events.Event) -> None:
    from shop import service

    heard = event.parse(_Checkout)
    async with ctx.sessions() as db:
        await service.lapsed(db, heard.purpose)
        await db.commit()


@events.on("payments.refund.issued", "shop.refunded")
async def refunded(ctx: jobs.Context, event: events.Event) -> None:
    from shop import service

    heard = event.parse(_Refund)
    async with ctx.sessions() as db:
        await service.refunded(db, heard.checkout_id, heard.purpose, full=heard.full)
        await db.commit()


@events.on("payments.dispute.changed", "shop.held")
async def held(ctx: jobs.Context, event: events.Event) -> None:
    from shop import service

    heard = event.parse(_Checkout)
    async with ctx.sessions() as db:
        await service.held(db, heard.checkout_id, heard.purpose)
        await db.commit()
