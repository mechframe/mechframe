"""mail-log's routes (`dev plans/contracts/mail-log.md` §2), mounted by the kernel
at /api/mail-log behind require_module("mail-log"). A list of who was emailed
what is private: no role starts with either permission but an owner, who holds
them all. No route answers what an email said, since nothing here knows."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import email, get_db, require_permission
from mail_log import service
from mail_log.schemas import Mails, MailSummary, MailView, State

router = APIRouter()

_READ = Depends(require_permission(service.READ))
_RETRY = Depends(require_permission(service.RETRY))


@router.get("/admin/mail", response_model=Mails, dependencies=[_READ])
async def mails(
    q: Annotated[str | None, Query(max_length=email.MAX_ADDRESS)] = None,
    kind: Annotated[str | None, Query(max_length=email.MAX_KIND)] = None,
    state: State | None = None,
    cursor: Annotated[str | None, Query(max_length=100)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The emails, newest first, 50 a page. `q` is an address or part of one.
    Newsletters are left out unless `kind` names one, or is `all`."""
    return await service.mails(db, q=q, kind=kind, state=state, cursor=cursor)


@router.get("/admin/summary", response_model=MailSummary, dependencies=[_READ])
async def summary(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The last 7 days and each month in counts, whether the site has mail set up,
    and the kinds in the log."""
    return await service.summary(db)


@router.post("/admin/mail/{mail_id}/retry", response_model=MailView, status_code=202)
async def retry(
    mail_id: uuid.UUID, user: Any = _RETRY, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Sends a failed email again, as System's Retry does: 404
    `mail-log.mail_not_found`; 409 `mail-log.not_failed`, `mail-log.run_out` once
    its code or link has, and `mail-log.gone` once its words aren't kept."""
    found = await service.again(db, mail_id, user.id)
    await db.commit()
    return found
