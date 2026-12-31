"""downloads' routes (`dev plans/contracts/marketplace.md` §2 C), mounted by the
kernel at /api/downloads behind require_module("downloads"). A link to a file
is for whoever hook 9 lets in (`require_access("downloads.file")`); an
emailed key's page is the public's, under a rate limit; a member's own list is
theirs; files are for `downloads.file.manage`, and who may download what, and
the Rules, for `downloads.access.manage`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from downloads import service
from downloads.schemas import (
    KEY_PATTERN,
    AdminFile,
    AdminFiles,
    AdminGrant,
    AdminGrants,
    DownloadLink,
    FileChange,
    KeyView,
    MoreIn,
    MyDownloads,
    NewFile,
    Resent,
    Rules,
    RulesIn,
    UploadPartLinks,
    UploadPartNumbers,
    UploadStart,
    UploadTicket,
)
from kernel import (
    Problem,
    answer,
    current_user,
    entitlements,
    get_db,
    public,
    rate_limit,
    require_access,
    require_permission,
    uploads,
)

router = APIRouter()

FILES = require_permission(service.MANAGE_FILES)
ACCESS = require_permission(service.MANAGE_ACCESS)
#: An emailed key's page, from one address.
KEY_LIMIT = "20/10m"
Key = Annotated[str, Path(pattern=KEY_PATTERN)]


# --- the buyer's -------------------------------------------------------------------------------


@router.get("/mine", response_model=MyDownloads)
async def my_downloads(
    user: Any = Depends(current_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The account's downloads, each file once with its uses left; none, and
    `in_account` false, while the site keeps them out of accounts."""
    return await service.mine(db, entitlements.subject_of(user))


