"""licensing's things another module may point at (kernel.refs, hook 11,
decision 0072): its beats, `licensing.work` ("Beats"), drafts too, so
`featured` can put one on the homepage without importing licensing.

- **A beat** is live while it's for sale: one sold exclusively isn't. Its line
  is "Trap, 92 BPM, A minor", leaving out what it hasn't got, and its cover's
  smallest copy is its image.
- **The picker** finds by title, drafts included, newest edit first, a page at
  a time; a cursor that isn't one is a ValueError, which `kernel.refs`'
  callers answer 422.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from media import public as media
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import refs
from licensing import service
from licensing.models import Work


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
        raise ValueError(f"{cursor!r} isn't a page of licensing's beats.")
    return when, uuid.UUID(ident)


class Beats(refs.Source):
    type = service.CONTENT_TYPE
    label = "Beats"

    async def _refs(self, db: AsyncSession, works: Sequence[Work]) -> list[refs.Ref]:
        parts = await service.parts_of(db, works)
        found = []
        for work in works:
            genre, live = parts[work.id].genre, service.for_sale(work)
            line = ", ".join(
                each for each in (genre.label if genre else "", service.tempo(work)) if each
            )
            found.append(
                refs.Ref(
                    id=work.id,
                    title=work.title,
                    line=line,
                    image=_thumb(parts[work.id].cover),
                    path=service.path_of(work.slug) if live else None,
                    live=live,
                )
            )
        return found

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        works = list(await db.scalars(select(Work).where(Work.id.in_(list(ids)))))
        return {ref.id: ref for ref in await self._refs(db, works)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        statement = select(Work)
        if q:
            statement = statement.where(Work.title.ilike(service.like(q), escape="\\"))
        if cursor is not None:
            at, ident = _after(cursor)
            statement = statement.where(
                or_(Work.updated_at < at, (Work.updated_at == at) & (Work.id > ident))
            )
        rows = list(
            await db.scalars(statement.order_by(Work.updated_at.desc(), Work.id).limit(limit + 1))
        )
        last = rows[limit - 1] if len(rows) > limit else None
        return {
            "items": await self._refs(db, rows[:limit]),
            "next_cursor": None if last is None else f"{last.updated_at.isoformat()}~{last.id}",
        }


REFS: tuple[refs.Source, ...] = (Beats(),)
