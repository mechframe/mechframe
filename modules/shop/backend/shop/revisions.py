"""A product's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the title, the address, the words, the
category and tags by their terms' ids (staff may rename them), the pictures, what
it's about, and each variant with its price and what it delivers. How many are in
stock and how many checkouts hold are never in it: they're the shelf's, not the
editor's, and orders change them. When a product went on sale isn't either.

**Brought back,** each variant still there keeps the stock it has today. One taken
off since comes back with the id it had and none in stock, which is named, so
nothing sells that isn't there. One added since goes, unless orders name it: then
it stays, and is named. What else can't come leaves the product as it is now
there, and is named: an address another product took, a category deleted since,
what it's about, a tag, a picture, or a thing a variant delivered, once it's gone.

**Out of the trash,** a product is a draft with its id, its variants with theirs,
the stock they had when it was deleted, and the day it first went on sale. A
product orders name is never deleted, so no order waits on one in the trash.

**Let go,** its pictures are free. A delete leaves them placed until then, so the
library keeps them while the product may come back.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any, ClassVar

from media import public as media
from payments import public as payments
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, lifecycle, markdown, revisions, taxonomy
from shop import service
from shop.models import Product, Variant

#: A variant's fields a version keeps: its stock and what checkouts hold aren't.
KEPT = ("label", "price", "preorder", "ships", "delivers")


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _kept(row: Variant) -> dict[str, Any]:
    return {"id": str(row.id), **{name: getattr(row, name) for name in KEPT}}


def _some(count: int, one: str, many: str) -> list[str]:
    """The words for `count` things that couldn't come."""
    if count == 0:
        return []
    return [one if count == 1 else f"{count} {many}"]


async def _terms(db: AsyncSession, product_id: uuid.UUID) -> tuple[str | None, list[str]]:
    """The ids of the category and tags the product has now, the tags in an order
    no renaming changes."""
    terms = (await taxonomy.terms_for(db, service.CONTENT_TYPE, [product_id]))[product_id]
    category = next((str(each.id) for each in terms if each.vocabulary == service.CATEGORY), None)
    return category, sorted(str(each.id) for each in terms if each.vocabulary == service.TAG)


async def _slugs(db: AsyncSession, vocabulary: str, ids: Iterable[str]) -> list[str]:
    """The slugs these terms have now, but of those deleted."""
    wanted = [uuid.UUID(each) for each in ids]
    found = await taxonomy.by_ids(db, wanted)
    return [
        found[each].slug
        for each in wanted
        if each in found and found[each].vocabulary == vocabulary
    ]


async def _pictures(db: AsyncSession, ids: Sequence[str]) -> list[str]:
    """The pictures the library still has, in order."""
    there = await media.names(db, [uuid.UUID(each) for each in ids])
    return [each for each in ids if uuid.UUID(each) in there]


async def _about(db: AsyncSession, about: Mapping[str, str]) -> bool:
    """Whether the thing the product is about is still there, held for the save."""
    key = (about["type"], uuid.UUID(about["id"]))
    return key in await service.things_found(db, [key], pin=True)


async def _delivering(
    db: AsyncSession, variants: Sequence[Mapping[str, Any]]
) -> tuple[list[list[dict[str, str]]], list[str]]:
    """For each variant, the things it can still deliver, held for the save, and
    the words for those it can't."""
    offered = await service.delivering_types(db)
    keys = [
        (thing["type"], uuid.UUID(thing["id"]))
        for each in variants
        for thing in each["delivers"]
        if thing["type"] in offered
    ]
    there = await service.things_found(db, keys, pin=True)
    can: list[list[dict[str, str]]] = []
    left: list[str] = []
    for each in variants:
        kept = [
            thing for thing in each["delivers"] if (thing["type"], uuid.UUID(thing["id"])) in there
        ]
        gone = len(each["delivers"]) - len(kept)
        left += _some(
            gone, f"something {each['label']} delivered", f"things {each['label']} delivered"
        )
        can.append(kept)
    return can, left


