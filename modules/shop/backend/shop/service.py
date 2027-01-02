"""shop's work (`dev plans/contracts/marketplace.md` §2 B, decision 0087).

**Products.** A product is a draft until it's published (hook 1); its
category and tags are the kernel's terms (hook 2), its pictures media's, each
placed as a use; what it's about is another module's thing (hook 11). Each
variant has a price, its stock (null: no limit) and `held`, how much open
checkouts hold. A variant that doesn't ship sells one at a time. What a
variant delivers must be a thing of a module that hears `shop.order.paid`
(`events.listeners`), so shop imports none of them. A variant sold in an
order kept can't be taken off its product, and a product an order names
can't be deleted: unpublish it, or set the stock to 0. Every save keeps the
version before it, and a delete goes to the trash (hook 15, `shop.revisions`):
`kernel.revisions` is told in each one's own transaction, once it holds the
product's row.

**The cart** lives in the browser. `quote` prices it from the rows as they
are now; `checkout` does the same, then in one transaction holds the stock
(each variant's row updated only while there's enough, so of two checkouts
for a painting's last one, the second waits for the first's row and finds it
held: 409 `shop.sold_out`), makes the order, and starts payments' checkout.
Whatever `payments.start` refuses with rolls all of it back: no order is
kept and nothing stays held.

**payments' events**, each heard at least once and in any order: completed
makes the order paid with Stripe's amounts and buyer, takes its stock, mails
the receipt, tells staff and emits `shop.order.paid`; expired gives the hold
back; a full refund makes it refunded, gives back the stock of what hadn't
shipped and emits `shop.order.refunded`. Each locks the order and does
nothing it finds done; a refund heard before its payment settles the payment
first.
"""

from __future__ import annotations

import csv
import hashlib
import io
import logging
import re
import secrets
import unicodedata
import uuid
from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from media import public as media
from payments import public as payments
from sqlalchemy import delete, exists, func, literal, or_, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from kernel import (
    Problem,
    attention,
    audit,
    clock,
    email,
    events,
    lifecycle,
    markdown,
    notifications,
    refs,
    revisions,
    search,
    setup,
    taxonomy,
)
from shop.events import OrderHeld, OrderPaid, OrderRefunded
from shop.models import (
    MAX_QUANTITY,
    MAX_SLUG,
    MAX_STOCK,
    Order,
    OrderKey,
    OrderLine,
    Product,
    ProductImage,
    Rate,
    Variant,
)
from shop.options import base
from shop.schemas import MAX_RATES_A_COUNTRY

log = logging.getLogger(__name__)

CONTENT_TYPE = "shop.product"
ORDER_TYPE = "shop.order"
CATEGORY = "shop_category"
TAG = "shop_tag"
MANAGE_PRODUCTS = "shop.product.manage"
MANAGE_ORDERS = "shop.order.manage"
PAID_EVENT = "shop.order.paid"
#: A checkout's purpose, as payments keeps it: `shop.order:<order id>`.
PURPOSE_PREFIX = f"{ORDER_TYPE}:"
PER_PAGE = 40
ADMIN_PER_PAGE = 50
#: How many categories one read of the kernel's terms takes.
_TERMS_A_READ = 500
#: The most orders an export holds.
MAX_EXPORT = 5000
#: How long a checkout waits for another's hold on the same variant before it
#: answers 503 `shop.busy`: the other is with Stripe, a second or two.
LOCK_WAIT = "8s"
SLUG_CONSTRAINT = "uq_shop_product_slug"
#: An order line's key to its variant: RESTRICT, so a variant an order names stays.
LINE_VARIANT = "fk_shop_order_line_variant_id_shop_variant"
#: shop's advisory lock on the rates: a save holds it from its delete to its commit.
RATES_LOCK = {"class": 84712087, "id": 1}
#: Postgres' "lock not available": a lock wait ran out.
LOCK_NOT_AVAILABLE = "55P03"
_COUNTRY = re.compile(r"[A-Z]{2}")
_DIGITS = re.compile(r"\d{1,9}")

ADMIN_PRODUCTS = "/admin/shop/products"
ADMIN_ORDERS = "/admin/shop/orders"


def _invalid(field: str, code: str, message: str) -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, TypeError):
        raise _invalid(field, "kernel.invalid_request", "That isn't an id.") from None


def path_of(slug: str) -> str:
    """A product's page on the site."""
    return f"{base()}/product/{slug}"


def owner(product_id: uuid.UUID) -> str:
    """A product as the owner of the pictures it places (`media.public.use`)."""
    return f"{CONTENT_TYPE}:{product_id}"


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _not_found() -> Problem:
    return Problem("shop.product_not_found", 404, "There's no such product.")


# --- slugs -----------------------------------------------------------------------------------


def slug_for(words: str) -> str:
    """The slug a title spells: "Don't stop" is `dont-stop` (blog's and portfolio's)."""
    folded = unicodedata.normalize("NFKD", words.replace("'", "").replace(chr(0x2019), ""))
    found: list[str] = []
    word = ""
    for each in folded.lower():
        if unicodedata.combining(each):
            continue
        if each.isascii() and each.isalnum():
            word += each
        elif word:
            found.append(word)
            word = ""
    if word:
        found.append(word)
    return "-".join(found)[:MAX_SLUG].strip("-")


async def unique_slug(db: AsyncSession, wanted: str) -> str:
    """`wanted`, or `wanted-2`, `wanted-3` and on, the first no other product has."""
    wanted = wanted or "product"
    slug, number = wanted, 2
    while await db.scalar(select(Product.id).where(Product.slug == slug)) is not None:
        suffix = f"-{number}"
        slug = f"{wanted[: MAX_SLUG - len(suffix)].rstrip('-')}{suffix}"
        number += 1
    return slug


def _taken(slug: str) -> Problem:
    said = f"Another product is at {path_of(slug)}."
    return Problem(
        "shop.slug_taken", 409, f"{said} Choose another address.", errors={"slug": [said]}
    )


async def taken_by(db: AsyncSession, slug: str, product_id: uuid.UUID | None) -> uuid.UUID | None:
    """The other product at `slug`, if there is one."""
    found: uuid.UUID | None = await db.scalar(
        select(Product.id).where(Product.slug == slug, Product.id != product_id)
    )
    return found


async def _free(db: AsyncSession, slug: str, product_id: uuid.UUID | None) -> None:
    if await taken_by(db, slug, product_id) is not None:
        raise _taken(slug)


async def _flushed(db: AsyncSession, slug: str) -> None:
    """Flushes; a slug another product took meanwhile is 409, any other failure goes up."""
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as error:
        if SLUG_CONSTRAINT in str(error.orig):
            raise _taken(slug) from None
        raise


# --- pictures, terms and things --------------------------------------------------------------


def picture_of(picture: media.Picture | None) -> dict[str, Any] | None:
    if picture is None:
        return None
    return {
        "id": str(picture.id),
        "url": picture.url,
        "srcset": picture.srcset,
        "width": picture.width,
        "height": picture.height,
        "alt": picture.alt,
    }


