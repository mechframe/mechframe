"""link-check's routes (`dev plans/contracts/link-check.md` §2), mounted by the
kernel at /api/link-check behind require_module("link-check"). Reading, and
checking again, take `link-check.link.read`; saying a link is fine,
`link-check.link.write`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import get_db, rate_limit, require_permission
from link_check import service
from link_check.models import MAX_ADDRESS
from link_check.schemas import Fine, LinkChecked, LinkOpened, Links, Summary

router = APIRouter()

_READ = Depends(require_permission(service.READ))
_WRITE = Depends(require_permission(service.WRITE))


@router.get("/admin/summary", response_model=Summary, dependencies=[_READ])
async def summary(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """How many links there are and how they stand, and when they were last looked at."""
    return await service.summary(db)


@router.get("/admin/links", response_model=Links, dependencies=[_READ])
async def links(
    show: service.Show | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=MAX_ADDRESS + 2)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The links on the site's pages, the broken ones first, 50 a page. `q` is part
    of an address."""
    return await service.links(db, show=show, q=q, cursor=cursor)


@router.get("/admin/links/{link_id}", response_model=LinkOpened, dependencies=[_READ])
async def link(link_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """A link and each page it's on: 404 `link-check.link_not_found`."""
    return await service.one(db, link_id)


@router.post("/admin/check", response_model=Summary, status_code=202, dependencies=[_READ])
async def check_all(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Asks for every page and every link to be checked, which the jobs worker does."""
    await service.check_all(db)
    await db.commit()
    return await service.summary(db)


@router.post(
    "/admin/links/{link_id}/check",
    response_model=LinkChecked,
    dependencies=[_READ, Depends(rate_limit("30/1m", key="account"))],
)
async def check(link_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Reads the pages the link is on again, then asks the link, now: 404
    `link-check.link_not_found`. `link` is null when it's on no page any more."""
    return {"link": await service.check(db, link_id)}


@router.put("/admin/links/{link_id}/fine", response_model=LinkOpened)
async def fine(
    link_id: uuid.UUID, body: Fine, user: Any = _WRITE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Says the link is fine as it is, until its trouble changes, or takes that back:
    404 `link-check.link_not_found`, 409 `link-check.nothing_wrong`."""
    await service.say_fine(db, link_id, body.fine, by=user.id)
    await db.commit()
    return await service.one(db, link_id)
