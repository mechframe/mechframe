"""The media library's logic (`dev plans/contracts/media.md`): upload, replace,
change what an image means, delete, list, and where each is placed.

Files go to the kernel's public bucket before the row that names them, so a
row never points at nothing; a failure after they're stored deletes them. A
replace or a delete takes the old files only once its row is committed
(`after_commit`), since until then the old row may still be the one read.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, audit, revisions, storage
from kernel import people as kernel_people
from media import pictures
from media.models import FILE_VERSIONS, MAX_FILENAME, MediaImage, MediaUse

#: A page of the library.
PAGE = 40
_CURSOR = re.compile(r"(\d{1,20})\.([0-9a-f]{32})")


def now() -> datetime:
    return datetime.now(UTC)


# --- where the files are ---------------------------------------------------------------


def storage_on() -> bool:
    """Whether the public bucket is set, which every upload needs."""
    try:
        storage.public_url("media/x")
    except storage.StorageNotConfigured:
        return False
    return True


def _storage_off() -> Problem:
    return Problem(
        "media.storage_off",
        503,
        "Uploads need the public bucket: set STORAGE_PUBLIC_BUCKET and STORAGE_PUBLIC_URL.",
    )


def file_key(
    image_id: uuid.UUID, file_version: int, content_type: str, width: int | None = None
) -> str:
    extension = pictures.EXTENSIONS[content_type]
    size = "" if width is None else f"-{width}"
    return f"media/{image_id}/{file_version}{size}.{extension}"


def keys(image: MediaImage) -> list[str]:
    """Every file of the image's current version: itself, then each smaller copy."""
    widths: Sequence[int | None] = [None, *pictures.widths_below(image.width)]
    return [file_key(image.id, image.file_version, image.content_type, each) for each in widths]


def _public(key: str) -> str:
    """A file's address in the public bucket; 503 `media.storage_off` while it's off."""
    try:
        return storage.public_url(key)
    except storage.StorageNotConfigured:
        raise _storage_off() from None


def url(image: MediaImage) -> str:
    return _public(file_key(image.id, image.file_version, image.content_type))


def srcset(image: MediaImage) -> str:
    """Each smaller copy below the image's width, then itself, for `<img srcset>`."""
    sized = [
        f"{_public(file_key(image.id, image.file_version, image.content_type, width))} {width}w"
        for width in pictures.widths_below(image.width)
    ]
    return ", ".join([*sized, f"{url(image)} {image.width}w"])


async def put_files(
    image_id: uuid.UUID, file_version: int, prepared: pictures.Prepared
) -> list[str]:
    """The files of a prepared image, stored; their keys."""
    stored: list[str] = []
    try:
        for width, data in [(None, prepared.data), *prepared.sizes]:
            key = file_key(image_id, file_version, prepared.content_type, width)
            await storage.put(key, data, content_type=prepared.content_type, public=True)
            stored.append(key)
    except storage.StorageNotConfigured:
        await _delete(stored)
        raise _storage_off() from None
    except BaseException:
        await _delete(stored)
        raise
    return stored


async def _delete(stored: Sequence[str]) -> None:
    """Files taken out of the bucket, as far as it goes: one that stays is unreachable."""
    for key in stored:
        try:
            await storage.delete(key, public=True)
        except (storage.StorageError, storage.StorageNotConfigured):
            continue


def _when_done(
    db: AsyncSession, *, if_committed: Sequence[str] = (), if_not: Sequence[str] = ()
) -> None:
    """Deletes `if_committed` once the session's outer transaction commits, or
    `if_not` once it ends any other way: a rollback, or a close with none
    (the kernel's get_db). A savepoint's release fires after_commit too, so
    only the outer transaction's end decides (CodeRabbit on #116)."""
    if not (if_committed or if_not):
        return
    state = {"committed": False, "done": False}

    def committed(_: Any) -> None:
        state["committed"] = True

    def ended(_: Any, transaction: Any) -> None:
        if state["done"]:
            return
        if transaction.nested or transaction.parent is not None:
            state["committed"] = False  # a savepoint's own release, not the commit
            return
        state["done"] = True
        gone = list(if_committed if state["committed"] else if_not)
        if gone:
            asyncio.get_running_loop().create_task(_delete(gone))

    sa.event.listen(db.sync_session, "after_commit", committed)
    sa.event.listen(db.sync_session, "after_transaction_end", ended)


