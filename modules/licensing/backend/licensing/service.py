"""licensing's beats, files, licenses on offer and agreements
(`dev plans/contracts/licensing.md`, decision 0118). `sales` sells them.

**A beat** is published through the kernel's lifecycle once it has its tagged
preview and its makers' shares. What the admin calls its state is read from
the lifecycle's columns and `sold_exclusive_at` (`state_of`): one published
before and hidden now is `withdrawn`.

**Its files** go straight from the browser to the bucket. The preview is a
file of its own in the public half; the WAV, the stems and the MP3 are only
ever in the private half. The format is in the key, so a ticket for one can
never land as another.

**Tiers and templates** are versioned: a save makes the next version and
leaves the last as it was, for what it sold. One version of a key is active.
A template with a mark left for the lawyer can't be made active, and a tier
whose template isn't active sells nothing.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from media import public as media
from payments import public as payments
from sqlalchemy import delete, exists, func, or_, select, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import (
    Problem,
    audit,
    clock,
    jobs,
    lifecycle,
    search,
    setup,
    storage,
    taxonomy,
    uploads,
)
from kernel import settings as module_settings
from licensing import options, terms
from licensing.models import (
    FORMATS,
    MAX_BYTES,
    MAX_SLUG,
    PREVIEW,
    File,
    License,
    Price,
    Sale,
    Split,
    Template,
    Tier,
    Work,
)
from licensing.schemas import Settings

log = logging.getLogger(__name__)

MODULE = "licensing"
CONTENT_TYPE = "licensing.work"
ADD = "licensing.work.add"
MANAGE = "licensing.work.manage"
MANAGE_TIERS = "licensing.tier.manage"
GENRE = "licensing_genre"
MOOD = "licensing_mood"
AGREEMENT_JOB = "licensing.agreement"
REFUND_JOB = "licensing.refund"
DELETE_FILES = "licensing.delete_files"
ADMIN_WORKS = "/admin/licensing/beats"
ADMIN_AGREEMENTS = "/admin/licensing/agreements"
ADMIN_REQUESTS = "/admin/licensing/requests"
PER_PAGE = 24
ADMIN_PER_PAGE = 50
#: Paths under the store's own that a beat's slug can't take.
RESERVED = frozenset({"thanks", "files"})
MAX_PREVIEW_BYTES = 50 * 1024**2

#: Each format as the bucket keeps it: its type, and how such a file starts.
TYPES = {
    PREVIEW: "audio/mpeg",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "stems": "application/zip",
}
_KEY = re.compile(r"licensing/([0-9a-f-]{36})/(preview|wav|stems|mp3)/[0-9a-f]{32}")


# --- small things --------------------------------------------------------------------------


def invalid(field: str, message: str, code: str = "kernel.invalid_request") -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def uuid_of(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise invalid(field, "That isn't an id.") from None


def when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def cursor_of(at: datetime, ident: uuid.UUID) -> str:
    return f"{at.isoformat()}~{ident}"


def after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, mark, ident = cursor.partition("~")
    try:
        found = datetime.fromisoformat(at) if mark else None
        if found is None or found.utcoffset() is None:
            raise ValueError
        return found, uuid.UUID(ident)
    except ValueError:
        raise invalid("cursor", "That isn't a page's cursor.") from None


def like(words: str) -> str:
    escaped = words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


#: Stripe takes these whole, with no hundredths (docs.stripe.com/currencies). UGX
#: and ISK have none either, but it still takes those in hundredths.
WHOLE_CURRENCIES = frozenset(
    [
        "bif",
        "clp",
        "djf",
        "gnf",
        "jpy",
        "kmf",
        "krw",
        "mga",
        "pyg",
        "rwf",
        "vnd",
        "vuv",
        "xaf",
        "xof",
        "xpf",
    ]
)


def money(amount: int, currency: str) -> str:
    """An amount as an agreement says it: $49.99, 49.99 EUR, or 4,999 JPY."""
    if currency.lower() in WHOLE_CURRENCIES:
        return f"{amount:,} {currency.upper()}"
    whole = f"{amount / 100:,.2f}"
    return f"${whole}" if currency.lower() == "usd" else f"{whole} {currency.upper()}"


def short(words: str, most: int) -> str:
    """`words` in at most `most` characters, for a mail's subject, which holds 255."""
    return words if len(words) <= most else words[: most - 1].rstrip() + "…"


def changed(what: str) -> Problem:
    return Problem(
        "licensing.changed", 409, f"Someone saved this {what} since you opened it. Open it again."
    )


def _owner(work_id: uuid.UUID) -> str:
    return f"{CONTENT_TYPE}:{work_id}"


async def settings(db: AsyncSession) -> Settings:
    found = await module_settings.for_module(db, MODULE)
    return found if isinstance(found, Settings) else Settings()


# --- a beat's parts, read for many at once ---------------------------------------------------


