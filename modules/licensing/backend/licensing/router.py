"""licensing's routes (`dev plans/contracts/licensing.md` §2), mounted by the
kernel at /api/licensing behind require_module("licensing")."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import (
    OwnerOr,
    Problem,
    answer,
    current_user,
    entitlements,
    get_db,
    optional_user,
    public,
    rate_limit,
    require_access,
    require_owner_or,
    require_permission,
    uploads,
)
from licensing import sales, service
from licensing.models import MAX_BPM, MIN_BPM, Work
from licensing.schemas import (
    CHECKOUT_KEY,
    KEY_NAME,
    AdminBeat,
    AdminBeats,
    AdminLicense,
    AdminLicenses,
    AdminRequest,
    AdminRequests,
    AdminTemplate,
    AdminTemplates,
    AdminTier,
    AdminTiers,
    Agreement,
    AgreementIn,
    Beat,
    BeatCheckoutEnd,
    BeatCheckoutIn,
    BeatCheckoutStarted,
    BeatFilters,
    BeatPage,
    BeatUploadLinks,
    BeatUploadNumbers,
    BeatUploadStart,
    BeatUploadTicket,
    FileIn,
    FileLink,
    Held,
    LicenseCheck,
    LicenseResent,
    MyLicense,
    MyLicenses,
    NewWork,
    PublishIn,
    RefundStarted,
    RequestChange,
    RequestIn,
    RequestReceived,
    RequestStatus,
    Store,
    TemplateIn,
    TierIn,
    WorkChange,
)

router = APIRouter()

_MANAGER = require_owner_or(service.MANAGE)
_ADDER = require_owner_or(service.ADD)
_PRICER = require_owner_or(service.MANAGE_TIERS)
TIERS = require_permission(service.MANAGE_TIERS)
READ = require_permission(sales.READ)
MANAGE = require_permission(sales.MANAGE)
REQUESTS = require_permission(sales.MANAGE_REQUESTS)

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"
Key = Annotated[str, Path(pattern=CHECKOUT_KEY)]
KeyName = Annotated[str, Path(pattern=KEY_NAME)]
Cursor = Annotated[str | None, Query(max_length=120)]
KEY_LIMIT = "20/10m"
#: The public's list may be a minute old.
CACHED = {"Cache-Control": "public, max-age=60"}


@dataclass(frozen=True)
class Who:
    """The signed-in person, and whether they edit everyone's beats or their own."""

    id: uuid.UUID
    manages: bool

    def check(self, work: Work) -> None:
        """403 for another person's beat, unless they manage them all."""
        if not self.manages and work.owner_id != self.id:
            raise _forbidden()


def _forbidden() -> Problem:
    return Problem("kernel.forbidden", 403, "You don't have permission to do that.")


async def _holds(guard: OwnerOr) -> bool:
    """Whether the guard's permission is held: `check(None)` passes staff
    holding it alone, since no one owns nothing."""
    try:
        await guard.check(None)
    except Problem:
        return False
    return True


async def who(manager: OwnerOr = Depends(_MANAGER), adder: OwnerOr = Depends(_ADDER)) -> Who:
    """403 unless the person holds `licensing.work.add` or `licensing.work.manage`."""
    manages = await _holds(manager)
    if not (manages or await _holds(adder)):
        raise _forbidden()
    return Who(manager.user.id, manages)


async def seller(
    manager: OwnerOr = Depends(_MANAGER),
    adder: OwnerOr = Depends(_ADDER),
    pricer: OwnerOr = Depends(_PRICER),
) -> None:
    """403 unless the person edits beats or the licenses they sell under."""
    if not (await _holds(manager) or await _holds(adder) or await _holds(pricer)):
        raise _forbidden()


async def _theirs(db: AsyncSession, work_id: uuid.UUID, person: Who, *, lock: bool = True) -> Work:
    work = await service.get(db, work_id, lock=lock)
    person.check(work)
    return work


# --- the public's ----------------------------------------------------------------------------