def until_committed(db: AsyncSession, stored: Sequence[str]) -> None:
    """Deletes the files `stored` wrote unless the outer transaction commits:
    no file outlives the row that would have named it."""
    _when_done(db, if_not=stored)


def after_commit(db: AsyncSession, stored: Sequence[str]) -> None:
    """Deletes `stored` once the outer transaction commits, and keeps them otherwise."""
    _when_done(db, if_committed=stored)


# --- reading ---------------------------------------------------------------------------


def clean_filename(name: str | None) -> str:
    """The name an upload came with, as a label: one line, no path, at most 150 characters."""
    text = unicodedata.normalize("NFC", name or "")
    text = re.split(r"[\\/]", text)[-1]
    text = "".join(each for each in text if unicodedata.category(each)[0] != "C").strip()
    return text[:MAX_FILENAME] or "image"


async def get(db: AsyncSession, image_id: uuid.UUID, *, lock: bool = False) -> MediaImage:
    query = select(MediaImage).where(MediaImage.id == image_id)
    found = await db.scalar(query.with_for_update() if lock else query)
    if found is None:
        raise Problem("media.image_not_found", 404, "There's no such image in the library.")
    return found


def missing_alt() -> sa.ColumnElement[bool]:
    """An image a screen reader would say nothing of: no alt text, and not decoration."""
    return sa.and_(
        MediaImage.decorative.is_(False),
        or_(MediaImage.alt.is_(None), func.btrim(MediaImage.alt) == ""),
    )


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICRO = timedelta(microseconds=1)


def _bad_cursor() -> Problem:
    return Problem(
        "kernel.invalid_request",
        422,
        "That page doesn't follow on from a list of the library.",
        errors={"cursor": ["Use the next_cursor a page gave."]},
    )


def _cursor_of(image: MediaImage) -> str:
    # Whole microseconds, never through a float, which loses one past 2038 (CodeRabbit on #116).
    micros = (image.created_at - _EPOCH) // _MICRO
    return f"{micros}.{image.id.hex}"


def _moment(cursor: str) -> datetime:
    """The instant a cursor names; 422 for one no page gave."""
    matched = _CURSOR.fullmatch(cursor)
    if matched is None:
        raise _bad_cursor()
    try:
        return _EPOCH + timedelta(microseconds=int(matched[1]))
    except OverflowError:
        raise _bad_cursor() from None


def _after(cursor: str) -> sa.ColumnElement[bool]:
    at = _moment(cursor)
    matched = _CURSOR.fullmatch(cursor)
    if matched is None:  # never: _moment checked it
        raise _bad_cursor()
    after = uuid.UUID(hex=matched[2])
    return or_(
        MediaImage.created_at < at, sa.and_(MediaImage.created_at == at, MediaImage.id < after)
    )


async def page(
    db: AsyncSession, *, cursor: str | None, q: str | None, only_missing_alt: bool
) -> tuple[list[MediaImage], str | None]:
    """The library newest first, `PAGE` at a time."""
    query = select(MediaImage)
    if cursor:
        query = query.where(_after(cursor))
    if q and q.strip():
        like = f"%{q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%"
        query = query.where(or_(MediaImage.filename.ilike(like), MediaImage.alt.ilike(like)))
    if only_missing_alt:
        query = query.where(missing_alt())
    rows = list(
        await db.scalars(
            query.order_by(MediaImage.created_at.desc(), MediaImage.id.desc()).limit(PAGE + 1)
        )
    )
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    return rows, _cursor_of(rows[-1]) if more and rows else None


async def count_missing_alt(db: AsyncSession) -> int:
    return int(
        await db.scalar(select(func.count()).select_from(MediaImage).where(missing_alt())) or 0
    )