@dataclass(frozen=True)
class Parts:
    """What a beat is shown and sold with, besides its own row."""

    files: dict[str, File]
    splits: list[Split]
    prices: dict[str, int]
    genre: taxonomy.Term | None
    moods: list[taxonomy.Term]
    cover: media.Picture | None


async def parts_of(db: AsyncSession, works: Sequence[Work]) -> dict[uuid.UUID, Parts]:
    ids = [work.id for work in works]
    if not ids:
        return {}
    files: dict[uuid.UUID, dict[str, File]] = {each: {} for each in ids}
    for file in await db.scalars(select(File).where(File.work_id.in_(ids))):
        files[file.work_id][file.format] = file
    splits: dict[uuid.UUID, list[Split]] = {each: [] for each in ids}
    for split in await db.scalars(
        select(Split).where(Split.work_id.in_(ids)).order_by(Split.work_id, Split.position)
    ):
        splits[split.work_id].append(split)
    prices: dict[uuid.UUID, dict[str, int]] = {each: {} for each in ids}
    for price in await db.scalars(select(Price).where(Price.work_id.in_(ids))):
        prices[price.work_id][price.tier_key] = price.amount
    terms_held = await taxonomy.terms_for(db, CONTENT_TYPE, ids)
    covers = await media.pictures(db, [work.cover_id for work in works if work.cover_id])
    return {
        work.id: Parts(
            files[work.id],
            splits[work.id],
            prices[work.id],
            next((t for t in terms_held[work.id] if t.vocabulary == GENRE), None),
            [t for t in terms_held[work.id] if t.vocabulary == MOOD],
            covers.get(work.cover_id) if work.cover_id else None,
        )
        for work in works
    }


# --- what's on offer -------------------------------------------------------------------------


@dataclass(frozen=True)
class Shelf:
    """What every beat is sold under now."""

    tiers: list[Tier]
    #: The active, finished template of each key.
    templates: dict[str, Template]
    currency: str
    #: The seller agreements name: empty when there's none, or none they can print.
    seller: str
    #: Whether payments is connected and open to buyers.
    open: bool
    #: Whether it's connected but shut, so staff may place a test order.
    tests: bool


async def _seller(db: AsyncSession) -> tuple[str, str]:
    """Payments' seller name, and what in it an agreement can't print."""
    name = (await payments.seller(db)).name.strip()
    return name, terms.undrawable(name) or ("" if terms.one_line(name) else "a line break")


async def shelf(db: AsyncSession) -> Shelf:
    tiers = list(
        await db.scalars(select(Tier).where(Tier.active).order_by(Tier.position, Tier.key))
    )
    templates = {
        each.key: each
        for each in await db.scalars(select(Template).where(Template.active))
        if not terms.unfinished(each.body)
    }
    seller, unprintable = await _seller(db)
    if unprintable:
        log.warning("licensing: agreements can't print payments' seller name, so nothing sells")
        seller = ""
    connected, open_ = await payments.connected(db), await payments.is_open(db)
    return Shelf(
        tiers,
        templates,
        await payments.currency(db),
        seller,
        open=connected and open_,
        tests=connected and not open_,
    )


async def store(db: AsyncSession) -> dict[str, Any]:
    """What staff need to know before a beat can sell: what's in the way, and
    the licenses each beat is sold under."""
    on = await shelf(db)
    seller, unprintable = await _seller(db)
    return {
        "path": options.base(),
        "connected": await payments.connected(db),
        "open": await payments.is_open(db),
        "currency": on.currency,
        "seller": seller,
        "unprintable": unprintable,
        "unfinished": sorted({each.template_key for each in on.tiers} - set(on.templates)),
        "tiers": [
            {
                "key": each.key,
                "name": each.name,
                "price": each.price,
                "per_work": each.per_work,
                "exclusive": each.exclusive,
                "files": list(each.files),
            }
            for each in on.tiers
        ],
    }


def price_of(tier: Tier, parts: Parts) -> int | None:
    """What a beat asks for a license: its own price, or the tier's. A tier each
    beat prices has none until the beat does, and never less than the tier's."""
    own = parts.prices.get(tier.key)
    if tier.per_work:
        return None if own is None else max(own, tier.price)
    return tier.price if own is None else own


def is_held(work: Work) -> bool:
    return work.held_until is not None and work.held_until > clock.now()


def for_sale(work: Work) -> bool:
    return work.status == lifecycle.PUBLISHED and work.sold_exclusive_at is None


def can_sell(work: Work, parts: Parts, tier: Tier, on: Shelf) -> bool:
    """Whether `tier` of this beat can be sold now. Whether payments is open is
    asked apart (`Shelf.open`): staff may place a test order while it's closed,
    and `payments.start` is what refuses anyone else."""
    return (
        for_sale(work)
        and not is_held(work)
        and price_of(tier, parts) is not None
        and tier.template_key in on.templates
        and bool(on.seller)
        and bool(parts.splits)
        and all(each in parts.files for each in tier.files)
    )


