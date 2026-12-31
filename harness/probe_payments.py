"""`probe-buyer`, the harness's stand-in for a module that sells (decision 0086),
mounted by its test support only, beside `harness.probe`.

payments has no route that starts a checkout: a seller does. So the contract
suite and the end-to-end tests check payments over HTTP through this one. It
requires `payments`, starts a checkout with the lines it's sent through
`payments.public.start` and commits (`POST /api/probe-buyer/checkouts`, open to
anyone, as a shop's cart is), reads one back (`GET .../{id}`: `checkout` and,
once paid, `details`), refunds one (`POST .../{id}/refund`, for those who hold
`payments.settings.manage`), and hears payments' four events, keeping each in
`HEARD`, in order, for `GET /api/probe-buyer/heard` (the reset forgets them).
Its purposes are `probe-buyer.order:<n>`.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Answer, events, jobs, require_permission
from kernel.access import public
from kernel.auth.dependencies import optional_user
from kernel.auth.models import User
from kernel.db import get_db
from kernel.modules import InstalledModule, Manifest

#: What the probe heard, oldest first: `{event, ...payload}`.
HEARD: list[dict[str, Any]] = []

router = APIRouter()


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    amount: int
    quantity: int = 1


class RateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    amount: int
    min_days: int = 3
    max_days: int = 7


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: list[LineIn] = Field(min_length=1)
    email: str | None = None
    countries: list[str] = Field(default_factory=list)
    rates: list[RateIn] = Field(default_factory=list)
    #: A purpose of the test's own, or a new one.
    order: str | None = None


class Started(Answer):
    id: str
    url: str
    purpose: str


@router.post("/checkouts", status_code=201, response_model=Started, dependencies=[Depends(public)])
async def start_checkout(
    body: Start, user: User | None = Depends(optional_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    from payments import public as payments

    purpose = f"probe-buyer.order:{body.order or uuid.uuid4().hex[:12]}"
    shipping = None
    if body.rates:
        shipping = payments.Shipping(
            tuple(body.countries or ["US"]),
            tuple(payments.Rate(r.label, r.amount, r.min_days, r.max_days) for r in body.rates),
        )
    made = await payments.start(
        db,
        purpose=purpose,
        lines=[payments.Line(line.name, line.amount, line.quantity) for line in body.lines],
        user_id=user.id if user else None,
        email=body.email,
        success_path="/probe/paid",
        cancel_path="/probe/cart",
        shipping=shipping,
    )
    await db.commit()
    return {"id": made.id, "url": made.url, "purpose": purpose}


class Shown(Answer):
    checkout: dict[str, Any]
    buyer: dict[str, Any] | None
    held: bool


@router.get("/checkouts/{checkout_id}", response_model=Shown, dependencies=[Depends(public)])
async def show_checkout(checkout_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from payments import public as payments

    paid = await payments.checkout(db, checkout_id)
    buyer = await payments.details(db, checkout_id) if paid.status == "paid" else None
    return {
        "checkout": vars(paid),
        "buyer": vars(buyer) if buyer else None,
        "held": await payments.held(db, checkout_id),
    }


class Refunded(Answer):
    id: str
    status: str
    amount: int


@router.post("/checkouts/{checkout_id}/refund", response_model=Refunded)
async def refund_checkout(
    checkout_id: str,
    user: User = Depends(require_permission("payments.settings.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    from payments import public as payments

    made = await payments.refund(db, checkout_id, by=user.id)
    await db.commit()
    return vars(made)


class Heard(Answer):
    heard: list[dict[str, Any]]


@router.get("/heard", response_model=Heard, dependencies=[Depends(public)])
async def heard() -> dict[str, Any]:
    return {"heard": list(HEARD)}


async def _hear(ctx: jobs.Context, event: events.Event) -> None:
    HEARD.append({"event": event.name, **event.payload})


_HEARD = (
    events.on("payments.checkout.completed", "probe-buyer.paid")(_hear),
    events.on("payments.checkout.expired", "probe-buyer.expired")(_hear),
    events.on("payments.refund.issued", "probe-buyer.refunded")(_hear),
    events.on("payments.dispute.changed", "probe-buyer.disputed")(_hear),
)

MODULES = (
    InstalledModule(
        Manifest.from_dict(
            {
                "id": "probe-buyer",
                "name": "Probe buyer",
                "version": "0.1.0",
                "summary": "Sells through payments, so the test support can check payments over HTTP",
                "category": "commerce",
                "requires": {"modules": {"payments": "^0.1"}},
                "routes": {"api": "/api/probe-buyer"},
                "events": {"emits": [], "listens": [listener.event for listener in _HEARD]},
            }
        ),
        router=router,
        listeners=_HEARD,
    ),
)