async def uses_of(db: AsyncSession, image_id: uuid.UUID) -> list[MediaUse]:
    return list(
        await db.scalars(
            select(MediaUse).where(MediaUse.image_id == image_id).order_by(MediaUse.created_at)
        )
    )


#: Where a trashed thing is restored, or deleted forever.
TRASH = "/admin/trash"


@dataclass(frozen=True)
class Place:
    """Where an image is, as the library shows it."""

    label: str
    link: str
    #: The thing that places it is in the trash: its page is gone, and the image
    #: waits for it (the kernel's hook 15).
    in_trash: bool = False


def _thing(owner: str) -> tuple[str, uuid.UUID] | None:
    """The type and id an owner names, `blog.post:<id>`, or None for one named
    another way."""
    kind, _, ident = owner.partition(":")
    try:
        return kind, uuid.UUID(ident)
    except ValueError:
        return None


async def places_of(db: AsyncSession, image_id: uuid.UUID) -> list[Place]:
    """Each place that shows the image, and each thing in the trash that would."""
    uses = await uses_of(db, image_id)
    things = [_thing(each.owner) for each in uses]
    held: set[tuple[str, uuid.UUID]] = set()
    for kind in {thing[0] for thing in things if thing is not None}:
        ids = [thing[1] for thing in things if thing is not None and thing[0] == kind]
        held |= {(kind, each) for each in await revisions.trashed(db, kind, ids)}
    return [
        (
            Place(f"{use.label}, in Trash", TRASH, in_trash=True)
            if thing in held
            else Place(use.label, use.link)
        )
        for use, thing in zip(uses, things, strict=True)
    ]


