"""What downloads hears of shop's events (SPEC.md section 11;
`dev plans/contracts/marketplace.md` §2 C, decision 0088). It emits none.

- `shop.order.paid`: a grant for each `downloads.file` a line delivers, once
  per file and order (`service.deliver`), and the links mailed.
- `shop.order.refunded`: the order's grants revoked, and the refund kept, so a
  delivery heard after it makes none (`service.refunded`).
- `shop.order.held`: the order's grants wait while the buyer's bank has the
  payment, and open again after (`service.held`); the newest event stands.
  Version 2 says whether the bank gave the buyer the money (decision 0164); a
  version 1 delivery still queued doesn't, so it reads as on hold.
- `auth.user.verified`: the guest purchases at the address an account just
  confirmed become the account's (`service.joined`). Version 2 names that
  address (decision 0079), so a move before the join runs loses none; a
  version 1 delivery still queued joins on the account's confirmed address.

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


class UserVerified(BaseModel):
    """downloads' view of the kernel's `auth.user.verified`, v1 and v2."""

    model_config = ConfigDict(extra="ignore")

    user_id: uuid.UUID
    #: The address confirmed (v2); None in a v1 delivery queued before it.
    email: str | None = None


class OrderRefunded(BaseModel):
    """downloads' view of shop's `shop.order.refunded` v1."""

    model_config = ConfigDict(extra="ignore")

    order_id: uuid.UUID


class OrderHeld(BaseModel):
    """downloads' view of shop's `shop.order.held`, v1 and v2."""

    model_config = ConfigDict(extra="ignore")

    order_id: uuid.UUID
    held: bool
    #: The bank gave the buyer the money (v2).
    lost: bool = False


async def _paid(ctx: jobs.Context, event: events.Event) -> None:
    from downloads import service

    heard = event.parse(OrderPaid)
    async with ctx.sessions() as db:
        await service.deliver(db, heard, emitted_at=event.emitted_at)
        await db.commit()


async def _refunded(ctx: jobs.Context, event: events.Event) -> None:
    from downloads import service

    heard = event.parse(OrderRefunded)
    async with ctx.sessions() as db:
        await service.refunded(db, service.order_source(heard.order_id))
        await db.commit()


async def _held(ctx: jobs.Context, event: events.Event) -> None:
    from downloads import service

    heard = event.parse(OrderHeld)
    async with ctx.sessions() as db:
        await service.held(
            db,
            service.order_source(heard.order_id),
            heard.held,
            lost=heard.lost,
            as_of=event.emitted_at,
        )
        await db.commit()


PAID = events.on("shop.order.paid", "downloads.deliver")(_paid)
REFUNDED = events.on("shop.order.refunded", "downloads.revoke")(_refunded)
HELD = events.on("shop.order.held", "downloads.hold")(_held)


async def _verified(ctx: jobs.Context, event: events.Event) -> None:
    from downloads import service

    heard = event.parse(UserVerified)
    async with ctx.sessions() as db:
        await service.joined(db, heard.user_id, heard.email)
        await db.commit()


VERIFIED = events.on("auth.user.verified", "downloads.join")(_verified)
