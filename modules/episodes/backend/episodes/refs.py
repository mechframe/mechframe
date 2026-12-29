"""episodes' things another module may point at (kernel.refs, hook 11,
decision 0072): its episodes, `episodes.episode` ("Episodes"), drafts too, so
`featured` can show one without importing episodes.

An episode is live while it's published; its line is its date, "December 14,
2026", and its picture's smallest copy its image. The picker finds by title,
newest edit first, a page at a time from a cursor of its own
(`<updated_at>~<id>`); a cursor that isn't one is a ValueError, which
`kernel.refs`' callers answer 422.

What an episode is about isn't a use of that thing (`refs.Pointer`): deleting
a dish drops the link and keeps the episode, so nothing here holds a delete.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from media import public as media
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from episodes import service
from episodes.models import Episode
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
        raise ValueError(f"{cursor!r} isn't a page of episodes.")
    return when, uuid.UUID(ident)


class Episodes(refs.Source):
    type = service.CONTENT_TYPE
    label = "Episodes"

    async def _refs(self, db: AsyncSession, episodes: Sequence[Episode]) -> list[refs.Ref]:
        pictures = await service.pictures_of(db, episodes)
        found: list[refs.Ref] = []
        for episode in episodes:
            live = episode.status == lifecycle.PUBLISHED
            found.append(
                refs.Ref(
                    id=episode.id,
                    title=episode.title,
                    line=service.day_words(episode.date),
                    image=_thumb(pictures.get(episode.image_id)) if episode.image_id else None,
                    path=service.path(episode) if live else None,
                    live=live,
                )
            )
        return found

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        episodes = list(await db.scalars(select(Episode).where(Episode.id.in_(list(ids)))))
        return {ref.id: ref for ref in await self._refs(db, episodes)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        statement = select(Episode)
        if q:
            statement = statement.where(Episode.title.ilike(service.like(q), escape="\\"))
        if cursor is not None:
            at, ident = _after(cursor)
            statement = statement.where(
                sa.tuple_(Episode.updated_at, Episode.id)
                < sa.tuple_(
                    sa.literal(at, Episode.updated_at.type), sa.literal(ident, Episode.id.type)
                )
            )
        rows = list(
            await db.scalars(
                statement.order_by(Episode.updated_at.desc(), Episode.id.desc()).limit(limit + 1)
            )
        )
        last = rows[limit - 1] if len(rows) > limit else None
        return {
            "items": await self._refs(db, rows[:limit]),
            "next_cursor": None if last is None else f"{last.updated_at.isoformat()}~{last.id}",
        }


REFS: tuple[refs.Source, ...] = (Episodes(),)
