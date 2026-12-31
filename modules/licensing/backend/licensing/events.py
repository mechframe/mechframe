"""licensing's events, and what it hears (SPEC.md section 11;
`dev plans/contracts/licensing.md` §2, decision 0118).

**Emitted** in the transaction that made the change:

- `licensing.license.issued` v1 `{license_id, work_id, tier, exclusive, user_id}`;
- `licensing.work.sold_exclusive` v1 `{work_id, license_id}`;
- `licensing.request.received` v1 `{request_id, work_id}`.

**Heard**, each a job of its own, at least once and in any order: payments'
four, by the purpose `licensing.sale:<id>`, and `auth.user.verified`, which
gives an account the licenses bought as a guest at the address it confirmed.
Each payments listener locks its sale and does nothing it finds done;
`payments.dispute.changed` only says to look: `sales.held` asks payments how
it stands now (decision 0153).
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict

from kernel import events, jobs


@events.payload("licensing.license.issued", v=1)
class LicenseIssued(events.Payload):
    license_id: uuid.UUID
    work_id: uuid.UUID
    tier: str
    exclusive: bool
    user_id: uuid.UUID | None


@events.payload("licensing.work.sold_exclusive", v=1)
class SoldExclusive(events.Payload):
    work_id: uuid.UUID
    license_id: uuid.UUID


@events.payload("licensing.request.received", v=1)
class RequestReceived(events.Payload):
    request_id: uuid.UUID
    work_id: uuid.UUID


class _Checkout(BaseModel):
    """What licensing reads of payments' checkout events."""

    model_config = ConfigDict(extra="ignore")

    purpose: str


class _Refund(_Checkout):
    full: bool


class _Verified(BaseModel):
    """licensing's view of the kernel's `auth.user.verified`, v1 and v2."""

    model_config = ConfigDict(extra="ignore")

    user_id: uuid.UUID
    #: The address confirmed (v2); None in a v1 delivery.
    email: str | None = None


@events.on("payments.checkout.completed", "licensing.paid")
async def paid(ctx: jobs.Context, event: events.Event) -> None:
    from licensing import sales

    async with ctx.sessions() as db:
        await sales.paid(db, event.parse(_Checkout).purpose)
        await db.commit()


@events.on("payments.checkout.expired", "licensing.lapsed")
async def lapsed(ctx: jobs.Context, event: events.Event) -> None:
    from licensing import sales

    async with ctx.sessions() as db:
        await sales.lapsed(db, event.parse(_Checkout).purpose)
        await db.commit()


@events.on("payments.refund.issued", "licensing.refunded")
async def refunded(ctx: jobs.Context, event: events.Event) -> None:
    from licensing import sales

    heard = event.parse(_Refund)
    async with ctx.sessions() as db:
        await sales.refunded(db, heard.purpose, full=heard.full)
        await db.commit()


@events.on("payments.dispute.changed", "licensing.held")
async def held(ctx: jobs.Context, event: events.Event) -> None:
    from licensing import sales

    async with ctx.sessions() as db:
        await sales.held(db, event.parse(_Checkout).purpose)
        await db.commit()


@events.on("auth.user.verified", "licensing.join")
async def verified(ctx: jobs.Context, event: events.Event) -> None:
    from licensing import sales

    heard = event.parse(_Verified)
    async with ctx.sessions() as db:
        await sales.joined(db, heard.user_id, heard.email)
        await db.commit()
