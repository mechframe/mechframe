"""An album's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is the album as its editor has it: the words, the address, the
day, and its photos by their ids, in order, each with its image and its
caption, and the one that stands for the album. When it went live isn't in it.

**Brought back,** its photos are the version's: one taken off since is on it
again, one added since is off it, and the library keeps both. What can't come
leaves the album as it is now there, and is named: an address another album
took, a photo whose picture was deleted from the library since. An album that's
live, or is to be, isn't emptied: a version from before its first photo brings
back the words alone.

**Out of the trash,** an album is a draft with its id, its photos theirs, and
the day it first went live. The library keeps its photos' images meanwhile,
since a delete leaves them placed: they're free once the album is let go.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any, ClassVar

from media import public as media
from sqlalchemy.ext.asyncio import AsyncSession

from galleries import service
from galleries.models import Album, Photo
from kernel import clock, lifecycle, revisions


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


async def _there(
    db: AsyncSession, photos: Sequence[Mapping[str, Any]]
) -> tuple[list[Mapping[str, Any]], list[str]]:
    """The photos whose image the library still has, and the words for the others."""
    images = [uuid.UUID(each["image_id"]) for each in photos]
    found = await media.pictures(db, images)
    there = [each for each in photos if uuid.UUID(each["image_id"]) in found]
    gone = len(photos) - len(there)
    if gone == 0:
        return there, []
    return there, ["a photo" if gone == 1 else f"{gone} photos"]


def _cover(value: str | None, photos: Sequence[Mapping[str, Any]]) -> uuid.UUID | None:
    """The cover, while it's one of the photos."""
    return uuid.UUID(value) if value and any(each["id"] == value for each in photos) else None


class Albums(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Photo album"
    edit = service.MANAGE
    delete = service.MANAGE
    link = "/admin/galleries/{id}"
    #: As the editor's fields read (`web/editing.ts`).
    labels: ClassVar[Mapping[str, str]] = {
        "title": "Title",
        "date": "Date",
        "place": "Place",
        "credit": "Photos by",
        "about": "Words",
        "slug": "Address",
        "photos": "Photos",
        "cover_id": "Cover",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        album = await db.get(Album, id)
        if album is None:
            return None
        return revisions.Fields(
            title=album.title,
            live=album.status == lifecycle.PUBLISHED,
            values={
                "title": album.title,
                "date": album.date.isoformat(),
                "place": album.place,
                "credit": album.credit,
                "about": album.about,
                "slug": album.slug,
                "photos": [
                    {
                        "id": str(photo.id),
                        "image_id": str(photo.image_id),
                        "caption": photo.caption,
                    }
                    for photo in await service.photos_of(db, id)
                ],
                "cover_id": str(album.cover_id) if album.cover_id else None,
            },
            aside={
                "version": album.version,
                "created_at": _when(album.created_at),
                "published_at": _when(album.published_at),
            },
            saved_at=album.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found = {"slug": f"{service.PREFIX}{values['slug']}"} if values.get("slug") else {}
        if values.get("date"):
            found["date"] = service.day_words(date.fromisoformat(values["date"]))
        photos = values.get("photos") or []
        names = await media.names(db, [uuid.UUID(each["image_id"]) for each in photos])
        said = {
            each["id"]: names.get(uuid.UUID(each["image_id"]), "A deleted picture")
            for each in photos
        }
        if "photos" in values:
            found["photos"] = "\n".join(
                f"{said[each['id']]}: {each['caption']}" if each["caption"] else said[each["id"]]
                for each in photos
            )
        if "cover_id" in values:
            found["cover_id"] = said.get(values["cover_id"] or "", "The first photo")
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
        album = await service.get(db, id, lock=True)
        kept, left = dict(values), []
        photos, cover = kept.pop("photos"), kept.pop("cover_id")
        if kept["slug"] != album.slug and await service.taken_by(db, kept["slug"], id):
            left.append(f"the address {service.PREFIX}{kept.pop('slug')}")
        there, gone = await _there(db, photos)
        if there or album.status == lifecycle.DRAFT:
            left += gone
            saved = await service.change(
                db, id, version, kept, by=by, photos=there, cover_id=_cover(cover, there)
            )
        else:
            left.append("its photos, which an album on the site can't be without")
            saved = await service.change(db, id, version, kept, by=by)
        return revisions.Restored(saved.version, left)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        slug = await service.unique_slug(db, values["slug"])
        if slug != values["slug"]:
            left.append(f"the address {service.PREFIX}{values['slug']}")
        there, gone = await _there(db, values.get("photos") or [])
        now = clock.now()
        album = Album(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values["title"],
            slug=slug,
            date=date.fromisoformat(values["date"]),
            place=values.get("place", ""),
            credit=values.get("credit", ""),
            about=values.get("about", ""),
            cover_id=_cover(values.get("cover_id"), there),
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or now,
            updated_at=now,
        )
        db.add(album)
        await db.flush()
        photos = [
            Photo(
                id=uuid.UUID(each["id"]),
                album_id=id,
                image_id=uuid.UUID(each["image_id"]),
                caption=each["caption"],
                position=place,
                created_at=now,
            )
            for place, each in enumerate(there, start=1)
        ]
        db.add_all(photos)
        await db.flush()
        await service.place_photos(db, album, photos)
        return revisions.Restored(album.version, left + gone)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))


REVISIONS: tuple[revisions.Source, ...] = (Albums(),)
