"""galleries' logic (`dev plans/contracts/galleries.md` §2): add, save,
publish, unpublish and delete an album; add, caption, move and remove its
photos; read a live one, and list them by page.

**Its words and its photos are saved apart.** The words wait for the editor's
Save, which carries the `version` it read: 409 when someone saved first. A
photo added, moved, captioned or removed is saved at once, asked of the album
as it is now under its row's lock, so two people adding at once both land.
Neither moves the other: a photo doesn't change `version`.

**A save of a live album changes the site at once:** there is no working
copy. Its search document is written again in the same transaction;
publishing and unpublishing are the kernel's to index.

**Its photos** are media's images: placing one records the album as the
image's use (`media.public.use_all`), so the library keeps it, and one taken
off is let go. Their places run from 1 with no gaps. An album with none can't
be put live, nor can a live one be emptied.

**Every change keeps the version before it, and a delete goes to the trash**
(hook 15, `galleries.revisions`): `kernel.revisions` is told in each one's own
transaction, once it holds the album's row.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from media import public as media
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from galleries.models import MAX_PHOTOS, MAX_SLUG, SLUG_PATTERN, Album, Photo
from kernel import Problem, audit, clock, lifecycle, revisions, search

CONTENT_TYPE = "galleries.album"
#: The list, and a live album's page: /photos/<slug>.
PHOTOS = "/photos"
PREFIX = "/photos/"
MANAGE = "galleries.album.manage"
#: A page of the public list, the admin's, and the photos an album's page starts with.
PER_PAGE = 24
ADMIN_PER_PAGE = 50
FIRST_PHOTOS = 60
_SLUG = re.compile(SLUG_PATTERN)


def _not_found() -> Problem:
    return Problem("galleries.album_not_found", 404, "There's no such album.")


def invalid(field: str, code: str, message: str) -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def uuid_of(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise invalid(field, "kernel.invalid_request", "That isn't an id.") from None


async def get(db: AsyncSession, album_id: uuid.UUID, *, lock: bool = False) -> Album:
    statement = select(Album).where(Album.id == album_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise _not_found()
    return found


def path(album: Album) -> str:
    return f"{PREFIX}{album.slug}"


def day_words(day: date) -> str:
    """A day in US order, as the web writes it: "December 14, 2026"."""
    return f"{day:%B} {day.day}, {day.year}"


def count_words(count: int) -> str:
    return "1 photo" if count == 1 else f"{count} photos"


def owner(album_id: uuid.UUID) -> str:
    """The album as the media library names a place an image is used."""
    return f"{CONTENT_TYPE}:{album_id}"


# --- slugs -----------------------------------------------------------------------------------


def slug_for(text: str) -> str:
    """The slug a title spells: "Don't stop" is `dont-stop`. Empty when it has
    no letters or digits to spell one with (blog's)."""
    folded = unicodedata.normalize("NFKD", text.replace("'", "").replace(chr(0x2019), ""))
    kept = "".join(each for each in folded.lower() if not unicodedata.combining(each))
    return re.sub(r"[^a-z0-9]+", "-", kept).strip("-")[:MAX_SLUG].rstrip("-")


async def unique_slug(db: AsyncSession, base: str) -> str:
    """`base`, or `base-2`, `base-3` and on, the first no other album has."""
    base = base or "album"
    slug, number = base, 2
    while await db.scalar(select(Album.id).where(Album.slug == slug)) is not None:
        suffix = f"-{number}"
        slug = f"{base[: MAX_SLUG - len(suffix)].rstrip('-')}{suffix}"
        number += 1
    return slug


def _taken(slug: str) -> Problem:
    said = f"Another album is at {PREFIX}{slug}."
    return Problem(
        "galleries.slug_taken", 409, f"{said} Choose another address.", errors={"slug": [said]}
    )


async def taken_by(db: AsyncSession, slug: str, album_id: uuid.UUID | None) -> uuid.UUID | None:
    """The other album at `slug`, if there is one."""
    other = select(Album.id).where(Album.slug == slug)
    if album_id is not None:
        other = other.where(Album.id != album_id)
    found: uuid.UUID | None = await db.scalar(other)
    return found


async def _free(db: AsyncSession, slug: str, album_id: uuid.UUID | None) -> None:
    if await taken_by(db, slug, album_id) is not None:
        raise _taken(slug)


#: The slug's own unique constraint: the one failure a flush answers 409 `galleries.slug_taken` for.
SLUG_CONSTRAINT = "uq_galleries_album_slug"


async def _flushed(db: AsyncSession, slug: str) -> None:
    """Flushes; a slug another album took meanwhile is 409, and any other
    failure goes up as it is."""
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as error:
        if SLUG_CONSTRAINT in str(error.orig):
            raise _taken(slug) from None
        raise


# --- the photos ------------------------------------------------------------------------------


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
        "decorative": picture.decorative,
    }


