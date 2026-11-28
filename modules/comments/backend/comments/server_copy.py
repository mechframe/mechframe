"""comments for crawlers that run no JavaScript (kernel.server_copy, SPEC.md
section 9, decision 0041; `dev plans/contracts/comments.md` §8, 5).

- **A thing's page** (`PARTS`): the newest 50 approved top-level comments and
  their approved replies join the words of the page that names the thing
  (`server_copy.Page(thing=...)`, decision 0069), as "Comments": what the
  AdminComments board says search engines read.
- **/comments/confirm and /comments/unsubscribe** each say what their link is
  for, answered `noindex`, never in the sitemap. Neither reads its token, as
  campaigns' don't: a link scanner opening one changes nothing.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from comments import service
from comments.models import Comment
from kernel import server_copy

#: The top-level comments a page's copy holds, newest first.
IN_COPY = 50

PAGES_WORDS = {
    service.CONFIRM_PAGE: (
        "Get replies by email",
        "Press Confirm and replies to your comments will be emailed to you.",
    ),
    service.UNSUBSCRIBE_PAGE: (
        "Stop replies by email",
        "Press Unsubscribe and replies to your comments won't be emailed to you again.",
    ),
}


class Landings(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        words = PAGES_WORDS.get(path)
        if words is None:
            return None
        title, line = words
        site = await server_copy.identity(db)
        return server_copy.Page(
            f"{title} · {site.name}",
            line,
            server_copy.article(server_copy.h1(title), server_copy.p(line)),
            noindex=True,
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        return []


def _one(row: Comment, name: str, replies: list[server_copy.Html]) -> server_copy.Html:
    return server_copy.article(
        server_copy.h3(name),
        server_copy.p(server_copy.time(row.created_at)),
        server_copy.cleaned(row.html),
        *replies,
    )


class ThingComments(server_copy.Part):
    async def words(self, db: AsyncSession, type: str, id: uuid.UUID) -> server_copy.Html | None:
        child = aliased(Comment)
        has_reply = (
            select(child.id)
            .where(child.parent_id == Comment.id, child.status == "approved")
            .exists()
        )
        tops = list(
            await db.scalars(
                select(Comment)
                .where(
                    Comment.target_type == type,
                    Comment.target_id == id,
                    Comment.parent_id.is_(None),
                    # A removed one with approved replies stays, as the live thread
                    # draws it (cubic on #175).
                    sa.or_(
                        Comment.status == "approved",
                        sa.and_(Comment.status.in_(("hidden", "removed")), has_reply),
                    ),
                )
                .order_by(Comment.created_at.desc(), Comment.id.desc())
                .limit(IN_COPY)
            )
        )
        if not tops:
            return None
        replies = list(
            await db.scalars(
                select(Comment)
                .where(
                    Comment.parent_id.in_([each.id for each in tops]),
                    Comment.status == "approved",
                )
                .order_by(Comment.created_at, Comment.id)
            )
        )
        authors = await service.authors(db, tops + replies)
        under: dict[uuid.UUID, list[server_copy.Html]] = {}
        for reply in replies:
            under.setdefault(reply.parent_id, []).append(  # type: ignore[arg-type]
                _one(reply, authors[reply.id].name, [])
            )
        return server_copy.section(
            server_copy.h2("Comments"),
            *[
                (
                    _one(top, authors[top.id].name, under.get(top.id, []))
                    if top.status == "approved"
                    else server_copy.article(
                        server_copy.p("This comment was removed."), *under.get(top.id, [])
                    )
                )
                for top in tops
            ],
        )


PAGES: server_copy.Pages | None = Landings()
PARTS: server_copy.Part | None = ThingComments()
