"""dishes' logic (`dev plans/contracts/dishes.md` §2): add, save, order, sign
off, take down and delete a dish; read a published one; list them in order.

**A dish shows only once it's signed off.** A new one is a draft.
`sign_off` publishes it as its signer read it (the `version` they send), and
keeps who and when. After that only someone who may sign off changes what's
showing, and each such save is their sign-off too, so the record always names
who approved the words on the site now. Its place on the home page and in the
order aren't its content: `dishes.dish.manage` alone moves those. Either
permission takes a dish down, so whoever finds a wrong allergen line can.

**No amounts:** nothing here reads, keeps or answers an ingredient's amount,
a ratio or a method (decision 0124).

**Its pictures** are renders the site's code names (`dishes.options`) or
media's images, answered in one shape. A save records the dish as each
image's use (`media.public.use`) and lets go of the ones it no longer has.

**A version keeps its id** from save to save: other modules point at it
(`refs.py`), so its row is changed in place, never deleted and made again. An
earlier version of the dish brings one taken off since back with the id it had.

**Every save of a dish is kept** (`revisions.py`, the kernel's hook 15), and a
deleted one waits in the trash for 30 days: its photos stay in use until then.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Collection, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import sqlalchemy as sa
from media import public as media
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from dishes import options
from dishes.events import VersionDeleted
from dishes.models import MAX_SLUG, SLUG_PATTERN, Dish, Part, Version
from dishes.schemas import MAX_DISHES
from kernel import Problem, audit, clock, events, lifecycle, revisions, search
from kernel import people as kernel_people

CONTENT_TYPE = "dishes.dish"
#: The list, and a published dish's page: /dishes/<slug>.
DISHES = "/dishes"
PREFIX = f"{DISHES}/"
MANAGE = "dishes.dish.manage"
SIGN_OFF = "dishes.dish.sign_off"
#: Where a dish stands on the home page: the one field of a save that isn't its content.
_ARRANGED = frozenset({"home"})
_PLAIN = ("name", "tagline", "summary", "allergens")
_SLUG = re.compile(SLUG_PATTERN)
#: The slug's own unique constraint: the one failure a flush answers 409 `dishes.slug_taken` for.
SLUG_CONSTRAINT = "uq_dishes_dish_slug"

#: What a picture keeps: a render's key, an image and its second frame.
Held = tuple[str | None, uuid.UUID | None, uuid.UUID | None]
NO_PICTURE: Held = (None, None, None)


def _not_found() -> Problem:
    return Problem("dishes.dish_not_found", 404, "There's no such dish.")


def _invalid(field: str, code: str, message: str) -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise _invalid(field, "kernel.invalid_request", "That isn't an id.") from None


async def get(db: AsyncSession, dish_id: uuid.UUID, *, lock: bool = False) -> Dish:
    statement = select(Dish).where(Dish.id == dish_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise _not_found()
    return found


def path(dish: Dish) -> str:
    return f"{PREFIX}{dish.slug}"


def owner(dish_id: uuid.UUID) -> str:
    """The dish as the media library names a place an image is used."""
    return f"{CONTENT_TYPE}:{dish_id}"


def _ordered(statement: Any) -> Any:
    return statement.order_by(Dish.position, Dish.name, Dish.id)


# --- slugs -----------------------------------------------------------------------------------


def slug_for(text: str) -> str:
    """The slug a name spells: "Mom's pie" is `moms-pie`. Empty when it has no
    letters or digits to spell one with (blog's)."""
    folded = unicodedata.normalize("NFKD", text.replace("'", "").replace(chr(0x2019), ""))
    parts: list[str] = []
    part = ""
    for each in folded.lower():
        if unicodedata.combining(each):
            continue
        if each.isascii() and each.isalnum():
            part += each
        elif part:
            parts.append(part)
            part = ""
    if part:
        parts.append(part)
    return "-".join(parts)[:MAX_SLUG].strip("-")


async def unique_slug(db: AsyncSession, base: str) -> str:
    """`base`, or `base-2`, `base-3` and on, the first no other dish has."""
    base = base or "dish"
    slug, number = base, 2
    while await db.scalar(select(Dish.id).where(Dish.slug == slug)) is not None:
        suffix = f"-{number}"
        slug = f"{base[: MAX_SLUG - len(suffix)].rstrip('-')}{suffix}"
        number += 1
    return slug


def _taken(slug: str) -> Problem:
    said = f"Another dish is at {PREFIX}{slug}."
    return Problem(
        "dishes.slug_taken", 409, f"{said} Choose another address.", errors={"slug": [said]}
    )


async def taken_by(db: AsyncSession, slug: str, dish_id: uuid.UUID | None) -> uuid.UUID | None:
    """The other dish at `slug`, or None."""
    other: uuid.UUID | None = await db.scalar(
        select(Dish.id).where(Dish.slug == slug, Dish.id != dish_id)
    )
    return other


async def _free(db: AsyncSession, slug: str, dish_id: uuid.UUID | None) -> None:
    if await taken_by(db, slug, dish_id) is not None:
        raise _taken(slug)


async def _flushed(db: AsyncSession, slug: str) -> None:
    """Flushes; a slug another dish took meanwhile is 409, and any other
    failure goes up as it is."""
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as error:
        if SLUG_CONSTRAINT in str(error.orig):
            raise _taken(slug) from None
        raise


# --- pictures --------------------------------------------------------------------------------


def held_of(row: Dish | Part) -> Held:
    return (row.render, row.image_id, row.blink_image_id)


def hold(row: Dish | Part, held: Held) -> None:
    row.render, row.image_id, row.blink_image_id = held


def _images(held: Iterable[Held]) -> list[uuid.UUID]:
    """The library's images among them, each once, in order."""
    return list(
        dict.fromkeys(
            each for _render, image, blink in held for each in (image, blink) if each is not None
        )
    )


def _rendered(render: options.Render) -> dict[str, Any]:
    size = {"srcset": "", "width": render.width, "height": render.height}
    return {
        "kind": "render",
        "id": render.key,
        "url": render.src,
        **size,
        "alt": render.alt,
        "decorative": render.alt == "",
        "blink": {"url": render.blink, **size} if render.blink is not None else None,
    }


def _photographed(picture: media.Picture, blink: media.Picture | None) -> dict[str, Any]:
    def frame(each: media.Picture) -> dict[str, Any]:
        return {
            "url": each.url,
            "srcset": each.srcset,
            "width": each.width,
            "height": each.height,
        }

    return {
        "kind": "photo",
        "id": str(picture.id),
        **frame(picture),
        "alt": picture.alt,
        "decorative": picture.decorative,
        "blink": frame(blink) if blink is not None else None,
    }


def picture_of(held: Held, library: Mapping[uuid.UUID, media.Picture]) -> dict[str, Any] | None:
    """A render or a photo in the one shape a page draws, or None when it has
    none, or the site's code or the library no longer has it."""
    render, image, blink = held
    if render is not None:
        found = options.given().render(render)
        return None if found is None else _rendered(found)
    if image is None or image not in library:
        return None
    return _photographed(library[image], library.get(blink) if blink is not None else None)


def choice_of(held: Held) -> dict[str, Any] | None:
    render, image, blink = held
    if render is None and image is None:
        return None
    return {
        "render": render,
        "image_id": str(image) if image else None,
        "blink_image_id": str(blink) if blink else None,
    }


async def _checked(
    db: AsyncSession, sent: Mapping[str, Any] | None, field: str, had: Sequence[Held]
) -> Held:
    """The picture `sent` as it's kept, or 422. One the dish has already
    (`had`) isn't judged again, so a render the site's code has dropped, or an
    image the library lost, doesn't hold up a save that doesn't touch it."""
    if sent is None:
        return NO_PICTURE
    render: str | None = sent.get("render")
    image = _uuid(sent["image_id"], field) if sent.get("image_id") else None
    blink = _uuid(sent["blink_image_id"], field) if sent.get("blink_image_id") else None
    held: Held = (render, image, blink)
    if held in had:
        return held
    if render is not None:
        if options.given().render(render) is None:
            raise _invalid(field, "dishes.unknown_render", "The site has no such picture.")
        return held
    found = await media.pictures(db, _images([held]))
    if any(each not in found for each in _images([held])):
        raise _invalid(field, "dishes.image_not_found", "The media library has no such image.")
    if image is not None and blink is not None:
        first, second = found[image], found[blink]
        if (first.width, first.height) != (second.width, second.height):
            raise _invalid(
                field,
                "dishes.blink_size",
                "The second frame has to be exactly the picture's size: "
                f"{first.width} by {first.height}.",
            )
    return held


async def place_images(db: AsyncSession, dish: Dish, held: Iterable[Held]) -> None:
    """Each image recorded as the dish's use, and every other one it placed let go."""
    images = _images(held)
    for image in images:
        await media.use(
            db,
            image,
            owner=owner(dish.id),
            label=dish.name,
            link=f"/admin/dishes/{dish.id}",
        )
    await media.release(db, owner=owner(dish.id), keep=images)


# --- a dish's parts and versions -------------------------------------------------------------


@dataclass(frozen=True)
class Whole:
    """What reading some dishes takes besides their rows, read once for all of them."""

    parts: dict[uuid.UUID, list[Part]]
    versions: dict[uuid.UUID, list[Version]]
    library: dict[uuid.UUID, media.Picture]


async def parts_of(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[Part]]:
    found: dict[uuid.UUID, list[Part]] = {each: [] for each in ids}
    if ids:
        for part in await db.scalars(
            select(Part).where(Part.dish_id.in_(ids)).order_by(Part.dish_id, Part.position)
        ):
            found[part.dish_id].append(part)
    return found


async def versions_of(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[Version]]:
    found: dict[uuid.UUID, list[Version]] = {each: [] for each in ids}
    if ids:
        for version in await db.scalars(
            select(Version)
            .where(Version.dish_id.in_(ids))
            .order_by(Version.dish_id, Version.position)
        ):
            found[version.dish_id].append(version)
    return found


async def whole(db: AsyncSession, dishes: Sequence[Dish]) -> Whole:
    ids = [dish.id for dish in dishes]
    parts = await parts_of(db, ids)
    held = [held_of(dish) for dish in dishes]
    held += [held_of(part) for each in parts.values() for part in each]
    return Whole(parts, await versions_of(db, ids), await media.pictures(db, _images(held)))


def _version_shown(version: Version) -> dict[str, Any]:
    return {"id": str(version.id), "name": version.name, "change": version.change}


# --- what the site shows ---------------------------------------------------------------------


def _card(dish: Dish, library: Mapping[uuid.UUID, media.Picture]) -> dict[str, Any]:
    site = options.given()
    return {
        "id": str(dish.id),
        "slug": dish.slug,
        "name": dish.name,
        "tagline": dish.tagline,
        "summary": dish.summary,
        # A key the site's code no longer names is none: its pages have nothing for it.
        "color": dish.color if site.color(dish.color) else None,
        "home": dish.home if site.place(dish.home) else None,
        "picture": picture_of(held_of(dish), library),
        "path": path(dish),
    }


async def cards(db: AsyncSession, dishes: Sequence[Dish]) -> list[dict[str, Any]]:
    """Dishes as a list shows them, in the order given."""
    library = await media.pictures(db, _images(held_of(dish) for dish in dishes))
    return [_card(dish, library) for dish in dishes]


async def published(db: AsyncSession, *, home: bool = False) -> list[Dish]:
    """The published dishes in the site's order; with `home`, those with a
    place on the home page that the site's code still names."""
    statement = select(Dish).where(lifecycle.visible(Dish))
    if home:
        statement = statement.where(Dish.home.in_([each.key for each in options.given().home]))
    return list(await db.scalars(_ordered(statement)))


async def live(db: AsyncSession, slug: str) -> Dish | None:
    """The published dish at `slug`, else None."""
    if len(slug) > MAX_SLUG or _SLUG.fullmatch(slug) is None:
        return None
    found: Dish | None = await db.scalar(
        select(Dish).where(Dish.slug == slug, lifecycle.visible(Dish))
    )
    return found


async def at(db: AsyncSession, slug: str) -> Dish | None:
    """The dish at `slug`, a draft too, else None: for the preview alone."""
    if len(slug) > MAX_SLUG or _SLUG.fullmatch(slug) is None:
        return None
    found: Dish | None = await db.scalar(select(Dish).where(Dish.slug == slug))
    return found


async def shown(db: AsyncSession, dish: Dish) -> dict[str, Any]:
    """A dish as its page draws it."""
    held = await whole(db, [dish])
    return {
        **_card(dish, held.library),
        "parts": [
            {
                "name": part.name,
                "job": part.job,
                "picture": picture_of(held_of(part), held.library),
            }
            for part in held.parts[dish.id]
        ],
        "versions": [_version_shown(each) for each in held.versions[dish.id]],
        "allergens": dish.allergens,
    }


async def documents(db: AsyncSession, dishes: Sequence[Dish]) -> list[search.Document]:
    """Dishes as site search finds them: every word on their pages."""
    ids = [dish.id for dish in dishes]
    parts, versions = await parts_of(db, ids), await versions_of(db, ids)
    found = []
    for dish in dishes:
        said = [dish.tagline, dish.summary]
        said += [word for part in parts[dish.id] for word in (part.name, part.job)]
        said += [word for each in versions[dish.id] for word in (each.name, each.change)]
        said.append(dish.allergens)
        body = " ".join(word for word in said if word)
        found.append(search.Document(CONTENT_TYPE, dish.id, dish.name, body, path(dish)))
    return found


async def document(db: AsyncSession, dish: Dish) -> search.Document:
    (found,) = await documents(db, [dish])
    return found


# --- the admin's reads -----------------------------------------------------------------------


def _missing(dish: Dish, library: Mapping[uuid.UUID, media.Picture]) -> list[str]:
    """What a sign-off still needs, in the editor's order."""
    needs = {
        "summary": bool(dish.summary),
        "picture": picture_of(held_of(dish), library) is not None,
        "allergens": bool(dish.allergens),
    }
    return [name for name, there in needs.items() if not there]


async def full(db: AsyncSession, dishes: Sequence[Dish]) -> list[dict[str, Any]]:
    """Dishes as the admin's list and editor show them, in the order given."""
    held = await whole(db, dishes)
    signers = await kernel_people.by_ids(
        db, {dish.signed_off_by for dish in dishes if dish.signed_off_by is not None}
    )
    out = []
    for dish in dishes:
        by = signers.get(dish.signed_off_by) if dish.signed_off_by else None
        live_now = dish.status == lifecycle.PUBLISHED
        out.append(
            {
                "id": str(dish.id),
                "slug": dish.slug,
                "slug_fixed": dish.published_at is not None,
                "name": dish.name,
                "tagline": dish.tagline,
                "summary": dish.summary,
                "parts": [
                    {
                        "name": part.name,
                        "job": part.job,
                        "picture": picture_of(held_of(part), held.library),
                        "choice": choice_of(held_of(part)),
                    }
                    for part in held.parts[dish.id]
                ],
                "versions": [_version_shown(each) for each in held.versions[dish.id]],
                "allergens": dish.allergens,
                "picture": picture_of(held_of(dish), held.library),
                "choice": choice_of(held_of(dish)),
                "color": dish.color,
                "home": dish.home,
                "status": dish.status,
                "signed_off": (
                    None
                    if dish.signed_off_at is None
                    else {
                        "by": (
                            None
                            if by is None
                            else {"id": str(by.id), "name": by.display_name or by.email}
                        ),
                        "at": dish.signed_off_at.isoformat(),
                    }
                ),
                "missing": _missing(dish, held.library),
                "version": dish.version,
                "updated_at": dish.updated_at.isoformat(),
                "path": path(dish) if live_now else None,
            }
        )
    return out


async def one(db: AsyncSession, dish: Dish) -> dict[str, Any]:
    (found,) = await full(db, [dish])
    return found


async def every(db: AsyncSession) -> list[dict[str, Any]]:
    """Every dish, drafts too, in the site's order."""
    return await full(db, list(await db.scalars(_ordered(select(Dish)))))


def choices() -> dict[str, Any]:
    """What the site's code offers a dish."""
    site = options.given()
    return {
        "renders": [
            {"key": each.key, "label": each.label, "picture": _rendered(each)}
            for each in site.renders
        ],
        "colors": [
            {"key": each.key, "label": each.label, "swatch": each.swatch} for each in site.colors
        ],
        "home": [{"key": each.key, "label": each.label} for each in site.home],
    }


# --- changing --------------------------------------------------------------------------------


async def one_at_a_time(db: AsyncSession) -> None:
    """Adds, orders and deletes queue until each one's transaction ends, so two
    never take one place, or both count the last one free (roster's)."""
    await db.execute(sa.text("SELECT pg_advisory_xact_lock(hashtext('dishes.dish.order'))"))


async def create(db: AsyncSession, name: str, slug: str | None, *, by: uuid.UUID) -> Dish:
    """A new dish, a draft, last in the order. Its slug, left out, is made from its name."""
    await one_at_a_time(db)  # before a slug is made, so two at once don't make the same one
    if slug:
        await _free(db, slug, None)
    else:
        slug = await unique_slug(db, slug_for(name))
    if (await db.scalar(select(func.count()).select_from(Dish)) or 0) >= MAX_DISHES:
        raise _invalid("name", "dishes.too_many", f"A site holds {MAX_DISHES} dishes at most.")
    last = await db.scalar(select(func.max(Dish.position)))
    now = clock.now()
    dish = Dish(
        id=uuid.uuid4(),
        version=1,
        name=name,
        slug=slug,
        tagline="",
        summary="",
        allergens="",
        position=0 if last is None else last + 1,
        created_at=now,
        updated_at=now,
    )
    db.add(dish)
    await _flushed(db, slug)
    await revisions.keep(db, CONTENT_TYPE, dish.id, by=by)
    audit.record(db, "dishes.dish.created", actor=by, target=(CONTENT_TYPE, dish.id))
    return dish


def _changed_since(now: dict[str, Any]) -> Problem:
    return Problem(
        "dishes.changed",
        409,
        "Someone saved this dish since you opened it. Here is how it reads now.",
        extra={"dish": now},
    )


def _not_ready(missing: Sequence[str]) -> Problem:
    said = {
        "summary": "Say what the dish is.",
        "picture": "Choose a picture that's on the site.",
        "allergens": "Write the allergen line, even when there's nothing to warn about.",
    }
    return Problem(
        "dishes.not_ready",
        422,
        "A dish on the site needs a summary, a picture and an allergen line.",
        errors={each: [said[each]] for each in missing},
    )


async def _still_ready(db: AsyncSession, dish: Dish, among: Container[str] | None = None) -> None:
    """422 while it lacks what a dish on the site needs; with `among`, only for those fields."""
    missing = _missing(dish, await media.pictures(db, _images([held_of(dish)])))
    if among is not None:
        missing = [each for each in missing if each in among]
    if missing:
        raise _not_ready(missing)


PartKept = tuple[str, str, Held]


async def _sent_parts(
    db: AsyncSession, sent: Sequence[Mapping[str, Any]], had: Sequence[Held]
) -> list[PartKept]:
    return [
        (each["name"], each["job"], await _checked(db, each.get("picture"), "parts", had))
        for each in sent
    ]


def _sent_versions(
    sent: Sequence[Mapping[str, Any]], had: Sequence[Version], again: Collection[uuid.UUID]
) -> list[tuple[uuid.UUID | None, str, str]]:
    """The versions sent, each naming one the dish has or had (`again`), once,
    or none; else 422."""
    mine = {each.id for each in had} | set(again)
    out = [
        (_uuid(each["id"], "versions") if each.get("id") else None, each["name"], each["change"])
        for each in sent
    ]
    named = [ident for ident, _name, _change in out if ident is not None]
    if len(set(named)) != len(named) or not set(named) <= mine:
        raise _invalid(
            "versions",
            "dishes.unknown_version",
            "A version is one this dish has, named once, or a new one without an id.",
        )
    return out


async def _keep_parts(db: AsyncSession, dish: Dish, parts: Sequence[PartKept]) -> None:
    """The dish's parts, whole. Nothing points at one, so its rows are made again."""
    await db.execute(
        delete(Part).where(Part.dish_id == dish.id),
        execution_options={"synchronize_session": "fetch"},
    )
    for number, (name, job, held) in enumerate(parts):
        part = Part(dish_id=dish.id, position=number, name=name, job=job)
        hold(part, held)
        db.add(part)


async def _keep_versions(
    db: AsyncSession,
    dish: Dish,
    sent: Sequence[tuple[uuid.UUID | None, str, str]],
    had: Sequence[Version],
) -> None:
    """The dish's versions, each row that stays changed in place, its id kept."""
    rows = {each.id: each for each in had}
    kept = {ident for ident, _name, _change in sent if ident is not None}
    for gone in [each for each in had if each.id not in kept]:
        await db.delete(gone)
        await events.emit(db, "dishes.version.deleted", VersionDeleted(id=gone.id))
    for number, (ident, name, change) in enumerate(sent):
        row = rows.get(ident) if ident is not None else None
        if row is None:  # a new one, or one taken off that comes back with its id
            row = Version(id=ident or uuid.uuid4(), dish_id=dish.id)
            db.add(row)
        row.position, row.name, row.change = number, name, change


def _key_of(value: str | None, now: str | None, field: str) -> str | None:
    """A colour's or a place's key the site's code names, the one it has already, or none."""
    if value is None or value == now:
        return value
    site = options.given()
    if (site.color(value) if field == "color" else site.place(value)) is None:
        named = "color" if field == "color" else "home page place"
        raise _invalid(field, f"dishes.unknown_{field}", f"The site has no such {named}.")
    return value


async def change(
    db: AsyncSession,
    dish_id: uuid.UUID,
    version: int,
    fields: dict[str, Any],
    *,
    by: uuid.UUID,
    signs: bool,
    again: Collection[uuid.UUID] = (),
) -> Dish:
    """Saves the fields sent; 409 `dishes.changed` on a stale `version`, with
    the dish now. What a published dish shows changes only for someone who may
    sign off (`signs`), and their save signs it off again. `again` names the
    versions taken off before that an earlier save of the dish brings back,
    each with the id it had."""
    dish = await get(db, dish_id, lock=True)
    if version != dish.version:
        raise _changed_since(await one(db, dish))
    await revisions.before(db, CONTENT_TYPE, dish.id)
    parts_had = (await parts_of(db, [dish.id]))[dish.id]
    versions_had = (await versions_of(db, [dish.id]))[dish.id]
    held_had = [held_of(dish), *(held_of(part) for part in parts_had)]

    wanted: dict[str, Any] = {}
    for name in _PLAIN:
        if fields.get(name) is not None and fields[name] != getattr(dish, name):
            wanted[name] = fields[name]
    slug: str = fields.get("slug") or dish.slug  # null leaves it as it is
    if slug != dish.slug:
        wanted["slug"] = slug
    for name in ("color", "home"):
        if name in fields:
            key = _key_of(fields[name], getattr(dish, name), name)
            if key != getattr(dish, name):
                wanted[name] = key
    if "picture" in fields:
        held = await _checked(db, fields["picture"], "picture", held_had)
        if held != held_of(dish):
            wanted["picture"] = held
    if fields.get("parts") is not None:
        parts = await _sent_parts(db, fields["parts"], held_had)
        if parts != [(each.name, each.job, held_of(each)) for each in parts_had]:
            wanted["parts"] = parts
    if fields.get("versions") is not None:
        versions = _sent_versions(fields["versions"], versions_had, again)
        if versions != [(each.id, each.name, each.change) for each in versions_had]:
            wanted["versions"] = versions
    if not wanted:
        return dish  # nothing to change, so nothing to sign off again

    live_now = dish.status == lifecycle.PUBLISHED
    content = set(wanted) - _ARRANGED
    if live_now and content and not signs:
        raise Problem(
            "dishes.signed_off",
            403,
            "This dish is signed off and on the site. Take it down to change it, "
            "or ask someone who may sign it off.",
        )
    if "slug" in wanted:
        if dish.published_at is not None:
            said = "A dish keeps its address once it has been on the site."
            raise Problem("dishes.slug_fixed", 409, said, errors={"slug": [said]})
        await _free(db, slug, dish.id)

    for name in (*_PLAIN, "slug", "color", "home"):
        if name in wanted:
            setattr(dish, name, wanted[name])
    if "picture" in wanted:
        hold(dish, wanted["picture"])
    if live_now and content:
        # Only what this save changes: a picture the site has dropped since doesn't
        # hold up a corrected allergen line.
        await _still_ready(db, dish, wanted)
        dish.signed_off_by, dish.signed_off_at = by, clock.now()
    dish.version += 1
    dish.updated_at = clock.now()
    # Before the reads and writes below flush it themselves: a slug taken meanwhile is a 409.
    await _flushed(db, slug)
    if "parts" in wanted:
        await _keep_parts(db, dish, wanted["parts"])
    if "versions" in wanted:
        await _keep_versions(db, dish, wanted["versions"], versions_had)
    await db.flush()
    if {"picture", "parts", "name"} & set(wanted):
        now = (await parts_of(db, [dish.id]))[dish.id]
        await place_images(db, dish, [held_of(dish), *(held_of(part) for part in now)])
    if live_now and content:
        await search.index(db, await document(db, dish))
    await revisions.keep(db, CONTENT_TYPE, dish.id, by=by)
    audit.record(
        db,
        "dishes.dish.changed",
        actor=by,
        target=(CONTENT_TYPE, dish.id),
        # A published dish's change is its signer's sign-off too: the log says which were.
        details={"fields": sorted(wanted), "signed_off": live_now and bool(content)},
    )
    return dish


async def sign_off(db: AsyncSession, dish_id: uuid.UUID, version: int, *, by: uuid.UUID) -> Dish:
    """The dish as its signer read it, on the site from now, with who and when.
    One that's published already is left as it is, so a second tap changes
    nothing. 409 `dishes.changed` when a draft was saved, or taken down, since
    it was read, and 422 `dishes.not_ready` while it lacks what a dish on the
    site needs. It moves `version`, so an editor who read the draft hears that
    their save would now show on the site."""
    dish = await get(db, dish_id, lock=True)
    if dish.status == lifecycle.PUBLISHED:
        return dish
    if version != dish.version:
        raise _changed_since(await one(db, dish))
    await _still_ready(db, dish)
    dish.signed_off_by, dish.signed_off_at = by, clock.now()
    dish.version += 1
    await lifecycle.publish(db, dish)
    audit.record(db, "dishes.dish.signed_off", actor=by, target=(CONTENT_TYPE, dish.id))
    return dish


async def take_down(db: AsyncSession, dish_id: uuid.UUID, *, by: uuid.UUID) -> Dish:
    """A draft again, its sign-off ended: its address answers 404 until it's
    signed off anew. It moves `version`, so the sign-off it ends can't be sent
    again and put it back."""
    dish = await get(db, dish_id, lock=True)
    if dish.status != lifecycle.PUBLISHED:
        return dish
    await lifecycle.unpublish(db, dish)
    dish.signed_off_by = dish.signed_off_at = None
    dish.version += 1
    await db.flush()
    audit.record(db, "dishes.dish.taken_down", actor=by, target=(CONTENT_TYPE, dish.id))
    return dish


async def reorder(db: AsyncSession, ids: Sequence[str], *, by: uuid.UUID) -> None:
    """Every dish at its place in `ids`, which names each one once; 422 otherwise."""
    wanted = [_uuid(each, "ids") for each in ids]
    await one_at_a_time(db)
    found = {
        each.id: each for each in await db.scalars(select(Dish).order_by(Dish.id).with_for_update())
    }
    if len(set(wanted)) != len(wanted) or set(wanted) != set(found):
        raise _invalid(
            "ids", "dishes.order_mismatch", "An order names every dish once, and nothing else."
        )
    for number, ident in enumerate(wanted):
        found[ident].position = number
    await db.flush()
    audit.record(db, "dishes.dish.reordered", actor=by, details={"dishes": len(wanted)})


async def remove(db: AsyncSession, dish_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """A draft into the trash (`revisions.py`), with its parts and its versions;
    its photos stay in use, and other modules aren't told, until it's gone for
    good. A published one is 409: take it down first."""
    await one_at_a_time(db)
    dish = await get(db, dish_id, lock=True)
    if dish.status == lifecycle.PUBLISHED:
        raise Problem(
            "dishes.published", 409, "This dish is on the site. Take it down, then delete it."
        )
    slug = dish.slug
    await revisions.trash(db, CONTENT_TYPE, dish_id, by=by)
    await db.delete(dish)  # its parts and versions go by their foreign keys
    await db.flush()
    await search.remove(db, CONTENT_TYPE, dish_id)
    audit.record(
        db,
        "dishes.dish.deleted",
        actor=by,
        target=(CONTENT_TYPE, dish_id),
        details={"slug": slug},
    )