@router.post("/files/{file_id}/link", response_model=DownloadLink)
async def file_link(
    file_id: uuid.UUID,
    grant: entitlements.Grant = Depends(
        require_access(service.TYPE, param="file_id", permission=service.MANAGE_FILES)
    ),
    user: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A link that downloads the file for a few minutes. A purchase's own spends
    one use (409 `downloads.used_up` with none left, 409 `downloads.held` while
    the buyer's bank has the payment); an owner's or staff's
    preview spends none."""
    file = await service.get_file(db, file_id)
    made = await service.signed_link(db, file)  # 503 while storage is off, before a use is spent
    uses_left: int | None = None
    if grant.reason == service.PURCHASE:
        cfg = await service.settings(db)
        if not cfg.in_account:
            raise Problem(
                "downloads.not_in_account",
                403,
                "Download it from the link in your email.",
            )
        spent = await service.spend(db, file.id, entitlements.subject_of(user))
        uses_left = spent.uses_left
    await db.commit()
    return {**made, "uses_left": uses_left}


@router.get(
    "/keys/{key}",
    response_model=KeyView,
    dependencies=[Depends(public), Depends(rate_limit(KEY_LIMIT))],
)
async def read_key(key: Key, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The file an emailed key opens: 404 `downloads.key_not_found`."""
    return await service.key_view(db, key)


@router.post(
    "/keys/{key}/link",
    response_model=DownloadLink,
    dependencies=[Depends(public), Depends(rate_limit(KEY_LIMIT))],
)
async def key_link(key: Key, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """A link for the key's file, spending one use: 409 `downloads.used_up`,
    409 `downloads.held` while the buyer's bank has the payment, and
    410 `downloads.revoked` once the purchase is refunded or revoked."""
    made = await service.key_link(db, key)
    await db.commit()
    return made


# --- files ---------------------------------------------------------------------------------------


def _ticket(ticket: uploads.Ticket) -> Response:
    """The ticket as the browser takes it: one PUT's `url`, or the `parts` it goes in."""
    parts = ticket.parts
    shown = {
        "id": str(ticket.id),
        "url": ticket.url,
        "headers": ticket.headers,
        "expires_at": ticket.expires_at.isoformat(),
        "parts": {"size": parts.size, "count": parts.count} if parts else None,
    }
    return answer(UploadTicket, shown, status_code=201)


def _links(links: list[uploads.PartLink]) -> Response:
    shown = [{"number": link.number, "url": link.url} for link in links]
    return answer(UploadPartLinks, {"links": shown})


@router.post("/admin/files/uploads", response_model=UploadTicket, status_code=201)
async def begin_upload(
    body: UploadStart, user: Any = Depends(FILES), db: AsyncSession = Depends(get_db)
) -> Response:
    """A ticket to PUT one file straight to the private bucket: 413
    `downloads.too_large` past 2 GB."""
    ticket = await service.begin_upload(
        db, filename=body.filename, content_type=body.content_type, size=body.size, by=user.id
    )
    await db.commit()
    return _ticket(ticket)


@router.post("/admin/files/uploads/{upload_id}/parts", response_model=UploadPartLinks)
async def link_parts(
    upload_id: uuid.UUID,
    body: UploadPartNumbers,
    user: Any = Depends(FILES),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A link for each of these parts of a big file, each for its part's exact
    length, good for 15 minutes and asked for again on each try: 404
    `kernel.upload_not_found`, 422 `kernel.upload_part` for a part it doesn't
    have."""
    return _links(await service.part_links(db, upload_id, body.numbers, by=user.id))


@router.delete("/admin/files/uploads/{upload_id}", status_code=204)
async def cancel_upload(
    upload_id: uuid.UUID, user: Any = Depends(FILES), db: AsyncSession = Depends(get_db)
) -> Response:
    """The upload given up: what landed, if anything, gone."""
    await service.cancel_upload(db, upload_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/files", response_model=AdminFile, status_code=201)
async def add_file(
    body: NewFile, user: Any = Depends(FILES), db: AsyncSession = Depends(get_db)
) -> Response:
    """The upload's file kept under its title."""
    file = await service.add_file(db, upload_id=body.upload_id, title=body.title, by=user.id)
    shown = await service.file_answer(db, file)
    await db.commit()
    return answer(AdminFile, shown, status_code=201)


@router.get("/admin/files", response_model=AdminFiles, dependencies=[Depends(FILES)])
async def list_files(
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The files, newest first, 50 a page, with where each is sold and how many grants it has."""
    return await service.files(db, cursor=cursor)


@router.patch("/admin/files/{file_id}", response_model=AdminFile)
async def change_file(
    file_id: uuid.UUID,
    body: FileChange,
    user: Any = Depends(FILES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Its title changed: 409 `downloads.changed` from an older version."""
    file = await service.change_file(
        db, file_id, version=body.version, title=body.title, by=user.id
    )
    shown = await service.file_answer(db, file)
    await db.commit()
    return shown


@router.delete("/admin/files/{file_id}", status_code=204)
async def delete_file(
    file_id: uuid.UUID, user: Any = Depends(FILES), db: AsyncSession = Depends(get_db)
) -> Response:
    """The file gone: 409 `downloads.in_use` while it's sold or bought."""
    await service.delete_file(db, file_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


# --- who may download what -------------------------------------------------------------------


@router.get("/admin/grants", response_model=AdminGrants, dependencies=[Depends(ACCESS)])
async def list_grants(
    file: Annotated[uuid.UUID | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Every grant, newest first, 50 a page: of a file, or matching a name, address or title."""
    return await service.grants_page(db, file_id=file, q=q, cursor=cursor)


@router.post("/admin/grants/{grant_id}/more", response_model=AdminGrant)
async def more_uses(
    grant_id: uuid.UUID,
    body: MoreIn,
    user: Any = Depends(ACCESS),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """More downloads for one purchase: 409 `downloads.revoked`."""
    await service.more(db, grant_id, body.uses, by=user.id)
    shown = await service.grant_answer(db, grant_id)
    await db.commit()
    return shown


@router.post("/admin/grants/{grant_id}/revoke", response_model=AdminGrant)
async def revoke_grant(
    grant_id: uuid.UUID, user: Any = Depends(ACCESS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The purchase stops downloading, its emailed key too."""
    await service.revoke(db, grant_id, by=user.id)
    shown = await service.grant_answer(db, grant_id)
    await db.commit()
    return shown


@router.post("/admin/grants/{grant_id}/resend", response_model=Resent)
async def resend_grant(
    grant_id: uuid.UUID, user: Any = Depends(ACCESS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The purchase's link mailed again with a new key (the old one stops): 409
    `downloads.revoked`, 409 `downloads.no_address`."""
    sent = await service.resend(db, grant_id, by=user.id)
    await db.commit()
    return {"sent": sent}


@router.post("/admin/orders/{order_id}/resend", response_model=Resent)
async def resend_order(
    order_id: uuid.UUID, user: Any = Depends(ACCESS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Shop's order's download links mailed again with new keys: 404
    `downloads.nothing_to_send` for an order with none."""
    sent = await service.resend_order(db, order_id, by=user.id)
    await db.commit()
    return {"sent": sent}


@router.get("/admin/rules", response_model=Rules, dependencies=[Depends(ACCESS)])
async def read_rules(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The Rules, with the version a save sends back."""
    return await service.rules(db)


@router.put("/admin/rules", response_model=Rules)
async def save_rules(
    body: RulesIn, user: Any = Depends(ACCESS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The Rules changed from the version read: 409 `kernel.settings_conflict`
    when someone changed the same one since."""
    await service.save_rules(db, version=body.version, changes=dict(body.changes), by=user.id)
    shown = await service.rules(db)
    await db.commit()
    return shown
