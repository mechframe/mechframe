"""galleries' things another module may point at (kernel.refs, hook 11,
decision 0072): its albums, `galleries.album` ("Photo albums"), drafts too, so
`featured` can show one without importing galleries.

An album is live while it's published; its line is its date and how many
photos it has, "July 4, 2026, 82 photos", and its cover's smallest copy its
image. The picker finds by title, newest edit first, a page at a time from a
cursor of its own (`<updated_at>~<id>`); a cursor that isn't one is a
ValueError, which `kernel.refs`' callers answer 422.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from media import public as media
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from galleries import service
from galleries.models import Album
from kernel import lifecycle, refs


def _thumb(picture: media.Picture | None) -> str | None:
    """A picture's smallest copy: the first of its srcset, smallest first."""
    if picture is None:
        return None
    first = picture.srcset.split(",", 1)[0].strip().rsplit(" ", 1)[0]
    return first or picture.url


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    """A page's cursor, `<updated_at>~<id>`; ValueError for anything else."""
    at, mark, ident = cursor.partition("~")
    when = datetime.fromisoformat(at) if mark else None
    if when is None or when.utcoffset() is None:
        raise ValueError(f"{cursor!r} isn't a page of albums.")
    return when, uuid.UUID(ident)


class Albums(refs.Source):
    type = service.CONTENT_TYPE
    label = "Photo albums"

    async def _refs(self, db: AsyncSession, albums: Sequence[Album]) -> list[refs.Ref]:
        covers, counts = await service.faces(db, albums)
        found: list[refs.Ref] = []
        for album in albums:
            live = album.status == lifecycle.PUBLISHED
            photos = service.count_words(counts.get(album.id, 0))
            found.append(
                refs.Ref(
                    id=album.id,
                    title=album.title,
                    line=f"{service.day_words(album.date)}, {photos}",
                    image=_thumb(covers.get(album.id)),
                    path=service.path(album) if live else None,
                    live=live,
                )
            )
        return found

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        albums = list(await db.scalars(select(Album).where(Album.id.in_(list(ids)))))
        return {ref.id: ref for ref in await self._refs(db, albums)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        statement = select(Album)
        if q:
            statement = statement.where(Album.title.ilike(service.like(q), escape="\\"))
        if cursor is not None:
            at, ident = _after(cursor)
            statement = statement.where(
                sa.tuple_(Album.updated_at, Album.id)
                < sa.tuple_(sa.literal(at, Album.updated_at.type), sa.literal(ident, Album.id.type))
            )
        rows = list(
            await db.scalars(
                statement.order_by(Album.updated_at.desc(), Album.id.desc()).limit(limit + 1)
            )
        )
        last = rows[limit - 1] if len(rows) > limit else None
        return {
            "items": await self._refs(db, rows[:limit]),
            "next_cursor": None if last is None else f"{last.updated_at.isoformat()}~{last.id}",
        }


REFS: tuple[refs.Source, ...] = (Albums(),)
