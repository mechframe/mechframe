"""galleries' routes (`dev plans/contracts/galleries.md` §2), mounted by the
kernel at /api/galleries behind require_module("galleries"). The published
albums are the public's; everything under /admin is for staff holding
`galleries.album.manage`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from galleries import service
from galleries.schemas import (
    AddPhotos,
    AdminAlbum,
    AdminAlbumList,
    AdminAlbumPage,
    AdminAlbumPhotos,
    AlbumChange,
    AlbumCover,
    GalleryPhotoPage,
    LiveAlbumList,
    LiveAlbumPage,
    MovePhotos,
    NewAlbum,
    PhotoChange,
    PublishAlbum,
    RemovePhotos,
)
from kernel import Problem, get_db, public, require_permission

router = APIRouter()

MANAGE = require_permission(service.MANAGE)


# --- the public's ----------------------------------------------------------------------------


async def _live(db: AsyncSession, slug: str) -> Any:
    found = await service.live(db, slug)
    if found is None:
        raise Problem("galleries.album_not_found", 404, "There's no album at that address.")
    return found


@router.get("/albums", response_model=LiveAlbumList, dependencies=[Depends(public)])
async def list_albums(
    cursor: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=60)] = service.PER_PAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The published albums, newest date first."""
    return await service.page_of(db, cursor=cursor, limit=limit)


@router.get("/albums/{slug}", response_model=LiveAlbumPage, dependencies=[Depends(public)])
async def read_album(slug: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The published album at /photos/<slug>, with its first 60 photos."""
    return await service.shown_page(db, await _live(db, slug))


@router.get(
    "/albums/{slug}/photos", response_model=GalleryPhotoPage, dependencies=[Depends(public)]
)
async def read_photos(
    slug: str,
    cursor: Annotated[str | None, Query(max_length=10)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = service.FIRST_PHOTOS,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A page of a published album's photos, in order."""
    return await service.photo_page(db, await _live(db, slug), cursor=cursor, limit=limit)


# --- the admin's -----------------------------------------------------------------------------


@router.get("/admin/albums", response_model=AdminAlbumList, dependencies=[Depends(MANAGE)])
async def list_admin_albums(
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = service.ADMIN_PER_PAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Every album, newest date first, 50 a page, matching `q` in the title or the place."""
    return await service.every(db, q=q, cursor=cursor, limit=limit)


@router.post("/admin/albums", response_model=AdminAlbum, status_code=201)
async def new_album(
    body: NewAlbum, user: Any = Depends(MANAGE), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A draft; 409 `galleries.slug_taken` for a slug another album has."""
    album = await service.create(db, body.model_dump(exclude_unset=True), by=user.id)
    shown = await service.one(db, album)
    await db.commit()
    return shown


@router.get(
    "/admin/albums/{album_id}", response_model=AdminAlbumPage, dependencies=[Depends(MANAGE)]
)
async def read_one(album_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """One album with its `version` and every photo."""
    return await service.one_page(db, await service.get(db, album_id))


@router.patch("/admin/albums/{album_id}", response_model=AdminAlbum)
async def save_album(
    album_id: uuid.UUID,
    body: AlbumChange,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves its words, and a live album changes on the site at once; 409
    `galleries.changed` on a stale `version`, with the album now."""
    fields = body.model_dump(include=body.model_fields_set - {"version"})
    album = await service.change(db, album_id, body.version, fields, by=user.id)
    shown = await service.one(db, album)
    await db.commit()
    return shown


@router.post("/admin/albums/{album_id}/publish", response_model=AdminAlbum)
async def publish_album(
    album_id: uuid.UUID,
    body: PublishAlbum | None = None,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Live now, or scheduled for `at`; 422 `galleries.no_photos` for an album with none."""
    album = await service.publish(db, album_id, body.at if body else None, by=user.id)
    shown = await service.one(db, album)
    await db.commit()
    return shown


@router.post("/admin/albums/{album_id}/unpublish", response_model=AdminAlbum)
async def unpublish_album(
    album_id: uuid.UUID,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Back to a draft: its address answers 404."""
    album = await service.unpublish(db, album_id, by=user.id)
    shown = await service.one(db, album)
    await db.commit()
    return shown


@router.delete("/admin/albums/{album_id}", status_code=204)
async def delete_album(
    album_id: uuid.UUID,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Gone from the site and into the trash for 30 days. Its photos stay in the library."""
    await service.remove(db, album_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


# --- an album's photos -----------------------------------------------------------------------


@router.post("/admin/albums/{album_id}/photos", response_model=AdminAlbumPhotos)
async def add_album_photos(
    album_id: uuid.UUID,
    body: AddPhotos,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The library's images at the album's end, in the order given, each once an album."""
    shown = await service.add_photos(db, album_id, body.image_ids, by=user.id)
    await db.commit()
    return shown


@router.post("/admin/albums/{album_id}/photos/move", response_model=AdminAlbumPhotos)
async def move_album_photos(
    album_id: uuid.UUID,
    body: MovePhotos,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Photos moved together, before another or to the end."""
    shown = await service.move_photos(db, album_id, body.ids, body.before, by=user.id)
    await db.commit()
    return shown


@router.post("/admin/albums/{album_id}/photos/remove", response_model=AdminAlbumPhotos)
async def remove_album_photos(
    album_id: uuid.UUID,
    body: RemovePhotos,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Photos off the album; 422 `galleries.last_photos` when that empties a live one."""
    shown = await service.remove_photos(db, album_id, body.ids, by=user.id)
    await db.commit()
    return shown


@router.patch("/admin/albums/{album_id}/photos/{photo_id}", response_model=AdminAlbumPhotos)
async def caption_album_photo(
    album_id: uuid.UUID,
    photo_id: uuid.UUID,
    body: PhotoChange,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A photo's caption."""
    shown = await service.caption_photo(db, album_id, photo_id, body.caption, by=user.id)
    await db.commit()
    return shown


@router.put("/admin/albums/{album_id}/cover", response_model=AdminAlbumPhotos)
async def choose_album_cover(
    album_id: uuid.UUID,
    body: AlbumCover,
    user: Any = Depends(MANAGE),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The photo that stands for the album, or its first."""
    shown = await service.choose_cover(db, album_id, body.photo_id, by=user.id)
    await db.commit()
    return shown
