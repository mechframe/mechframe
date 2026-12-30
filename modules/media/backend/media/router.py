"""The media library's routes (`dev plans/contracts/media.md` §2), mounted by
the kernel at /api/media behind require_module("media"). All are staff's: the
images themselves are served from the public bucket, not from here."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, answer, get_db, public, require_permission, uploads
from media import pictures, service, videos
from media.schemas import (
    Image,
    ImageChange,
    ImagePage,
    PublicVideos,
    Video,
    VideoChange,
    VideoPage,
    VideoPartLinks,
    VideoPartNumbers,
    VideoTicket,
    VideoUploadStart,
)

router = APIRouter()

UPLOAD = require_permission("media.image.upload")
MANAGE = require_permission("media.image.manage")
VIDEO_UPLOAD = require_permission("media.video.upload")
VIDEO_MANAGE = require_permission("media.video.manage")
#: The public read's answer may be kept a minute.
CACHE = "public, max-age=60"
#: A video's measures as the browser read them: about 24 days long, 16384 px a side at most.
MAX_DURATION_MS = 2**31 - 1
MAX_SIDE = 16384


async def _read(file: UploadFile) -> bytes:
    """The upload's bytes, reading one past the limit at most, so a huge one costs nothing more."""
    data = await file.read(pictures.MAX_UPLOAD_BYTES + 1)
    return bytes(data)


async def _shown(db: AsyncSession, image: Any, *, uses: bool = False) -> dict[str, Any]:
    named = await service.names(db, {image.uploaded_by} if image.uploaded_by else set())
    placed = await service.places_of(db, image.id) if uses else None
    return service.as_answer(image, named, placed)