@router.get("/works", response_model=BeatPage, dependencies=[Depends(public)])
async def list_works(
    genre: Annotated[str | None, Query(max_length=80, pattern=_SLUG)] = None,
    mood: Annotated[str | None, Query(max_length=80, pattern=_SLUG)] = None,
    key: Annotated[str | None, Query(max_length=20)] = None,
    bpm_min: Annotated[int | None, Query(ge=MIN_BPM, le=MAX_BPM)] = None,
    bpm_max: Annotated[int | None, Query(ge=MIN_BPM, le=MAX_BPM)] = None,
    cursor: Cursor = None,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The beats for sale, newest first, 24 a page."""
    found = await service.beats(
        db, genre=genre, mood=mood, key=key, bpm_min=bpm_min, bpm_max=bpm_max, cursor=cursor
    )
    return answer(BeatPage, found, headers=CACHED)


@router.get("/filters", response_model=BeatFilters, dependencies=[Depends(public)])
async def read_filters(db: AsyncSession = Depends(get_db)) -> Response:
    """The genres, moods, keys and tempos the beats for sale have, to choose from."""
    return answer(BeatFilters, await service.filters(db), headers=CACHED)


@router.get("/works/{slug}", response_model=Beat, dependencies=[Depends(public)])
async def read_work(slug: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One beat for sale, with what each license costs and whether it can be bought now."""
    return await service.beat(db, slug)


@router.post(
    "/works/{slug}/agreement",
    response_model=Agreement,
    dependencies=[Depends(public), Depends(rate_limit("30/10m"))],
)
async def read_agreement(
    slug: str, body: AgreementIn, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The agreement as it would be sold to this buyer, its hash, and the price
    it was written with; 409 `licensing.unavailable` for a license that can't be
    bought now."""
    return await sales.agreement(
        db, slug, tier=body.tier, legal_name=body.legal_name, artist_name=body.artist_name
    )


@router.post(
    "/works/{slug}/checkout",
    response_model=BeatCheckoutStarted,
    status_code=201,
    dependencies=[Depends(public), Depends(rate_limit("10/10m"))],
)
async def checkout(
    slug: str,
    body: BeatCheckoutIn,
    request: Request,
    user: Any = Depends(optional_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Stripe's page for the license, with the agreement accepted: 409
    `licensing.terms_changed` when its hash isn't today's, 409
    `licensing.unavailable` when it can't be bought now."""
    url = await sales.checkout(
        db,
        request,
        slug,
        tier_key=body.tier,
        legal_name=body.legal_name,
        artist_name=body.artist_name,
        address=body.email,
        accepted=body.hash,
        user_id=user.id if user else None,
    )
    await db.commit()
    return {"url": url}


@router.post(
    "/checkout/end",
    status_code=204,
    dependencies=[Depends(public), Depends(rate_limit("20/10m"))],
)
async def end_checkout(body: BeatCheckoutEnd, db: AsyncSession = Depends(get_db)) -> Response:
    """Back from Stripe's page: that checkout ended, and the beat it held free
    again once Stripe has ended it. 204 also when Stripe wouldn't, or can't be
    reached (the hold then runs out by itself), and for a key nobody has."""
    await sales.end_checkout(db, body.key)
    await db.commit()
    return Response(status_code=204)


@router.post(
    "/requests",
    response_model=RequestReceived,
    status_code=202,
    dependencies=[Depends(public), Depends(rate_limit("5/1h"))],
)
async def request_license(
    body: RequestIn, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, bool]:
    """A license asked for, for a film, a show, an ad or a game. The answer is
    the same for one held as spam, so a bot learns nothing."""
    await sales.ask(db, request, body.model_dump(exclude={"bot"}), body.bot)
    await db.commit()
    return {"received": True}


@router.get(
    "/licenses/{number}",
    response_model=LicenseCheck,
    dependencies=[Depends(public), Depends(rate_limit("30/1m"))],
)
async def check_license(number: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Whether a license is real and still stands. One 404 for unknown and malformed."""
    return await sales.checked(db, number)


# --- the buyer's -----------------------------------------------------------------------------


@router.get("/mine", response_model=MyLicenses)
async def my_licenses(
    cursor: Cursor = None,
    user: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await sales.mine(db, entitlements.subject_of(user), cursor)


@router.post(
    "/licenses/{license_id}/files/{format}/link",
    response_model=FileLink,
)
async def file_link(
    license_id: uuid.UUID,
    format: Held,
    grant: entitlements.Grant = Depends(
        require_access(sales.TYPE, param="license_id", permission=sales.READ)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """A link of 5 minutes to one of the license's files, or its agreement: 409
    `licensing.held` for its buyer while their bank has the payment."""
    staff = grant.reason != sales.PURCHASE
    made = await sales.link(db, await sales.get(db, license_id), format, staff=staff)
    await db.commit()
    return made


@router.get(
    "/keys/{key}",
    response_model=MyLicense,
    dependencies=[Depends(public), Depends(rate_limit(KEY_LIMIT))],
)
async def read_key(key: Key, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The license a mailed key opens."""
    return await sales.license_view(db, await sales.by_key(db, key))


@router.post(
    "/keys/{key}/files/{format}/link",
    response_model=FileLink,
    dependencies=[Depends(public), Depends(rate_limit(KEY_LIMIT))],
)
async def key_link(key: Key, format: Held, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """The same link for whoever holds the mailed key: 410 `licensing.revoked`
    once the license is refunded or ended, 409 `licensing.held` while the
    buyer's bank has the payment."""
    made = await sales.link(db, await sales.by_key(db, key), format)
    await db.commit()
    return made


# --- beats, the admin's ------------------------------------------------------------------------


@router.get("/admin/store", response_model=Store, dependencies=[Depends(seller)])
async def read_store(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """What stops a beat from selling, if anything does, and the licenses on sale."""
    return await service.store(db)


@router.get("/admin/works", response_model=AdminBeats)
async def list_admin_works(
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Cursor = None,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Every beat, newest edit first; an artist's own for one who only adds."""
    return await service.admin_list(
        db, q=q, cursor=cursor, owner_id=None if person.manages else person.id
    )


@router.post("/admin/works", response_model=AdminBeat, status_code=201)
async def new_work(
    body: NewWork, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A draft, whoever adds it its owner."""
    work = await service.create(db, body.model_dump(exclude_unset=True), by=person.id)
    shown = await service.admin_view(db, work)
    await db.commit()
    return shown


@router.get("/admin/works/{work_id}", response_model=AdminBeat)
async def read_admin_work(
    work_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    return await service.admin_view(db, await _theirs(db, work_id, person, lock=False))


@router.patch("/admin/works/{work_id}", response_model=AdminBeat)
async def change_work(
    work_id: uuid.UUID,
    body: WorkChange,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The fields sent: 409 `licensing.changed` from an older version."""
    work = await _theirs(db, work_id, person)
    fields = body.model_dump(exclude_unset=True, exclude={"version"})
    await service.change(db, work, body.version, fields, by=person.id)
    shown = await service.admin_view(db, work)
    await db.commit()
    return shown


@router.delete("/admin/works/{work_id}", status_code=204)
async def delete_work(
    work_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> Response:
    """Gone with its files: 409 `licensing.in_use` once anyone began buying it."""
    await service.remove(db, await _theirs(db, work_id, person), by=person.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/works/{work_id}/publish", response_model=AdminBeat)
async def publish_work(
    work_id: uuid.UUID,
    body: PublishIn | None = None,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """For sale now, or at a time: 409 `licensing.not_ready`, 409 `licensing.sold_exclusive`."""
    work = await _theirs(db, work_id, person)
    await service.publish(db, work, body.at if body else None, by=person.id)
    shown = await service.admin_view(db, work)
    await db.commit()
    return shown


@router.post("/admin/works/{work_id}/withdraw", response_model=AdminBeat)
async def withdraw_work(
    work_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Off sale. What it sold stands, and so does a checkout already begun."""
    work = await _theirs(db, work_id, person)
    await service.withdraw(db, work, by=person.id)
    shown = await service.admin_view(db, work)
    await db.commit()
    return shown


@router.post("/admin/works/{work_id}/uploads", response_model=BeatUploadTicket, status_code=201)
async def begin_upload(
    work_id: uuid.UUID,
    body: BeatUploadStart,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A ticket to PUT one of the beat's files straight to the bucket."""
    work = await _theirs(db, work_id, person, lock=False)
    ticket = await service.begin_upload(
        db, work, name=body.format, filename=body.filename, size=body.size, by=person.id
    )
    await db.commit()
    parts = ticket.parts
    shown = {
        "id": str(ticket.id),
        "url": ticket.url,
        "headers": ticket.headers,
        "expires_at": ticket.expires_at.isoformat(),
        "parts": {"size": parts.size, "count": parts.count} if parts else None,
    }
    return answer(BeatUploadTicket, shown, status_code=201)


@router.post("/admin/uploads/{upload_id}/parts", response_model=BeatUploadLinks)
async def link_parts(
    upload_id: uuid.UUID,
    body: BeatUploadNumbers,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A link for each of these parts of a big file (decision 0115)."""
    links = await uploads.part_links(
        db, upload_id, module=service.MODULE, by=person.id, numbers=body.numbers
    )
    return {"links": [{"number": each.number, "url": each.url} for each in links]}


@router.delete("/admin/uploads/{upload_id}", status_code=204)
async def cancel_upload(
    upload_id: uuid.UUID, person: Who = Depends(who), db: AsyncSession = Depends(get_db)
) -> Response:
    await uploads.cancel(db, upload_id, module=service.MODULE, by=person.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/works/{work_id}/files", response_model=AdminBeat, status_code=201)
async def add_file(
    work_id: uuid.UUID,
    body: FileIn,
    person: Who = Depends(who),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The upload kept as the beat's file of its format, in place of the last one."""
    work = await _theirs(db, work_id, person)
    await service.add_file(db, work, body.upload_id, body.format, by=person.id)
    shown = await service.admin_view(db, work)
    await db.commit()
    return shown


# --- licenses on offer and their agreements ------------------------------------------------------


@router.get("/admin/tiers", response_model=AdminTiers, dependencies=[Depends(TIERS)])
async def list_tiers(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await service.tiers(db)


@router.put("/admin/tiers/{key}", response_model=AdminTier)
async def save_tier(
    key: KeyName, body: TierIn, user: Any = Depends(TIERS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The license's next version, on sale from now. What the last one sold keeps its terms."""
    fields = body.model_dump(exclude={"version"})
    shown = service.tier_view(await service.save_tier(db, key, body.version, fields, by=user.id))
    await db.commit()
    return shown


@router.delete("/admin/tiers/{key}", status_code=204)
async def retire_tier(
    key: KeyName, user: Any = Depends(TIERS), db: AsyncSession = Depends(get_db)
) -> Response:
    """Off sale for every beat."""
    await service.retire_tier(db, key, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.get("/admin/templates", response_model=AdminTemplates, dependencies=[Depends(TIERS)])
async def list_templates(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await service.templates(db)


@router.put("/admin/templates/{key}", response_model=AdminTemplate)
async def save_template(
    key: KeyName, body: TemplateIn, user: Any = Depends(TIERS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The agreement's next version, not in use until it's made active."""
    made = await service.save_template(db, key, body.version, body.body, by=user.id)
    shown = service.template_view(made)
    await db.commit()
    return shown


@router.post("/admin/templates/{key}/{version}/activate", response_model=AdminTemplate)
async def activate_template(
    key: KeyName,
    version: Annotated[int, Path(ge=1)],
    user: Any = Depends(TIERS),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """What every sale from now uses: 409 `licensing.unfinished` while it holds a [LAWYER: mark."""
    found = await service.activate_template(db, key, version, by=user.id)
    shown = service.template_view(found)
    await db.commit()
    return shown


# --- licenses sold, and requests -------------------------------------------------------------------


@router.get("/admin/licenses", response_model=AdminLicenses, dependencies=[Depends(READ)])
async def list_licenses(
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Cursor = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await sales.admin_list(db, q=q, cursor=cursor)


@router.get(
    "/admin/licenses/{license_id}", response_model=AdminLicense, dependencies=[Depends(READ)]
)
async def read_license(license_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await sales.admin_view(db, await sales.get(db, license_id))


@router.post("/admin/licenses/{license_id}/resend", response_model=LicenseResent)
async def resend_license(
    license_id: uuid.UUID, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, bool]:
    """Its link mailed again with a new key; the old one stops."""
    await sales.resend(db, license_id, by=user.id)
    await db.commit()
    return {"sent": True}


@router.post("/admin/licenses/{license_id}/revoke", response_model=AdminLicense)
async def revoke_license(
    license_id: uuid.UUID, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The license ended, its money kept."""
    shown = await sales.admin_view(db, await sales.revoke(db, license_id, by=user.id))
    await db.commit()
    return shown


@router.post("/admin/licenses/{license_id}/refund", response_model=RefundStarted)
async def refund_license(
    license_id: uuid.UUID, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, bool]:
    """The whole payment sent back; the license ends once Stripe confirms it. 502
    `licensing.refund_failed` when Stripe turns it down at once: ask again."""
    going = await sales.refund(db, license_id, by=user.id)
    # Kept even when it failed: the next goes to Stripe under a key of its own.
    await db.commit()
    if not going:
        raise Problem(
            "licensing.refund_failed",
            502,
            "Stripe couldn't send the money back. Try again, or refund it in Stripe.",
        )
    return {"started": True}


@router.get("/admin/requests", response_model=AdminRequests, dependencies=[Depends(REQUESTS)])
async def list_requests(
    status: RequestStatus | None = None,
    cursor: Cursor = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await sales.requests(db, status=status, cursor=cursor)


@router.get(
    "/admin/requests/{request_id}", response_model=AdminRequest, dependencies=[Depends(REQUESTS)]
)
async def read_request(request_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await sales.request(db, request_id)


@router.post("/admin/requests/{request_id}/status", response_model=AdminRequest)
async def mark_request(
    request_id: uuid.UUID,
    body: RequestChange,
    user: Any = Depends(REQUESTS),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    shown = await sales.mark(db, request_id, body.status, by=user.id)
    await db.commit()
    return shown