def _offers(work: Work, parts: Parts, on: Shelf) -> list[dict[str, Any]]:
    offers = []
    for tier in on.tiers:
        sells = can_sell(work, parts, tier, on)
        offers.append(
            {
                "key": tier.key,
                "name": tier.name,
                "price": price_of(tier, parts),
                "files": list(tier.files),
                "exclusive": tier.exclusive,
                "available": on.open and sells,
                "testable": on.tests and sells,
            }
        )
    return offers


# --- the public's beats ----------------------------------------------------------------------


def path_of(slug: str) -> str:
    """A beat's page: under `/beats`, or where the site's code has the store."""
    return f"{options.base()}/{slug}"


def tempo(work: Work) -> str:
    """ "92 BPM, A minor", leaving out what it hasn't got."""
    parts = [f"{work.bpm} BPM" if work.bpm else "", work.key or ""]
    return ", ".join(each for each in parts if each)


def _picture(picture: media.Picture | None) -> dict[str, Any] | None:
    if picture is None:
        return None
    return {
        "url": picture.url,
        "srcset": picture.srcset,
        "width": picture.width,
        "height": picture.height,
        "alt": picture.alt,
    }


def _term(term: taxonomy.Term | None) -> dict[str, str] | None:
    return None if term is None else {"slug": term.slug, "label": term.label}


def _preview(parts: Parts) -> str | None:
    file = parts.files.get(PREVIEW)
    if file is None:
        return None
    try:
        return storage.public_url(file.storage_key)
    except storage.StorageNotConfigured:
        return None


def _beat(work: Work, parts: Parts, on: Shelf) -> dict[str, Any]:
    return {
        "slug": work.slug,
        "title": work.title,
        "bpm": work.bpm,
        "key": work.key,
        "genre": _term(parts.genre),
        "moods": [_term(each) for each in parts.moods],
        "producers": [split.name for split in parts.splits],
        "cover": _picture(parts.cover),
        "preview": _preview(parts),
        "currency": on.currency,
        "held": is_held(work),
        "tiers": _offers(work, parts, on),
    }


def _live() -> tuple[Any, ...]:
    return (lifecycle.visible(Work), Work.sold_exclusive_at.is_(None))


async def live(db: AsyncSession, slug: str, *, lock: str | None = None) -> Work:
    """The beat for sale at `slug`, or 404. `lock` is `share` (a lease) or
    `update` (an exclusive), held to the caller's commit."""
    statement = select(Work).where(Work.slug == slug, *_live())
    if lock is not None:
        statement = statement.with_for_update(read=lock == "share").execution_options(
            populate_existing=True
        )
    found = await db.scalar(statement)
    if found is None:
        raise Problem("licensing.work_not_found", 404, "There's no beat for sale at that address.")
    return found


async def shown(db: AsyncSession, works: Sequence[Work]) -> list[dict[str, Any]]:
    """Beats for sale as the public sees them."""
    parts, on = await parts_of(db, works), await shelf(db)
    return [_beat(work, parts[work.id], on) for work in works]


async def beat(db: AsyncSession, slug: str) -> dict[str, Any]:
    return (await shown(db, [await live(db, slug)]))[0]


async def beats(
    db: AsyncSession,
    *,
    genre: str | None,
    mood: str | None,
    key: str | None,
    bpm_min: int | None,
    bpm_max: int | None,
    cursor: str | None,
) -> dict[str, Any]:
    """The beats for sale, newest first."""
    query = select(Work).where(*_live())
    if genre is not None:
        query = query.where(Work.id.in_(taxonomy.tagged(CONTENT_TYPE, GENRE, genre)))
    if mood is not None:
        query = query.where(Work.id.in_(taxonomy.tagged(CONTENT_TYPE, MOOD, mood)))
    if key is not None:
        query = query.where(func.lower(Work.key) == key.strip().lower())
    if bpm_min is not None:
        query = query.where(Work.bpm >= bpm_min)
    if bpm_max is not None:
        query = query.where(Work.bpm <= bpm_max)
    if cursor:
        at, ident = after(cursor)
        query = query.where(
            or_(Work.published_at < at, (Work.published_at == at) & (Work.id > ident))
        )
    rows = list(
        await db.scalars(query.order_by(Work.published_at.desc(), Work.id).limit(PER_PAGE + 1))
    )
    page = rows[:PER_PAGE]
    last = page[-1] if len(rows) > PER_PAGE else None
    return {
        "items": await shown(db, page),
        "next_cursor": (
            cursor_of(last.published_at, last.id) if last and last.published_at else None
        ),
    }


