"""licensing's sales (`dev plans/contracts/licensing.md`, decision 0118): the
agreement a buyer reads, the checkout, the license, its files, and the
requests for what no tier covers.

**What's accepted is what's sold.** The agreement is rendered for the buyer
and answered with its hash; the checkout renders it again and refuses another
hash (409 `licensing.terms_changed`), then keeps the words on the sale. The
license copies them: nothing is rendered after the payment.

**An exclusive sells once.** Its checkout locks the beat and holds it for
payments' 31 minutes, and nothing of that beat starts a checkout meanwhile. A
lease begun before is honoured. Should two exclusives be paid (one after its
hold ran out), the first heard has it, a partial unique index is the last
guard, and the other is refunded in full and told.

**Payments' notices** come at least once and in any order. Each locks the sale,
then the beat, always in that order, and does nothing it finds done.

**Files** open with a signed link of five minutes: for the account through
hook 9, or for whoever holds the key mailed for the license, kept as its hash.
A refund or a revocation ends both.

**On hold.** While the buyer's bank has the payment (`payments.dispute.changed`,
decision 0153) the license stands and its files are closed: 409
`licensing.held`, for the buyer; staff open them, to answer the bank. An
exclusive's beat stays off the site. It opens again by itself when that's
over; a bank can change its mind, so nothing is ended. Once the bank has given
the buyer the money, the same refusal says so (decision 0164), and the page
that checks a license says what it says of one refunded.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

from fastapi import Request as HttpRequest
from fastapi.concurrency import run_in_threadpool
from payments import public as payments
from sqlalchemy import delete, exists, func, or_, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import (
    Problem,
    attention,
    audit,
    bot,
    client_address,
    clock,
    email,
    entitlements,
    events,
    jobs,
    lifecycle,
    moderation,
    notifications,
    storage,
)
from kernel import people as kernel_people
from licensing import service, terms
from licensing.events import LicenseIssued, RequestReceived, SoldExclusive
from licensing.models import File, License, Request, Sale, Tier, Work
from licensing.options import base

log = logging.getLogger(__name__)

TYPE = "licensing.license"
READ = "licensing.license.read"
MANAGE = "licensing.license.manage"
MANAGE_REQUESTS = "licensing.request.manage"
#: The reason hook 9 gives the buyer: staff and owners pass on another.
PURCHASE = "purchase"
PURPOSE = "licensing.sale:"
#: How long an exclusive's checkout holds its beat: payments' own (decision 0086).
HOLD = timedelta(minutes=31)
#: How long after each try a lost sale's refund is asked for again: ten days in all.
REFUND_WAITS = (
    *(timedelta(minutes=minutes) for minutes in (5, 20, 80, 320)),
    *(timedelta(days=1),) * 10,
)
#: A lost sale's refund has this long to go through before staff are told.
OWED_AFTER = timedelta(days=1)
LINK_SECONDS = 300
LOCK_WAIT = "5s"
_LOCK_NOT_AVAILABLE = "55P03"
AGREEMENT = "agreement"
#: What a license the buyer's bank has says to the buyer, and to staff.
ON_HOLD = (
    "Your bank is looking into this payment, so this is on hold. If that's a mistake, "
    "tell your bank or write to us."
)
STAFF_ON_HOLD = (
    "The buyer's bank took this payment back, so its link isn't sent until that's settled."
)
#: The same once the bank has decided, and the money is the buyer's.
LOST = "Your bank gave you this payment back, so this is closed. If that's a mistake, write to us."
STAFF_LOST = "The buyer's bank gave them this payment back, so its link isn't sent."
FORM = "licensing.request"
USES = {
    "film": "A film",
    "tv": "A TV show",
    "ad": "An ad",
    "game": "A game",
    "other": "Something else",
}


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _new_key() -> tuple[str, str]:
    key = secrets.token_urlsafe(24)
    return key, _hash(key)


def _address(sent: str) -> str:
    found = sent.strip().lower()
    if not email.is_address(found):
        raise service.invalid("email", "That isn't an email address.")
    return found


def _day(at: datetime) -> str:
    return f"{at:%B} {at.day}, {at.year}"


def _unavailable() -> Problem:
    return Problem(
        "licensing.unavailable", 409, "This license can't be bought right now. Try again later."
    )


# --- the agreement -----------------------------------------------------------------------------


def _listed(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


FILE_WORDS = {"wav": "WAV", "stems": "stems", "mp3": "MP3"}


def shares(splits: Sequence[Mapping[str, Any]], buyer: str, buyer_share: int) -> str:
    """Who has how much of the writing: the buyer's share, and the makers' of the rest."""
    found = [f"{buyer} {buyer_share}%"] if buyer_share else []
    left = 100 - buyer_share
    if left:
        found += [f"{each['name']} {each['share'] * left / 100:g}%" for each in splits]
    return _listed(found)


async def _drawn(
    db: AsyncSession, work: Work, tier_key: str, legal_name: str, artist_name: str
) -> tuple[Tier, uuid.UUID, int, str, str, dict[str, Any]]:
    """The agreement as this beat is sold now: its tier, template, price,
    currency, words and the terms kept with a sale."""
    service.printable("legal_name", legal_name)
    service.printable("artist_name", artist_name)
    on = await service.shelf(db)
    parts = (await service.parts_of(db, [work]))[work.id]
    tier = next((each for each in on.tiers if each.key == tier_key), None)
    if tier is None or not service.can_sell(work, parts, tier, on):
        raise _unavailable()
    price = service.price_of(tier, parts)
    if price is None:  # never: can_sell asks
        raise _unavailable()
    template = on.templates[tier.template_key]
    makers = [{"name": each.name, "share": each.share} for each in parts.splits]
    producers = _listed([each.name for each in parts.splits])
    credit = (await service.settings(db)).credit_line.strip() or f"Produced by {producers}"
    try:
        words = terms.render(
            template.body,
            {
                "licensor": on.seller,
                "licensee_name": legal_name,
                "artist_name": artist_name,
                "work_title": work.title,
                "producers": producers,
                "tier": tier.name,
                "files": _listed([FILE_WORDS[each] for each in tier.files]),
                "price": service.money(price, on.currency),
                "exclusive": "Exclusive" if tier.exclusive else "Non-exclusive",
                "splits": shares(makers, legal_name, tier.buyer_share),
                "credit_line": credit,
            },
        )
    except terms.TemplateProblem as problem:
        log.error("licensing: %s's agreement can't be written: %s", tier.key, problem)
        raise _unavailable() from None
    frozen = {
        "title": work.title,
        "tier": tier.key,
        "tier_version": tier.version,
        "name": tier.name,
        "files": list(tier.files),
        "exclusive": tier.exclusive,
        "buyer_share": tier.buyer_share,
        "template": template.key,
        "template_version": template.version,
        "splits": makers,
    }
    return tier, template.id, price, on.currency, words, frozen


async def agreement(
    db: AsyncSession, slug: str, *, tier: str, legal_name: str, artist_name: str
) -> dict[str, Any]:
    work = await service.live(db, slug)
    _, _, price, currency, words, _ = await _drawn(db, work, tier, legal_name, artist_name)
    return {"text": words, "hash": terms.digest(words), "price": price, "currency": currency}


# --- checkout ----------------------------------------------------------------------------------


def _busy() -> Problem:
    return Problem("licensing.busy", 503, "Someone else is checking out the same beat. Try again.")


async def _locked_for(db: AsyncSession, slug: str, *, exclusive: bool) -> Work:
    """The beat locked: leases beside each other, an exclusive alone."""
    await db.execute(text(f"SET LOCAL lock_timeout = '{LOCK_WAIT}'"))
    try:
        work = await service.live(db, slug, lock="update" if exclusive else "share")
    except DBAPIError as error:
        cause = getattr(error.orig, "__cause__", None)
        if _LOCK_NOT_AVAILABLE in (
            getattr(error.orig, "sqlstate", None),
            getattr(cause, "sqlstate", None),
        ):
            raise _busy() from None
        raise
    await db.execute(text("SET LOCAL lock_timeout TO DEFAULT"))
    return work


async def checkout(
    db: AsyncSession,
    request: HttpRequest,
    slug: str,
    *,
    tier_key: str,
    legal_name: str,
    artist_name: str,
    address: str,
    accepted: str,
    user_id: uuid.UUID | None,
) -> str:
    """The sale begun with the words accepted, its beat held if it's exclusive,
    and Stripe's page's address, in the caller's transaction."""
    buyer = _address(address)
    exclusive = await db.scalar(select(Tier.exclusive).where(Tier.key == tier_key, Tier.active))
    if exclusive is None:
        raise _unavailable()
    work = await _locked_for(db, slug, exclusive=exclusive)
    tier, template_id, price, currency, words, frozen = await _drawn(
        db, work, tier_key, legal_name, artist_name
    )
    if tier.exclusive != exclusive:  # saved again since: the lock taken was the wrong one
        raise _busy()
    if terms.digest(words) != accepted:
        raise Problem(
            "licensing.terms_changed",
            409,
            "The agreement changed since you read it. Read it again before you pay.",
        )
    sale_id = uuid.uuid4()
    key, back_hash = _new_key()
    store = base()
    started = await payments.start(
        db,
        purpose=f"{PURPOSE}{sale_id}",
        lines=[payments.Line(f"{work.title}, {tier.name} license"[:200], price, 1)],
        user_id=user_id,
        email=buyer,
        success_path=f"{store}/thanks",
        cancel_path=f"{store}/{work.slug}?back={key}",
    )
    found = await payments.checkout(db, started.id)
    if found.currency.lower() != currency.lower():
        raise _busy()  # the site's currency changed since the agreement was written
    now = clock.now()
    db.add(
        Sale(
            id=sale_id,
            status="pending",
            checkout_id=uuid.UUID(started.id),
            back_hash=back_hash,
            work_id=work.id,
            tier_id=tier.id,
            template_id=template_id,
            user_id=user_id,
            email=buyer,
            legal_name=legal_name,
            artist_name=artist_name,
            amount=price,
            currency=currency,
            live=found.live,
            body=words,
            body_hash=accepted,
            terms=frozen,
            accepted_at=now,
            accepted_ip=client_address(request)[:64],
            accepted_agent=(request.headers.get("user-agent") or "")[:400] or None,
        )
    )
    if tier.exclusive:
        work.held_until, work.held_by = now + HOLD, sale_id
    await db.flush()
    return started.url


