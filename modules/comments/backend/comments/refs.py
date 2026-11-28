"""comments' things another module may point at (kernel.refs, hook 11, decision
0072): its comments, `comments.comment` ("Comments"), so reactions can put a
heart under each through `kernel.refs` without importing comments.

- **A comment** is live while it's approved and its thing is live, and open to
  reactions while its thing is open; its path is its thing's with
  `#comment-<id>`, its title the start of its words and its line who wrote it.
- **The picker** finds comments by their words, waiting ones too, newest first.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from comments import service
from comments.models import Comment
from kernel import refs

TITLE = 80


def _title(body: str) -> str:
    words = " ".join(body.split())
    return words if len(words) <= TITLE else words[: TITLE - 1].rstrip() + "…"


class Comments(refs.Source):
    type = service.CONTENT_TYPE
    label = "Comments"

    async def _refs(self, db: AsyncSession, rows: Sequence[Comment]) -> list[refs.Ref]:
        things = await service.things(db, [(row.target_type, row.target_id) for row in rows])
        authors = await service.authors(db, rows)
        found: list[refs.Ref] = []
        for row in rows:
            thing = things.get((row.target_type, row.target_id))
            live = row.status == "approved" and thing is not None and thing.live
            found.append(
                refs.Ref(
                    id=row.id,
                    # A comment staff hid or removed keeps its words out of sight (cubic on #175).
                    title=(
                        "A removed comment"
                        if row.status in ("hidden", "removed")
                        else _title(row.body) or "A removed comment"
                    ),
                    line=authors[row.id].name,
                    image=None,
                    path=(
                        f"{thing.path}#comment-{row.id}" if live and thing and thing.path else None
                    ),
                    live=live,
                    open=live and thing is not None and thing.open,
                )
            )
        return found

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        rows = list(await db.scalars(select(Comment).where(Comment.id.in_(ids))))
        return {ref.id: ref for ref in await self._refs(db, rows)}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        if cursor is not None and not (cursor.isdigit() and len(cursor) <= 5):
            raise ValueError(f"{cursor!r} isn't a page of comments.")
        start = int(cursor) if cursor else 0
        query = select(Comment)
        if q:
            escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            query = query.where(Comment.body.ilike(f"%{escaped}%", escape="\\"))
        rows = list(
            await db.scalars(
                query.order_by(Comment.created_at.desc(), Comment.id).offset(start).limit(limit + 1)
            )
        )
        return {
            "items": await self._refs(db, rows[:limit]),
            "next_cursor": str(start + limit) if len(rows) > limit else None,
        }


REFS = (Comments(),)