async def filters(db: AsyncSession) -> dict[str, Any]:
    """What the beats for sale can be found by: only what one of them has, so no
    choice comes back empty. A key is given once, as the first beat has it."""
    rows = (
        await db.execute(
            select(Work.id, Work.key, Work.bpm).where(*_live()).order_by(Work.published_at, Work.id)
        )
    ).all()
    keys: dict[str, str] = {}
    for row in rows:
        if row.key:
            keys.setdefault(row.key.lower(), row.key)
    tempos = [row.bpm for row in rows if row.bpm]
    held = await taxonomy.terms_for(db, CONTENT_TYPE, [row.id for row in rows])
    terms_found = {term.id: term for each in held.values() for term in each}
    ordered = sorted(terms_found.values(), key=lambda term: (term.position, term.slug))
    return {
        "genres": [_term(term) for term in ordered if term.vocabulary == GENRE],
        "moods": [_term(term) for term in ordered if term.vocabulary == MOOD],
        "keys": [keys[each] for each in sorted(keys)],
        "bpm_min": min(tempos, default=None),
        "bpm_max": max(tempos, default=None),
    }


async def live_beats(db: AsyncSession) -> list[dict[str, Any]]:
    """Every beat for sale, newest first: its address, title and last change,
    for a sitemap and a site's own pages."""
    rows = await db.scalars(
        select(Work).where(*_live()).order_by(Work.published_at.desc(), Work.id)
    )
    return [
        {
            "slug": work.slug,
            "title": work.title,
            "path": path_of(work.slug),
            "updated_at": work.updated_at,
        }
        for work in rows
    ]


async def documents(db: AsyncSession, works: Sequence[Work]) -> list[search.Document]:
    """Each beat as site search finds it: its title, tempo and key, genre, moods and makers."""
    parts = await parts_of(db, works)
    return [
        search.Document(
            CONTENT_TYPE,
            work.id,
            work.title,
            " ".join(
                each
                for each in (
                    tempo(work),
                    *(term.label for term in (parts[work.id].genre,) if term is not None),
                    *(term.label for term in parts[work.id].moods),
                    *(split.name for split in parts[work.id].splits),
                )
                if each
            ),
            path_of(work.slug),
        )
        for work in works
    ]


# --- beats, the admin's ----------------------------------------------------------------------


def state_of(work: Work) -> str:
    if work.sold_exclusive_at is not None:
        return "sold_exclusive"
    if work.status == lifecycle.PUBLISHED:
        return "for_sale"
    if work.status == lifecycle.SCHEDULED:
        return "scheduled"
    return "draft" if work.published_at is None else "withdrawn"


def _missing(parts: Parts) -> list[str]:
    return [
        name
        for name, there in (("preview", PREVIEW in parts.files), ("splits", bool(parts.splits)))
        if not there
    ]


async def get(db: AsyncSession, work_id: uuid.UUID, *, lock: bool = False) -> Work:
    statement = select(Work).where(Work.id == work_id)
    if lock:
        statement = statement.with_for_update()
    found = await db.scalar(statement.execution_options(populate_existing=True))
    if found is None:
        raise Problem("licensing.work_not_found", 404, "There's no such beat.")
    return found


async def admin_views(db: AsyncSession, works: Sequence[Work]) -> list[dict[str, Any]]:
    parts, on = await parts_of(db, works), await shelf(db)
    counted = await db.execute(
        select(License.work_id, func.count())
        .where(License.work_id.in_([work.id for work in works]), License.status == "active")
        .group_by(License.work_id)
    )
    sold: dict[uuid.UUID, int] = {row[0]: row[1] for row in counted}
    return [
        {
            "id": str(work.id),
            "version": work.version,
            "slug": work.slug,
            "title": work.title,
            "bpm": work.bpm,
            "key": work.key,
            "genre": _term(parts[work.id].genre),
            "moods": [_term(each) for each in parts[work.id].moods],
            "cover_id": str(work.cover_id) if work.cover_id else None,
            "cover": _picture(parts[work.id].cover),
            "preview": _preview(parts[work.id]),
            "splits": [
                {"name": split.name, "share": split.share} for split in parts[work.id].splits
            ],
            "prices": parts[work.id].prices,
            "files": [
                {
                    "format": name,
                    "filename": parts[work.id].files[name].filename,
                    "bytes": parts[work.id].files[name].bytes,
                    "added_at": when(parts[work.id].files[name].created_at),
                }
                for name in (PREVIEW, *FORMATS)
                if name in parts[work.id].files
            ],
            "tiers": _offers(work, parts[work.id], on),
            "currency": on.currency,
            "state": state_of(work),
            "publish_at": when(work.publish_at),
            "held_until": when(work.held_until) if is_held(work) else None,
            "missing": _missing(parts[work.id]),
            "sold": sold.get(work.id, 0),
            "updated_at": when(work.updated_at),
        }
        for work in works
    ]


async def admin_view(db: AsyncSession, work: Work) -> dict[str, Any]:
    await db.flush()
    return (await admin_views(db, [work]))[0]