async def end_checkout(db: AsyncSession, key: str) -> None:
    """Back from Stripe's page: the checkout ended there and its hold given
    back. Any other key or state changes nothing."""
    sale_id = await db.scalar(select(Sale.id).where(Sale.back_hash == _hash(key)))
    sale = await _locked(db, sale_id)
    if sale is None or sale.status != "pending":
        return
    if await payments.end(db, str(sale.checkout_id)):
        await _lapse(db, sale)


# --- payments' notices ---------------------------------------------------------------------------


def _sale_id(purpose: str) -> uuid.UUID | None:
    if not purpose.startswith(PURPOSE):
        return None
    try:
        return uuid.UUID(purpose.removeprefix(PURPOSE))
    except ValueError:
        return None


async def _locked(db: AsyncSession, sale_id: uuid.UUID | None) -> Sale | None:
    if sale_id is None:
        return None
    return await db.scalar(
        select(Sale)
        .where(Sale.id == sale_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def sold(db: AsyncSession, purpose: str) -> tuple[Sale, License] | None:
    """The sale a payment was for and its license, once it's issued; None for
    anyone else's purpose. For its proof."""
    sale_id = _sale_id(purpose)
    if sale_id is None:
        return None
    row = (
        await db.execute(
            select(Sale, License)
            .join(License, License.sale_id == Sale.id)
            .where(Sale.id == sale_id)
        )
    ).first()
    return (row[0], row[1]) if row is not None else None


async def _release(db: AsyncSession, sale: Sale) -> Work:
    """The sale's beat, locked, with this sale's hold off it."""
    work = await service.get(db, sale.work_id, lock=True)
    if work.held_by == sale.id:
        work.held_until = work.held_by = None
    return work


async def _lapse(db: AsyncSession, sale: Sale) -> None:
    sale.status = "expired"
    await _release(db, sale)
    await db.flush()


async def lapsed(db: AsyncSession, purpose: str) -> None:
    sale = await _locked(db, _sale_id(purpose))
    if sale is not None and sale.status == "pending":
        await _lapse(db, sale)


async def paid(db: AsyncSession, purpose: str) -> None:
    """The license issued, once; or, for an exclusive already sold, the payment
    sent back and the buyer told."""
    sale = await _locked(db, _sale_id(purpose))
    if sale is None or sale.status not in ("pending", "expired"):
        return
    checkout_id = str(sale.checkout_id)
    found = await payments.checkout(db, checkout_id)
    if found.status != "paid":
        log.warning("licensing: sale %s heard paid, but its checkout is %s", sale.id, found.status)
        return
    work = await _release(db, sale)
    sale.live = found.live
    if sale.terms["exclusive"] and await _taken(db, work):
        await _lose(db, sale)
    else:
        await _issue(db, sale, work)


async def _taken(db: AsyncSession, work: Work) -> bool:
    if work.sold_exclusive_at is not None:
        return True
    return bool(
        await db.scalar(
            select(
                exists().where(
                    License.work_id == work.id, License.exclusive, License.status == "active"
                )
            )
        )
    )


async def _lose(db: AsyncSession, sale: Sale) -> None:
    sale.status = "lost"
    await db.flush()
    audit.record(db, "licensing.sale.lost", actor=None, target=("licensing.sale", sale.id))
    await _give_back(db, sale, tried=0)


async def _give_back(db: AsyncSession, sale: Sale, *, tried: int) -> None:
    """A lost sale's payment sent back, and asked for again until it is. A refund
    can be refused, or made and then fail: a failed one is kept by payments, so
    the next goes under a key of its own. One Stripe holds and payments hasn't
    heard of yet can fail too, so it's asked after like the rest. `refunded`
    tells the buyer, once Stripe says it's back."""
    try:
        made = await payments.refund(db, str(sale.checkout_id), by=None)
        if made.status == "succeeded":
            return
    except Problem as problem:
        log.warning("licensing: sale %s isn't known refunded: %s", sale.id, problem.code)
    if tried == len(REFUND_WAITS):
        log.error("licensing: sale %s was never refunded: refund it in Stripe", sale.id)
        return
    await jobs.enqueue(
        db,
        service.REFUND_JOB,
        {"sale_id": str(sale.id), "tried": tried + 1},
        run_at=clock.now() + REFUND_WAITS[tried],
        # A job can run twice: its next try is queued once.
        key=f"{sale.id}:{tried + 1}",
    )


async def give_back_again(db: AsyncSession, sale_id: uuid.UUID, tried: int) -> None:
    sale = await _locked(db, sale_id)
    if sale is not None and sale.status == "lost":
        await _give_back(db, sale, tried=tried)


async def _issue(db: AsyncSession, sale: Sale, work: Work) -> License:
    now = clock.now()
    key, key_hash = _new_key()
    found = License(
        id=uuid.uuid4(),
        public_id=terms.new_license_id(),
        sale_id=sale.id,
        work_id=work.id,
        work_title=sale.terms["title"],
        user_id=sale.user_id,
        email=sale.email,
        legal_name=sale.legal_name,
        artist_name=sale.artist_name,
        terms=dict(sale.terms),
        files=list(sale.terms["files"]),
        exclusive=bool(sale.terms["exclusive"]),
        body=sale.body,
        body_hash=sale.body_hash,
        key_hash=key_hash,
        status="active",
        issued_at=now,
    )
    db.add(found)
    sale.status = "issued"
    await db.flush()
    if found.exclusive:
        work.sold_exclusive_at = now
        await lifecycle.unpublish(db, work)
        await events.emit(
            db,
            "licensing.work.sold_exclusive",
            SoldExclusive(work_id=work.id, license_id=found.id),
        )
    if found.body is not None:
        await jobs.enqueue(db, service.AGREEMENT_JOB, {"license_id": str(found.id)})
    await _mail(db, found, key)
    await notifications.notify_holders(
        db,
        READ,
        "licensing.license_issued",
        {
            "beat": found.work_title,
            "about": service.short(found.work_title, 120),
            "tier": found.terms["name"],
            "buyer": found.artist_name or "A buyer",
            "price": service.money(sale.amount, sale.currency),
            "license": found.public_id,
        },
    )
    await events.emit(
        db,
        "licensing.license.issued",
        LicenseIssued(
            license_id=found.id,
            work_id=work.id,
            tier=found.terms["tier"],
            exclusive=found.exclusive,
            user_id=found.user_id,
        ),
    )
    audit.record(db, "licensing.license.issued", actor=None, target=(TYPE, found.id))
    return found


async def refunded(db: AsyncSession, purpose: str, *, full: bool) -> None:
    """The whole payment back: the license revoked, or the buyer who lost the
    beat told. Heard before the payment, none is ever issued. A part refunded in
    Stripe changes nothing."""
    if not full:
        return
    sale = await _locked(db, _sale_id(purpose))
    if sale is None or sale.status == "refunded":
        return
    if sale.status == "issued":
        found = await db.scalar(select(License).where(License.sale_id == sale.id).with_for_update())
        if found is not None:
            await _revoke(db, found, by=None)
    else:
        await _release(db, sale)
    if sale.status == "lost" and sale.email:
        await email.queue(
            db,
            "licensing.sold_already",
            sale.email,
            {"beat": sale.terms["title"], "price": service.money(sale.amount, sale.currency)},
        )
    sale.status = "refunded"
    await db.flush()


async def held(db: AsyncSession, purpose: str) -> None:
    """The buyer's bank took the payment back, or that's over: the license held
    or let go, as payments says it stands now, so notices heard late or out of
    order end the same. Heard before its payment, the license is issued first."""
    sale = await _locked(db, _sale_id(purpose))
    if sale is None:
        return
    holding = await payments.held(db, str(sale.checkout_id))
    if holding and sale.status in ("pending", "expired"):
        await paid(db, purpose)
    found = await db.scalar(
        select(License)
        .where(License.sale_id == sale.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if found is None or holding is (found.held_at is not None):
        return
    found.held_at = clock.now() if holding else None
    await db.flush()
    audit.record(
        db,
        "licensing.license.held" if holding else "licensing.license.let_go",
        actor=None,
        target=(TYPE, found.id),
    )


async def _lost(db: AsyncSession, licenses: Sequence[License]) -> set[uuid.UUID]:
    """The held licenses among these whose payment the bank gave to the buyer, by
    id: a page says that, where it would say the bank has it still."""
    waiting = {each.sale_id: each.id for each in licenses if each.held_at is not None}
    if not waiting:
        return set()
    rows = await db.execute(select(Sale.id, Sale.checkout_id).where(Sale.id.in_(waiting)))
    paid_by = {str(checkout): waiting[sale] for sale, checkout in rows.all()}
    return {paid_by[each] for each in await payments.lost(db, list(paid_by))}


async def _revoke(db: AsyncSession, found: License, *, by: uuid.UUID | None) -> None:
    """The license ended with its links. An exclusive's beat is off the site,
    `withdrawn`, for staff to list again."""
    if found.status == "revoked":
        return
    found.status = "revoked"
    found.revoked_at = clock.now()
    if found.exclusive:
        work = await service.get(db, found.work_id, lock=True)
        work.sold_exclusive_at = None
    await db.flush()
    audit.record(db, "licensing.license.revoked", actor=by, target=(TYPE, found.id))


async def joined(db: AsyncSession, user_id: uuid.UUID, confirmed: str | None) -> None:
    """What was bought as a guest at the address an account confirmed is the account's."""
    person = (await kernel_people.by_ids(db, [user_id])).get(user_id)
    if person is None:
        return
    if confirmed is None:
        if not person.verified:
            return
        confirmed = person.email
    for model in (Sale, License):
        await db.execute(
            update(model)
            .where(model.user_id.is_(None), model.email == confirmed.strip().lower())
            .values(user_id=user_id)
        )


# --- the license's mail, agreement and files -----------------------------------------------------


def _check_url(found: License) -> str:
    return f"{email.site_url()}/license/{found.public_id}"


async def _mail(db: AsyncSession, found: License, key: str) -> None:
    if not found.email:
        return  # its buyer was erased
    await email.queue(
        db,
        "licensing.ready",
        found.email,
        {
            "beat": found.work_title,
            "tier": found.terms["name"],
            "link": f"{email.site_url()}{base()}/files/{key}",
            "license": found.public_id,
            "check": _check_url(found),
        },
    )


def _storage_off() -> Problem:
    return Problem("kernel.storage_off", 503, "This site's files can't be reached right now.")


def _pdf_key(found: License) -> str:
    """Always the same for a license, so a try whose row was never kept leaves
    a file the next try, or an erasure, finds."""
    return f"licensing/agreements/{found.id}/agreement.pdf"


async def agreement_key(db: AsyncSession, license_id: uuid.UUID) -> str | None:
    """Where the license's PDF is, made and kept the first time it's asked for
    and never again. None for an erased buyer's."""
    found = await db.scalar(
        select(License)
        .where(License.id == license_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if found is None or found.body is None:
        return None
    if found.pdf_key is None:
        # Off the event loop: a long agreement takes a while to draw.
        made = await run_in_threadpool(
            terms.pdf,
            found.body,
            license_id=found.public_id,
            issued=_day(found.issued_at),
            check_url=_check_url(found),
        )
        key = _pdf_key(found)
        await storage.put(
            key, made, content_type="application/pdf", filename=f"{found.public_id}.pdf"
        )
        found.pdf_key = key
        await db.flush()
    return found.pdf_key


def held_files(found: License) -> list[str]:
    return [*found.files, *([AGREEMENT] if found.body is not None else [])]


async def link(
    db: AsyncSession, found: License, name: str, *, staff: bool = False
) -> dict[str, str]:
    """A signed link to one of the license's files: 410 `licensing.revoked` once
    it's ended, 409 `licensing.held` while the buyer's bank has the payment
    (but for `staff`), 404 for a file it doesn't come with. The license is locked and
    read again first: one a refund has ended since gives no link."""
    await db.refresh(found, with_for_update=True)
    if found.status != "active":
        raise Problem(
            "licensing.revoked", 410, "This license was refunded or ended, so its files are closed."
        )
    if found.held_at is not None and not staff:
        lost = bool(await _lost(db, [found]))
        words = LOST if lost else ON_HOLD
        raise Problem("licensing.held", 409, words, extra={"lost": lost})
    missing = Problem("licensing.file_not_found", 404, "This license doesn't come with that file.")
    if name not in held_files(found):
        raise missing
    try:
        if name == AGREEMENT:
            key, filename = await agreement_key(db, found.id), f"{found.public_id}.pdf"
        else:
            file = await db.scalar(
                select(File).where(File.work_id == found.work_id, File.format == name)
            )
            key, filename = (file.storage_key, file.filename) if file else (None, "")
        if key is None:
            raise missing
        url = await storage.signed_url(key, expires_in=LINK_SECONDS, filename=filename)
    except storage.StorageNotConfigured:
        raise _storage_off() from None
    return {"url": url, "expires_at": (clock.now() + timedelta(seconds=LINK_SECONDS)).isoformat()}


async def get(db: AsyncSession, license_id: uuid.UUID, *, lock: bool = False) -> License:
    statement = select(License).where(License.id == license_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise Problem("licensing.license_not_found", 404, "There's no such license.")
    return found


async def by_key(db: AsyncSession, key: str) -> License:
    found = await db.scalar(select(License).where(License.key_hash == _hash(key)))
    if found is None:
        raise Problem("licensing.key_not_found", 404, "That link doesn't open a license.")
    return found


async def license_view(db: AsyncSession, found: License) -> dict[str, Any]:
    """The license as its holder sees it."""
    return _view(found, lost=bool(await _lost(db, [found])))


def _view(found: License, *, lost: bool) -> dict[str, Any]:
    return {
        "id": str(found.id),
        "license_id": found.public_id,
        "beat": found.work_title,
        "tier": found.terms["name"],
        "exclusive": found.exclusive,
        "issued_at": found.issued_at.isoformat(),
        "status": found.status,
        "held": found.held_at is not None,
        "lost": lost,
        "files": held_files(found) if found.status == "active" and found.held_at is None else [],
    }


async def checked(db: AsyncSession, public_id: str) -> dict[str, Any]:
    """What anyone may know of a license; one 404 for unknown and malformed. One
    whose payment the bank gave back reads as one refunded: it gives no rights,
    and how the money went is its buyer's business."""
    row = None
    if terms.LICENSE_ID.fullmatch(public_id):
        row = (
            await db.execute(
                select(License, Sale.live)
                .join(Sale, Sale.id == License.sale_id)
                .where(License.public_id == public_id)
            )
        ).first()
    if row is None:
        raise Problem("licensing.license_not_found", 404, "There's no license with that number.")
    found, live = row
    lost = bool(await _lost(db, [found]))
    ended = found.status == "revoked" or lost
    return {
        "license_id": found.public_id,
        "beat": found.work_title,
        "tier": found.terms["name"],
        "artist_name": found.artist_name,
        "issued_at": found.issued_at.isoformat(),
        "status": "revoked" if ended else "active" if live else "test",
        "held": found.held_at is not None and not ended,
    }


def _theirs(model: Any, user_id: uuid.UUID | None, address: str | None) -> Any:
    found = []
    if user_id is not None:
        found.append(model.user_id == user_id)
    if address:
        found.append(model.email == address.strip().lower())
    return or_(*found) if found else model.id.is_(None)


async def holds(db: AsyncSession, subject: entitlements.Subject, license_id: uuid.UUID) -> bool:
    return bool(
        await db.scalar(
            select(
                exists().where(
                    License.id == license_id,
                    License.status == "active",
                    _theirs(License, subject.user_id, subject.email),
                )
            )
        )
    )


async def mine(
    db: AsyncSession, subject: entitlements.Subject, cursor: str | None
) -> dict[str, Any]:
    """The account's licenses, newest first."""
    query = select(License).where(_theirs(License, subject.user_id, subject.email))
    if cursor:
        at, ident = service.after(cursor)
        query = query.where(
            or_(License.issued_at < at, (License.issued_at == at) & (License.id > ident))
        )
    rows = list(
        await db.scalars(
            query.order_by(License.issued_at.desc(), License.id).limit(service.PER_PAGE + 1)
        )
    )
    page = rows[: service.PER_PAGE]
    more = len(rows) > service.PER_PAGE
    lost = await _lost(db, page)
    return {
        "items": [_view(each, lost=each.id in lost) for each in page],
        "next_cursor": service.cursor_of(page[-1].issued_at, page[-1].id) if more else None,
    }


# --- licenses, the admin's -------------------------------------------------------------------------


def _admin_view(found: License, sale: Sale, *, lost: bool) -> dict[str, Any]:
    return {
        "id": str(found.id),
        "license_id": found.public_id,
        "work_id": str(found.work_id),
        "beat": found.work_title,
        "tier": found.terms["name"],
        "exclusive": found.exclusive,
        "price": sale.amount,
        "currency": sale.currency,
        "legal_name": found.legal_name,
        "artist_name": found.artist_name,
        "email": found.email,
        "status": found.status,
        "held_at": service.when(found.held_at),
        "lost": lost,
        "files": held_files(found) if found.status == "active" else [],
        "test": not sale.live,
        "hash": found.body_hash,
        "issued_at": found.issued_at.isoformat(),
        "revoked_at": service.when(found.revoked_at),
    }


async def admin_view(db: AsyncSession, found: License) -> dict[str, Any]:
    sale = await db.get_one(Sale, found.sale_id)
    return _admin_view(found, sale, lost=bool(await _lost(db, [found])))


async def admin_list(db: AsyncSession, *, q: str | None, cursor: str | None) -> dict[str, Any]:
    """Every license, newest first, searched by number, beat, name or address."""
    query = select(License, Sale).join(Sale, Sale.id == License.sale_id)
    if q and q.strip():
        words = service.like(q.strip())
        query = query.where(
            or_(
                *(
                    column.ilike(words, escape="\\")
                    for column in (
                        License.public_id,
                        License.work_title,
                        License.legal_name,
                        License.artist_name,
                        License.email,
                    )
                )
            )
        )
    if cursor:
        at, ident = service.after(cursor)
        query = query.where(
            or_(License.issued_at < at, (License.issued_at == at) & (License.id > ident))
        )
    rows = (
        await db.execute(
            query.order_by(License.issued_at.desc(), License.id).limit(service.ADMIN_PER_PAGE + 1)
        )
    ).all()
    page = rows[: service.ADMIN_PER_PAGE]
    more = len(rows) > service.ADMIN_PER_PAGE
    lost = await _lost(db, [found for found, _ in page])
    return {
        "items": [_admin_view(found, sale, lost=found.id in lost) for found, sale in page],
        "next_cursor": service.cursor_of(page[-1][0].issued_at, page[-1][0].id) if more else None,
    }


async def resend(db: AsyncSession, license_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The buyer's link mailed again with a new key; the old one stops."""
    found = await get(db, license_id, lock=True)
    if found.status != "active":
        raise Problem("licensing.revoked", 409, "This license was refunded or ended.")
    if found.held_at is not None:
        lost = bool(await _lost(db, [found]))
        words = STAFF_LOST if lost else STAFF_ON_HOLD
        raise Problem("licensing.held", 409, words, extra={"lost": lost})
    if not found.email:
        raise Problem("licensing.no_address", 409, "This license's buyer was erased.")
    key, found.key_hash = _new_key()
    await db.flush()
    await _mail(db, found, key)
    audit.record(db, "licensing.license.resent", actor=by, target=(TYPE, found.id))


async def _with_sale(db: AsyncSession, license_id: uuid.UUID) -> tuple[Sale, License]:
    """The license and its sale, locked in the order payments' notices lock them."""
    sale = await _locked(db, (await get(db, license_id)).sale_id)
    found = await get(db, license_id, lock=True)
    if sale is None:  # never: a sale with a license can't be deleted
        raise Problem("licensing.license_not_found", 404, "There's no such license.")
    await db.refresh(found)
    return sale, found


async def revoke(db: AsyncSession, license_id: uuid.UUID, *, by: uuid.UUID) -> License:
    """The license ended without giving the money back."""
    _, found = await _with_sale(db, license_id)
    await _revoke(db, found, by=by)
    return found


async def refund(db: AsyncSession, license_id: uuid.UUID, *, by: uuid.UUID) -> bool:
    """The whole payment sent back; the license ends when payments says it's done.
    False when the refund failed at once, so nothing is on its way."""
    sale, found = await _with_sale(db, license_id)
    going = (await payments.refund(db, str(sale.checkout_id), by=by)).status != "failed"
    audit.record(
        db,
        "licensing.license.refund",
        actor=by,
        target=(TYPE, found.id),
        result="success" if going else "failed",
    )
    return going


# --- requests --------------------------------------------------------------------------------------


async def ask(
    db: AsyncSession, request: HttpRequest, sent: Mapping[str, Any], proof: bot.BotProof | None
) -> None:
    """A license asked for: kept, and the staff told unless it looks like spam.
    It sells nothing and holds nothing."""
    work = await service.live(db, sent["work"])
    address = _address(sent["email"])
    judged = await bot.verify(request, proof, form=FORM, db=db)
    held: str | None = None
    if isinstance(judged, bot.Held):
        held = judged.reason[:40]
    else:
        words = "\n".join(str(sent[each]) for each in ("name", "company", "project", "message"))
        screened = await moderation.screen(db, words)
        if screened.hold:
            held = screened.reasons[0][:40]
    now = clock.now()
    row = Request(
        id=uuid.uuid4(),
        work_id=work.id,
        work_title=work.title,
        name=sent["name"],
        email=address,
        company=sent["company"],
        use=sent["use"],
        project=sent["project"],
        budget=sent["budget"],
        message=sent["message"],
        status="new",
        held=held,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    await db.flush()
    if held is not None:
        return
    await notifications.notify_holders(
        db,
        MANAGE_REQUESTS,
        "licensing.request_received",
        {
            "beat": row.work_title,
            "about": service.short(row.work_title, 120),
            "name": row.name,
            "who": service.short(row.name, 80),
            "email": row.email,
            "use": USES[row.use],
            "company": row.company or "Not given",
            "project": row.project or "Not given",
            "budget": row.budget or "Not given",
            "message": row.message,
        },
    )
    await events.emit(
        db, "licensing.request.received", RequestReceived(request_id=row.id, work_id=work.id)
    )


def request_view(row: Request) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "work_id": str(row.work_id) if row.work_id else None,
        "beat": row.work_title,
        "name": row.name,
        "email": row.email,
        "company": row.company,
        "use": row.use,
        "project": row.project,
        "budget": row.budget,
        "message": row.message,
        "status": row.status,
        "held": row.held,
        "created_at": row.created_at.isoformat(),
    }


async def _waiting(db: AsyncSession) -> int:
    """How many requests nobody has answered, those held as spam aside."""
    query = select(func.count()).where(Request.status == "new", Request.held.is_(None))
    return await db.scalar(query) or 0


async def requests_item(db: AsyncSession) -> attention.Item | None:
    """The Dashboard's card while someone waits for an answer."""
    waiting = await _waiting(db)
    if not waiting:
        return None
    return attention.Item(
        "licensing.requests",
        "info",
        (
            "1 license request is waiting for an answer"
            if waiting == 1
            else f"{waiting} license requests are waiting for an answer"
        ),
        "Someone wants a beat for a film, a show, an ad or a game.",
        "Read them",
        f"{service.ADMIN_REQUESTS}?status=new",
        permission=MANAGE_REQUESTS,
    )


async def owed_item(db: AsyncSession) -> attention.Item | None:
    """The Dashboard's card while a lost sale's money isn't back a day after it was paid."""
    owed = await db.scalar(
        select(func.count())
        .select_from(Sale)
        .where(Sale.status == "lost", Sale.accepted_at < clock.now() - OWED_AFTER)
    )
    if not owed:
        return None
    return attention.Item(
        "licensing.owed",
        "danger",
        (
            "A buyer is still owed a refund"
            if owed == 1
            else f"{owed} buyers are still owed a refund"
        ),
        (
            "They paid for an exclusive someone else had first, and Stripe hasn't sent their "
            "money back. Refund it in Stripe: the site emails them once it's done."
        ),
        "Open Payments",
        "/admin/payments",
        permission="payments.settings.manage",
    )


async def request(db: AsyncSession, request_id: uuid.UUID) -> dict[str, Any]:
    row = await db.get(Request, request_id)
    if row is None:
        raise Problem("licensing.request_not_found", 404, "There's no such request.")
    return request_view(row)


async def requests(db: AsyncSession, *, status: str | None, cursor: str | None) -> dict[str, Any]:
    query = select(Request)
    if status is not None:
        query = query.where(Request.status == status)
    if cursor:
        at, ident = service.after(cursor)
        query = query.where(
            or_(Request.created_at < at, (Request.created_at == at) & (Request.id > ident))
        )
    rows = list(
        await db.scalars(
            query.order_by(Request.created_at.desc(), Request.id).limit(service.ADMIN_PER_PAGE + 1)
        )
    )
    page = rows[: service.ADMIN_PER_PAGE]
    more = len(rows) > service.ADMIN_PER_PAGE
    return {
        "items": [request_view(each) for each in page],
        "waiting": await _waiting(db),
        "next_cursor": service.cursor_of(page[-1].created_at, page[-1].id) if more else None,
    }


async def mark(
    db: AsyncSession, request_id: uuid.UUID, status: str, *, by: uuid.UUID
) -> dict[str, Any]:
    row = await db.scalar(select(Request).where(Request.id == request_id).with_for_update())
    if row is None:
        raise Problem("licensing.request_not_found", 404, "There's no such request.")
    if row.status != status:
        row.status = status
        row.updated_at = clock.now()
        audit.record(
            db,
            "licensing.request.marked",
            actor=by,
            target=("licensing.request", row.id),
            details={"status": status},
        )
    return request_view(row)


# --- people ------------------------------------------------------------------------------------------


async def export(db: AsyncSession, user_id: uuid.UUID, address: str) -> dict[str, Any]:
    bought = (
        await db.execute(
            select(Sale, License)
            .outerjoin(License, License.sale_id == Sale.id)
            .where(_theirs(Sale, user_id, address))
            .order_by(Sale.accepted_at)
        )
    ).all()
    asked = await db.scalars(
        select(Request).where(Request.email == address.strip().lower()).order_by(Request.created_at)
    )
    return {
        "licenses": [
            {
                "beat": found.work_title if found else None,
                "tier": sale.terms["name"],
                "license_id": found.public_id if found else None,
                "status": found.status if found else sale.status,
                "held_by_the_bank": found is not None and found.held_at is not None,
                "legal_name": sale.legal_name,
                "artist_name": sale.artist_name,
                "email": sale.email,
                "price": sale.amount,
                "currency": sale.currency,
                "accepted_at": sale.accepted_at.isoformat(),
                "accepted_from": sale.accepted_ip,
                "browser": sale.accepted_agent,
                "agreement": sale.body,
            }
            for sale, found in bought
        ],
        "license_requests": [
            {**request_view(each), "id": None, "work_id": None, "held": None} for each in asked
        ],
    }


async def forget(db: AsyncSession, user_id: uuid.UUID, address: str) -> None:
    """See `privacy`. The sales first, in the order the notices lock them, so
    one being issued now is found by the licenses' turn."""
    await db.execute(
        update(Sale)
        .where(_theirs(Sale, user_id, address))
        .values(
            user_id=None,
            email=None,
            legal_name=None,
            artist_name=None,
            body=None,
            accepted_ip=None,
            accepted_agent=None,
            forgotten_at=func.coalesce(Sale.forgotten_at, clock.now()),
        )
    )
    held = list(
        await db.scalars(
            select(License).where(_theirs(License, user_id, address)).with_for_update()
        )
    )
    gone = [_pdf_key(each) for each in held if each.body is not None]
    for each in held:
        each.user_id = each.email = each.legal_name = each.artist_name = None
        each.body = each.pdf_key = None
        each.key_hash = _new_key()[1]  # the link mailed for it stops
    await db.flush()
    if gone:
        await jobs.enqueue(db, service.DELETE_FILES, {"private": gone})
    await db.execute(delete(Request).where(Request.email == address.strip().lower()))
