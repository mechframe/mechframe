"""chargebacks' routes (`dev plans/contracts/chargebacks.md` §4), mounted by the
kernel at /api/chargebacks behind require_module("chargebacks"). All of it takes
`chargebacks.dispute.manage`, which no role is given: it shows buyers' names and
addresses, and where the money is. Those that call Stripe spend a budget a person.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from chargebacks import service
from chargebacks.schemas import DisputeOpened, Disputes, Stage, Telling, WordsSave
from kernel import get_db, rate_limit, require_permission

router = APIRouter()

_MANAGE = Depends(require_permission(service.PERMISSION))
#: Opening one reads its buyer from Stripe.
_READS = Depends(rate_limit("120/10m", key="account", scope="chargebacks.read"))
_CALLS = Depends(rate_limit("30/10m", key="account", scope="chargebacks.stripe"))


@router.get("/admin/disputes", response_model=Disputes, dependencies=[_MANAGE])
async def disputes(
    cursor: Annotated[str | None, Query(max_length=100)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The chargebacks: the ones the bank waits on first, the soonest to answer at
    the top, then the rest, newest first, 50 a page."""
    return await service.page(db, cursor=cursor)


@router.get(
    "/admin/disputes/{dispute_id}", response_model=DisputeOpened, dependencies=[_MANAGE, _READS]
)
async def dispute(dispute_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One, with the proof the site holds of its sale: 404 `payments.dispute_not_found`."""
    return await service.opened(db, dispute_id)


@router.put(
    "/admin/disputes/{dispute_id}/words",
    response_model=DisputeOpened,
    dependencies=[_MANAGE, _READS],
)
async def words(
    dispute_id: str, body: WordsSave, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Keeps the owner's own words, read at `version`: 409 `chargebacks.changed`."""
    await service.say(db, dispute_id, body.words, version=body.version)
    await db.commit()
    return await service.opened(db, dispute_id)


@router.post(
    "/admin/disputes/{dispute_id}/stage", response_model=DisputeOpened, dependencies=[_CALLS]
)
async def stage(
    dispute_id: str, body: Stage, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Puts the proof and the words on the dispute in Stripe, as a draft: it's never
    sent to the bank from here. 409 `chargebacks.changed`, `chargebacks.nothing_to_put`,
    `payments.not_answerable` or `payments.key_lacks_disputes`; 502 `payments.stripe_failed`."""
    await service.stage(db, dispute_id, version=body.version, by=user.id)
    await db.commit()
    return await service.opened(db, dispute_id)


@router.post("/admin/disputes/{dispute_id}/reopen", response_model=DisputeOpened)
async def reopen(
    dispute_id: str, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Opens what was bought to its buyer again, whatever the bank says: 409
    `payments.not_held` when it isn't on hold."""
    await service.reopen(db, dispute_id, by=user.id)
    await db.commit()
    return await service.opened(db, dispute_id)


@router.get("/admin/telling", response_model=Telling, dependencies=[_MANAGE])
async def telling(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Whether Stripe tells this site about chargebacks, as last asked."""
    return await service.telling(db)


@router.post("/admin/check", response_model=Telling, dependencies=[_MANAGE, _CALLS])
async def check(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Asks Stripe now whether its endpoint here sends the three notices."""
    await service.check(db)
    await db.commit()
    return await service.telling(db)