async def names(db: AsyncSession, people: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    """The name each uploader goes by: their display name, else their address."""
    found = await kernel_people.by_ids(db, people)
    return {each.id: each.display_name or each.email for each in found.values()}


def as_answer(
    image: MediaImage, named: dict[uuid.UUID, str], uses: list[Place] | None = None
) -> dict[str, Any]:
    shown: dict[str, Any] = {
        "id": str(image.id),
        "url": url(image),
        "srcset": srcset(image),
        "width": image.width,
        "height": image.height,
        "bytes": image.byte_count,
        "content_type": image.content_type,
        "filename": image.filename,
        "alt": image.alt,
        "decorative": image.decorative,
        "uploaded_by": named.get(image.uploaded_by) if image.uploaded_by else None,
        "created_at": image.created_at.isoformat(),
        "version": image.version,
    }
    if uses is not None:
        shown["uses"] = [{"label": each.label, "link": each.link} for each in uses]
    return shown


# --- changing --------------------------------------------------------------------------


async def _prepared(data: bytes) -> pictures.Prepared:
    try:
        return await asyncio.to_thread(pictures.prepare, data)
    except pictures.Refused as refused:
        raise Problem(refused.code, refused.status, str(refused)) from None


async def _by_sha(db: AsyncSession, sha256: str) -> MediaImage | None:
    found: MediaImage | None = await db.scalar(
        select(MediaImage).where(MediaImage.sha256 == sha256)
    )
    return found


async def upload(
    db: AsyncSession, data: bytes, *, filename: str | None, by: uuid.UUID | None
) -> tuple[MediaImage, bool]:
    """The image for an upload, stored now (`True`) or found already stored (`False`)."""
    if not storage_on():
        raise _storage_off()
    prepared = await _prepared(data)
    found = await _by_sha(db, prepared.sha256)
    if found is not None:
        return found, False
    image_id = uuid.uuid4()
    stored = await put_files(image_id, 1, prepared)
    at = now()
    image = MediaImage(
        id=image_id,
        version=1,
        file_version=1,
        content_type=prepared.content_type,
        sha256=prepared.sha256,
        width=prepared.width,
        height=prepared.height,
        byte_count=len(prepared.data),
        filename=clean_filename(filename),
        alt=None,
        decorative=False,
        uploaded_by=by,
        created_at=at,
        updated_at=at,
    )
    try:
        async with db.begin_nested():
            db.add(image)
    except IntegrityError:
        # The same image, uploaded at once by someone else: theirs is the one kept.
        await _delete(stored)
        found = await _by_sha(db, prepared.sha256)
        if found is None:
            raise
        return found, False
    except BaseException:
        await _delete(stored)
        raise
    until_committed(db, stored)  # before anything else can fail (CodeRabbit on #116)
    # Not the file's name: the audit log refuses some of what a name may hold (CodeRabbit on #116).
    audit.record(db, "media.image.uploaded", actor=by, target=("media.image", image.id))
    return image, True


async def replace(
    db: AsyncSession,
    image_id: uuid.UUID,
    data: bytes,
    *,
    filename: str | None,
    by: uuid.UUID | None,
) -> MediaImage:
    """The image with a new file under the same id: every page that places it shows it."""
    if not storage_on():
        raise _storage_off()
    prepared = await _prepared(data)
    image = await get(db, image_id, lock=True)
    if prepared.sha256 == image.sha256:
        return image
    other = await _by_sha(db, prepared.sha256)
    if other is not None:
        raise Problem(
            "media.already_in_library",
            409,
            "That image is already in the library: place that one instead.",
            extra={"id": str(other.id)},
        )
    old = keys(image)
    # A version no try has had, rolled back or not (CodeRabbit on #116).
    version = int(await db.scalar(select(FILE_VERSIONS.next_value())) or 0)
    stored = await put_files(image.id, version, prepared)
    until_committed(db, stored)  # before anything else can fail (CodeRabbit on #116)
    try:
        image.file_version = version
        image.version += 1
        image.content_type = prepared.content_type
        image.sha256 = prepared.sha256
        image.width = prepared.width
        image.height = prepared.height
        image.byte_count = len(prepared.data)
        image.filename = clean_filename(filename)
        image.updated_at = now()
        await db.flush()
    except BaseException:
        await _delete(stored)
        raise
    audit.record(db, "media.image.replaced", actor=by, target=("media.image", image.id))
    after_commit(db, old)
    return image


_LINE_BREAKS = (chr(0x85), chr(0x2028), chr(0x2029))


async def change(
    db: AsyncSession,
    image_id: uuid.UUID,
    *,
    version: int,
    alt: str | None,
    decorative: bool,
    by: uuid.UUID | None,
) -> MediaImage:
    """What an image means: its alt text, or that it's only decoration."""
    image = await get(db, image_id, lock=True)
    if version != image.version:
        raise Problem(
            "media.changed",
            409,
            "Someone changed this image since you opened it. Here is how it reads now.",
            extra={"version": image.version, "alt": image.alt, "decorative": image.decorative},
        )
    said = (alt or "").strip()
    if any(unicodedata.category(each) == "Cc" or each in _LINE_BREAKS for each in said):
        raise Problem(
            "kernel.invalid_request",
            422,
            "Alt text is one line.",
            errors={"alt": ["Alt text is one line, with no line breaks or control characters."]},
        )
    if decorative and said:
        raise Problem(
            "kernel.invalid_request",
            422,
            "A picture that's only decoration has no alt text.",
            errors={"alt": ["Leave it empty, or untick Only decoration."]},
        )
    image.alt = said or None
    image.decorative = decorative
    image.version += 1
    image.updated_at = now()
    await db.flush()
    audit.record(
        db,
        "media.image.described",
        actor=by,
        target=("media.image", image.id),
        details={"decorative": decorative},
    )
    return image


async def delete(db: AsyncSession, image_id: uuid.UUID, *, by: uuid.UUID | None) -> None:
    """The image gone, once nothing places it; its files after the commit."""
    image = await get(db, image_id, lock=True)
    uses = await places_of(db, image_id)
    if uses:
        raise Problem(
            "media.in_use",
            409,
            (
                "Something in Trash still uses that image. Delete that forever first, or wait: "
                "Trash lets go of it after 30 days."
                if all(each.in_trash for each in uses)
                else "That image is in use. Take it off those pages first."
            ),
            extra={"uses": [{"label": each.label, "link": each.link} for each in uses]},
        )
    gone = keys(image)
    await db.delete(image)
    await db.flush()
    audit.record(db, "media.image.deleted", actor=by, target=("media.image", image_id))
    after_commit(db, gone)
