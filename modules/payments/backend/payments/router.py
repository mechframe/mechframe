"""payments' routes (`dev plans/contracts/marketplace.md` §2 A), mounted by the
kernel at /api/payments behind require_module("payments").

Stripe's notices come to `POST /webhooks/stripe`: public, exempt from the
cross-site check (SPEC 15) and checked by their signature instead. Everything
else is the admin page's, for `payments.settings.manage` (the owner's): the key's
save and removal also need a recent sign-in, since the key says where payouts go,
and they and the notices' check call Stripe, so they spend a budget a person.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Answer, get_db, public, rate_limit, require_permission, require_recent_auth
from payments import service
from payments.schemas import Connect, MoneySave, NoticesChecked, PaymentsPage

router = APIRouter()

MANAGE = require_permission(service.PERMISSION)
#: Saves of the key and checks of the notices: 20 between them every 10 minutes a
#: person, each a call or two to Stripe.
STRIPE_CALLS = "20/10m"


class Received(Answer):
    """What a notice came to: `handled`, `ignored` (not one payments acts on) or `repeat`."""

    outcome: Literal["handled", "ignored", "repeat"]


@router.post("/webhooks/stripe", response_model=Received, dependencies=[Depends(public)])
async def stripe_notice(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """A notice from Stripe: 400 unless it's signed with the kept secret within 300 s."""
    payload = await request.body()
    outcome = await service.receive(db, payload, request.headers.get("stripe-signature"))
    await db.commit()
    return {"outcome": outcome}


@router.get("/admin/payments", response_model=PaymentsPage, dependencies=[Depends(MANAGE)])
async def payments_page(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Payments as its page draws it: never a key, where things stand."""
    return await service.page(db)


async def _budget(request: Request) -> None:
    await rate_limit(STRIPE_CALLS, key="account", scope="payments.stripe")(request)


@router.put("/admin/payments/stripe", response_model=PaymentsPage)
async def connect_stripe(
    body: Connect,
    user: Any = Depends(MANAGE),
    _: Any = Depends(require_recent_auth()),
    __: None = Depends(_budget),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Keeps the key once Stripe takes it (422 `payments.key_refused`), and the signing secret."""
    await service.connect(
        db, secret_key=body.secret_key, webhook_secret=body.webhook_secret, by=user.id
    )
    await db.commit()
    return await service.page(db)


@router.delete("/admin/payments/stripe", status_code=204)
async def disconnect_stripe(
    user: Any = Depends(MANAGE),
    _: Any = Depends(require_recent_auth()),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Forgets the key and the signing secret: checkouts stop until Stripe is connected again."""
    await service.disconnect(db, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/payments/check", response_model=NoticesChecked)
async def check_notices(
    _: Any = Depends(MANAGE), __: None = Depends(_budget), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Asks Stripe for its webhook endpoints: one at this site's address, on, sending the five events."""
    return await service.check(db)


@router.put("/admin/payments/settings", response_model=PaymentsPage)
async def save_money(
    body: MoneySave, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The money settings and the Open switch, read at `version` (409 on a conflict).
    The currency is fixed once a checkout exists; opening needs steps 1 to 4 done."""
    await service.save_money(db, version=body.version, changes=body.changes, by=user.id)
    await db.commit()
    return await service.page(db)
