"""comments' routes (`dev plans/contracts/comments.md` §2), mounted by the kernel
at /api/comments behind require_module("comments"). Reading a thread is public;
posting is a member who may post now, or a guest while guests may comment,
against COMMENTS_RATE_LIMIT; the queue and its decisions are staff's.
Reports go to the kernel's own route, `POST /api/kernel/moderation/reports`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from comments import service
from comments.schemas import (
    NewComment,
    Posted,
    Queue,
    QueuedComment,
    Sort,
    Status,
    Thread,
    TokenBody,
)
from kernel import (
    answer,
    get_db,
    moderation,
    opt_out,
    optional_user,
    public,
    rate_limit,
    refs,
    require_permission,
)

router = APIRouter()

APPROVE = "comments.comment.approve"
TYPE = f"^{refs.TYPE.pattern}$"
ContentType = Annotated[str, Query(min_length=3, max_length=refs.MAX_TYPE, pattern=TYPE)]
Cursor = Annotated[str | None, Query(max_length=8)]
Verdict = Annotated[Literal["approve", "reject", "spam"], Path()]


async def poster(person: Any = Depends(optional_user)) -> Any:
    """The account posting, checked as moderation's `can_post` does, or None for a
    guest: before the budget, so a member timed out spends none of it (cubic on #175)."""
    if person is not None:
        await moderation.can_post(person)
    return person


async def budget(request: Request) -> None:
    """One comment against COMMENTS_RATE_LIMIT: per account, or a guest's IP address."""
    await rate_limit(service.rate_rule(), key="account", scope="comments.post")(request)


@router.get("", response_model=Thread)
async def read(
    type: ContentType,
    id: Annotated[uuid.UUID, Query()],
    sort: Annotated[Sort, Query()] = "top",
    cursor: Cursor = None,
    person: Any = Depends(optional_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A page of the thing's comments, each with its approved replies."""
    found = await service.thread(db, type, id, sort, cursor, person)
    return answer(Thread, found, headers={"Cache-Control": "no-store"})


@router.post("", status_code=201, response_model=Posted)
async def post(
    request: Request,
    body: NewComment,
    person: Any = Depends(poster),
    __: None = Depends(budget),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A comment or a reply: shown now, waiting for staff, or held."""
    found = await service.post(db, request, body, person)
    await db.commit()
    return found


@router.post("/guests/confirm", status_code=204, dependencies=[Depends(public)])
async def confirm(body: TokenBody, db: AsyncSession = Depends(get_db)) -> Response:
    """A guest's address confirmed for replies by mail."""
    await service.confirm_guest(db, body.token)
    await db.commit()
    return Response(status_code=204)


@router.post("/unsubscribe", status_code=204, dependencies=[Depends(opt_out)])
async def unsubscribe(body: TokenBody, db: AsyncSession = Depends(get_db)) -> Response:
    """No more replies mailed to a guest (RFC 8058's one click posts here too)."""
    await service.unsubscribe(db, body.token)
    await db.commit()
    return Response(status_code=204)


@router.post("/webhooks/unsubscribe", status_code=204, dependencies=[Depends(opt_out)])
async def one_click(
    token: Annotated[str, Query(min_length=20, max_length=200)],
    db: AsyncSession = Depends(get_db),
) -> Response:
    """RFC 8058's one click from a mail client: no session, no Origin, and whatever
    form body it sends is ignored; the token in the address is the proof."""
    await service.unsubscribe(db, token)
    await db.commit()
    return Response(status_code=204)


@router.get("/admin", response_model=Queue)
async def queue(
    status: Annotated[Status, Query()] = "waiting",
    cursor: Cursor = None,
    _: Any = Depends(require_permission(APPROVE)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A tab of Comments to approve."""
    return await service.queue(db, status, cursor)


@router.post("/admin/{id}/{verdict}", response_model=QueuedComment)
async def decide(
    id: uuid.UUID,
    verdict: Verdict,
    _: Any = Depends(require_permission(APPROVE)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Approve, reject (Don't publish) or spam a waiting comment; approve one held as spam."""
    found = await service.decide(db, id, verdict)
    await db.commit()
    return found