async def admin_list(
    db: AsyncSession, *, q: str | None, cursor: str | None, owner_id: uuid.UUID | None
) -> dict[str, Any]:
    """Every beat, newest edit first; only `owner_id`'s when it's given."""
    query = select(Work)
    if owner_id is not None:
        query = query.where(Work.owner_id == owner_id)
    if q and q.strip():
        query = query.where(Work.title.ilike(like(q.strip()), escape="\\"))
    if cursor:
        at, ident = after(cursor)
        query = query.where(or_(Work.updated_at < at, (Work.updated_at == at) & (Work.id > ident)))
    rows = list(
        await db.scalars(query.order_by(Work.updated_at.desc(), Work.id).limit(ADMIN_PER_PAGE + 1))
    )
    page = rows[:ADMIN_PER_PAGE]
    return {
        "items": await admin_views(db, page) if page else [],
        "next_cursor": (
            cursor_of(page[-1].updated_at, page[-1].id) if len(rows) > ADMIN_PER_PAGE else None
        ),
    }


def _slug_for(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return words[: MAX_SLUG - 5].strip("-") or "beat"


async def _free_slug(db: AsyncSession, title: str) -> str:
    wanted = _slug_for(title)
    taken = set(await db.scalars(select(Work.slug).where(Work.slug.startswith(wanted))))
    taken |= RESERVED
    found, number = wanted, 2
    while found in taken:
        found, number = f"{wanted}-{number}", number + 1
    return found


def _slug_taken(slug: str) -> Problem:
    return Problem(
        "licensing.slug_taken",
        409,
        f"{slug} is taken: choose another address.",
        errors={"slug": ["That address is taken."]},
    )


def _title(sent: str) -> str:
    title = sent.strip()
    if not title:
        raise invalid("title", "A beat needs a title.")
    printable("title", title)
    return title


def printable(field: str, value: str) -> None:
    """422 unless an agreement can print `value`: on one line, in letters its font
    has, and never as a heading."""
    if not terms.one_line(value):
        raise invalid(field, "Keep it on one line.")
    # A template may put a space after it, so `##` alone would start one too.
    if f"{value.strip()} ".startswith(terms.HEADING):
        raise invalid(field, "Start it with something other than ##.")
    missing = terms.undrawable(value)
    if missing:
        raise invalid(field, f"The agreement can't print {missing}. Write it another way.")


async def _set_parts(db: AsyncSession, work: Work, fields: Mapping[str, Any]) -> None:
    """The splits, prices and terms sent; what isn't sent stays."""
    splits = fields.get("splits")
    if splits is not None:
        if splits and sum(each["share"] for each in splits) != 100:
            raise invalid("splits", "The shares have to add up to 100.")
        for each in splits:
            printable("splits", each["name"])
        await db.execute(delete(Split).where(Split.work_id == work.id))
        db.add_all(
            Split(work_id=work.id, position=position, name=each["name"], share=each["share"])
            for position, each in enumerate(splits)
        )
    prices = fields.get("prices")
    if prices is not None:
        tiers = {tier.key: tier for tier in await db.scalars(select(Tier).where(Tier.active))}
        for key, amount in prices.items():
            if key not in tiers:
                raise invalid("prices", f"There's no license called {key}.")
            if tiers[key].per_work and amount < tiers[key].price:
                least = money(tiers[key].price, await payments.currency(db))
                raise invalid("prices", f"{tiers[key].name} starts at {least}.")
        await db.execute(delete(Price).where(Price.work_id == work.id))
        db.add_all(
            Price(work_id=work.id, tier_key=key, amount=amount) for key, amount in prices.items()
        )
    if "genre" in fields:
        genre = fields["genre"]
        await taxonomy.tag(db, CONTENT_TYPE, work.id, GENRE, [genre] if genre else [])
    if fields.get("moods") is not None:
        await taxonomy.tag(db, CONTENT_TYPE, work.id, MOOD, fields["moods"])


async def _place_cover(db: AsyncSession, work: Work) -> None:
    keep = [work.cover_id] if work.cover_id else []
    await media.release(db, owner=_owner(work.id), keep=keep)
    for image in keep:
        await media.use(
            db,
            image,
            owner=_owner(work.id),
            label=work.title,
            link=f"{ADMIN_WORKS}/{work.id}",
        )


async def _cover(db: AsyncSession, sent: str | None) -> uuid.UUID | None:
    if sent is None:
        return None
    image = uuid_of(sent, "cover")
    if await media.picture(db, image) is None:
        raise invalid("cover", "The library has no such image.")
    return image


async def _save(db: AsyncSession, work: Work) -> None:
    """Flushed, a slug taken meanwhile as a 409."""
    slug = work.slug
    if slug in RESERVED:
        raise _slug_taken(slug)
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as error:
        if "uq_licensing_work_slug" in str(error.orig):
            raise _slug_taken(slug) from None
        raise


async def create(db: AsyncSession, fields: Mapping[str, Any], *, by: uuid.UUID) -> Work:
    """A draft, its maker's own."""
    title = _title(fields["title"])
    now = clock.now()
    work = Work(
        id=uuid.uuid4(),
        version=1,
        slug=fields.get("slug") or await _free_slug(db, title),
        title=title,
        bpm=fields.get("bpm"),
        key=fields.get("key") or None,
        cover_id=await _cover(db, fields.get("cover")),
        owner_id=by,
        created_at=now,
        updated_at=now,
    )
    if work.slug in RESERVED:
        raise _slug_taken(work.slug)
    try:
        async with db.begin_nested():
            db.add(work)
            await db.flush()
    except IntegrityError as error:
        if "uq_licensing_work_slug" in str(error.orig):
            raise _slug_taken(fields.get("slug") or title) from None
        raise
    await _set_parts(db, work, fields)
    await _place_cover(db, work)
    audit.record(db, "licensing.work.created", actor=by, target=(CONTENT_TYPE, work.id))
    return work


async def change(
    db: AsyncSession, work: Work, version: int, fields: Mapping[str, Any], *, by: uuid.UUID
) -> Work:
    """The fields sent, on a beat the caller locked. What's sold keeps its terms."""
    if version != work.version:
        raise changed("beat")
    # Looked up before anything changes: a query sends what has changed, and an
    # address already taken has to fail in `_save`, which says so.
    cover = await _cover(db, fields.get("cover"))
    if fields.get("title") is not None:
        work.title = _title(fields["title"])
    if fields.get("slug") is not None:
        work.slug = fields["slug"]
    if "bpm" in fields:
        work.bpm = fields["bpm"]
    if "key" in fields:
        work.key = fields["key"] or None
    if "cover" in fields:
        work.cover_id = cover
    if fields.get("splits") == [] and work.status != lifecycle.DRAFT:
        raise invalid("splits", "A beat for sale names who made it.")
    work.version += 1
    work.updated_at = clock.now()
    await _save(db, work)
    await _set_parts(db, work, fields)
    await _place_cover(db, work)
    if for_sale(work):
        await search.index(db, (await documents(db, [work]))[0])
    audit.record(
        db,
        "licensing.work.changed",
        actor=by,
        target=(CONTENT_TYPE, work.id),
        details={"fields": sorted(fields)},
    )
    return work


def _at(words: str) -> datetime:
    try:
        at = datetime.fromisoformat(words)
    except ValueError:
        at = None
    if at is None or at.utcoffset() is None:
        raise invalid("at", "A time with its zone, such as 2026-12-01T09:00:00+00:00.")
    return at


async def publish(db: AsyncSession, work: Work, at: str | None, *, by: uuid.UUID) -> None:
    """For sale now, or at `at`."""
    if work.sold_exclusive_at is not None:
        raise Problem(
            "licensing.sold_exclusive", 409, "Its exclusive license is sold, so it can't be sold."
        )
    missing = _missing((await parts_of(db, [work]))[work.id])
    if missing:
        raise Problem(
            "licensing.not_ready",
            409,
            "A beat needs its tagged preview and its makers' shares before it's published.",
            extra={"missing": missing},
        )
    if at is None:
        await lifecycle.publish(db, work)
    else:
        await lifecycle.schedule(db, work, _at(at))
    what = "published" if at is None else "scheduled"
    audit.record(db, f"licensing.work.{what}", actor=by, target=(CONTENT_TYPE, work.id))


async def withdraw(db: AsyncSession, work: Work, *, by: uuid.UUID | None) -> None:
    """Off sale. A checkout already begun is still honoured."""
    await lifecycle.unpublish(db, work)
    audit.record(db, "licensing.work.withdrawn", actor=by, target=(CONTENT_TYPE, work.id))


async def remove(db: AsyncSession, work: Work, *, by: uuid.UUID) -> None:
    """Gone with its files; 409 `licensing.in_use` once anyone began buying it."""
    in_use = Problem(
        "licensing.in_use", 409, "Licenses name this beat, so it stays: withdraw it instead."
    )
    if await db.scalar(select(exists().where(Sale.work_id == work.id))):
        raise in_use
    work_id = work.id
    files = list(await db.scalars(select(File).where(File.work_id == work_id)))
    await db.delete(work)
    await db.flush()
    await taxonomy.untag_all(db, CONTENT_TYPE, work_id)
    await media.release(db, owner=_owner(work_id))
    await search.remove(db, CONTENT_TYPE, work_id)
    await drop(db, files)
    audit.record(db, "licensing.work.deleted", actor=by, target=(CONTENT_TYPE, work_id))


# --- files -------------------------------------------------------------------------------------


async def drop(db: AsyncSession, files: Iterable[File]) -> None:
    """The files' objects deleted from their buckets, once the caller commits."""
    found = [(each.format == PREVIEW, each.storage_key) for each in files]
    if found:
        await jobs.enqueue(
            db,
            DELETE_FILES,
            {
                "private": [key for public, key in found if not public],
                "public": [key for public, key in found if public],
            },
        )


def looks_like(name: str, start: bytes) -> bool:
    """Whether a file's first bytes are its format's."""
    if name == "wav":
        return start[:4] in (b"RIFF", b"RF64") and start[8:12] == b"WAVE"
    if name == "stems":
        return start[:4] == b"PK\x03\x04"
    return start[:3] == b"ID3" or (len(start) > 1 and start[0] == 0xFF and start[1] & 0xE0 == 0xE0)


async def begin_upload(
    db: AsyncSession, work: Work, *, name: str, filename: str, size: int, by: uuid.UUID
) -> uploads.Ticket:
    return await uploads.begin(
        db,
        module=MODULE,
        key=f"licensing/{work.id}/{name}/{uuid.uuid4().hex}",
        content_type=TYPES[name],
        size=size,
        max_bytes=MAX_PREVIEW_BYTES if name == PREVIEW else MAX_BYTES,
        public=name == PREVIEW,
        filename=clean_filename(filename),
        by=by,
        parts=True,
    )


def clean_filename(name: str | None) -> str:
    found = re.split(r"[\\/]", name or "")[-1]
    return "".join(each for each in found if each.isprintable()).strip()[:150] or "file"


async def add_file(
    db: AsyncSession, work: Work, upload_id: str, name: str, *, by: uuid.UUID
) -> None:
    """The upload kept as the beat's file of its format, in place of the last
    one: whoever holds a license downloads the new one from then on."""
    ticket = uuid_of(upload_id, "upload_id")
    # Asked before it lands: a file finished for something else would be nobody's.
    key = await uploads.key_of(db, ticket, module=MODULE, by=by)
    matched = _KEY.fullmatch(key) if key else None
    if key and (matched is None or (matched[1], matched[2]) != (str(work.id), name)):
        raise Problem("kernel.upload_mismatch", 422, "That upload was for something else.")
    landed = await uploads.finish(
        db,
        ticket,
        module=MODULE,
        by=by,
        looks_like=lambda start: looks_like(name, start),
    )
    old = await db.scalar(select(File).where(File.work_id == work.id, File.format == name))
    if old is not None:
        await drop(db, [old])
        await db.delete(old)
        await db.flush()
    db.add(
        File(
            id=uuid.uuid4(),
            work_id=work.id,
            format=name,
            storage_key=landed.key,
            filename=clean_filename(landed.filename),
            content_type=landed.content_type,
            bytes=landed.size,
            created_at=clock.now(),
        )
    )
    work.version += 1
    work.updated_at = clock.now()
    await db.flush()
    audit.record(
        db,
        "licensing.file.added",
        actor=by,
        target=(CONTENT_TYPE, work.id),
        details={"format": name},
    )


# --- tiers -------------------------------------------------------------------------------------


def tier_view(tier: Tier) -> dict[str, Any]:
    return {
        "key": tier.key,
        "version": tier.version,
        "name": tier.name,
        "price": tier.price,
        "per_work": tier.per_work,
        "files": list(tier.files),
        "exclusive": tier.exclusive,
        "buyer_share": tier.buyer_share,
        "template": tier.template_key,
        "position": tier.position,
        "active": tier.active,
    }


async def tiers(db: AsyncSession) -> dict[str, Any]:
    """Each license's newest version, one taken off sale too."""
    newest = select(Tier.key, func.max(Tier.version)).group_by(Tier.key)
    rows = await db.scalars(select(Tier).where(tuple_(Tier.key, Tier.version).in_(newest)))
    found = sorted(rows, key=lambda tier: (not tier.active, tier.position, tier.key))
    return {"items": [tier_view(each) for each in found]}


async def _lock_versions(db: AsyncSession, kind: str, key: str) -> None:
    """One save of a key's versions at a time, a first version's too."""
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"licensing.{kind}:{key}", 0)))
    )


