"""What people may report (kernel.moderation, decision 0039): a comment,
`comments.comment`, through the kernel's `POST /api/kernel/moderation/reports`.
Staff's hide keeps its words out of sight and delete wipes them; either leaves
"This comment was removed." while approved replies hang on it, and takes the
comment away otherwise (`dev plans/contracts/comments.md` §2, Reports)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from comments import service
from comments.models import Comment
from kernel import moderation


def _ident(id: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(id)
    except ValueError:
        return None


@moderation.kind("comments.comment", actions=("hide", "delete"))
class Reportable(moderation.Kind):
    async def describe(self, db: AsyncSession, id: str) -> moderation.Item | None:
        ident = _ident(id)
        row = await db.get(Comment, ident) if ident is not None else None
        if row is None or row.status != "approved":
            return None
        found = await service.things(db, [(row.target_type, row.target_id)])
        ref = found.get((row.target_type, row.target_id))
        if ref is None or not ref.live:  # its thing is gone or hidden (cubic on #175)
            return None
        link = f"{ref.path}#comment-{row.id}" if ref.path else None
        # The Moderation queue's words (0.1.4, decision 0078): what it's on, and a guest's
        # name, since a guest has no account the kernel could name.
        return moderation.Item(
            author_id=row.author_id,
            excerpt=row.body[:1000],
            link=link,
            what=f"A comment on {ref.title}",
            author_name=row.guest_name if row.author_id is None else None,
        )

    async def apply(self, db: AsyncSession, id: str, action: str) -> None:
        ident = _ident(id)
        row = await db.get(Comment, ident, with_for_update=True) if ident is not None else None
        if row is None or row.status not in ("approved", "hidden"):
            return
        await service.remove(db, row, keep_words=action == "hide")


REPORTABLE = (Reportable,)
