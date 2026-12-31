"""download-codes' routes (`dev plans/contracts/download-codes.md` §2), mounted by the kernel
at /api/download-codes behind require_module("download-codes"). Opening a code and
downloading what it opens are anyone's, under a rate limit; everything under /admin takes
`download-codes.batch.manage`. A code is only ever sent in a body."""

from __future__ import annotations

import asyncio
import base64
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from download_codes import cards, service
from download_codes.schemas import (
    BatchChange,
    Batches,
    BatchNew,
    BatchView,
    CodeLink,
    CodeLinkIn,
    FilePicks,
    FindIn,
    FoundCode,
    MadeFile,
    Opened,
    OpenIn,
)
from kernel import get_db, optional_user, public, rate_limit, require_permission

router = APIRouter()

#: From one address: a room full of people at a show has one between them.
OPENS = "300/10m"
_ANYONE = [Depends(public), Depends(rate_limit(OPENS, scope="download-codes.open"))]
_MANAGE = Depends(require_permission(service.MANAGE))


@router.post("/open", response_model=Opened, dependencies=_ANYONE)
async def open_code(
    body: OpenIn, user: Any = Depends(optional_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """What a code opens. 404 `download-codes.not_found`, 410 `download-codes.stopped` and
    `download-codes.ended`, 409 `download-codes.all_used`. Opened again it answers the
    same, and no download is spent."""
    found = await service.open_code(db, body.code, body.key, user.id if user else None)
    await db.commit()
    return found


@router.post("/link", response_model=CodeLink, dependencies=_ANYONE)
async def link(
    body: CodeLinkIn, user: Any = Depends(optional_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A link that downloads one of its files for a few minutes, one download spent: 409
    `download-codes.not_opened`, 409 `downloads.used_up`, 410 `downloads.revoked`, 503
    `downloads.storage_off`."""
    made = await service.link(db, body.code, body.key, body.file_id, user.id if user else None)
    await db.commit()
    return made


@router.get("/admin/batches", response_model=Batches, dependencies=[_MANAGE])
async def batches(
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Every batch, the newest first, 30 a page."""
    return await service.batches(db, cursor=cursor)


@router.post("/admin/batches", response_model=BatchView, status_code=201)
async def make(
    body: BatchNew, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Makes a batch and its codes: 422 `download-codes.not_usable`, by its field."""
    batch_id = await service.make(db, body, by=user.id)
    await db.commit()
    return await service.view(db, batch_id)


@router.put("/admin/batches/{batch_id}", response_model=BatchView)
async def change(
    batch_id: uuid.UUID,
    body: BatchChange,
    user: Any = _MANAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Changes one, read at `version`: 404 `download-codes.batch_not_found`, 409
    `download-codes.changed`, 422 `download-codes.not_usable`. The codes stay as printed."""
    await service.change(db, batch_id, body, by=user.id)
    await db.commit()
    return await service.view(db, batch_id)


@router.delete("/admin/batches/{batch_id}", status_code=204)
async def delete(
    batch_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> Response:
    """Deletes one nobody has opened a code of: 409 `download-codes.opened` otherwise."""
    await service.delete(db, batch_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/batches/{batch_id}/stop", response_model=BatchView)
async def stop(
    batch_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Nobody new opens its codes. What was opened already stays theirs."""
    await service.stop(db, batch_id, True, by=user.id)
    await db.commit()
    return await service.view(db, batch_id)


@router.post("/admin/batches/{batch_id}/start", response_model=BatchView)
async def start(
    batch_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Its codes open again."""
    await service.stop(db, batch_id, False, by=user.id)
    await db.commit()
    return await service.view(db, batch_id)


def _made(content: bytes, content_type: str, filename: str) -> dict[str, Any]:
    return {
        "filename": filename,
        "content_type": content_type,
        "base64": base64.b64encode(content).decode(),
    }


@router.post("/admin/batches/{batch_id}/cards", response_model=MadeFile)
async def print_cards(
    batch_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Its codes as cards to print, a PDF of ten a page: 409 `download-codes.too_many`
    past 500."""
    batch, site, values = await service.printed(db, batch_id, by=user.id)
    name = batch.name
    await db.commit()
    made = await asyncio.to_thread(cards.sheet, name, f"{site}{service.PATH}", values)
    return _made(made, "application/pdf", "download-cards.pdf")


@router.post("/admin/batches/{batch_id}/list", response_model=MadeFile)
async def list_codes(
    batch_id: uuid.UUID, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Its codes for a print shop, a CSV: each code, its link and the day it was opened."""
    made = await service.listed(db, batch_id, by=user.id)
    await db.commit()
    return _made(made.encode(), "text/csv", "download-codes.csv")


@router.post("/admin/find", response_model=FoundCode, dependencies=[_MANAGE])
async def find(body: FindIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One code, for whoever wrote that theirs doesn't work: 404 `download-codes.not_found`."""
    return await service.find(db, body.code)


@router.post("/admin/more", response_model=FoundCode)
async def more(
    body: FindIn, user: Any = _MANAGE, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """As many downloads again for whoever has this code: 404 `download-codes.not_found`,
    409 `download-codes.not_opened`."""
    found = await service.allow_more(db, body.code, by=user.id)
    await db.commit()
    return found


@router.get("/admin/files", response_model=FilePicks, dependencies=[_MANAGE])
async def files(
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A page of downloads' files to choose from."""
    return await service.pick(db, q, cursor)