async def save_tier(
    db: AsyncSession, key: str, version: int, fields: Mapping[str, Any], *, by: uuid.UUID
) -> Tier:
    """The license's next version, on sale from now; the last one stays for what it sold."""
    await _lock_versions(db, "tier", key)
    newest = await db.scalar(select(func.max(Tier.version)).where(Tier.key == key))
    if version != (newest or 0):
        raise changed("license")
    printable("name", fields["name"])
    if not await db.scalar(select(exists().where(Template.key == fields["template"]))):
        raise invalid("template", "There's no such agreement.")
    await db.execute(update(Tier).where(Tier.key == key, Tier.active).values(active=False))
    tier = Tier(
        id=uuid.uuid4(),
        key=key,
        version=version + 1,
        name=fields["name"],
        price=fields["price"],
        per_work=fields["per_work"],
        files=[each for each in FORMATS if each in fields["files"]],
        exclusive=fields["exclusive"],
        buyer_share=fields["buyer_share"],
        template_key=fields["template"],
        position=fields["position"],
        active=True,
        created_by=by,
        created_at=clock.now(),
    )
    db.add(tier)
    await db.flush()
    audit.record(
        db,
        "licensing.tier.saved",
        actor=by,
        target=("licensing.tier", tier.id),
        details={"key": key, "version": tier.version},
    )
    return tier


