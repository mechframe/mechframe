"""media 0.2.0's videos (`dev plans/contracts/video-and-players.md` §2 D,
decision 0083): uploaded straight to the public bucket through the kernel's
tickets (`kernel.uploads`, decision 0080), each with its first frame as its
own poster, captions, and an optional YouTube link.

The browser asks for a ticket (`begin`), PUTs the file to the bucket itself,
then sends what it read of the file and its first frame (`create`): the
ticket is finished there, its file copied to the video's key and checked to
start as MP4 or WebM. The frame is checked as an image upload is and kept
beside it, never listed in Images. A poster picked from Images is a use of
that image, so the image can't go while the video shows it. A video can't be
deleted while another module places it: they say where through hook 11's
`USES` (decision 0081), which `kernel.refs.uses` asks.

A replace (media 0.2.4, `dev plans/contracts/video-replace.md`) takes a
ticket begun under the video's own id, so its file lands at the video's own
key, and keeps everything staff set: only the file, its measures and its
first frame change. The old files go a day later (`media.delete_files`), so
a page already playing them plays to the end.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import sqlalchemy as sa
from embeds.public import recognise
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, audit, clock, jobs, refs, storage, uploads
from media import pictures, public, service
from media.models import FILE_VERSIONS, MAX_TITLE, VIDEO_TYPES, MediaImage, MediaVideo

MB = 1024 * 1024
#: The largest video taken (the contract's 500 MB).
MAX_BYTES = 500 * MB
#: The largest captions file taken.
MAX_CAPTIONS_BYTES = 1 * MB
#: A page of the list.
PAGE = 40
#: The most ids one public read answers.
MAX_PUBLIC_IDS = 50
#: A thing of media's, as hook 11 names it.
TYPE = "media.video"
#: The job that deletes a replaced video's old files (`jobs.py`).
DELETE_FILES = "media.delete_files"
#: How long a replaced video's old files stay: a page already playing one plays to the end.
KEEP_REPLACED = timedelta(days=1)
WATCH = "https://www.youtube.com/watch?v="

#: A video's file: its id, then `replace-` when a replace brought it. The key says so
#: itself, so a replace's ticket is known as one even once its video is deleted.
_KEY = re.compile(r"media/videos/([0-9a-f-]{36})/(replace-)?[0-9a-f]{32}\.(?:mp4|webm)")
_CURSOR = re.compile(r"(\d{1,20})\.([0-9a-f]{32})")
_PLAYER = re.compile(r"/embed/([A-Za-z0-9_-]{11})(?:\?|$)", re.ASCII)
_VIDEOS = frozenset({"video", "short"})
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICRO = timedelta(microseconds=1)
_BOM = b"\xef\xbb\xbf"


def now() -> datetime:
    return datetime.now(UTC)


# --- what a file is --------------------------------------------------------------------


def kind_of(head: bytes) -> str | None:
    """The video type a file's first bytes say it is: an MP4's `ftyp` box, or
    WebM's EBML header; None for anything else."""
    if head[4:8] == b"ftyp":
        return "video/mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    return None


def is_webvtt(data: bytes) -> bool:
    """Whether `data` is a WebVTT file: UTF-8, starting `WEBVTT` (after a byte
    order mark, if any), then a space, a tab, a line break, or nothing."""
    body = data.removeprefix(_BOM)
    if not body.startswith(b"WEBVTT"):
        return False
    rest = body[6:7]
    if rest not in (b"", b" ", b"\t", b"\n", b"\r"):
        return False
    try:
        body.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def youtube_id(url: str) -> str | None:
    """The id of the one YouTube video `url` is, as embeds reads it, or None."""
    found = recognise(url)
    if found is None or found.provider != "youtube" or found.kind not in _VIDEOS:
        return None
    match = _PLAYER.search(found.player)
    return match.group(1) if match else None


def length(duration_ms: int) -> str:
    """A video's length as people read it: "3:12", or "1:02:05"."""
    seconds = max(0, round(duration_ms / 1000))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def line(video: MediaVideo) -> str:
    """What hook 11 says under a video's title."""
    said = f"Uploaded, {length(video.duration_ms)}"
    if video.youtube_id:
        return f"{said}, and its YouTube link"
    if video.captions_key:
        return f"{said}, with captions"
    return f"{said}, no captions yet"


# --- where its files are ---------------------------------------------------------------