@router.post(
    "/admin/images",
    response_model=Image,
    status_code=201,
    responses={200: {"model": Image, "description": "The same image, already in the library"}},
)
async def upload_image(
    file: Annotated[UploadFile, File()],
    user: Any = Depends(UPLOAD),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """An image into the library: 201 when it's new, 200 with the one stored when it's there."""
    image, made = await service.upload(db, await _read(file), filename=file.filename, by=user.id)
    shown = await _shown(db, image)
    await db.commit()
    return answer(Image, shown, status_code=201 if made else 200)


@router.get("/admin/images", response_model=ImagePage, dependencies=[Depends(UPLOAD)])
async def list_images(
    cursor: str | None = None,
    q: str | None = None,
    missing_alt: bool = False,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The library newest first, 40 at a time: by its name or alt text (`q`), or only those without alt text."""
    rows, next_cursor = await service.page(db, cursor=cursor, q=q, only_missing_alt=missing_alt)
    named = await service.names(db, {row.uploaded_by for row in rows if row.uploaded_by})
    return {
        "items": [service.as_answer(row, named) for row in rows],
        "next_cursor": next_cursor,
        "missing_alt": await service.count_missing_alt(db),
    }


@router.get("/admin/images/{image_id}", response_model=Image, dependencies=[Depends(UPLOAD)])
async def read_image(image_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One image, with where it's placed."""
    return await _shown(db, await service.get(db, image_id), uses=True)


@router.patch("/admin/images/{image_id}", response_model=Image)
async def change_image(
    image_id: uuid.UUID,
    body: ImageChange,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Its alt text, or that it's only decoration; 409 `media.changed` on a stale `version`."""
    image = await service.change(
        db, image_id, version=body.version, alt=body.alt, decorative=body.decorative, by=user.id
    )
    shown = await _shown(db, image, uses=True)
    await db.commit()
    return shown


@router.put("/admin/images/{image_id}/file", response_model=Image)
async def replace_image(
    image_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A new file under the same id: every page that places it shows the new one."""
    image = await service.replace(
        db, image_id, await _read(file), filename=file.filename, by=user.id
    )
    shown = await _shown(db, image, uses=True)
    await db.commit()
    return shown


@router.delete("/admin/images/{image_id}", status_code=204)
async def delete_image(
    image_id: uuid.UUID, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> Response:
    """Gone, once nothing places it; 409 `media.in_use` naming the uses until then."""
    await service.delete(db, image_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


# --- videos (media 0.2.0) ----------------------------------------------------------------


async def _video_shown(db: AsyncSession, video: Any, *, uses: bool) -> dict[str, Any]:
    named = await videos.names(db, {video.uploaded_by} if video.uploaded_by else set())
    pictured = await videos.posters(db, [video])
    used = await videos.used_in(db, video.id) if uses else None
    return videos.as_answer(video, named, pictured, used)


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise Problem(
            "kernel.invalid_request", 422, "That isn't an id.", errors={field: ["Give an id."]}
        ) from None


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
    return answer(VideoTicket, shown, status_code=201)


def _links(links: list[uploads.PartLink]) -> Response:
    shown = [{"number": link.number, "url": link.url} for link in links]
    return answer(VideoPartLinks, {"links": shown})


@router.post("/admin/videos/uploads", response_model=VideoTicket, status_code=201)
async def begin_video_upload(
    body: VideoUploadStart, user: Any = Depends(VIDEO_UPLOAD), db: AsyncSession = Depends(get_db)
) -> Response:
    """A ticket to PUT one video straight to the bucket: 413 `media.video_too_large`
    past 500 MB, 415 `media.not_video` for a type that isn't MP4 or WebM."""
    ticket = await videos.begin(
        db, filename=body.filename, content_type=body.content_type, size=body.size, by=user.id
    )
    await db.commit()
    return _ticket(ticket)


@router.post("/admin/videos/uploads/{upload_id}/parts", response_model=VideoPartLinks)
async def link_video_parts(
    upload_id: uuid.UUID,
    body: VideoPartNumbers,
    user: Any = Depends(VIDEO_UPLOAD),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A link for each of these parts of a big video, each for its part's exact
    length, good for 15 minutes and asked for again on each try: 404
    `kernel.upload_not_found`, a replace's ticket included, 422
    `kernel.upload_part` for a part it doesn't have."""
    return _links(await videos.part_links(db, upload_id, body.numbers, by=user.id))


@router.delete("/admin/videos/uploads/{upload_id}", status_code=204)
async def cancel_video_upload(
    upload_id: uuid.UUID, user: Any = Depends(VIDEO_UPLOAD), db: AsyncSession = Depends(get_db)
) -> Response:
    """The upload given up: what landed, if anything, gone."""
    await videos.cancel(db, upload_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/videos/{video_id}/uploads", response_model=VideoTicket, status_code=201)
async def begin_video_replace(
    video_id: uuid.UUID,
    body: VideoUploadStart,
    user: Any = Depends(VIDEO_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A ticket to PUT a new file for this video straight to the bucket, under
    its own id: 404 `media.video_not_found`, and an upload's 413 and 415."""
    ticket = await videos.begin(
        db,
        filename=body.filename,
        content_type=body.content_type,
        size=body.size,
        by=user.id,
        video_id=video_id,
    )
    await db.commit()
    return _ticket(ticket)


@router.post("/admin/videos/{video_id}/uploads/{upload_id}/parts", response_model=VideoPartLinks)
async def link_video_replace_parts(
    video_id: uuid.UUID,
    upload_id: uuid.UUID,
    body: VideoPartNumbers,
    user: Any = Depends(VIDEO_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """An upload's part links, for a big file that replaces this video's: 404
    `kernel.upload_not_found` for a ticket that isn't this video's."""
    links = await videos.part_links(db, upload_id, body.numbers, by=user.id, video_id=video_id)
    return _links(links)


@router.delete("/admin/videos/{video_id}/uploads/{upload_id}", status_code=204)
async def cancel_video_replace(
    video_id: uuid.UUID,
    upload_id: uuid.UUID,
    user: Any = Depends(VIDEO_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A replace given up: what landed, if anything, gone."""
    await videos.cancel(db, upload_id, by=user.id, video_id=video_id)
    await db.commit()
    return Response(status_code=204)


@router.put("/admin/videos/{video_id}/file", response_model=Video)
async def replace_video(
    video_id: uuid.UUID,
    upload_id: Annotated[str, Form(max_length=36)],
    duration_ms: Annotated[int, Form(ge=1, le=MAX_DURATION_MS)],
    width: Annotated[int, Form(ge=1, le=MAX_SIDE)],
    height: Annotated[int, Form(ge=1, le=MAX_SIDE)],
    frame: Annotated[UploadFile, File()],
    user: Any = Depends(VIDEO_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A new file under the same id, from a ticket begun for this video: every
    player that places it plays the new one. Its title, poster pick, captions
    and YouTube link stay (422 `kernel.upload_mismatch` for a ticket begun for
    another, or bytes that aren't MP4 or WebM)."""
    video = await videos.replace(
        db,
        video_id,
        upload_id=_uuid(upload_id, "upload_id"),
        duration_ms=duration_ms,
        width=width,
        height=height,
        frame_data=await _read(frame),
        by=user.id,
    )
    shown = await _video_shown(db, video, uses=True)
    await db.commit()
    return shown


@router.post("/admin/videos", response_model=Video, status_code=201)
async def add_video(
    upload_id: Annotated[str, Form(max_length=36)],
    title: Annotated[str, Form(max_length=400)],
    duration_ms: Annotated[int, Form(ge=1, le=MAX_DURATION_MS)],
    width: Annotated[int, Form(ge=1, le=MAX_SIDE)],
    height: Annotated[int, Form(ge=1, le=MAX_SIDE)],
    frame: Annotated[UploadFile, File()],
    user: Any = Depends(VIDEO_UPLOAD),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The video an upload landed, with what the browser read of it and its first
    frame: the bytes must start as MP4 or WebM (422 `kernel.upload_mismatch`).
    A replace's ticket is 404 `kernel.upload_not_found`."""
    video = await videos.create(
        db,
        upload_id=_uuid(upload_id, "upload_id"),
        title=title,
        duration_ms=duration_ms,
        width=width,
        height=height,
        frame_data=await _read(frame),
        by=user.id,
    )
    shown = await _video_shown(db, video, uses=False)
    shown["used_in"] = []
    await db.commit()
    return answer(Video, shown, status_code=201)


@router.get("/admin/videos", response_model=VideoPage, dependencies=[Depends(VIDEO_UPLOAD)])
async def list_videos(
    cursor: str | None = None,
    q: str | None = None,
    no_captions: bool = False,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The videos newest first, 40 at a time: by title or file name (`q`), or only those without captions."""
    rows, next_cursor = await videos.page(db, cursor=cursor, q=q, only_no_captions=no_captions)
    named = await videos.names(db, {row.uploaded_by for row in rows if row.uploaded_by})
    pictured = await videos.posters(db, rows)
    return {
        "items": [videos.as_answer(row, named, pictured) for row in rows],
        "next_cursor": next_cursor,
        "no_captions": await videos.count_no_captions(db),
    }


@router.get("/admin/videos/{video_id}", response_model=Video, dependencies=[Depends(VIDEO_UPLOAD)])
async def read_video(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One video, with where it's placed."""
    return await _video_shown(db, await videos.get(db, video_id), uses=True)


@router.patch("/admin/videos/{video_id}", response_model=Video)
async def change_video(
    video_id: uuid.UUID,
    body: VideoChange,
    user: Any = Depends(VIDEO_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Its title, poster or YouTube link; 409 `media.changed` on a stale `version`,
    422 `media.not_youtube` for a link that isn't one YouTube video."""
    given: dict[str, Any] = body.model_dump(include=body.model_fields_set - {"version"})
    if given.get("poster_image_id") is not None:
        given["poster_image_id"] = _uuid(str(given["poster_image_id"]), "poster_image_id")
    video = await videos.change(db, video_id, version=body.version, given=given, by=user.id)
    shown = await _video_shown(db, video, uses=True)
    await db.commit()
    return shown


@router.put("/admin/videos/{video_id}/captions", response_model=Video)
async def set_captions(
    video_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    user: Any = Depends(VIDEO_MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A WebVTT file of up to 1 MB as its captions; 422 `media.not_webvtt` otherwise."""
    data = bytes(await file.read(videos.MAX_CAPTIONS_BYTES + 1))
    video = await videos.set_captions(db, video_id, data, by=user.id)
    shown = await _video_shown(db, video, uses=True)
    await db.commit()
    return shown


@router.delete("/admin/videos/{video_id}/captions", response_model=Video)
async def remove_captions(
    video_id: uuid.UUID, user: Any = Depends(VIDEO_MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Its captions gone."""
    video = await videos.remove_captions(db, video_id, by=user.id)
    shown = await _video_shown(db, video, uses=True)
    await db.commit()
    return shown


@router.delete("/admin/videos/{video_id}", status_code=204)
async def delete_video(
    video_id: uuid.UUID, user: Any = Depends(VIDEO_MANAGE), db: AsyncSession = Depends(get_db)
) -> Response:
    """Gone, once nothing places it; 409 `media.in_use` naming the places until then."""
    await videos.delete(db, video_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.get("/videos", response_model=PublicVideos, dependencies=[Depends(public)])
async def read_public_videos(
    ids: Annotated[str, Query(max_length=40 * videos.MAX_PUBLIC_IDS)],
    db: AsyncSession = Depends(get_db),
) -> Response:
    """What the site plays for the ids given, at most 50, comma-separated: an id
    that isn't a video is left out."""
    wanted = [each.strip() for each in ids.split(",") if each.strip()]
    if len(wanted) > videos.MAX_PUBLIC_IDS:
        raise Problem(
            "kernel.invalid_request",
            422,
            f"At most {videos.MAX_PUBLIC_IDS} videos are read at once.",
            errors={"ids": [f"Give at most {videos.MAX_PUBLIC_IDS} ids."]},
        )
    asked = list(dict.fromkeys(_uuid(each, "ids") for each in wanted))
    rows = await videos.find(db, asked)
    pictured = await videos.posters(db, rows)
    by_id = {row.id: row for row in rows}
    found = [videos.as_public(by_id[each], pictured) for each in asked if each in by_id]
    return answer(PublicVideos, {"items": found}, headers={"Cache-Control": CACHE})