async def image_ids(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    found: dict[uuid.UUID, list[uuid.UUID]] = {each: [] for each in ids}
    if not ids:
        return found
    rows = await db.execute(
        select(ProductImage.product_id, ProductImage.image_id)
        .where(ProductImage.product_id.in_(ids))
        .order_by(ProductImage.position)
    )
    for product_id, image_id in rows:
        found[product_id].append(image_id)
    return found


async def _pictures(
    db: AsyncSession, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    """Each product's pictures in order, those the library still has."""
    held = await image_ids(db, ids)
    shown = await media.pictures(db, [image for images in held.values() for image in images])
    return {
        product: [
            picture for image in images if (picture := picture_of(shown.get(image))) is not None
        ]
        for product, images in held.items()
    }


async def _check_images(db: AsyncSession, sent: Sequence[str]) -> list[uuid.UUID]:
    ids = list(dict.fromkeys(_uuid(each, "images") for each in sent))
    found = await media.pictures(db, ids)
    if len(found) != len(ids):
        raise _invalid("images", "shop.no_such_image", "The library has no such image.")
    return ids


async def place_images(db: AsyncSession, product: Product, images: Sequence[uuid.UUID]) -> None:
    await db.execute(delete(ProductImage).where(ProductImage.product_id == product.id))
    for position, image in enumerate(images):
        db.add(ProductImage(product_id=product.id, image_id=image, position=position))
    await db.flush()
    await media.release(db, owner=owner(product.id), keep=images)
    for image in images:
        await media.use(
            db,
            image,
            owner=owner(product.id),
            label=product.title,
            link=f"{ADMIN_PRODUCTS}/{product.id}",
        )


def _term(term: taxonomy.Term) -> dict[str, str]:
    return {"slug": term.slug, "label": term.label}


async def terms_of(
    db: AsyncSession, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, tuple[dict[str, str] | None, list[dict[str, str]]]]:
    """Each product's category and tags."""
    held = await taxonomy.terms_for(db, CONTENT_TYPE, ids)
    found: dict[uuid.UUID, tuple[dict[str, str] | None, list[dict[str, str]]]] = {}
    for each in ids:
        terms = held.get(each, [])
        category = next((_term(t) for t in terms if t.vocabulary == CATEGORY), None)
        found[each] = (category, [_term(t) for t in terms if t.vocabulary == TAG])
    return found


def _tags(sent: Iterable[str]) -> list[str]:
    found = list(dict.fromkeys(sent))
    for each in found:
        if taxonomy.SLUG.fullmatch(each) is None:
            raise _invalid("tags", "kernel.invalid_request", f"{each!r} isn't a tag's slug.")
    return found


async def _file(
    db: AsyncSession, product_id: uuid.UUID, category: str | None, tags: list[str]
) -> None:
    await taxonomy.tag(db, CONTENT_TYPE, product_id, CATEGORY, [category] if category else [])
    await taxonomy.tag(db, CONTENT_TYPE, product_id, TAG, tags)


def _thing(ref: refs.Ref, kind: str) -> dict[str, Any]:
    return {
        "type": kind,
        "id": str(ref.id),
        "title": ref.title,
        "line": ref.line,
        "image": ref.image,
        "path": ref.path if ref.live else None,
    }


async def things_found(
    db: AsyncSession, wanted: Iterable[tuple[str, uuid.UUID]], *, pin: bool = False
) -> dict[tuple[str, uuid.UUID], refs.Ref]:
    """The things among `wanted` there are, by (type, id); a type no module on gives finds none.
    `pin` for a save storing them: a delete of one waits for it, then sees the use (decision 0092).
    """
    by_type: dict[str, list[uuid.UUID]] = {}
    for kind, ident in wanted:
        by_type.setdefault(kind, []).append(ident)
    found: dict[tuple[str, uuid.UUID], refs.Ref] = {}
    for kind, ids in by_type.items():
        try:
            answered = await refs.find(db, kind, ids, pin=pin)
        except refs.UnknownType:
            continue
        found.update({(kind, ident): ref for ident, ref in answered.items()})
    return found


async def _check_about(
    db: AsyncSession, sent: dict[str, str] | None
) -> tuple[str, uuid.UUID] | None:
    if sent is None:
        return None
    wanted = (sent["type"], _uuid(sent["id"], "about"))
    if wanted not in await things_found(db, [wanted], pin=True):
        raise _invalid("about", "shop.no_such_thing", "There's no such thing to be about.")
    return wanted


async def delivering_types(db: AsyncSession) -> dict[str, str]:
    """The types a variant may deliver, by type: their labels. Those of the
    modules on that hear `shop.order.paid`, so a paid order reaches them."""
    hearing = set(events.listeners(PAID_EVENT))
    return {
        kind: label
        for kind, label in (await refs.types(db)).items()
        if kind.partition(".")[0] in hearing
    }


async def _check_delivers(db: AsyncSession, variants: Sequence[dict[str, Any]]) -> None:
    offered = await delivering_types(db)
    wanted: list[tuple[str, uuid.UUID]] = []
    for each in variants:
        for thing in each.get("delivers") or []:
            if thing["type"] not in offered:
                raise _invalid(
                    "variants",
                    "shop.cant_deliver",
                    f"Nothing on this site delivers {thing['type']} when an order is paid.",
                )
            wanted.append((thing["type"], _uuid(thing["id"], "variants")))
    found = await things_found(db, wanted, pin=True)
    if any(each not in found for each in wanted):
        raise _invalid("variants", "shop.cant_deliver", "A thing it delivers is gone.")


# --- variants --------------------------------------------------------------------------------


def available(variant: Variant, own: int = 0) -> int | None:
    """How many can be bought now; None for no limit. A variant that doesn't
    ship sells one at a time. `own` is what the asker's own open checkout holds
    of it, theirs to buy again."""
    left = None if variant.stock is None else max(variant.stock - max(variant.held - own, 0), 0)
    if not variant.ships:
        return 1 if left is None else min(left, 1)
    return left


async def variants_of(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[Variant]]:
    found: dict[uuid.UUID, list[Variant]] = {each: [] for each in ids}
    if not ids:
        return found
    rows = await db.scalars(
        select(Variant)
        .where(Variant.product_id.in_(ids))
        .order_by(Variant.product_id, Variant.position)
        .execution_options(populate_existing=True)
    )
    for row in rows:
        found[row.product_id].append(row)
    return found


async def sold_variants(db: AsyncSession, variant_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """The variants an order kept names."""
    wanted = set(variant_ids)
    if not wanted:
        return set()
    rows = await db.scalars(
        select(OrderLine.variant_id).where(OrderLine.variant_id.in_(wanted)).distinct()
    )
    return {each for each in rows if each is not None}


def _delivers_kept(sent: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    kept: list[dict[str, str]] = []
    for thing in sent:
        entry = {"type": thing["type"], "id": str(_uuid(thing["id"], "variants"))}
        if entry not in kept:
            kept.append(entry)
    return kept


def _variant_sold() -> Problem:
    return Problem(
        "shop.variant_sold",
        409,
        "Orders name that variant, so it stays: set its stock to 0 instead.",
        errors={"variants": ["Orders name that variant: set its stock to 0 instead."]},
    )


async def locked_variants(db: AsyncSession, product_id: uuid.UUID) -> list[Variant]:
    """The product's variants read again and locked, in id order as every lock on
    variants is taken: a save sees the holds as they are, and waits for a
    checkout still writing a line that names one (the line's key holds it)."""
    rows = await db.scalars(
        select(Variant)
        .where(Variant.product_id == product_id)
        .order_by(Variant.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return sorted(rows, key=lambda each: each.position)


async def _hold_unlimited(db: AsyncSession, variant: Variant) -> None:
    """A variant with no limit given one, its row locked: the checkouts under way
    that bought it with none hold what they buy, as if it had had the limit when
    they started, so the limit counts them and can't sell one twice (CodeRabbit
    on #219). A checkout writing its line after this reads the limit again."""
    lines = list(
        await db.scalars(
            select(OrderLine)
            .join(Order, Order.id == OrderLine.order_id)
            .where(
                OrderLine.variant_id == variant.id,
                OrderLine.held.is_(False),
                Order.status == "pending",
            )
            .with_for_update(of=OrderLine)
        )
    )
    for line in lines:
        line.held = True
    variant.held += sum(line.quantity for line in lines)


async def _set_variants(
    db: AsyncSession,
    product: Product,
    sent: Sequence[dict[str, Any]],
    *,
    new: bool,
    again: AbstractSet[uuid.UUID] = frozenset(),
) -> list[str]:
    """The product's variants made `sent`, in its order; answers what changed.
    `again` are the ids of those taken off since that a version brings back, each
    made again with the id it had (`shop.revisions`)."""
    await _check_delivers(db, sent)
    existing = {} if new else {v.id: v for v in await locked_variants(db, product.id)}
    keep: set[uuid.UUID] = set()
    changed: list[str] = []
    for position, each in enumerate(sent):
        fields = {
            "label": each["label"].strip(),
            "price": each["price"],
            "stock": each.get("stock"),
            "preorder": each.get("preorder", False),
            "ships": each.get("ships", True),
            "delivers": _delivers_kept(each.get("delivers") or []),
            "position": position,
        }
        if not fields["label"]:
            raise _invalid("variants", "kernel.invalid_request", "A variant needs a label.")
        ident = _uuid(each["id"], "variants") if each.get("id") else None
        if ident is not None and ident not in existing and ident not in again:
            raise _invalid(
                "variants", "kernel.invalid_request", "That variant isn't this product's."
            )
        row = existing.get(ident) if ident is not None else None
        if row is None:
            db.add(Variant(id=ident or uuid.uuid4(), product_id=product.id, held=0, **fields))
            changed.append("variants")
            continue
        if ident in keep:
            raise _invalid("variants", "kernel.invalid_request", "A variant is sent twice.")
        keep.add(row.id)
        if row.stock is None and fields["stock"] is not None:
            await _hold_unlimited(db, row)
        if fields["stock"] is not None and fields["stock"] < row.held:
            raise _invalid(
                "variants",
                "shop.stock_held",
                f"{row.held} of {row.label} are held by checkouts in progress: "
                f"its stock can't go below {row.held} until they end.",
            )
        for name, value in fields.items():
            if getattr(row, name) != value:
                setattr(row, name, value)
                changed.append("variants")
    dropped = [row for ident, row in existing.items() if ident not in keep]
    if dropped:
        if await sold_variants(db, [row.id for row in dropped]):
            raise _variant_sold()
        try:
            async with db.begin_nested():
                for row in dropped:
                    await db.delete(row)
                await db.flush()
        except IntegrityError as error:
            if LINE_VARIANT in str(error.orig):
                raise _variant_sold() from None
            raise
        changed.append("variants")
    await db.flush()
    return changed


# --- products, the admin's -------------------------------------------------------------------


async def get(db: AsyncSession, product_id: uuid.UUID, *, lock: bool = False) -> Product:
    statement = select(Product).where(Product.id == product_id)
    if lock:
        statement = statement.with_for_update()
    found = await db.scalar(statement.execution_options(populate_existing=True))
    if found is None:
        raise _not_found()
    return found


async def _sold_products(db: AsyncSession, ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    rows = await db.scalars(
        select(Variant.product_id)
        .join(OrderLine, OrderLine.variant_id == Variant.id)
        .where(Variant.product_id.in_(ids))
        .distinct()
    )
    return set(rows)


async def create(db: AsyncSession, fields: dict[str, Any], *, by: uuid.UUID) -> Product:
    """A draft from the fields sent; its slug, left out, made from its title."""
    title: str = fields["title"].strip()
    if not title:
        raise _invalid("title", "kernel.invalid_request", "A product needs a title.")
    if fields.get("slug"):
        slug = fields["slug"]
        await _free(db, slug, None)
    else:
        slug = await unique_slug(db, slug_for(title))
    images = await _check_images(db, fields.get("images") or [])
    about = await _check_about(db, fields.get("about"))
    tags = _tags(fields.get("tags") or [])
    now = clock.now()
    description = fields.get("description") or ""
    product = Product(
        id=uuid.uuid4(),
        version=1,
        slug=slug,
        title=title,
        line=(fields.get("line") or "").strip(),
        description_md=description,
        description_html=markdown.render(description) if description.strip() else "",
        about_type=about[0] if about else None,
        about_id=about[1] if about else None,
        created_at=now,
        updated_at=now,
    )
    db.add(product)
    await _flushed(db, slug)
    await _set_variants(db, product, fields["variants"], new=True)
    await _file(db, product.id, fields.get("category"), tags)
    await place_images(db, product, images)
    await revisions.keep(db, CONTENT_TYPE, product.id, by=by)
    audit.record(db, "shop.product.created", actor=by, target=(CONTENT_TYPE, product.id))
    return product


async def change(
    db: AsyncSession,
    product_id: uuid.UUID,
    version: int,
    fields: dict[str, Any],
    *,
    by: uuid.UUID,
    again: AbstractSet[uuid.UUID] = frozenset(),
) -> Product:
    """Saves the fields sent; 409 `shop.changed` on a stale `version`, with the
    product now. `again` is `_set_variants`'."""
    product = await get(db, product_id, lock=True)
    if version != product.version:
        raise Problem(
            "shop.changed",
            409,
            "Someone saved this product since you opened it. Here is how it reads now.",
            extra={"product": await admin_view(db, product)},
        )
    await revisions.before(db, CONTENT_TYPE, product.id)
    changed: list[str] = []
    old_title = product.title
    if fields.get("title") is not None:
        title = fields["title"].strip()
        if not title:
            raise _invalid("title", "kernel.invalid_request", "A product needs a title.")
        if title != product.title:
            product.title, changed = title, [*changed, "title"]
    if fields.get("slug") is not None and fields["slug"] != product.slug:
        await _free(db, fields["slug"], product.id)
        product.slug, changed = fields["slug"], [*changed, "slug"]
        # Now, so a slug taken meanwhile is 409 before a later read's autoflush (CodeRabbit).
        await _flushed(db, product.slug)
    if fields.get("line") is not None and fields["line"].strip() != product.line:
        product.line, changed = fields["line"].strip(), [*changed, "line"]
    if fields.get("description") is not None and fields["description"] != product.description_md:
        product.description_md = fields["description"]
        product.description_html = (
            markdown.render(fields["description"]) if fields["description"].strip() else ""
        )
        changed.append("description")
    if "about" in fields:
        about = await _check_about(db, fields["about"])
        kept = (product.about_type, product.about_id) if product.about_id else None
        if about != kept:
            product.about_type = about[0] if about else None
            product.about_id = about[1] if about else None
            changed.append("about")
    if "category" in fields or fields.get("tags") is not None:
        category, tags = (await terms_of(db, [product.id]))[product.id]
        wanted_category = (
            fields["category"] if "category" in fields else (category["slug"] if category else None)
        )
        wanted_tags = (
            _tags(fields["tags"])
            if fields.get("tags") is not None
            else [tag["slug"] for tag in tags]
        )
        await _file(db, product.id, wanted_category, wanted_tags)
        changed.append("terms")
    if fields.get("variants") is not None:
        changed += await _set_variants(db, product, fields["variants"], new=False, again=again)
    images = None
    if fields.get("images") is not None:
        images = await _check_images(db, fields["images"])
        changed.append("images")
    product.version += 1
    product.updated_at = clock.now()
    await _flushed(db, product.slug)
    if images is not None or product.title != old_title:
        if images is None:
            images = (await image_ids(db, [product.id]))[product.id]
        await place_images(db, product, images)
    if product.status == lifecycle.PUBLISHED:
        await search.index(db, await document(db, product))
    await revisions.keep(db, CONTENT_TYPE, product.id, by=by)
    audit.record(
        db,
        "shop.product.changed",
        actor=by,
        target=(CONTENT_TYPE, product.id),
        details={"fields": sorted(set(changed))},
    )
    return product


def _at(words: str) -> datetime:
    try:
        at = datetime.fromisoformat(words)
    except ValueError:
        at = None
    if at is None or at.utcoffset() is None:
        raise _invalid(
            "at",
            "kernel.invalid_request",
            "A time with its zone, such as 2026-12-01T09:00:00+00:00.",
        )
    return at


async def publish(
    db: AsyncSession, product_id: uuid.UUID, at: str | None, *, by: uuid.UUID
) -> Product:
    """Live now, or at `at` (the kernel's `publish_due` shows it within a minute)."""
    product = await get(db, product_id, lock=True)
    if at is None:
        await lifecycle.publish(db, product)
        audit.record(db, "shop.product.published", actor=by, target=(CONTENT_TYPE, product.id))
    else:
        when = _at(at)
        await lifecycle.schedule(db, product, when)
        audit.record(
            db,
            "shop.product.scheduled",
            actor=by,
            target=(CONTENT_TYPE, product.id),
            details={"at": when.isoformat()},
        )
    return product


async def unpublish(db: AsyncSession, product_id: uuid.UUID, *, by: uuid.UUID) -> Product:
    product = await get(db, product_id, lock=True)
    await lifecycle.unpublish(db, product)
    audit.record(db, "shop.product.unpublished", actor=by, target=(CONTENT_TYPE, product.id))
    return product


def _in_use() -> Problem:
    return Problem(
        "shop.in_use",
        409,
        "Orders name this product, so it stays in their history: unpublish it instead.",
    )


async def remove(db: AsyncSession, product_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """Off the site and into the trash for 30 days, with its terms and its search
    document; 409 `shop.in_use` while an order names it. Its pictures stay placed
    until it's let go (`shop.revisions`), so they're there if it comes back."""
    product = await get(db, product_id, lock=True)
    if await _sold_products(db, [product.id]):
        raise _in_use()
    slug = product.slug
    try:
        async with db.begin_nested():
            await revisions.trash(db, CONTENT_TYPE, product_id, by=by)
            await db.delete(product)
            await db.flush()
    except IntegrityError as error:
        # A checkout naming it committed after the check above: the key held it.
        if LINE_VARIANT in str(error.orig):
            raise _in_use() from None
        raise
    await taxonomy.untag_all(db, CONTENT_TYPE, product_id)
    await search.remove(db, CONTENT_TYPE, product_id)
    audit.record(
        db,
        "shop.product.deleted",
        actor=by,
        target=(CONTENT_TYPE, product_id),
        details={"slug": slug},
    )


async def _variant_views(db: AsyncSession, variants: Sequence[Variant]) -> list[dict[str, Any]]:
    wanted = [(thing["type"], uuid.UUID(thing["id"])) for row in variants for thing in row.delivers]
    found = await things_found(db, wanted)
    sold = await sold_variants(db, [row.id for row in variants])
    shown: list[dict[str, Any]] = []
    for row in variants:
        things = []
        for thing in row.delivers:
            key = (thing["type"], uuid.UUID(thing["id"]))
            ref = found.get(key)
            things.append(
                _thing(ref, thing["type"])
                if ref is not None
                else {
                    "type": thing["type"],
                    "id": thing["id"],
                    "title": "Gone",
                    "line": "",
                    "image": None,
                    "path": None,
                }
            )
        shown.append(
            {
                "id": str(row.id),
                "label": row.label,
                "price": row.price,
                "stock": row.stock,
                "held": row.held,
                "preorder": row.preorder,
                "ships": row.ships,
                "delivers": things,
                "sold": row.id in sold,
            }
        )
    return shown


async def _abouts(db: AsyncSession, products: Sequence[Product]) -> dict[uuid.UUID, dict[str, Any]]:
    wanted = {
        product.id: (product.about_type, product.about_id)
        for product in products
        if product.about_type is not None and product.about_id is not None
    }
    found = await things_found(db, wanted.values())
    return {
        product_id: _thing(found[key], key[0]) for product_id, key in wanted.items() if key in found
    }


async def admin_view(db: AsyncSession, product: Product) -> dict[str, Any]:
    category, tags = (await terms_of(db, [product.id]))[product.id]
    variants = (await variants_of(db, [product.id]))[product.id]
    return {
        "id": str(product.id),
        "version": product.version,
        "title": product.title,
        "slug": product.slug,
        "line": product.line,
        "description": product.description_md,
        "status": product.status,
        "publish_at": _when(product.publish_at),
        "published_at": _when(product.published_at),
        "category": category,
        "tags": tags,
        "pictures": (await _pictures(db, [product.id]))[product.id],
        "about": (await _abouts(db, [product])).get(product.id),
        "variants": await _variant_views(db, variants),
        "path": path_of(product.slug),
        "sold": bool(await _sold_products(db, [product.id])),
        "created_at": product.created_at.isoformat(),
        "updated_at": product.updated_at.isoformat(),
    }


def _like(words: str) -> str:
    escaped = words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _cursor_of(at: datetime, ident: uuid.UUID) -> str:
    return f"{at.isoformat()}~{ident}"


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, mark, ident = cursor.partition("~")
    try:
        when = datetime.fromisoformat(at) if mark else None
        if when is None or when.utcoffset() is None:
            raise ValueError
        return when, uuid.UUID(ident)
    except ValueError:
        raise _invalid("cursor", "kernel.invalid_request", "That isn't a page's cursor.") from None


def _total_available(variants: Sequence[Variant]) -> int | None:
    if any(row.stock is None for row in variants):
        return None
    return sum(max((row.stock or 0) - row.held, 0) for row in variants)


def _total_stock(variants: Sequence[Variant]) -> int | None:
    if any(row.stock is None for row in variants):
        return None
    return sum(row.stock or 0 for row in variants)


def handled_by(variants: Sequence[Variant]) -> list[str]:
    """Who sees a product to its buyer: shop when a variant ships (or nothing
    else does), then each module whose things its variants deliver, in order."""
    found: list[str] = []
    if any(row.ships for row in variants) or not any(row.delivers for row in variants):
        found.append("shop")
    for row in variants:
        for thing in row.delivers:
            module = str(thing["type"]).partition(".")[0]
            if module not in found:
                found.append(module)
    return found


async def admin_list(
    db: AsyncSession, *, q: str | None, category: str | None, cursor: str | None, limit: int
) -> dict[str, Any]:
    """Every product, newest edit first, matching `q` in the title, of one category."""
    statement = select(Product)
    if q:
        statement = statement.where(Product.title.ilike(_like(q), escape="\\"))
    if category:
        statement = statement.where(
            Product.id.in_(taxonomy.tagged(CONTENT_TYPE, CATEGORY, category))
        )
    if cursor:
        at, ident = _after(cursor)
        statement = statement.where(
            or_(Product.updated_at < at, (Product.updated_at == at) & (Product.id < ident))
        )
    rows = list(
        await db.scalars(
            statement.order_by(Product.updated_at.desc(), Product.id.desc()).limit(limit + 1)
        )
    )
    page = rows[:limit]
    ids = [row.id for row in page]
    variants = await variants_of(db, ids)
    terms = await terms_of(db, ids)
    pictures = await _pictures(db, ids)
    items = [
        {
            "id": str(row.id),
            "title": row.title,
            "slug": row.slug,
            "status": row.status,
            "publish_at": _when(row.publish_at),
            "published_at": _when(row.published_at),
            "price": min((v.price for v in variants[row.id]), default=0),
            "available": _total_available(variants[row.id]),
            "stock": _total_stock(variants[row.id]),
            "variants": len(variants[row.id]),
            "ships": any(v.ships for v in variants[row.id]),
            "preorder": any(v.preorder for v in variants[row.id]),
            "handled_by": handled_by(variants[row.id]),
            "category": terms[row.id][0],
            "picture": next(iter(pictures[row.id]), None),
            "path": path_of(row.slug),
            "updated_at": row.updated_at.isoformat(),
        }
        for row in page
    ]
    more = len(rows) > limit
    return {
        "items": items,
        "next_cursor": _cursor_of(page[-1].updated_at, page[-1].id) if more and page else None,
    }


async def thing_types(db: AsyncSession, wanted: str) -> list[dict[str, str]]:
    """The types the editor may pick: anything for `about`, a deliverer's for `delivers`."""
    found = await delivering_types(db) if wanted == "delivers" else await refs.types(db)
    return [{"type": kind, "label": label} for kind, label in found.items()]


async def pick(
    db: AsyncSession, kind: str, q: str | None, cursor: str | None, limit: int
) -> dict[str, Any]:
    try:
        page = await refs.pick(db, kind, q, cursor=cursor, limit=limit)
    except refs.UnknownType:
        raise _invalid(
            "type", "shop.no_such_type", "No module that's on gives that type."
        ) from None
    except ValueError:
        raise _invalid("cursor", "kernel.invalid_request", "That isn't a page's cursor.") from None
    return {
        "items": [
            {
                "type": kind,
                "id": str(ref.id),
                "title": ref.title,
                "line": ref.line,
                "image": ref.image,
                "live": ref.live,
            }
            for ref in page["items"]
        ],
        "next_cursor": page["next_cursor"],
    }


# --- products, the public's ------------------------------------------------------------------


async def status(db: AsyncSession) -> dict[str, Any]:
    open_ = await payments.connected(db) and await payments.is_open(db)
    return {"open": open_, "currency": await payments.currency(db), "path": base()}


async def live(db: AsyncSession, slug: str) -> Product | None:
    return await db.scalar(select(Product).where(Product.slug == slug, lifecycle.visible(Product)))


async def cards(
    db: AsyncSession,
    products: Sequence[Product],
    variants: dict[uuid.UUID, list[Variant]] | None = None,
) -> list[dict[str, Any]]:
    ids = [row.id for row in products]
    if variants is None:
        variants = await variants_of(db, ids)
    terms = await terms_of(db, ids)
    pictures = await _pictures(db, ids)
    money = await payments.currency(db)
    shown = []
    for row in products:
        each = variants[row.id]
        sold_out = all(available(v) == 0 for v in each)
        price = min((v.price for v in each), default=0)
        shown.append(
            {
                "id": str(row.id),
                "slug": row.slug,
                "title": row.title,
                "line": row.line,
                "path": path_of(row.slug),
                "price": price,
                # Some variant costs more: a card says "From" (SP12).
                "price_varies": any(v.price > price for v in each),
                "currency": money,
                "picture": next(iter(pictures[row.id]), None),
                "category": terms[row.id][0],
                "tags": terms[row.id][1],
                "sold_out": sold_out,
                "preorder": any(v.preorder for v in each),
                "updated_at": row.updated_at.isoformat(),
            }
        )
    return shown


async def shown(db: AsyncSession, product: Product) -> dict[str, Any]:
    """A live product as its page draws it."""
    read = await variants_of(db, [product.id])
    # The card's and the variants' sold out from one read of the rows (CodeRabbit).
    (card,) = await cards(db, [product], read)
    variants = read[product.id]
    return {
        **card,
        "description_html": product.description_html,
        "pictures": (await _pictures(db, [product.id]))[product.id],
        "variants": [
            {
                "id": str(row.id),
                "label": row.label,
                "price": row.price,
                "available": available(row),
                "preorder": row.preorder,
                "ships": row.ships,
                "sold_out": available(row) == 0,
            }
            for row in variants
        ],
        "about": (await _abouts(db, [product])).get(product.id),
    }


def _about_filter(about: str) -> tuple[str, uuid.UUID]:
    kind, mark, ident = about.rpartition(":")
    try:
        if not mark or not kind:
            raise ValueError
        return kind, uuid.UUID(ident)
    except ValueError:
        raise _invalid("about", "kernel.invalid_request", "About is <type>:<id>.") from None


async def newest(
    db: AsyncSession,
    *,
    category: str | None = None,
    about: str | None = None,
    cursor: str | None = None,
    limit: int = PER_PAGE,
) -> tuple[list[Product], bool]:
    """Live products, newest published first: a page, and whether there's more."""
    statement = select(Product).where(lifecycle.visible(Product))
    if category:
        statement = statement.where(
            Product.id.in_(taxonomy.tagged(CONTENT_TYPE, CATEGORY, category))
        )
    if about:
        kind, ident = _about_filter(about)
        statement = statement.where(Product.about_type == kind, Product.about_id == ident)
    if cursor:
        at, ident = _after(cursor)
        statement = statement.where(
            or_(Product.published_at < at, (Product.published_at == at) & (Product.id < ident))
        )
    rows = list(
        await db.scalars(
            statement.order_by(Product.published_at.desc(), Product.id.desc()).limit(limit + 1)
        )
    )
    return rows[:limit], len(rows) > limit


async def live_products(db: AsyncSession, *, category: str | None = None) -> list[dict[str, Any]]:
    """Every live product's card, newest published first, its `updated_at` a
    `datetime`: for a site's own server copy and sitemap (SP10)."""
    statement = select(Product).where(lifecycle.visible(Product))
    if category:
        statement = statement.where(
            Product.id.in_(taxonomy.tagged(CONTENT_TYPE, CATEGORY, category))
        )
    rows = list(
        await db.scalars(statement.order_by(Product.published_at.desc(), Product.id.desc()))
    )
    changed = {str(row.id): row.updated_at for row in rows}
    return [{**card, "updated_at": changed[card["id"]]} for card in await cards(db, rows)]


async def live_categories(db: AsyncSession) -> list[dict[str, str]]:
    """The categories with a live product, in the order staff set (SP11)."""
    found = taxonomy.vocabulary(CATEGORY)
    if found is None:
        return []
    ids = list(await db.scalars(select(Product.id).where(lifecycle.visible(Product))))
    held = {category["slug"] for category, _ in (await terms_of(db, ids)).values() if category}
    out: list[dict[str, str]] = []
    cursor: str | None = None
    while True:
        listed = await taxonomy.listed(db, found, cursor=cursor, limit=_TERMS_A_READ)
        out.extend(
            {"slug": term["slug"], "label": term["label"]}
            for term in listed["items"]
            if term["slug"] in held
        )
        cursor = listed["next_cursor"]
        if cursor is None:
            return out


async def page_of(
    db: AsyncSession, *, category: str | None, about: str | None, cursor: str | None
) -> dict[str, Any]:
    rows, more = await newest(db, category=category, about=about, cursor=cursor)
    last = rows[-1] if rows else None
    return {
        "items": await cards(db, rows),
        "next_cursor": (
            _cursor_of(last.published_at, last.id)
            if more and last is not None and last.published_at is not None
            else None
        ),
    }


async def document(db: AsyncSession, product: Product) -> search.Document:
    category, tags = (await terms_of(db, [product.id]))[product.id]
    words = [
        product.line,
        markdown.plain(product.description_md) if product.description_md else "",
        category["label"] if category else "",
        *(tag["label"] for tag in tags),
    ]
    return search.Document(
        CONTENT_TYPE,
        product.id,
        product.title,
        " ".join(each for each in words if each),
        path_of(product.slug),
    )


# --- the cart --------------------------------------------------------------------------------


@dataclass
class _CartLine:
    variant_id: uuid.UUID
    quantity: int
    variant: Variant | None
    product: Product | None
    #: What the buyer's own open checkout holds of it (`replaces`).
    own: int = 0

    @property
    def gone(self) -> bool:
        return self.variant is None or self.product is None

    @property
    def available(self) -> int | None:
        return None if self.variant is None else available(self.variant, self.own)

    @property
    def held(self) -> int:
        """What other people's open checkouts hold of it now: back if they don't pay."""
        if self.variant is None or self.variant.stock is None:
            return 0
        return max(self.variant.held - self.own, 0)

    @property
    def short(self) -> bool:
        left = self.available
        return not self.gone and left is not None and self.quantity > left


def _merged(lines: Sequence[dict[str, Any]]) -> list[tuple[uuid.UUID, int]]:
    """The cart's lines, a variant sent twice counted once, at most 10 of each."""
    found: dict[uuid.UUID, int] = {}
    for line in lines:
        ident = _uuid(line["variant_id"], "lines")
        found[ident] = min(found.get(ident, 0) + line["quantity"], MAX_QUANTITY)
    return list(found.items())


async def _cart(
    db: AsyncSession, lines: Sequence[dict[str, Any]], replaces: str | None = None
) -> list[_CartLine]:
    """The cart's variants as they are now. With `replaces`, what the buyer's own
    pending order holds of each, read in the same statement as what every
    checkout holds, so the two are of one moment (CodeRabbit on #274)."""
    wanted = _merged(lines)
    own: ColumnElement[Any] = literal(0)
    if replaces:
        own = (
            select(func.coalesce(func.sum(OrderLine.quantity), 0))
            .join(Order, Order.id == OrderLine.order_id)
            .where(
                OrderLine.variant_id == Variant.id,
                OrderLine.held.is_(True),
                Order.view_hash == _key_hash(replaces),
                Order.status == "pending",
            )
            .correlate(Variant)
            .scalar_subquery()
        )
    rows = await db.execute(
        select(Variant, Product, own)
        .join(Product, Product.id == Variant.product_id)
        .where(Variant.id.in_([ident for ident, _ in wanted]), lifecycle.visible(Product))
        .execution_options(populate_existing=True)
    )
    found = {variant.id: (variant, product, int(mine)) for variant, product, mine in rows}
    cart = []
    for ident, quantity in wanted:
        variant, product, held = found.get(ident, (None, None, 0))
        cart.append(_CartLine(ident, quantity, variant, product, own=held))
    return cart


async def _pending_order_id(db: AsyncSession, key: str | None) -> uuid.UUID | None:
    """The pending order whose key the browser kept (`replaces`), or None."""
    if not key:
        return None
    found: uuid.UUID | None = await db.scalar(
        select(Order.id).where(Order.view_hash == _key_hash(key), Order.status == "pending")
    )
    return found


async def end_checkout(db: AsyncSession, key: str | None) -> bool:
    """The buyer's pending order, by the key the browser kept, ended: Stripe's
    page first (`payments.end`), then its stock back and the order `expired`,
    in the caller's transaction. False, changing nothing, for any other key or
    state, or while Stripe won't end it (paid meanwhile): its hold stays."""
    order_id = await _pending_order_id(db, key)
    if order_id is None:
        return False
    order = await _locked(db, order_id)
    if order is None or order.status != "pending":
        return False
    if not await payments.end(db, str(order.checkout_id)):
        return False
    await _lapse(db, order)
    return True


@dataclass(frozen=True)
class _Shipping:
    rates: list[Rate]
    countries: list[str]
    ask: bool
    chosen: list[Rate]


async def _shipping(db: AsyncSession, country: str | None) -> _Shipping:
    rates = list(await db.scalars(select(Rate).order_by(Rate.position, Rate.label)))
    regions = {frozenset(rate.countries) for rate in rates}
    countries = sorted({each for rate in rates for each in rate.countries})
    ask = len(regions) > 1
    if country is not None:
        chosen = [rate for rate in rates if country in rate.countries]
    else:
        chosen = [] if ask else rates
    return _Shipping(rates, countries, ask, chosen)


def _rate(rate: Rate) -> dict[str, Any]:
    return {
        "id": str(rate.id),
        "label": rate.label,
        "amount": rate.amount,
        "countries": list(rate.countries),
        "min_days": rate.min_days,
        "max_days": rate.max_days,
    }


async def quote(
    db: AsyncSession,
    lines: Sequence[dict[str, Any]],
    country: str | None,
    replaces: str | None = None,
) -> dict[str, Any]:
    """The cart at today's prices and stock; what the buyer's own open checkout
    holds (`replaces`) counts as theirs, and `held` says what others' hold."""
    cart = await _cart(db, lines, replaces)
    shipping = await _shipping(db, country)
    pictures = await _pictures(db, list({line.product.id for line in cart if line.product}))
    ships = any(line.variant.ships for line in cart if not line.gone and line.variant)
    shown = []
    for line in cart:
        product, variant = line.product, line.variant
        shown.append(
            {
                "variant_id": str(line.variant_id),
                "product_id": str(product.id) if product else None,
                "title": product.title if product else "",
                "variant_label": variant.label if variant and product else "",
                "path": path_of(product.slug) if product else None,
                "picture": next(iter(pictures.get(product.id, ())), None) if product else None,
                "unit_price": variant.price if variant and product else 0,
                "quantity": line.quantity,
                "available": line.available if not line.gone else 0,
                "ships": bool(variant.ships) if variant and product else False,
                "gone": line.gone,
                "short": line.short,
                "held": line.held if not line.gone else 0,
            }
        )
    can_ship = not ships or bool(shipping.chosen)
    return {
        "lines": shown,
        "currency": await payments.currency(db),
        "subtotal": sum(
            line.variant.price * line.quantity
            for line in cart
            if not line.gone and line.variant is not None
        ),
        "ships": ships,
        "countries": shipping.countries if ships else [],
        "ask_country": ships and shipping.ask,
        "rates": [_rate(rate) for rate in shipping.chosen] if ships else [],
        "ready": all(not line.gone and not line.short for line in cart) and can_ship,
    }


def _sold_out(ids: Iterable[uuid.UUID]) -> Problem:
    return Problem(
        "shop.sold_out",
        409,
        "Some of what's in your cart sold out or is gone: take it out to check out.",
        extra={"variants": [str(each) for each in ids]},
    )


def _lock_ran_out(error: DBAPIError) -> bool:
    code = (
        getattr(error.orig, "sqlstate", None)
        or getattr(error.orig, "pgcode", None)
        or getattr(getattr(error.orig, "__cause__", None), "sqlstate", None)
    )
    return code == LOCK_NOT_AVAILABLE


async def _hold(db: AsyncSession, cart: Sequence[_CartLine]) -> None:
    """Holds each limited variant's quantity, its row updated only while
    there's enough, in id order so two carts never wait on each other in a
    ring. A checkout holding the same row makes this wait for its end, then
    read it again: 409 `shop.sold_out` naming every variant there wasn't
    enough of, 503 `shop.busy` if the wait runs out."""
    await db.execute(text(f"SET LOCAL lock_timeout = '{LOCK_WAIT}'"))
    short: list[uuid.UUID] = []
    try:
        for line in sorted(cart, key=lambda each: each.variant_id):
            variant = line.variant
            if variant is None or variant.stock is None:
                continue
            held = await db.execute(
                update(Variant)
                .where(
                    Variant.id == variant.id,
                    Variant.stock.is_not(None),
                    Variant.stock - Variant.held >= line.quantity,
                )
                .values(held=Variant.held + line.quantity)
                .returning(Variant.id)
            )
            if held.first() is None:
                short.append(variant.id)
    except DBAPIError as error:
        if _lock_ran_out(error):
            raise Problem(
                "shop.busy", 503, "Someone else is checking out the same thing. Try again."
            ) from None
        raise
    await db.execute(text("SET LOCAL lock_timeout TO DEFAULT"))
    if short:
        raise _sold_out(short)


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _image_url(picture: dict[str, Any] | None) -> str | None:
    """A picture Stripe can show: an https address."""
    if picture is None:
        return None
    url = str(picture["url"])
    if url.startswith("/"):
        url = email.site_url() + url
    return url if url.startswith("https://") else None


async def checkout(
    db: AsyncSession,
    lines: Sequence[dict[str, Any]],
    country: str | None,
    *,
    user_id: uuid.UUID | None,
    user_email: str | None,
    number: int | None = None,
) -> tuple[str, str]:
    """The order made pending with its stock held, and payments' checkout
    started, in the caller's transaction; answers Stripe's page's address and
    the order's key. The buyer's last checkout (`replaces`) is ended before
    this, in a transaction of its own (`end_checkout`, the route's), so a
    refusal here can't roll its end back over a page Stripe has closed, and
    this one never waits on a variant's lock while holding another's. An order's
    `number` is the next one, unless it's never to be kept (`shop.rehearsals`)."""
    cart = await _cart(db, lines)
    unbuyable = [line.variant_id for line in cart if line.gone or line.short]
    if unbuyable:
        raise _sold_out(unbuyable)
    ships = any(line.variant.ships for line in cart if line.variant is not None)
    shipping = None
    plan = await _shipping(db, country)
    if ships:
        if not plan.rates:
            raise Problem("shop.no_shipping", 409, "This shop doesn't ship anything yet.")
        if country is None and plan.ask:
            raise _invalid("country", "shop.country_needed", "Say where it ships first.")
        if not plan.chosen:
            raise _invalid("country", "shop.no_shipping", "We don't ship there yet.")
        shipping = payments.Shipping(
            (country,) if country is not None else tuple(plan.countries),
            tuple(
                payments.Rate(rate.label, rate.amount, rate.min_days, rate.max_days)
                for rate in plan.chosen[:MAX_RATES_A_COUNTRY]
            ),
        )
    await _hold(db, cart)
    pictures = await _pictures(db, list({line.product.id for line in cart if line.product}))
    order_id = uuid.uuid4()
    key = secrets.token_urlsafe(24)
    started = await payments.start(
        db,
        purpose=f"{PURPOSE_PREFIX}{order_id}",
        lines=[
            payments.Line(
                f"{line.product.title}, {line.variant.label}",
                line.variant.price,
                line.quantity,
                _image_url(next(iter(pictures.get(line.product.id, ())), None)),
            )
            for line in cart
            if line.product is not None and line.variant is not None
        ],
        user_id=user_id,
        email=user_email,
        success_path=f"{base()}/thanks?order={key}",
        cancel_path=f"{base()}/cart?back={key}",
        shipping=shipping,
    )
    found = await payments.checkout(db, started.id)
    order = Order(
        id=order_id,
        view_hash=_key_hash(key),
        **({} if number is None else {"number": number}),
        status="pending",
        fulfilment="none",
        checkout_id=uuid.UUID(started.id),
        user_id=user_id,
        country=country if ships else None,
        live=found.live,
        currency=found.currency,
        created_at=clock.now(),
    )
    db.add(order)
    await db.flush()
    written: dict[uuid.UUID, OrderLine] = {}
    try:
        # The lines inside the savepoint, which flushes what came before it, so a
        # variant deleted since the cart was read fails only them (CodeRabbit on
        # #219); in id order, as every lock on variants is taken.
        async with db.begin_nested():
            for position, line in sorted(enumerate(cart), key=lambda each: each[1].variant_id):
                if line.product is None or line.variant is None:
                    continue  # never: `unbuyable` refused every gone line above
                written[line.variant_id] = OrderLine(
                    id=uuid.uuid4(),
                    order_id=order_id,
                    variant_id=line.variant.id,
                    product_title=line.product.title,
                    variant_label=line.variant.label,
                    unit_price=line.variant.price,
                    quantity=line.quantity,
                    ships=line.variant.ships,
                    held=line.variant.stock is not None,
                    delivers=list(line.variant.delivers),
                    position=position,
                )
                db.add(written[line.variant_id])
            await db.flush()
    except IntegrityError as error:
        if LINE_VARIANT not in str(error.orig):
            raise
        # Deleted since the cart was read: gone, as a sold out one is.
        sent = [line.variant_id for line in cart]
        kept = set(await db.scalars(select(Variant.id).where(Variant.id.in_(sent))))
        raise _sold_out([ident for ident in sent if ident not in kept]) from None
    await _hold_if_limited(db, cart, written)
    return started.url, key


async def _hold_if_limited(
    db: AsyncSession, cart: Sequence[_CartLine], written: dict[uuid.UUID, OrderLine]
) -> None:
    """A limit set since the cart was read on a variant it bought with none: held
    now, or 409 `shop.sold_out`. A limit set from here on waits for this
    checkout's end (its lines' keys hold the rows), then counts it as a hold
    (`_hold_unlimited`)."""
    unheld = [each.variant_id for each in written.values() if not each.held and each.variant_id]
    if not unheld:
        return
    await db.scalars(
        select(Variant).where(Variant.id.in_(unheld)).execution_options(populate_existing=True)
    )
    limited = [
        line
        for line in cart
        if line.variant_id in unheld and line.variant is not None and line.variant.stock is not None
    ]
    if not limited:
        return
    await _hold(db, limited)
    for line in limited:
        written[line.variant_id].held = True
    await db.flush()


# --- payments' events ------------------------------------------------------------------------


def _order_id(purpose: str) -> uuid.UUID | None:
    if not purpose.startswith(PURPOSE_PREFIX):
        return None
    try:
        return uuid.UUID(purpose[len(PURPOSE_PREFIX) :])
    except ValueError:
        return None


async def sold_order(db: AsyncSession, purpose: str) -> Order | None:
    """The order a payment was for, once it's paid; None for anyone else's purpose."""
    order_id = _order_id(purpose)
    if order_id is None:
        return None
    return await db.scalar(
        select(Order).where(Order.id == order_id, Order.status.in_(("paid", "refunded")))
    )


async def _locked(db: AsyncSession, order_id: uuid.UUID) -> Order | None:
    return await db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def lines_of(
    db: AsyncSession, order_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[OrderLine]]:
    found: dict[uuid.UUID, list[OrderLine]] = {each: [] for each in order_ids}
    if not order_ids:
        return found
    rows = await db.scalars(
        select(OrderLine).where(OrderLine.order_id.in_(order_ids)).order_by(OrderLine.position)
    )
    for row in rows:
        found[row.order_id].append(row)
    return found


async def _stock(db: AsyncSession, lines: Sequence[OrderLine], *, take: int, release: int) -> None:
    """Each line's variant: paid (`take` 1), its stock less the line's quantity,
    never below what other checkouts hold, and what that took kept on the line;
    refunded (`take` -1), what the payment took given back, within the column's
    limit; and its hold less `release` of it if checkout held it, whatever the
    stock is by now (Codex on #219). A variant with no limit keeps none and takes
    none (CodeRabbit on #219). Stock taken or given back changes the products'
    version, so an editor's save read before it is refused rather than putting a
    sold one back on sale (Codex on #219)."""
    # Variants in id order, as `_hold` takes them, so a checkout and a payment never
    # wait on each other in a ring; their products first, as an editor's save does.
    ordered = sorted(
        (line for line in lines if line.variant_id is not None),
        key=lambda each: str(each.variant_id),
    )
    if take and ordered:
        await db.execute(
            update(Product)
            .where(
                Product.id.in_(
                    select(Variant.product_id).where(
                        Variant.id.in_([line.variant_id for line in ordered]),
                        Variant.stock.is_not(None),
                    )
                )
            )
            .values(version=Product.version + 1)
        )
    for line in ordered:
        found = (
            await db.execute(
                select(Variant.stock, Variant.held)
                .where(Variant.id == line.variant_id)
                .with_for_update()
            )
        ).one_or_none()
        if found is None:
            continue  # never: a variant an order names stays (RESTRICT)
        # Read again under the variant's lock: a limit set meanwhile may have made
        # the line a hold (`_hold_unlimited`).
        await db.refresh(line, ["held"])
        stock, held = found
        held = max(held - (release * line.quantity if line.held else 0), 0)
        if take > 0 and stock is not None:
            # Never below what stays held: the stock check holds whatever came first.
            after = min(max(stock - line.quantity, held, 0), MAX_STOCK)
            line.taken, stock = max(stock - after, 0), after
        elif take < 0:
            if stock is not None:
                stock = min(stock + line.taken, MAX_STOCK)
            line.taken = 0
        await db.execute(
            update(Variant).where(Variant.id == line.variant_id).values(stock=stock, held=held)
        )
    await db.flush()


def money(amount: int | None, currency: str) -> str:
    """An amount as a receipt says it: $15.00, or 15.00 EUR."""
    if amount is None:
        return "—"
    whole = f"{amount / 100:,.2f}"
    return f"${whole}" if currency.lower() == "usd" else f"{whole} {currency.upper()}"


def _items(lines: Sequence[OrderLine], currency: str) -> str:
    return "\n".join(
        f"{line.quantity} x {line.product_title}, {line.variant_label}: "
        f"{money(line.unit_price * line.quantity, currency)}"
        for line in lines
    )


def view_link(key: str | None = None) -> str:
    return f"{base()}/thanks" + (f"?order={key}" if key else "")


async def _mail_link(db: AsyncSession, order: Order) -> str:
    """Where a mail's "See your order" goes: a member's Orders, or a guest's own
    order by a key of this mail's, so every mail's link goes on working (SP14)."""
    if order.user_id:
        return email.site_url() + f"{base()}/orders"
    key = secrets.token_urlsafe(24)
    db.add(OrderKey(key_hash=_key_hash(key), order_id=order.id, created_at=clock.now()))
    return email.site_url() + view_link(key)


async def _receipt(db: AsyncSession, order: Order, lines: Sequence[OrderLine]) -> None:
    if not order.email:
        return
    seller = await payments.seller(db)
    paid_at = order.paid_at or clock.now()
    await email.queue(
        db,
        "shop.receipt",
        order.email,
        {
            "number": order.number,
            "date": f"{paid_at:%B} {paid_at.day}, {paid_at.year}",
            "items": _items(lines, order.currency),
            "subtotal": money(order.subtotal, order.currency),
            "shipping": money(order.shipping, order.currency),
            "tax": money(order.tax, order.currency),
            "total": money(order.total, order.currency),
            "paid_by": f"card ending {order.card_last4}" if order.card_last4 else "card",
            "link": await _mail_link(db, order),
            "seller": seller.name or "The shop",
            "seller_address": seller.address,
            "policies": seller.policies_url,
        },
    )
    order.receipt_at = clock.now()


async def _settle(db: AsyncSession, order: Order) -> bool:
    """A pending (or lapsed) order made paid from payments' checkout: answers
    False, changing nothing, if payments hasn't it paid."""
    checkout_id = str(order.checkout_id)
    found = await payments.checkout(db, checkout_id)
    if found.status != "paid":
        log.warning("shop: order %s heard paid, but its checkout is %s", order.id, found.status)
        return False
    buyer = await payments.details(db, checkout_id)
    lines = (await lines_of(db, [order.id]))[order.id]
    await _stock(db, lines, take=1, release=1 if order.status == "pending" else 0)
    order.status = "paid"
    order.fulfilment = "to_ship" if any(line.ships for line in lines) else "none"
    order.live = found.live
    order.currency = found.currency
    order.subtotal, order.shipping = found.subtotal, found.shipping
    order.tax, order.total = found.tax, found.total
    order.paid_at = found.paid_at or clock.now()
    order.rate_label = buyer.rate_label
    if order.forgotten_at is None:
        order.email = buyer.email or None
        order.name = buyer.name or None
        order.address = dict(buyer.address) if buyer.address else None
        order.card_last4 = buyer.card_last4
    # else: its buyer was erased before Stripe's notice; Stripe's copy isn't brought back.
    await db.flush()
    await _receipt(db, order, lines)
    await notifications.notify_holders(
        db,
        MANAGE_ORDERS,
        "shop.order_paid",
        {
            "number": order.number,
            "total": money(order.total, order.currency),
            "buyer": order.name or order.email or "a guest",
            "what": _items(lines, order.currency),
        },
        link=f"{ADMIN_ORDERS}/{order.id}",
    )
    await events.emit(
        db,
        PAID_EVENT,
        OrderPaid(
            order_id=order.id,
            number=order.number,
            user_id=order.user_id,
            email=order.email or "",
            name=order.name or "",
            lines=[
                {
                    "line_id": str(line.id),
                    "title": f"{line.product_title}, {line.variant_label}",
                    "quantity": line.quantity,
                    "delivers": list(line.delivers),
                }
                for line in lines
            ],
        ),
    )
    audit.record(db, "shop.order.paid", actor=None, target=(ORDER_TYPE, order.id))
    return True


async def paid(db: AsyncSession, checkout_id: str, purpose: str) -> None:
    """payments' checkout completed: the order paid, once."""
    order_id = _order_id(purpose)
    if order_id is None:
        return
    order = await _locked(db, order_id)
    if order is None or order.status in ("paid", "refunded"):
        return  # a start rolled back, or heard already
    await _settle(db, order)


async def lapsed(db: AsyncSession, purpose: str) -> None:
    """payments' checkout lapsed: a pending order's hold given back, once."""
    order_id = _order_id(purpose)
    if order_id is None:
        return
    order = await _locked(db, order_id)
    if order is None or order.status != "pending":
        return
    await _lapse(db, order)


async def _lapse(db: AsyncSession, order: Order) -> None:
    """A locked pending order's hold given back and the order `expired`: its
    checkout lapsed, or the buyer ended it (`end_checkout`)."""
    lines = (await lines_of(db, [order.id]))[order.id]
    await _stock(db, lines, take=0, release=1)
    order.status = "expired"
    audit.record(db, "shop.order.expired", actor=None, target=(ORDER_TYPE, order.id))


async def refunded(db: AsyncSession, checkout_id: str, purpose: str, *, full: bool) -> None:
    """payments refunded the whole checkout: the order refunded, once, and
    what hadn't shipped back in stock. A part refunded in Stripe's dashboard
    changes nothing here (partial refunds aren't shop's, §6)."""
    order_id = _order_id(purpose)
    if order_id is None:
        return
    if not full:
        log.info("shop: part of order %s's payment was refunded in Stripe", order_id)
        return
    order = await _locked(db, order_id)
    if order is None or order.status == "refunded":
        return
    if order.status in ("pending", "expired") and not await _settle(db, order):
        return
    lines = (await lines_of(db, [order.id]))[order.id]
    if order.fulfilment != "shipped":
        await _stock(db, lines, take=-1, release=0)
        order.fulfilment = "none"
    order.status = "refunded"
    order.refunded_at = clock.now()
    await events.emit(
        db,
        "shop.order.refunded",
        OrderRefunded(order_id=order.id, line_ids=[line.id for line in lines]),
    )
    audit.record(db, "shop.order.refunded", actor=None, target=(ORDER_TYPE, order.id))


async def held(db: AsyncSession, checkout_id: str, purpose: str) -> None:
    """The buyer's bank took the payment back, or that's over: the order held or
    let go, as payments says it stands now, so notices heard late or out of order
    end the same (decision 0153). One held still is said again, since the bank may
    have decided: what it delivered is closed either way, and only `lost` tells
    them apart (decision 0164). Its stock stays taken: a lost one that never
    shipped is put back by hand."""
    order_id = _order_id(purpose)
    if order_id is None:
        return
    order = await _locked(db, order_id)
    if order is None:
        return
    holding = await payments.held(db, checkout_id)
    was = order.held_at is not None
    if not holding and not was:
        return
    if order.status in ("pending", "expired") and not await _settle(db, order):
        return
    lost = holding and bool(await payments.lost(db, [checkout_id]))
    await events.emit(db, "shop.order.held", OrderHeld(order_id=order.id, held=holding, lost=lost))
    if holding is was:
        return
    order.held_at = clock.now() if holding else None
    await db.flush()
    audit.record(
        db,
        "shop.order.held" if holding else "shop.order.let_go",
        actor=None,
        target=(ORDER_TYPE, order.id),
    )


# --- orders, the buyer's ---------------------------------------------------------------------


def _line_shown(line: OrderLine) -> dict[str, Any]:
    return {
        "id": str(line.id),
        "title": line.product_title,
        "variant_label": line.variant_label,
        "unit_price": line.unit_price,
        "quantity": line.quantity,
        "ships": line.ships,
    }


def order_shown(order: Order, lines: Sequence[OrderLine], *, lost: bool) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "number": order.number,
        "status": order.status,
        "fulfilment": order.fulfilment,
        "currency": order.currency,
        "subtotal": order.subtotal,
        "shipping": order.shipping,
        "tax": order.tax,
        "total": order.total,
        "lines": [_line_shown(line) for line in lines],
        "tracking": order.tracking,
        "held": order.held_at is not None,
        "lost": lost,
        "created_at": order.created_at.isoformat(),
        "paid_at": _when(order.paid_at),
        "shipped_at": _when(order.shipped_at),
    }


async def by_key(db: AsyncSession, key: str) -> dict[str, Any]:
    """An order by the key the browser that bought it has, or one mailed to its guest."""
    hashed = _key_hash(key)
    order = await db.scalar(select(Order).where(Order.view_hash == hashed))
    if order is None:
        order = await db.scalar(select(Order).join(OrderKey).where(OrderKey.key_hash == hashed))
    if order is None or order.status == "expired":
        raise Problem("shop.order_not_found", 404, "There's no such order.")
    lines = (await lines_of(db, [order.id]))[order.id]
    return order_shown(order, lines, lost=order.id in await _lost(db, [order]))


async def mine(db: AsyncSession, user_id: uuid.UUID, cursor: str | None) -> dict[str, Any]:
    """The account's orders, paid or refunded, newest first."""
    statement = select(Order).where(
        Order.user_id == user_id, Order.status.in_(("paid", "refunded"))
    )
    if cursor:
        at, ident = _after(cursor)
        statement = statement.where(
            or_(Order.created_at < at, (Order.created_at == at) & (Order.id < ident))
        )
    rows = list(
        await db.scalars(
            statement.order_by(Order.created_at.desc(), Order.id.desc()).limit(ADMIN_PER_PAGE + 1)
        )
    )
    page = rows[:ADMIN_PER_PAGE]
    lines = await lines_of(db, [row.id for row in page])
    lost = await _lost(db, page)
    return {
        "items": [order_shown(row, lines[row.id], lost=row.id in lost) for row in page],
        "next_cursor": (
            _cursor_of(page[-1].created_at, page[-1].id) if len(rows) > len(page) else None
        ),
    }


# --- orders, the admin's ---------------------------------------------------------------------


#: Paid, to ship, no refund asked and not held by the buyer's bank: the orders
#: waiting on staff to ship them.
_TO_SHIP = (
    Order.status == "paid",
    Order.fulfilment == "to_ship",
    Order.refund_asked_at.is_(None),
    Order.held_at.is_(None),
)


def _viewed(statement: Any, view: str | None) -> Any:
    if view == "to_ship":
        return statement.where(*_TO_SHIP)
    if view == "shipped":
        return statement.where(Order.status == "paid", Order.fulfilment == "shipped")
    if view == "digital":
        return statement.where(Order.status == "paid", Order.fulfilment == "none")
    if view == "refunded":
        return statement.where(Order.status == "refunded")
    return statement.where(Order.status.in_(("paid", "refunded", "pending")))


def _matching(statement: Any, q: str | None) -> Any:
    if not q:
        return statement
    words = q.strip().lstrip("#")
    matches: list[ColumnElement[bool]] = [
        Order.email.ilike(_like(words), escape="\\"),
        Order.name.ilike(_like(words), escape="\\"),
        Order.id.in_(
            select(OrderLine.order_id).where(
                OrderLine.product_title.ilike(_like(words), escape="\\")
            )
        ),
    ]
    if _DIGITS.fullmatch(words):
        matches.append(Order.number == int(words))
    return statement.where(or_(*matches))


async def counts(db: AsyncSession) -> dict[str, int]:
    row = (
        await db.execute(
            select(
                func.count().filter(*_TO_SHIP),
                func.count().filter(Order.status == "paid", Order.fulfilment == "shipped"),
                func.count().filter(Order.status == "paid", Order.fulfilment == "none"),
                func.count().filter(Order.status == "refunded"),
            )
        )
    ).one()
    return {"to_ship": row[0], "shipped": row[1], "digital": row[2], "refunded": row[3]}


def summary(lines: Sequence[OrderLine]) -> str:
    """An order's items as the board's list says them: each line's title and
    variant, the quantity and a times sign first when it's more than one."""
    return "; ".join(
        f"{'' if line.quantity == 1 else f'{line.quantity} \N{MULTIPLICATION SIGN} '}{line.product_title}, {line.variant_label}"
        for line in lines
    )


async def oldest_to_ship(db: AsyncSession) -> dict[str, Any] | None:
    """The order that has waited longest to ship, for the Orders page's "Ship the oldest"."""
    found = (
        await db.execute(
            select(Order.id, Order.number, Order.paid_at)
            .where(*_TO_SHIP)
            .order_by(Order.paid_at.asc().nulls_last(), Order.id)
            .limit(1)
        )
    ).first()
    if found is None:
        return None
    return {"id": str(found.id), "number": found.number, "paid_at": _when(found.paid_at)}


async def _lost(db: AsyncSession, orders: Sequence[Order]) -> set[uuid.UUID]:
    """The held orders among these whose payment the bank gave to the buyer, by
    id: Orders and the buyer's own pages say that, where they would say the bank
    has it still."""
    held = {str(order.checkout_id): order.id for order in orders if order.held_at is not None}
    return {held[each] for each in await payments.lost(db, list(held))}


async def orders_page(
    db: AsyncSession, *, view: str | None, q: str | None, cursor: str | None, limit: int
) -> dict[str, Any]:
    """Orders newest first: by default every one paid, refunded or waiting on
    Stripe; a view narrows it; `q` finds a number, a name, an address or a title."""
    statement = _matching(_viewed(select(Order), view), q)
    if cursor:
        at, ident = _after(cursor)
        statement = statement.where(
            or_(Order.created_at < at, (Order.created_at == at) & (Order.id < ident))
        )
    rows = list(
        await db.scalars(
            statement.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit + 1)
        )
    )
    page = rows[:limit]
    lines = await lines_of(db, [row.id for row in page])
    lost = await _lost(db, page)
    return {
        "items": [
            {
                "id": str(row.id),
                "number": row.number,
                "status": row.status,
                "fulfilment": row.fulfilment,
                "name": row.name,
                "email": row.email,
                "items": sum(line.quantity for line in lines[row.id]),
                "summary": summary(lines[row.id]),
                "ships": any(line.ships for line in lines[row.id]),
                "member": row.user_id is not None,
                "refund_asked": row.refund_asked_at is not None,
                "held": row.held_at is not None,
                "lost": row.id in lost,
                "total": row.total,
                "currency": row.currency,
                "live": row.live,
                "created_at": row.created_at.isoformat(),
                "paid_at": _when(row.paid_at),
            }
            for row in page
        ],
        "next_cursor": (
            _cursor_of(page[-1].created_at, page[-1].id) if len(rows) > limit else None
        ),
        "counts": await counts(db),
        "oldest_to_ship": await oldest_to_ship(db),
    }


async def get_order(db: AsyncSession, order_id: uuid.UUID, *, lock: bool = False) -> Order:
    statement = select(Order).where(Order.id == order_id)
    if lock:
        statement = statement.with_for_update()
    found = await db.scalar(statement.execution_options(populate_existing=True))
    if found is None:
        raise Problem("shop.order_not_found", 404, "There's no such order.")
    return found


async def _order_picture(db: AsyncSession, product: uuid.UUID | None) -> dict[str, Any] | None:
    """An order's picture for its panel, or none while public storage is off: the
    order still opens, ships and refunds (CodeRabbit on #222)."""
    if product is None:
        return None
    try:
        return next(iter((await _pictures(db, [product]))[product]), None)
    except Problem as problem:
        if problem.code != "media.storage_off":
            raise
        return None


async def order_view(db: AsyncSession, order: Order) -> dict[str, Any]:
    lines = (await lines_of(db, [order.id]))[order.id]
    variant_ids = [line.variant_id for line in lines if line.variant_id is not None]
    products = (
        dict(
            (
                await db.execute(
                    select(Variant.id, Variant.product_id).where(Variant.id.in_(variant_ids))
                )
            ).all()
        )
        if variant_ids
        else {}
    )
    first = next((products[line.variant_id] for line in lines if line.variant_id in products), None)
    picture = await _order_picture(db, first)
    address = (
        {str(key): (None if value is None else str(value)) for key, value in order.address.items()}
        if order.address
        else None
    )
    return {
        "id": str(order.id),
        "number": order.number,
        "status": order.status,
        "fulfilment": order.fulfilment,
        "name": order.name,
        "email": order.email,
        "address": address,
        "rate_label": order.rate_label,
        "card_last4": order.card_last4,
        "country": order.country,
        "live": order.live,
        "currency": order.currency,
        "subtotal": order.subtotal,
        "shipping": order.shipping,
        "tax": order.tax,
        "total": order.total,
        "tracking": order.tracking,
        "picture": picture,
        "lines": [
            {
                "id": str(line.id),
                "variant_id": str(line.variant_id) if line.variant_id else None,
                "product_id": (
                    str(products[line.variant_id]) if line.variant_id in products else None
                ),
                "title": line.product_title,
                "variant_label": line.variant_label,
                "unit_price": line.unit_price,
                "quantity": line.quantity,
                "ships": line.ships,
                "delivers": list(line.delivers),
            }
            for line in lines
        ],
        "user_id": str(order.user_id) if order.user_id else None,
        "created_at": order.created_at.isoformat(),
        "paid_at": _when(order.paid_at),
        "receipt_at": _when(order.receipt_at),
        "shipped_at": _when(order.shipped_at),
        "refunded_at": _when(order.refunded_at),
        "refund_asked_at": _when(order.refund_asked_at),
        "held_at": _when(order.held_at),
        "lost": order.id in await _lost(db, [order]),
        "refundable": (
            order.status == "paid"
            and order.fulfilment != "shipped"
            and order.held_at is None
            and order.refund_asked_at is None
        ),
    }


async def ship(db: AsyncSession, order_id: uuid.UUID, tracking: str, *, by: uuid.UUID) -> Order:
    """Marked shipped, with its tracking, and the buyer told; 409 `shop.not_to_ship` otherwise."""
    order = await get_order(db, order_id, lock=True)
    if order.refund_asked_at is not None and order.status == "paid":
        raise Problem(
            "shop.refund_underway", 409, "This order is being refunded, so it doesn't ship."
        )
    if order.held_at is not None and order.status == "paid":
        raise Problem(
            "shop.held",
            409,
            "The buyer's bank took this payment back, so it doesn't ship until that's settled.",
        )
    if order.status != "paid" or order.fulfilment != "to_ship":
        raise Problem("shop.not_to_ship", 409, "This order has nothing waiting to ship.")
    order.fulfilment = "shipped"
    order.shipped_at = clock.now()
    order.tracking = tracking.strip() or None
    lines = (await lines_of(db, [order.id]))[order.id]
    if order.email:
        seller = await payments.seller(db)
        await email.queue(
            db,
            "shop.shipped",
            order.email,
            {
                "number": order.number,
                "seller": seller.name or "the shop",
                "items": _items([line for line in lines if line.ships], order.currency),
                "tracking": (
                    f"Tracking: {order.tracking}"
                    if order.tracking
                    else "It has no tracking number."
                ),
                "link": await _mail_link(db, order),
            },
        )
    audit.record(db, "shop.order.shipped", actor=by, target=(ORDER_TYPE, order.id))
    await db.flush()
    return order


async def refund(db: AsyncSession, order_id: uuid.UUID, *, by: uuid.UUID) -> Order:
    """The whole order refunded through payments, before it ships: 409
    `shop.already_shipped` after. The order turns refunded when payments' event
    says the money went back (`refunded`)."""
    order = await get_order(db, order_id, lock=True)
    if order.fulfilment == "shipped":
        raise Problem(
            "shop.already_shipped",
            409,
            "This order has shipped: refund it in Stripe's dashboard once it's returned.",
        )
    if order.status != "paid":
        raise Problem("shop.not_paid", 409, "Only a paid order can be refunded.")
    done = await payments.refund(db, str(order.checkout_id), by=by)
    if done.status != "failed":
        # Until payments' event turns it refunded, it's paid: shipping checks this.
        order.refund_asked_at = order.refund_asked_at or clock.now()
    audit.record(db, "shop.order.refund_asked", actor=by, target=(ORDER_TYPE, order.id))
    await db.flush()
    return order


async def resend_receipt(db: AsyncSession, order_id: uuid.UUID, *, by: uuid.UUID) -> Order:
    order = await get_order(db, order_id, lock=True)
    if order.status not in ("paid", "refunded") or not order.email:
        raise Problem("shop.not_paid", 409, "Only a paid order has a receipt.")
    await _receipt(db, order, (await lines_of(db, [order.id]))[order.id])
    audit.record(db, "shop.order.receipt_sent", actor=by, target=(ORDER_TYPE, order.id))
    await db.flush()
    return order


async def export(db: AsyncSession, *, view: str | None, q: str | None) -> dict[str, str]:
    """The orders a view and a search show, as CSV, newest first."""
    rows = list(
        await db.scalars(
            _matching(_viewed(select(Order), view), q)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(MAX_EXPORT)
        )
    )
    lines = await lines_of(db, [row.id for row in rows])
    out = io.StringIO()
    # The default CRLF ends a record, so a carriage return inside a cell is quoted.
    writer = csv.writer(out)
    writer.writerow(
        [
            "number",
            "date",
            "status",
            "fulfilment",
            "name",
            "email",
            "items",
            "subtotal",
            "shipping",
            "tax",
            "total",
            "currency",
            "tracking",
            "test",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.number,
                row.created_at.date().isoformat(),
                row.status,
                row.fulfilment,
                _cell(row.name),
                _cell(row.email),
                "; ".join(
                    f"{line.quantity} x {line.product_title}, {line.variant_label}"
                    for line in lines[row.id]
                ),
                _amount(row.subtotal),
                _amount(row.shipping),
                _amount(row.tax),
                _amount(row.total),
                row.currency,
                _cell(row.tracking),
                "" if row.live else "yes",
            ]
        )
    stamp = clock.now().strftime("%Y-%m-%d")
    return {"filename": f"orders-{view or 'all'}-{stamp}.csv", "csv": out.getvalue()}


def _cell(value: str | None) -> str:
    """A cell a spreadsheet won't run: one starting =, +, - or @ gets a quote first."""
    if not value:
        return ""
    return f"'{value}" if value[0] in "=+-@\t\r" else value


def _amount(value: int | None) -> str:
    return "" if value is None else f"{value / 100:.2f}"


# --- rates -----------------------------------------------------------------------------------


async def rates(db: AsyncSession) -> list[dict[str, Any]]:
    found = await db.scalars(select(Rate).order_by(Rate.position, Rate.id))
    return [_rate(rate) for rate in found]


async def rates_read(db: AsyncSession) -> dict[str, Any]:
    """The rates and their version, as `GET /admin/rates` answers them. Each save makes
    its rates anew, so their ids in order change with every save, and a save made from
    an older read is refused. The version is of the rates answered, from the same read:
    two queries could pair the old rates with a save's new version (CodeRabbit on #222)."""
    items = await rates(db)
    ids = ",".join(each["id"] for each in items)
    return {"items": items, "version": hashlib.sha256(ids.encode()).hexdigest()[:16]}


async def save_rates(
    db: AsyncSession, sent: Sequence[dict[str, Any]], *, version: str, by: uuid.UUID
) -> None:
    """Every rate replaced by those sent, if the list is still at `version` (409
    `shop.rates_changed` with the list as it is now); a country takes at most 5
    (Stripe's page shows 5)."""
    for each in sent:
        if each["min_days"] > each["max_days"]:
            raise _invalid(
                "rates", "kernel.invalid_request", "A rate's days run from fewer to more."
            )
        for country in each["countries"]:
            if _COUNTRY.fullmatch(country) is None:
                raise _invalid(
                    "rates", "kernel.invalid_request", f"{country!r} isn't a country's code, as US."
                )
        if not each["label"].strip():
            raise _invalid("rates", "kernel.invalid_request", "A rate needs a label.")
    for country in {c for each in sent for c in each["countries"]}:
        if sum(country in each["countries"] for each in sent) > MAX_RATES_A_COUNTRY:
            raise _invalid(
                "rates",
                "shop.too_many_rates",
                f"{country} has more than {MAX_RATES_A_COUNTRY} rates: Stripe's page shows 5.",
            )
    # One save at a time, from its delete to its commit, so two never keep both lists,
    # and the second finds the first's list: refused, not saved over it.
    await db.execute(text("SELECT pg_advisory_xact_lock(:class, :id)"), RATES_LOCK)
    now = await rates_read(db)
    if now["version"] != version:
        raise Problem(
            "shop.rates_changed",
            409,
            "Someone saved the shipping rates since you opened them. Here they are now.",
            extra={"rates": now["items"], "version": now["version"]},
        )
    await db.execute(delete(Rate))
    for position, each in enumerate(sent):
        db.add(
            Rate(
                id=uuid.uuid4(),
                label=each["label"].strip(),
                amount=each["amount"],
                countries=sorted(set(each["countries"])),
                min_days=each["min_days"],
                max_days=each["max_days"],
                position=position,
            )
        )
    await db.flush()
    audit.record(db, "shop.rates.saved", actor=by, details={"rates": len(sent)})


# --- the Dashboard ---------------------------------------------------------------------------


async def to_ship_item(db: AsyncSession) -> attention.Item | None:
    waiting = await db.scalar(select(func.count()).where(*_TO_SHIP))
    if not waiting:
        return None
    what = "1 order is waiting to ship" if waiting == 1 else f"{waiting} orders are waiting to ship"
    return attention.Item(
        "shop.to_ship",
        "warning",
        what,
        "Their buyers have paid.",
        "Ship them",
        f"{ADMIN_ORDERS}?view=to_ship",
        permission=MANAGE_ORDERS,
    )


async def _has_product(db: AsyncSession) -> bool:
    return bool(await db.scalar(select(exists().where(Product.id.is_not(None)))))


async def _has_live_product(db: AsyncSession) -> bool:
    return bool(await db.scalar(select(exists().where(lifecycle.visible(Product)))))


ADD_PRODUCT = setup.Step(
    "shop.product",
    "Add a product",
    "What the Marketplace sells: its price, its stock and whether it ships.",
    f"{ADMIN_PRODUCTS}/new",
    MANAGE_PRODUCTS,
    done=_has_product,
)
PUBLISH_PRODUCT = setup.Step(
    "shop.publish",
    "Publish a product",
    "A draft is the admin's; published, it's on the site's shop.",
    ADMIN_PRODUCTS,
    MANAGE_PRODUCTS,
    done=_has_live_product,
)


# --- people ----------------------------------------------------------------------------------


def _theirs(user_id: uuid.UUID | None, address: str | None) -> Any:
    found = []
    if user_id is not None:
        found.append(Order.user_id == user_id)
    if address:
        found.append(func.lower(Order.email) == address.lower())
    return or_(*found) if found else Order.id.is_(None)


async def theirs(db: AsyncSession, user_id: uuid.UUID | None, address: str | None) -> list[Order]:
    """Every order of theirs, whatever its state, as `forget` finds them: the export's."""
    return list(
        await db.scalars(select(Order).where(_theirs(user_id, address)).order_by(Order.created_at))
    )


async def forget(db: AsyncSession, user_id: uuid.UUID | None, address: str | None) -> None:
    """Their orders keep their amounts and lines, and lose who they were, and
    the links mailed to them stop. The orders first: a mail being written has its
    order locked, so its key is there by the time the keys go."""
    forgotten = await db.scalars(
        update(Order)
        .where(_theirs(user_id, address))
        .values(
            user_id=None,
            email=None,
            name=None,
            address=None,
            card_last4=None,
            forgotten_at=func.coalesce(Order.forgotten_at, clock.now()),
        )
        .returning(Order.id)
    )
    await db.execute(delete(OrderKey).where(OrderKey.order_id.in_(forgotten.all())))