def frame_key(video: MediaVideo, width: int) -> str:
    return f"media/videos/{video.id}/frame-{video.frame_version}-{width}.webp"


def frame_widths(video: MediaVideo) -> list[int]:
    """The widths its first frame is kept at: its own, and each smaller copy."""
    width, _ = pictures.frame_size(video.width, video.height)
    return [*pictures.widths_below(width), width]


def keys(video: MediaVideo) -> list[str]:
    """Every file the video has: itself, its frame and copies, its captions."""
    found = [video.key]
    if video.frame_version is not None:
        found += [frame_key(video, each) for each in frame_widths(video)]
    if video.captions_key:
        found.append(video.captions_key)
    return found


def public_url(key: str) -> str:
    try:
        return storage.public_url(key)
    except storage.StorageNotConfigured:
        raise service._storage_off() from None


def frame(video: MediaVideo) -> dict[str, Any] | None:
    """Its first frame as a picture to draw, or None while it has none."""
    if video.frame_version is None:
        return None
    width, height = pictures.frame_size(video.width, video.height)
    sizes = frame_widths(video)
    return {
        "url": public_url(frame_key(video, width)),
        "srcset": ", ".join(f"{public_url(frame_key(video, each))} {each}w" for each in sizes),
        "width": width,
        "height": height,
    }


def poster(video: MediaVideo, picked: public.Picture | None) -> dict[str, Any] | None:
    """What shows before it plays: the image picked from Images, else its first frame."""
    if picked is not None:
        return {
            "url": picked.url,
            "srcset": picked.srcset,
            "width": picked.width,
            "height": picked.height,
        }
    return frame(video)


def smallest(video: MediaVideo, picked: public.Picture | None) -> str | None:
    """The poster's smallest copy, for a list's small picture."""
    shown = poster(video, picked)
    if shown is None:
        return None
    first = str(shown["srcset"]).split(",")[0].strip()
    return first.rsplit(" ", 1)[0] if first else str(shown["url"])


# --- reading ---------------------------------------------------------------------------


def _not_found() -> Problem:
    return Problem("media.video_not_found", 404, "There's no such video in the library.")


async def get(db: AsyncSession, video_id: uuid.UUID, *, lock: bool = False) -> MediaVideo:
    query = select(MediaVideo).where(MediaVideo.id == video_id)
    found = await db.scalar(query.with_for_update() if lock else query)
    if found is None:
        raise _not_found()
    return found


def no_captions() -> sa.ColumnElement[bool]:
    return MediaVideo.captions_key.is_(None)


def _bad_cursor() -> Problem:
    return Problem(
        "kernel.invalid_request",
        422,
        "That page doesn't follow on from a list of the videos.",
        errors={"cursor": ["Use the next_cursor a page gave."]},
    )


def _cursor_of(video: MediaVideo) -> str:
    micros = (video.created_at - _EPOCH) // _MICRO
    return f"{micros}.{video.id.hex}"


def _after(cursor: str) -> sa.ColumnElement[bool]:
    matched = _CURSOR.fullmatch(cursor)
    if matched is None:
        raise _bad_cursor()
    try:
        at = _EPOCH + timedelta(microseconds=int(matched[1]))
    except OverflowError:
        raise _bad_cursor() from None
    after = uuid.UUID(hex=matched[2])
    return or_(
        MediaVideo.created_at < at, sa.and_(MediaVideo.created_at == at, MediaVideo.id < after)
    )


async def page(
    db: AsyncSession, *, cursor: str | None, q: str | None, only_no_captions: bool
) -> tuple[list[MediaVideo], str | None]:
    """The videos newest first, `PAGE` at a time: by title or file name (`q`),
    or only those without captions."""
    query = select(MediaVideo)
    if cursor:
        query = query.where(_after(cursor))
    if q and q.strip():
        like = f"%{q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%"
        query = query.where(or_(MediaVideo.title.ilike(like), MediaVideo.filename.ilike(like)))
    if only_no_captions:
        query = query.where(no_captions())
    rows = list(
        await db.scalars(
            query.order_by(MediaVideo.created_at.desc(), MediaVideo.id.desc()).limit(PAGE + 1)
        )
    )
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    return rows, _cursor_of(rows[-1]) if more and rows else None


async def count_no_captions(db: AsyncSession) -> int:
    return int(
        await db.scalar(select(func.count()).select_from(MediaVideo).where(no_captions())) or 0
    )