async def retire_tier(db: AsyncSession, key: str, *, by: uuid.UUID) -> None:
    """Off sale for every beat. What it sold stands."""
    await _lock_versions(db, "tier", key)
    tier = await db.scalar(select(Tier).where(Tier.key == key, Tier.active))
    if tier is None:
        raise Problem("licensing.tier_not_found", 404, "There's no such license on sale.")
    tier.active = False
    audit.record(db, "licensing.tier.retired", actor=by, target=("licensing.tier", tier.id))


# --- agreements --------------------------------------------------------------------------------


def template_view(template: Template) -> dict[str, Any]:
    return {
        "key": template.key,
        "version": template.version,
        "body": template.body,
        "active": template.active,
        "unfinished": terms.unfinished(template.body),
        "created_at": when(template.created_at),
    }


async def templates(db: AsyncSession) -> dict[str, Any]:
    """The active and the newest version of each agreement, and the fields one may name."""
    newest = select(Template.key, func.max(Template.version)).group_by(Template.key)
    rows = await db.scalars(
        select(Template)
        .where(or_(Template.active, tuple_(Template.key, Template.version).in_(newest)))
        .order_by(Template.key, Template.version.desc())
    )
    return {
        "items": [template_view(each) for each in rows],
        "fields": [{"name": name, "what": what} for name, what in terms.FIELDS.items()],
    }