async def photos_of(db: AsyncSession, album_id: uuid.UUID) -> list[Photo]:
    """Every photo of the album, in order."""
    return list(
        await db.scalars(select(Photo).where(Photo.album_id == album_id).order_by(Photo.position))
    )


async def covers_of(db: AsyncSession, album_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    """The image that stands for each album: its chosen photo's, else its first's."""
    rows = await db.execute(
        select(Photo.album_id, Photo.image_id)
        .join(Album, Album.id == Photo.album_id)
        .where(Photo.album_id.in_(list(album_ids)))
        .ext(distinct_on(Photo.album_id))
        .order_by(
            Photo.album_id,
            func.coalesce(Photo.id == Album.cover_id, sa.false()).desc(),
            Photo.position,
        )
    )
    return {row.album_id: row.image_id for row in rows}


async def counts_of(db: AsyncSession, album_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = await db.execute(
        select(Photo.album_id, func.count().label("photos"))
        .where(Photo.album_id.in_(list(album_ids)))
        .group_by(Photo.album_id)
    )
    return {row.album_id: row.photos for row in rows}


async def faces(
    db: AsyncSession, albums: Sequence[Album]
) -> tuple[dict[uuid.UUID, media.Picture], dict[uuid.UUID, int]]:
    """Each album's cover, and how many photos it has."""
    ids = [album.id for album in albums]
    if not ids:
        return {}, {}
    covers = await covers_of(db, ids)
    pictures = await media.pictures(db, covers.values())
    return (
        {album_id: pictures[image] for album_id, image in covers.items() if image in pictures},
        await counts_of(db, ids),
    )


async def _admin_photos(db: AsyncSession, photos: Sequence[Photo]) -> list[dict[str, Any]]:
    pictures = await media.pictures(db, [photo.image_id for photo in photos])
    return [
        {
            "id": str(photo.id),
            "image_id": str(photo.image_id),
            "number": photo.position,
            "caption": photo.caption,
            "picture": picture_of(pictures.get(photo.image_id)),
        }
        for photo in photos
    ]


async def place_photos(db: AsyncSession, album: Album, photos: Sequence[Photo]) -> None:
    """The album recorded as the use of each of its photos, and any other image let go."""
    images = [photo.image_id for photo in photos]
    await media.use_all(
        db,
        images,
        owner=owner(album.id),
        label=album.title,
        link=f"/admin/galleries/{album.id}",
    )
    await media.release(db, owner=owner(album.id), keep=images)


def _in_order(photos: Sequence[Photo]) -> None:
    """The photos' places from 1, in the order given. Only what moved is written."""
    for place, photo in enumerate(photos, start=1):
        if photo.position != place:
            photo.position = place


# --- what the site shows ---------------------------------------------------------------------


async def document(db: AsyncSession, album: Album) -> search.Document:
    """The album as site search finds it: its title, its place, its words and its captions."""
    captions = await db.scalars(
        select(Photo.caption)
        .where(Photo.album_id == album.id, Photo.caption != "")
        .order_by(Photo.position)
    )
    body = "\n".join(each for each in (album.place, album.about, *captions) if each)
    return search.Document(CONTENT_TYPE, album.id, album.title, body, path(album))


async def live(db: AsyncSession, slug: str) -> Album | None:
    """The live album at `slug`, else None."""
    if len(slug) > MAX_SLUG or _SLUG.fullmatch(slug) is None:
        return None
    found: Album | None = await db.scalar(
        select(Album).where(Album.slug == slug, lifecycle.visible(Album))
    )
    return found


async def shown(db: AsyncSession, albums: Sequence[Album]) -> list[dict[str, Any]]:
    """Live albums as the site's lists show them, in the order given."""
    covers, counts = await faces(db, albums)
    return [
        {
            "id": str(album.id),
            "slug": album.slug,
            "title": album.title,
            "date": album.date.isoformat(),
            "place": album.place,
            "count": counts.get(album.id, 0),
            "cover": picture_of(covers.get(album.id)),
            "path": path(album),
        }
        for album in albums
    ]


async def photo_page(
    db: AsyncSession, album: Album, *, cursor: str | None, limit: int
) -> dict[str, Any]:
    """A page of the album's photos, in order; the cursor is the last one's place."""
    after = 0
    if cursor is not None:
        if not (cursor.isascii() and cursor.isdecimal()) or int(cursor) > MAX_PHOTOS:
            raise invalid("cursor", "kernel.invalid_request", "Not a page of these photos.")
        after = int(cursor)
    rows = list(
        await db.scalars(
            select(Photo)
            .where(Photo.album_id == album.id, Photo.position > after)
            .order_by(Photo.position)
            .limit(limit + 1)
        )
    )
    page = rows[:limit]
    pictures = await media.pictures(db, [photo.image_id for photo in page])
    return {
        "items": [
            {
                "id": str(photo.id),
                "number": photo.position,
                "caption": photo.caption,
                "picture": picture_of(pictures[photo.image_id]),
            }
            for photo in page
            if photo.image_id in pictures
        ],
        "next_cursor": str(page[-1].position) if len(rows) > limit else None,
    }


async def shown_page(db: AsyncSession, album: Album) -> dict[str, Any]:
    """A live album as its own page shows it, with its first photos."""
    (card,) = await shown(db, [album])
    photos = await photo_page(db, album, cursor=None, limit=FIRST_PHOTOS)
    return {**card, "about": album.about, "credit": album.credit, "photos": photos}


def _cursor_of(album: Album) -> str:
    return f"{album.date.isoformat()}~{album.id}"


def _after(cursor: str) -> Any:
    """A page's cursor, `<date>~<id>`, as a row is compared with it, or 422."""
    at, mark, ident = cursor.partition("~")
    try:
        day, found = date.fromisoformat(at), uuid.UUID(ident)
    except ValueError:
        mark = ""
    if not mark:
        raise invalid("cursor", "kernel.invalid_request", "Not a page of these albums.")
    return sa.tuple_(Album.date, Album.id) < sa.tuple_(
        sa.literal(day, Album.date.type), sa.literal(found, Album.id.type)
    )


async def _page(
    db: AsyncSession, statement: Any, *, cursor: str | None, limit: int
) -> tuple[list[Album], str | None]:
    """A page of the albums `statement` picks, newest date first, and the next page's cursor."""
    if cursor is not None:
        statement = statement.where(_after(cursor))
    rows = list(
        await db.scalars(statement.order_by(Album.date.desc(), Album.id.desc()).limit(limit + 1))
    )
    return rows[:limit], _cursor_of(rows[limit - 1]) if len(rows) > limit else None


async def newest(db: AsyncSession, *, limit: int = PER_PAGE) -> list[Album]:
    """The live albums with the newest dates."""
    statement = select(Album).where(lifecycle.visible(Album))
    rows, _ = await _page(db, statement, cursor=None, limit=limit)
    return rows


async def page_of(
    db: AsyncSession, *, cursor: str | None = None, limit: int = PER_PAGE
) -> dict[str, Any]:
    """A page of live albums, newest date first."""
    statement = select(Album).where(lifecycle.visible(Album))
    rows, after = await _page(db, statement, cursor=cursor, limit=limit)
    return {"items": await shown(db, rows), "next_cursor": after}


# --- the admin's reads -----------------------------------------------------------------------


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


async def full(db: AsyncSession, albums: Sequence[Album]) -> list[dict[str, Any]]:
    """Albums as the admin's list and editor show them, in the order given."""
    covers, counts = await faces(db, albums)
    return [
        {
            "id": str(album.id),
            "slug": album.slug,
            "title": album.title,
            "date": album.date.isoformat(),
            "place": album.place,
            "credit": album.credit,
            "about": album.about,
            "count": counts.get(album.id, 0),
            "cover": picture_of(covers.get(album.id)),
            "cover_id": str(album.cover_id) if album.cover_id else None,
            "status": album.status,
            "publish_at": _when(album.publish_at),
            "published_at": _when(album.published_at),
            "version": album.version,
            "updated_at": album.updated_at.isoformat(),
            "path": path(album) if album.status == lifecycle.PUBLISHED else None,
        }
        for album in albums
    ]


async def one(db: AsyncSession, album: Album) -> dict[str, Any]:
    (found,) = await full(db, [album])
    return found


async def one_page(db: AsyncSession, album: Album) -> dict[str, Any]:
    """An album with every photo, as its editor opens it."""
    photos = await _admin_photos(db, await photos_of(db, album.id))
    return {**await one(db, album), "photos": photos}


def like(words: str) -> str:
    """`words` as typed for an ILIKE, `%` and `_` meaning themselves (escape \\)."""
    escaped = words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def every(
    db: AsyncSession, *, q: str | None, cursor: str | None, limit: int = ADMIN_PER_PAGE
) -> dict[str, Any]:
    """A page of every album, newest date first, matching `q` in the title or the place."""
    statement = select(Album)
    if q and q.strip():
        words = like(q.strip())
        statement = statement.where(
            Album.title.ilike(words, escape="\\") | Album.place.ilike(words, escape="\\")
        )
    rows, after = await _page(db, statement, cursor=cursor, limit=limit)
    return {"items": await full(db, rows), "next_cursor": after}


# --- changing an album -----------------------------------------------------------------------


async def create(db: AsyncSession, fields: Mapping[str, Any], *, by: uuid.UUID) -> Album:
    """A new album, a draft with no photos. Its slug, left out, is made from
    its title; its day, left out, is today's (UTC: the editor sends the
    person's own)."""
    title: str = fields["title"]
    if fields.get("slug"):
        slug = fields["slug"]
        await _free(db, slug, None)
    else:
        slug = await unique_slug(db, slug_for(title))
    now = clock.now()
    album = Album(
        id=uuid.uuid4(),
        version=1,
        title=title,
        slug=slug,
        date=date.fromisoformat(fields["date"]) if fields.get("date") else now.date(),
        place=fields.get("place") or "",
        credit=fields.get("credit") or "",
        about=fields.get("about") or "",
        created_at=now,
        updated_at=now,
    )
    db.add(album)
    await _flushed(db, slug)
    await revisions.keep(db, CONTENT_TYPE, album.id, by=by)
    audit.record(db, "galleries.album.created", actor=by, target=(CONTENT_TYPE, album.id))
    return album


async def change(
    db: AsyncSession,
    album_id: uuid.UUID,
    version: int,
    fields: Mapping[str, Any],
    *,
    by: uuid.UUID,
    photos: Sequence[Mapping[str, Any]] | None = None,
    cover_id: uuid.UUID | None = None,
) -> Album:
    """Saves the fields sent; 409 `galleries.changed` on a stale `version`, with
    the album now. An earlier version brings its `photos` and its cover too
    (`galleries.revisions`), each of an image the library has."""
    album = await get(db, album_id, lock=True)
    if version != album.version:
        raise Problem(
            "galleries.changed",
            409,
            "Someone saved this album since you opened it. Here is how it reads now.",
            extra={"album": await one(db, album)},
        )
    await revisions.before(db, CONTENT_TYPE, album.id)
    if fields.get("slug") and fields["slug"] != album.slug:
        await _free(db, fields["slug"], album.id)
    changed: list[str] = []
    for name in ("title", "slug", "date", "place", "credit", "about"):
        value = fields.get(name)
        if value is None:
            continue
        value = date.fromisoformat(value) if name == "date" else value
        if getattr(album, name) != value:
            changed.append(name)
            setattr(album, name, value)
    album.version += 1
    album.updated_at = clock.now()
    await _flushed(db, album.slug)
    if photos is not None:
        await _photos_as(db, album, photos)
        album.cover_id = cover_id
        changed.append("photos")
        await db.flush()
    if photos is not None or "title" in changed:
        await place_photos(db, album, await photos_of(db, album.id))
    if album.status == lifecycle.PUBLISHED:
        await search.index(db, await document(db, album))
    await revisions.keep(db, CONTENT_TYPE, album.id, by=by)
    audit.record(
        db,
        "galleries.album.changed",
        actor=by,
        target=(CONTENT_TYPE, album.id),
        details={"fields": sorted(changed)},
    )
    return album


async def _photos_as(db: AsyncSession, album: Album, wanted: Sequence[Mapping[str, Any]]) -> None:
    """The album's photos exactly as `wanted` has them: those it doesn't hold
    go first, so an image that left and came back under another id can return."""
    held = {photo.id: photo for photo in await photos_of(db, album.id)}
    keep = {uuid.UUID(each["id"]) for each in wanted}
    for ident, photo in held.items():
        if ident not in keep:
            await db.delete(photo)
    await db.flush()
    for place, each in enumerate(wanted, start=1):
        found = held.get(uuid.UUID(each["id"]))
        if found is None:
            found = Photo(
                id=uuid.UUID(each["id"]),
                album_id=album.id,
                image_id=uuid.UUID(each["image_id"]),
                created_at=clock.now(),
            )
            db.add(found)
        found.caption, found.position = each["caption"], place
    await db.flush()


def _at(text: str) -> datetime:
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        at = None
    if at is None or at.utcoffset() is None:
        raise invalid(
            "at",
            "kernel.invalid_request",
            "A time with its zone, such as 2026-12-01T09:00:00+00:00.",
        )
    return at


async def publish(db: AsyncSession, album_id: uuid.UUID, at: str | None, *, by: uuid.UUID) -> Album:
    """Live now, or at `at` (the kernel's `publish_due` shows it within a
    minute). 422 `galleries.no_photos` for an album with none."""
    album = await get(db, album_id, lock=True)
    if not (await counts_of(db, [album.id])).get(album.id):
        raise Problem(
            "galleries.no_photos", 422, "An album needs a photo before it goes on the site."
        )
    target = (CONTENT_TYPE, album.id)
    if at is None:
        await lifecycle.publish(db, album)
        audit.record(db, "galleries.album.published", actor=by, target=target)
    else:
        when = _at(at)
        await lifecycle.schedule(db, album, when)
        audit.record(
            db,
            "galleries.album.scheduled",
            actor=by,
            target=target,
            details={"at": when.isoformat()},
        )
    return album


async def unpublish(db: AsyncSession, album_id: uuid.UUID, *, by: uuid.UUID) -> Album:
    """Back to a draft: its address answers 404."""
    album = await get(db, album_id, lock=True)
    await lifecycle.unpublish(db, album)
    audit.record(db, "galleries.album.unpublished", actor=by, target=(CONTENT_TYPE, album.id))
    return album


async def remove(db: AsyncSession, album_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The album off the site and into the trash for 30 days, with its search
    document. Its photos stay placed until it's let go (`galleries.revisions`)."""
    album = await get(db, album_id, lock=True)
    slug = album.slug
    await revisions.trash(db, CONTENT_TYPE, album_id, by=by)
    await db.delete(album)
    await db.flush()
    await search.remove(db, CONTENT_TYPE, album_id)
    audit.record(
        db,
        "galleries.album.deleted",
        actor=by,
        target=(CONTENT_TYPE, album_id),
        details={"slug": slug},
    )


# --- changing its photos ---------------------------------------------------------------------


async def _photos_changed(
    db: AsyncSession,
    album: Album,
    *,
    by: uuid.UUID,
    details: Mapping[str, Any],
    already: int = 0,
    reindex: bool = False,
) -> dict[str, Any]:
    """The end of every change to an album's photos: kept as a version, found
    by search as it reads now, recorded, and the photos answered whole."""
    album.updated_at = clock.now()
    await db.flush()
    if reindex and album.status == lifecycle.PUBLISHED:
        await search.index(db, await document(db, album))
    await revisions.keep(db, CONTENT_TYPE, album.id, by=by)
    audit.record(
        db,
        "galleries.album.photos_changed",
        actor=by,
        target=(CONTENT_TYPE, album.id),
        details=dict(details),
    )
    return {
        "photos": await _admin_photos(db, await photos_of(db, album.id)),
        "cover_id": str(album.cover_id) if album.cover_id else None,
        "updated_at": album.updated_at.isoformat(),
        "already": already,
    }


async def _to_change(db: AsyncSession, album_id: uuid.UUID) -> tuple[Album, list[Photo]]:
    """The album, held, and its photos in order, once the version before is kept."""
    album = await get(db, album_id, lock=True)
    await revisions.before(db, CONTENT_TYPE, album.id)
    return album, await photos_of(db, album.id)


async def _in_the_library(db: AsyncSession, image_ids: Sequence[uuid.UUID]) -> None:
    """422 `galleries.image_not_found` unless the library has every one of them."""
    found = await media.pictures(db, image_ids)
    missing = sum(each not in found for each in image_ids)
    if missing:
        raise invalid(
            "image_ids",
            "galleries.image_not_found",
            (
                "The media library has no such image."
                if missing == 1
                else f"The media library doesn't have {missing} of those images."
            ),
        )


async def add_photos(
    db: AsyncSession, album_id: uuid.UUID, image_ids: Sequence[str], *, by: uuid.UUID
) -> dict[str, Any]:
    """The library's images at the album's end, in the order given; one that's
    there already stays where it is."""
    wanted = list(dict.fromkeys(uuid_of(each, "image_ids") for each in image_ids))
    album, photos = await _to_change(db, album_id)
    there = {photo.image_id for photo in photos}
    new = [each for each in wanted if each not in there]
    await _in_the_library(db, new)
    if len(photos) + len(new) > MAX_PHOTOS:
        raise invalid(
            "image_ids",
            "galleries.too_many_photos",
            f"An album holds {MAX_PHOTOS} photos, and this one has {len(photos)}. "
            "Put the rest in another.",
        )
    now = clock.now()
    for place, image_id in enumerate(new, start=len(photos) + 1):
        db.add(
            Photo(
                id=uuid.uuid4(),
                album_id=album.id,
                image_id=image_id,
                caption="",
                position=place,
                created_at=now,
            )
        )
    try:
        async with db.begin_nested():
            await media.use_all(
                db,
                new,
                owner=owner(album.id),
                label=album.title,
                link=f"/admin/galleries/{album.id}",
            )
    except IntegrityError:
        # One was deleted from the library between the look and here: said as if it had gone before.
        await _in_the_library(db, new)
        raise
    return await _photos_changed(
        db, album, by=by, details={"added": len(new)}, already=len(wanted) - len(new)
    )


async def caption_photo(
    db: AsyncSession, album_id: uuid.UUID, photo_id: uuid.UUID, caption: str, *, by: uuid.UUID
) -> dict[str, Any]:
    """The photo's caption, or none for an empty one."""
    album, photos = await _to_change(db, album_id)
    photo = next((each for each in photos if each.id == photo_id), None)
    if photo is None:
        raise Problem("galleries.photo_not_found", 404, "That photo isn't in the album any more.")
    photo.caption = caption
    return await _photos_changed(
        db, album, by=by, details={"captioned": str(photo_id)}, reindex=True
    )


async def move_photos(
    db: AsyncSession, album_id: uuid.UUID, ids: Sequence[str], before: str | None, *, by: uuid.UUID
) -> dict[str, Any]:
    """The photos of `ids`, together and in the album's order, before another
    or at the end. One that's gone since is passed over."""
    wanted = {uuid_of(each, "ids") for each in ids}
    target = uuid_of(before, "before") if before is not None else None
    album, photos = await _to_change(db, album_id)
    moving = [photo for photo in photos if photo.id in wanted]
    staying = [photo for photo in photos if photo.id not in wanted]
    at = len(staying)
    if target is not None:
        place = next((n for n, photo in enumerate(staying) if photo.id == target), None)
        if place is None:
            raise invalid(
                "before",
                "galleries.photo_not_found",
                "The photo to put them before isn't in the album any more.",
            )
        at = place
    _in_order([*staying[:at], *moving, *staying[at:]])
    return await _photos_changed(db, album, by=by, details={"moved": len(moving)}, reindex=True)


async def remove_photos(
    db: AsyncSession, album_id: uuid.UUID, ids: Sequence[str], *, by: uuid.UUID
) -> dict[str, Any]:
    """The photos of `ids` off the album; the library keeps them. One that's
    gone already is passed over. 422 `galleries.last_photos` when that would
    leave an album that's live, or is to be, with none."""
    wanted = {uuid_of(each, "ids") for each in ids}
    album, photos = await _to_change(db, album_id)
    leaving = [photo for photo in photos if photo.id in wanted]
    staying = [photo for photo in photos if photo.id not in wanted]
    if leaving and not staying and album.status != lifecycle.DRAFT:
        raise Problem(
            "galleries.last_photos",
            422,
            "An album on the site keeps at least one photo. Unpublish it first, or delete it.",
        )
    for photo in leaving:
        await db.delete(photo)
    if album.cover_id in wanted:
        album.cover_id = None
    await db.flush()
    _in_order(staying)
    await media.release(db, owner=owner(album.id), keep=[photo.image_id for photo in staying])
    return await _photos_changed(db, album, by=by, details={"removed": len(leaving)}, reindex=True)


async def choose_cover(
    db: AsyncSession, album_id: uuid.UUID, photo_id: str | None, *, by: uuid.UUID
) -> dict[str, Any]:
    """The photo that stands for the album, or its first for None."""
    chosen = uuid_of(photo_id, "photo_id") if photo_id is not None else None
    album, photos = await _to_change(db, album_id)
    if chosen is not None and all(photo.id != chosen for photo in photos):
        raise invalid(
            "photo_id", "galleries.photo_not_found", "That photo isn't in the album any more."
        )
    album.cover_id = chosen
    return await _photos_changed(
        db, album, by=by, details={"cover": str(chosen) if chosen else None}
    )