async def posters(
    db: AsyncSession, videos: Iterable[MediaVideo]
) -> dict[uuid.UUID, public.Picture]:
    """The pictures picked as their posters, by image id."""
    wanted = {each.poster_image_id for each in videos if each.poster_image_id}
    return await public.pictures(db, wanted) if wanted else {}


async def names(db: AsyncSession, people: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    return await service.names(db, people)


def as_answer(
    video: MediaVideo,
    named: dict[uuid.UUID, str],
    pictured: dict[uuid.UUID, public.Picture],
    used_in: list[refs.Use] | None = None,
) -> dict[str, Any]:
    picked = pictured.get(video.poster_image_id) if video.poster_image_id else None
    shown: dict[str, Any] = {
        "id": str(video.id),
        "version": video.version,
        "title": video.title,
        "src": public_url(video.key),
        "content_type": video.content_type,
        "bytes": video.byte_count,
        "duration_ms": video.duration_ms,
        "width": video.width,
        "height": video.height,
        "filename": video.filename,
        "poster": poster(video, picked),
        "poster_image_id": str(video.poster_image_id) if video.poster_image_id else None,
        "captions": public_url(video.captions_key) if video.captions_key else None,
        "youtube_url": video.youtube_url,
        "youtube_id": video.youtube_id,
        "uploaded_by": (
            {"id": str(video.uploaded_by), "name": named.get(video.uploaded_by, "")}
            if video.uploaded_by
            else None
        ),
        "created_at": video.created_at.isoformat(),
    }
    if used_in is not None:
        shown["used_in"] = [{"label": each.label, "link": each.link} for each in used_in]
    return shown


def as_public(video: MediaVideo, pictured: dict[uuid.UUID, public.Picture]) -> dict[str, Any]:
    picked = pictured.get(video.poster_image_id) if video.poster_image_id else None
    return {
        "id": str(video.id),
        "title": video.title,
        "src": public_url(video.key),
        "type": video.content_type,
        "poster": poster(video, picked),
        "captions": public_url(video.captions_key) if video.captions_key else None,
        "duration_ms": video.duration_ms,
        "width": video.width,
        "height": video.height,
        "youtube_id": video.youtube_id,
    }


async def used_in(
    db: AsyncSession, video_id: uuid.UUID, *, deleting: bool = False
) -> list[refs.Use]:
    """Where other modules place the video (hook 11's `USES`). `deleting`
    holds off a save placing it until the delete's transaction ends, so the
    save then finds it gone (decision 0092)."""
    return (await refs.uses(db, TYPE, [video_id], deleting=deleting)).get(video_id, [])


async def find(db: AsyncSession, ids: Sequence[uuid.UUID]) -> list[MediaVideo]:
    if not ids:
        return []
    return list(await db.scalars(select(MediaVideo).where(MediaVideo.id.in_(ids))))


# --- uploading -------------------------------------------------------------------------


def _title(title: str) -> str:
    said = " ".join(title.split())
    if not 1 <= len(said) <= MAX_TITLE:
        raise Problem(
            "kernel.invalid_request",
            422,
            "A video needs a title.",
            errors={"title": [f"Give it a title of 1 to {MAX_TITLE} characters."]},
        )
    return said


async def begin(
    db: AsyncSession,
    *,
    filename: str,
    content_type: str,
    size: int,
    by: uuid.UUID,
    video_id: uuid.UUID | None = None,
) -> uploads.Ticket:
    """A ticket to PUT one video straight to the public bucket: 415
    `media.not_video` for a type that isn't MP4 or WebM, 413
    `media.video_too_large` past 500 MB, 503 `media.storage_off`. With
    `video_id`, a replace's: its file lands under that video's id, its name
    marked `replace-` (404 `media.video_not_found`)."""
    if video_id is not None:
        await get(db, video_id)
    if content_type not in VIDEO_TYPES:
        raise Problem(
            "media.not_video",
            415,
            "Videos here are MP4 or WebM. Export it as an MP4 (H.264 and AAC) and upload that.",
        )
    if size > MAX_BYTES:
        raise Problem(
            "media.video_too_large",
            413,
            "A video can be up to 500 MB. Export a smaller copy (MP4, H.264 and AAC) and upload that.",
            extra={"max_bytes": MAX_BYTES},
        )
    if not service.storage_on():
        raise service._storage_off()
    extension = VIDEO_TYPES[content_type][0]
    folder = f"{video_id}/replace-" if video_id is not None else f"{uuid.uuid4()}/"
    key = f"media/videos/{folder}{uuid.uuid4().hex}.{extension}"
    return await uploads.begin(
        db,
        module="media",
        key=key,
        content_type=content_type,
        size=size,
        max_bytes=MAX_BYTES,
        public=True,
        filename=service.clean_filename(filename),
        by=by,
        parts=True,
    )


async def _for_video(
    db: AsyncSession, ticket_id: uuid.UUID, by: uuid.UUID, video_id: uuid.UUID | None
) -> None:
    """With `video_id`, only a replace's ticket begun for that video: any other
    is 404 `kernel.upload_not_found`, as the kernel answers."""
    if video_id is not None:
        key = await uploads.key_of(db, ticket_id, module="media", by=by)
        if key is None or not key.startswith(f"media/videos/{video_id}/"):
            raise Problem("kernel.upload_not_found", 404, "There's no such upload.")


async def _for_new(db: AsyncSession, ticket_id: uuid.UUID, by: uuid.UUID) -> None:
    """Never a replace's ticket, whose routes take a permission of their own,
    whether or not its video is still there: 404 `kernel.upload_not_found`, as
    the kernel answers (CodeRabbit and cubic on #292)."""
    key = await uploads.key_of(db, ticket_id, module="media", by=by)
    matched = _KEY.fullmatch(key or "")
    if matched is None or matched[2]:
        raise Problem("kernel.upload_not_found", 404, "There's no such upload.")


async def part_links(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    numbers: list[int],
    *,
    by: uuid.UUID,
    video_id: uuid.UUID | None = None,
) -> list[uploads.PartLink]:
    """A link for each of these parts of a big video (decision 0115), with
    `video_id` a replace's for that video only, without it a new video's only:
    422 `kernel.upload_part` for a part it doesn't have."""
    if video_id is None:
        await _for_new(db, ticket_id, by)
    else:
        await _for_video(db, ticket_id, by, video_id)
    return await uploads.part_links(db, ticket_id, module="media", by=by, numbers=numbers)


async def cancel(
    db: AsyncSession, ticket_id: uuid.UUID, *, by: uuid.UUID, video_id: uuid.UUID | None = None
) -> None:
    """The upload given up; with `video_id`, a replace's for that video only."""
    await _for_video(db, ticket_id, by, video_id)
    await uploads.cancel(db, ticket_id, module="media", by=by)


async def _frame_files(video: MediaVideo, prepared: pictures.Prepared) -> list[str]:
    stored: list[str] = []
    try:
        for width, data in [(prepared.width, prepared.data), *prepared.sizes]:
            key = frame_key(video, width)
            await storage.put(key, data, content_type="image/webp", public=True)
            stored.append(key)
    except storage.StorageNotConfigured:
        await service._delete(stored)
        raise service._storage_off() from None
    except BaseException:
        await service._delete(stored)
        raise
    return stored


async def _landed(
    db: AsyncSession, upload_id: uuid.UUID, *, by: uuid.UUID
) -> tuple[uploads.Landed, uuid.UUID]:
    """The ticket finished: its file copied to the video's key, or its parts
    joined there, and checked to start as the MP4 or WebM it said (422
    `kernel.upload_mismatch`, the file gone). Gives what landed and the video
    id its key is under. Until the commit that file is the ticket's, not the
    video's: a rollback leaves it for the next try, as it's all that's left of
    joined parts, and the ticket's cancel or prune takes it (CodeRabbit on #292)."""
    seen: dict[str, str | None] = {}

    def looks_like(head: bytes) -> bool:
        seen["kind"] = kind_of(head)
        return seen["kind"] is not None

    landed = await uploads.finish(db, upload_id, module="media", by=by, looks_like=looks_like)
    matched = _KEY.fullmatch(landed.key)
    if seen.get("kind") != landed.content_type or matched is None:
        await service._delete([landed.key])
        raise _mismatch()
    return landed, uuid.UUID(matched[1])


def _mismatch() -> Problem:
    return Problem(
        "kernel.upload_mismatch",
        422,
        "What arrived isn't the file this upload was for, so it was deleted.",
    )


def _prepared_frame(frame_data: bytes, width: int, height: int) -> pictures.Prepared:
    try:
        return pictures.prepare_frame(frame_data, width, height)
    except pictures.Refused as refused:
        raise Problem(
            refused.code,
            refused.status,
            f"The video's first frame couldn't be kept: {refused}",
        ) from None


async def create(
    db: AsyncSession,
    *,
    upload_id: uuid.UUID,
    title: str,
    duration_ms: int,
    width: int,
    height: int,
    frame_data: bytes,
    by: uuid.UUID,
) -> MediaVideo:
    """The video a finished ticket landed, with its first frame as its poster.
    The frame is checked first, so a refused one keeps nothing; then the
    ticket's file is copied to the video's key and checked to be the MP4 or
    WebM it said (422 `kernel.upload_mismatch`, the file gone). A replace's
    ticket makes no video: 404 `kernel.upload_not_found`."""
    said = _title(title)
    prepared = await asyncio.to_thread(_prepared_frame, frame_data, width, height)
    await _for_new(db, upload_id, by)
    landed, video_id = await _landed(db, upload_id, by=by)
    at = now()
    video = MediaVideo(
        id=video_id,
        version=1,
        key=landed.key,
        content_type=landed.content_type,
        byte_count=landed.size,
        duration_ms=duration_ms,
        width=width,
        height=height,
        filename=service.clean_filename(
            landed.filename or f"video.{VIDEO_TYPES[landed.content_type][0]}"
        ),
        title=said,
        poster_image_id=None,
        frame_version=1,
        captions_key=None,
        youtube_url=None,
        youtube_id=None,
        uploaded_by=by,
        created_at=at,
        updated_at=at,
    )
    stored = await _frame_files(video, prepared)
    service.until_committed(db, stored)
    db.add(video)
    await db.flush()
    audit.record(db, "media.video.uploaded", actor=by, target=(TYPE, video.id))
    return video


async def replace(
    db: AsyncSession,
    video_id: uuid.UUID,
    *,
    upload_id: uuid.UUID,
    duration_ms: int,
    width: int,
    height: int,
    frame_data: bytes,
    by: uuid.UUID,
) -> MediaVideo:
    """The video with a new file under the same id: every player that places
    it plays the new one. The frame is checked first, then the ticket's file,
    which must have been begun for this video (422 `kernel.upload_mismatch`
    otherwise, the file gone). Its title, poster pick, captions and YouTube
    link stay; its first frame is made again from the new file. The old file
    and frame go a day after the commit (`media.delete_files`)."""
    await get(db, video_id)
    prepared = await asyncio.to_thread(_prepared_frame, frame_data, width, height)
    landed, landed_for = await _landed(db, upload_id, by=by)
    if landed_for != video_id:
        await service._delete([landed.key])
        raise _mismatch()
    video = await get(db, video_id, lock=True)
    old = [
        video.key,
        *(
            [frame_key(video, each) for each in frame_widths(video)]
            if video.frame_version is not None
            else []
        ),
    ]
    # A version no try has had, rolled back or not, as an image's replace takes.
    video.frame_version = int(await db.scalar(select(FILE_VERSIONS.next_value())) or 0)
    video.width, video.height, video.duration_ms = width, height, duration_ms
    stored = await _frame_files(video, prepared)
    service.until_committed(db, stored)
    video.key = landed.key
    video.content_type = landed.content_type
    video.byte_count = landed.size
    video.filename = service.clean_filename(
        landed.filename or f"video.{VIDEO_TYPES[landed.content_type][0]}"
    )
    video.version += 1
    video.updated_at = now()
    await db.flush()
    await jobs.enqueue(db, DELETE_FILES, {"keys": old}, run_at=clock.now() + KEEP_REPLACED)
    audit.record(db, "media.video.replaced", actor=by, target=(TYPE, video.id))
    return video


# --- changing --------------------------------------------------------------------------


def _owner(video: MediaVideo) -> str:
    """The video as a user of its poster image, in `media_use`."""
    return f"{TYPE}:{video.id}"


def link(video_id: uuid.UUID) -> str:
    """The video on the admin."""
    return f"/admin/media?tab=video&video={video_id}"


def _changed(video: MediaVideo) -> Problem:
    return Problem(
        "media.changed",
        409,
        "Someone changed this video since you opened it. Here is how it reads now.",
        extra={"version": video.version},
    )


async def change(
    db: AsyncSession,
    video_id: uuid.UUID,
    *,
    version: int,
    given: dict[str, Any],
    by: uuid.UUID,
) -> MediaVideo:
    """Its title, its poster (an image from Images, or None for its first
    frame) and its YouTube link (None clears it), each only when `given`
    names it; 409 `media.changed` on a stale `version`, 422
    `media.not_youtube` for a link that isn't one YouTube video."""
    video = await get(db, video_id, lock=True)
    if version != video.version:
        raise _changed(video)
    if "title" in given:
        video.title = _title(str(given["title"] or ""))
    if "youtube_url" in given:
        url = given["youtube_url"]
        if url is None or not str(url).strip():
            video.youtube_url = video.youtube_id = None
        else:
            found = youtube_id(str(url).strip())
            if found is None:
                raise Problem(
                    "media.not_youtube",
                    422,
                    "That isn't a link to one YouTube video.",
                    errors={"youtube_url": ["Paste the video's link from YouTube's Share button."]},
                )
            video.youtube_url, video.youtube_id = WATCH + found, found
    if "poster_image_id" in given:
        picked = given["poster_image_id"]
        if (
            picked is not None
            and await db.scalar(select(MediaImage.id).where(MediaImage.id == picked)) is None
        ):
            raise Problem("media.image_not_found", 404, "There's no such image in the library.")
        video.poster_image_id = picked
    if video.poster_image_id is not None:
        await public.use(
            db, video.poster_image_id, owner=_owner(video), label=video.title, link=link(video.id)
        )
    await public.release(
        db, owner=_owner(video), keep=[video.poster_image_id] if video.poster_image_id else []
    )
    video.version += 1
    video.updated_at = now()
    await db.flush()
    audit.record(
        db,
        "media.video.changed",
        actor=by,
        target=(TYPE, video.id),
        details={"fields": sorted(given)},
    )
    return video


async def set_captions(
    db: AsyncSession, video_id: uuid.UUID, data: bytes, *, by: uuid.UUID
) -> MediaVideo:
    """A WebVTT file of up to 1 MB as its captions, replacing any it had;
    422 `media.not_webvtt` for anything else."""
    if len(data) > MAX_CAPTIONS_BYTES or not is_webvtt(data):
        raise Problem(
            "media.not_webvtt",
            422,
            "Captions here are a WebVTT file (.vtt) of up to 1 MB. Export them as WebVTT and "
            "upload that.",
        )
    if not service.storage_on():
        raise service._storage_off()
    video = await get(db, video_id, lock=True)
    old = video.captions_key
    key = f"media/videos/{video.id}/{uuid.uuid4().hex}.vtt"
    stem = video.filename.rsplit(".", 1)[0] or "captions"
    try:
        await storage.put(key, data, content_type="text/vtt", public=True, filename=f"{stem}.vtt")
    except storage.StorageNotConfigured:
        raise service._storage_off() from None
    service.until_committed(db, [key])
    video.captions_key = key
    video.version += 1
    video.updated_at = now()
    await db.flush()
    audit.record(db, "media.video.captioned", actor=by, target=(TYPE, video.id))
    if old:
        service.after_commit(db, [old])
    return video


async def remove_captions(db: AsyncSession, video_id: uuid.UUID, *, by: uuid.UUID) -> MediaVideo:
    video = await get(db, video_id, lock=True)
    old = video.captions_key
    if old is None:
        return video
    video.captions_key = None
    video.version += 1
    video.updated_at = now()
    await db.flush()
    audit.record(db, "media.video.uncaptioned", actor=by, target=(TYPE, video.id))
    service.after_commit(db, [old])
    return video


async def delete(db: AsyncSession, video_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """The video gone, once nothing places it (409 `media.in_use` naming the
    places); its files after the commit."""
    video = await get(db, video_id, lock=True)
    places = await used_in(db, video_id, deleting=True)
    if places:
        raise Problem(
            "media.in_use",
            409,
            "That video is in use. Take it off those players first.",
            extra={"uses": [{"label": each.label, "link": each.link} for each in places]},
        )
    gone = keys(video)
    await public.release(db, owner=_owner(video))
    await db.delete(video)
    await db.flush()
    audit.record(db, "media.video.deleted", actor=by, target=(TYPE, video_id))
    service.after_commit(db, gone)
