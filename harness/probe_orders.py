"""`probe-orders`, the harness's stand-in for an order shop has been paid for
or has refunded (decision 0088), mounted by its test support only, beside
`harness.probe_delivery`.

downloads' end-to-end spec needs a purchase heard: a grant, its email and its
key. A real one goes through payments, whose settings are the site's, one row,
which payments' own spec connects, clears and closes while other specs run. So
this module emits shop's own events as shop would once Stripe's notice is heard:
`POST /api/probe-orders/paid` `{email, name, files, user_id?}` emits
`shop.order.paid` with one line a file, delivering `downloads.file`, and answers
the made-up order's id; `POST /api/probe-orders/refunded` `{order_id}` emits
`shop.order.refunded`. Each is in its own transaction, as shop's are; the
listeners run as jobs (`/api/_test/jobs/run`). downloads' contract suite buys
through shop and the fake Stripe instead.
"""

from __future__ import annotations

import itertools
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Answer, events
from kernel.access import public
from kernel.db import get_db
from kernel.modules import InstalledModule, Manifest

router = APIRouter()

#: Order numbers far from shop's own (from 1001), so a page never shows two the same.
_NUMBERS = itertools.count(90001)


class Paid(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    name: str = Field(default="", max_length=200)
    user_id: uuid.UUID | None = None
    files: list[uuid.UUID] = Field(min_length=1, max_length=10)


class Ordered(Answer):
    order_id: str
    number: int


class Refunded(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: uuid.UUID


@router.post("/paid", status_code=201, response_model=Ordered, dependencies=[Depends(public)])
async def paid(body: Paid, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    from shop.events import OrderPaid

    order_id = uuid.uuid4()
    number = next(_NUMBERS)
    lines = [
        {
            "line_id": str(uuid.uuid4()),
            "title": "A file",
            "quantity": 1,
            "delivers": [{"type": "downloads.file", "id": str(ident)}],
        }
        for ident in body.files
    ]
    await events.emit(
        db,
        "shop.order.paid",
        OrderPaid(
            order_id=order_id,
            number=number,
            user_id=body.user_id,
            email=body.email,
            name=body.name,
            lines=lines,
        ),
    )
    await db.commit()
    return {"order_id": str(order_id), "number": number}


@router.post("/refunded", status_code=204, dependencies=[Depends(public)])
async def refunded(body: Refunded, db: AsyncSession = Depends(get_db)) -> Response:
    from shop.events import OrderRefunded

    await events.emit(db, "shop.order.refunded", OrderRefunded(order_id=body.order_id, line_ids=[]))
    await db.commit()
    return Response(status_code=204)


MODULES = (
    InstalledModule(
        Manifest.from_dict(
            {
                "id": "probe-orders",
                "name": "Probe orders",
                "version": "0.1.0",
                "summary": "Emits shop's paid and refunded events, so downloads' e2e hears a purchase",
                "category": "commerce",
                "requires": {"modules": {"shop": "^0.1"}},
                "routes": {"api": "/api/probe-orders"},
                "events": {"emits": [], "listens": []},
            }
        ),
        router=router,
    ),
)
