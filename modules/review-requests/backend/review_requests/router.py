"""review-requests' routes (`dev plans/contracts/review-requests.md` §3), mounted
by the kernel at /api/review-requests behind require_module("review-requests").
The Stop link is the public's. The rest needs `review-requests.request.manage`,
and the switch `review-requests.sending.switch`, which only an owner's role
holds until it's given one."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import get_db, opt_out, rate_limit, require_permission
from review_requests import sending, service
from review_requests.schemas import (
    MAX_TOKEN,
    NewReviewRequest,
    NewStopped,
    ReviewOverview,
    ReviewRequestChange,
    ReviewRequestItem,
    ReviewRequestList,
    ReviewSeen,
    ReviewsHeld,
    ReviewSwitch,
    ReviewTestSent,
    StopLink,
    StoppedAddress,
    StoppedList,
    Tab,
)

router = APIRouter()

MANAGE = require_permission(service.MANAGE)
SWITCH = require_permission(service.SWITCH)
#: Tests from one person.
TESTS = "10/1h"
Token = Annotated[str, Query(min_length=1, max_length=MAX_TOKEN)]
Cursor = Annotated[str | None, Query(max_length=80)]
Limit = Annotated[int, Query(ge=1, le=100)]


# --- the public's ----------------------------------------------------------------------------


@router.get("/stop", response_model=StopLink, dependencies=[Depends(opt_out)])
async def stop_link(token: Token, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """What the link would stop, changing nothing: mail scanners open links."""
    return await service.looked_up(db, token)


@router.post("/stop", response_model=StopLink, dependencies=[Depends(opt_out)])
async def stop(token: Token, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The page's button: no sign-in, the token is the proof. A second time
    answers the same."""
    shown = await service.stopped_by_link(db, token)
    await db.commit()
    return shown


@router.post("/webhooks/stop", status_code=204, dependencies=[Depends(opt_out)])
async def one_click(token: Token, db: AsyncSession = Depends(get_db)) -> Response:
    """A mail app's one click (RFC 8058), wherever it's sent from: whatever form
    body it carries is ignored, and the token in the address is the proof."""
    await service.stopped_by_link(db, token)
    await db.commit()
    return Response(status_code=204)


# --- the page --------------------------------------------------------------------------------


@router.get("/admin/overview", response_model=ReviewOverview, dependencies=[Depends(MANAGE)])
async def overview(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Whether it's on, what's missing, the counts, and the email as it would go."""
    return await service.overview(db)


@router.put("/admin/switch", response_model=ReviewOverview)
async def switch(
    body: ReviewSwitch, user: Any = Depends(SWITCH), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Sending, on or off. 409 `review-requests.not_ready` names what's missing."""
    await service.switch(db, body.on, by=user.id)
    shown = await service.overview(db)
    await db.commit()
    return shown


@router.post(
    "/admin/test",
    response_model=ReviewTestSent,
    dependencies=[Depends(rate_limit(TESTS, key="account"))],
)
async def send_test(
    user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    """To the person asking only, marked [Test], also while it's off."""
    await sending.test(db, user.email)
    await db.commit()
    return {"to": user.email}


# --- the customers ---------------------------------------------------------------------------


@router.get("/admin/requests", response_model=ReviewRequestList, dependencies=[Depends(MANAGE)])
async def list_requests(
    tab: Tab = "to-ask",
    cursor: Cursor = None,
    limit: Limit = service.PER_PAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """`to-ask`, the next to go first, or `asked`, the newest first."""
    return await service.listed(db, tab, cursor=cursor, limit=limit)


@router.post("/admin/requests", response_model=ReviewRequestItem, status_code=201)
async def add_request(
    body: NewReviewRequest, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    shown = service.item(await service.add(db, body, by=user.id))
    await db.commit()
    return shown


@router.patch("/admin/requests/{request_id}", response_model=ReviewRequestItem)
async def change_request(
    request_id: uuid.UUID,
    body: ReviewRequestChange,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    shown = service.item(await service.change(db, request_id, body, by=user.id))
    await db.commit()
    return shown


@router.delete("/admin/requests/{request_id}", status_code=204)
async def remove_request(
    request_id: uuid.UUID, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> Response:
    """One still to go is dropped; one asked is forgotten, its address kept on the don't-ask list."""
    await service.remove(db, request_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/requests/{request_id}/ask", response_model=ReviewRequestItem)
async def ask_now(
    request_id: uuid.UUID, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The email, now. 409 `review-requests.off` while sending is switched off."""
    shown = service.item(await sending.ask_now(db, request_id, by=user.id))
    await db.commit()
    return shown


@router.post("/admin/requests/{request_id}/reviewed", response_model=ReviewRequestItem)
async def mark_reviewed(
    request_id: uuid.UUID,
    body: ReviewSeen,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    shown = service.item(await service.reviewed(db, request_id, body.reviewed, by=user.id))
    await db.commit()
    return shown


@router.post("/admin/held/ask", response_model=ReviewsHeld)
async def ask_held(
    user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, int]:
    """Every held customer goes with the next rounds, `per_day` to a day."""
    asking = await sending.ask_held(db, by=user.id)
    await db.commit()
    return {"asking": asking}


# --- the don't-ask list ----------------------------------------------------------------------


@router.get("/admin/stopped", response_model=StoppedList, dependencies=[Depends(MANAGE)])
async def list_stopped(
    cursor: Cursor = None, limit: Limit = service.PER_PAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    return await service.stopped_page(db, cursor=cursor, limit=limit)


@router.post("/admin/stopped", response_model=StoppedAddress, status_code=201)
async def stop_address(
    body: NewStopped, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """For someone who asked by phone or by reply."""
    shown = service.stopped_item(await service.stop_by_hand(db, body.email, by=user.id))
    await db.commit()
    return shown


@router.delete("/admin/stopped/{stopped_id}", status_code=204)
async def allow_address(
    stopped_id: uuid.UUID, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> Response:
    """Only one staff put there; what a person or their mail server did stays."""
    await service.let_back(db, stopped_id, by=user.id)
    await db.commit()
    return Response(status_code=204)