async def save_template(
    db: AsyncSession, key: str, version: int, body: str, *, by: uuid.UUID
) -> Template:
    """The agreement's next version, not in use until it's made active."""
    await _lock_versions(db, "template", key)
    newest = await db.scalar(select(func.max(Template.version)).where(Template.key == key))
    if version != (newest or 0):
        raise changed("agreement")
    try:
        terms.check(body)
    except terms.TemplateProblem as problem:
        raise invalid("body", str(problem), "licensing.bad_template") from None
    missing = terms.undrawable(body)
    if missing:
        raise invalid("body", f"The PDF's font can't print {missing}.", "licensing.bad_template")
    template = Template(
        id=uuid.uuid4(),
        key=key,
        version=version + 1,
        body=body,
        active=False,
        created_by=by,
        created_at=clock.now(),
    )
    db.add(template)
    await db.flush()
    audit.record(
        db,
        "licensing.template.saved",
        actor=by,
        target=("licensing.template", template.id),
        details={"key": key, "version": template.version},
    )
    return template


async def activate_template(db: AsyncSession, key: str, version: int, *, by: uuid.UUID) -> Template:
    """What every sale from now uses; 409 `licensing.unfinished` while a lawyer
    still has words to write in it."""
    await _lock_versions(db, "template", key)
    template = await db.scalar(
        select(Template).where(Template.key == key, Template.version == version)
    )
    if template is None:
        raise Problem("licensing.template_not_found", 404, "There's no such agreement.")
    if terms.unfinished(template.body):
        raise Problem(
            "licensing.unfinished",
            409,
            "A lawyer still has words to write in this agreement: every [LAWYER: …] has to go first.",
        )
    if not template.active:
        await db.execute(
            update(Template).where(Template.key == key, Template.active).values(active=False)
        )
        template.active = True
        await db.flush()
        audit.record(
            db,
            "licensing.template.activated",
            actor=by,
            target=("licensing.template", template.id),
            details={"key": key, "version": version},
        )
    return template


# --- the Dashboard's setup steps ---------------------------------------------------------------


async def _agreements_in_use(db: AsyncSession) -> bool:
    on = await shelf(db)
    return bool(on.tiers) and all(each.template_key in on.templates for each in on.tiers)


async def _has_live_beat(db: AsyncSession) -> bool:
    return bool(await db.scalar(select(exists().where(*_live()))))


USE_AGREEMENTS = setup.Step(
    "licensing.agreements",
    "Put your license agreements in use",
    "No beat sells until a lawyer's words are in every agreement its licenses use.",
    ADMIN_AGREEMENTS,
    MANAGE_TIERS,
    done=_agreements_in_use,
)
SELL_BEAT = setup.Step(
    "licensing.beat",
    "Put a beat on sale",
    "It needs a tagged preview and each maker's share.",
    ADMIN_WORKS,
    MANAGE,
    done=_has_live_beat,
)
