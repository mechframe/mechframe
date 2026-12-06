"""What other modules may point at (hook 11, decision 0072): downloads' files,
`downloads.file`, which shop's variants deliver (Delivers offers them because
downloads hears `shop.order.paid`, decision 0087). A file is never public, so
it has no path on the site; it's always "live" to pick.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from downloads import service
from downloads.models import File
from kernel import refs


def _size(count: int) -> str:
    for unit, scale in (("GB", 1024**3), ("MB", 1024**2), ("KB", 1024)):
        if count >= scale:
            return f"{count / scale:.1f} {unit}"
    return f"{count} bytes"


def _ref(file: File) -> refs.Ref:
    return refs.Ref(file.id, file.title, f"{file.filename}, {_size(file.bytes)}", None, None, True)


class Files(refs.Source):
    type = service.TYPE
    label = "Files"

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        if not ids:
            return {}
        rows = await db.scalars(select(File).where(File.id.in_(ids)))
        return {row.id: _ref(row) for row in rows}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        query = select(File)
        words = (q or "").strip()
        if words:
            like = service._like(words)
            query = query.where(
                or_(File.title.ilike(like, escape="\\"), File.filename.ilike(like, escape="\\"))
            )
        if cursor:
            at, ident = service._after(cursor)
            query = query.where(
                or_(File.updated_at < at, (File.updated_at == at) & (File.id > ident))
            )
        rows = list(
            (
                await db.scalars(query.order_by(File.updated_at.desc(), File.id).limit(limit + 1))
            ).all()
        )
        page = rows[:limit]
        return {
            "items": [_ref(row) for row in page],
            "next_cursor": (
                service._cursor_of(page[-1].updated_at, page[-1].id) if len(rows) > limit else None
            ),
        }


REFS: tuple[refs.Source, ...] = (Files(),)