class Products(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Product"
    edit = service.MANAGE_PRODUCTS
    delete = service.MANAGE_PRODUCTS
    link = f"{service.ADMIN_PRODUCTS}/{{id}}"
    labels: ClassVar[Mapping[str, str]] = {
        "title": "Title",
        "line": "One line",
        "description": "Description",
        "variants": "Variants",
        "slug": "Address",
        "category": "Category",
        "tags": "Tags",
        "images": "Pictures",
        "about": "About",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        product = await db.get(Product, id)
        if product is None:
            return None
        category, tags = await _terms(db, id)
        variants = (await service.variants_of(db, [id]))[id]
        return revisions.Fields(
            title=product.title,
            live=product.status == lifecycle.PUBLISHED,
            values={
                "title": product.title,
                "slug": product.slug,
                "line": product.line,
                "description": product.description_md,
                "category": category,
                "tags": tags,
                "images": [str(each) for each in (await service.image_ids(db, [id]))[id]],
                "about": (
                    {"type": product.about_type, "id": str(product.about_id)}
                    if product.about_id is not None
                    else None
                ),
                "variants": [_kept(row) for row in variants],
            },
            aside={
                "version": product.version,
                "created_at": _when(product.created_at),
                "published_at": _when(product.published_at),
                "stock": {str(row.id): row.stock for row in variants},
            },
            saved_at=product.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found: dict[str, str] = {}
        if values.get("slug"):
            found["slug"] = service.path_of(values["slug"])
        terms = [
            uuid.UUID(each)
            for each in [values.get("category"), *(values.get("tags") or [])]
            if each
        ]
        named = await taxonomy.by_ids(db, terms)
        if values.get("category"):
            category = named.get(uuid.UUID(values["category"]))
            found["category"] = category.label if category else "A deleted category"
        if values.get("tags"):
            tags = [named.get(uuid.UUID(each)) for each in values["tags"]]
            found["tags"] = "\n".join(
                [
                    *sorted(tag.label for tag in tags if tag),
                    *("A deleted tag" for tag in tags if not tag),
                ]
            )
        if values.get("images"):
            images = [uuid.UUID(each) for each in values["images"]]
            names = await media.names(db, images)
            found["images"] = "\n".join(names.get(each, "A deleted picture") for each in images)
        variants = values.get("variants") or []
        about = values.get("about")
        things = [thing for each in variants for thing in each["delivers"]] + (
            [about] if about else []
        )
        titles = {
            key: ref.title
            for key, ref in (
                await service.things_found(
                    db, [(each["type"], uuid.UUID(each["id"])) for each in things]
                )
            ).items()
        }

        def title(thing: Mapping[str, str]) -> str:
            return titles.get((thing["type"], uuid.UUID(thing["id"])), "something deleted since")

        if about:
            found["about"] = title(about)
        if variants:
            currency = await payments.currency(db)
            found["variants"] = "\n".join(
                "".join(
                    [
                        f"{each['label']} at {service.money(each['price'], currency)}",
                        ", pre-order" if each["preorder"] else "",
                        ", ships" if each["ships"] else ", nothing ships",
                        (
                            f", delivers {', '.join(title(thing) for thing in each['delivers'])}"
                            if each["delivers"]
                            else ""
                        ),
                    ]
                )
                for each in variants
            )
        return found

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        product = await service.get(db, id, lock=True)
        kept, left = dict(values), []
        if kept["slug"] != product.slug and await service.taken_by(db, kept["slug"], id):
            left.append(f"the address {service.path_of(kept.pop('slug'))}")
        category, tags = await _terms(db, id)
        category_id = kept.pop("category")
        if category_id is None:
            kept["category"] = None
        elif category_id != category:
            slugs = await _slugs(db, service.CATEGORY, [category_id])
            if slugs:
                kept["category"] = slugs[0]
            else:
                left.append("the category")
        tag_ids = kept.pop("tags")
        if tag_ids != tags:
            kept["tags"] = await _slugs(db, service.TAG, tag_ids)
            left += _some(len(tag_ids) - len(kept["tags"]), "a tag", "tags")
        images = kept.pop("images")
        if images != [str(each) for each in (await service.image_ids(db, [id]))[id]]:
            kept["images"] = await _pictures(db, images)
            left += _some(len(images) - len(kept["images"]), "a picture", "pictures")
        about = kept["about"]
        today = {"type": product.about_type, "id": str(product.about_id)}
        if about == today:
            del kept["about"]  # as it is, whether it's still there or not
        elif about is not None and not await _about(db, about):
            left.append("what it's about")
            del kept["about"]
        kept["variants"], again, unsaid = await self._variants(db, id, values["variants"])
        saved = await service.change(db, id, version, kept, by=by, again=again)
        return revisions.Restored(saved.version, left + unsaid)

    async def _variants(
        self, db: AsyncSession, id: uuid.UUID, wanted: Sequence[Mapping[str, Any]]
    ) -> tuple[list[dict[str, Any]], set[uuid.UUID], list[str]]:
        """The variants a version had as a save sends them, the ids of those made
        again, and the words for what can't be as it was."""
        # Locked, so an order paid meanwhile takes its stock before this reads it, or after it's saved.
        now = {row.id: row for row in await service.locked_variants(db, id)}
        sent: list[dict[str, Any]] = []
        again: set[uuid.UUID] = set()
        left: list[str] = []
        for each in wanted:
            row = now.pop(uuid.UUID(each["id"]), None)
            if row is None:
                again.add(uuid.UUID(each["id"]))
                left.append(f"the stock of {each['label']}, which is 0 until you set it")
            sent.append({**each, "stock": row.stock if row else 0})
        sold = await service.sold_variants(db, now)
        for row in now.values():
            if row.id in sold:
                left.append(f"taking off {row.label}, which orders name")
                sent.append({**_kept(row), "stock": row.stock})
        delivers, gone = await _delivering(db, sent)
        for each, things in zip(sent, delivers, strict=True):
            each["delivers"] = things
        return sent, again, left + gone

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        slug = await service.unique_slug(db, values["slug"])
        if slug != values["slug"]:
            left.append(f"the address {service.path_of(values['slug'])}")
        category = await _slugs(
            db, service.CATEGORY, [values["category"]] if values.get("category") else []
        )
        if values.get("category") and not category:
            left.append("the category")
        tags = await _slugs(db, service.TAG, values.get("tags") or [])
        left += _some(len(values.get("tags") or []) - len(tags), "a tag", "tags")
        images = await _pictures(db, values.get("images") or [])
        left += _some(len(values.get("images") or []) - len(images), "a picture", "pictures")
        about = values.get("about")
        if about is not None and not await _about(db, about):
            left.append("what it's about")
            about = None
        delivers, unsaid = await _delivering(db, values["variants"])
        description = values.get("description", "")
        product = Product(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values["title"],
            slug=slug,
            line=values.get("line", ""),
            description_md=description,
            description_html=markdown.render(description) if description.strip() else "",
            about_type=about["type"] if about else None,
            about_id=uuid.UUID(about["id"]) if about else None,
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        db.add(product)
        await db.flush()
        stock = aside.get("stock") or {}
        for position, (each, things) in enumerate(zip(values["variants"], delivers, strict=True)):
            db.add(
                Variant(
                    id=uuid.UUID(each["id"]),
                    product_id=id,
                    **{name: each[name] for name in KEPT if name != "delivers"},
                    delivers=things,
                    stock=stock.get(each["id"], 0),
                    held=0,
                    position=position,
                )
            )
        await db.flush()
        await taxonomy.tag(db, service.CONTENT_TYPE, id, service.CATEGORY, category)
        await taxonomy.tag(db, service.CONTENT_TYPE, id, service.TAG, tags)
        await service.place_images(db, product, [uuid.UUID(each) for each in images])
        return revisions.Restored(product.version, left + unsaid)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))


REVISIONS: tuple[revisions.Source, ...] = (Products(),)
