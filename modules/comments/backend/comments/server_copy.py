"""comments for crawlers that run no JavaScript (kernel.server_copy, SPEC.md
section 9, decision 0041; `dev plans/contracts/comments.md` §8, 5).

- **A thing's page** (`PARTS`): the newest 50 approved top-level comments and
  their approved replies join the words of the page that names the thing
  (`server_copy.Page(thing=...)`, decision 0069), as "Comments": what the
  AdminComments board says search engines read. The section says what it says
  to a signed-out reader (VM Website's S1): its heading and the form's note, or
  that comments are closed, even with none shown; each comment's name, badge
  and date in one paragraph, as the page draws them.
- **/comments/confirm and /comments/unsubscribe** each say what their link is
  for, answered `noindex`, never in the sitemap. Neither reads its token, as
  campaigns' don't: a link scanner opening one changes nothing.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from datetime import datetime
from urllib.parse import quote

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from comments import service
from comments.models import Comment
from kernel import refs, server_copy

#: The top-level comments a page's copy holds, newest first.
IN_COPY = 50

#: What the section says to a signed-out reader (web/CommentForm.tsx's words).
GUEST_NOTE = (
    "Comments from guests, and anyone's first comment, show once a moderator approves them."
)
CLOSED = "Comments are closed."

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


def _day(when: datetime) -> str:
    """The date in US order, as the kit's TimeAgo writes it: "March 3, 2026"."""
    return f"{when:%B} {when.day}, {when.year}"


def _one(row: Comment, author: service.Author, replies: list[server_copy.Html]) -> server_copy.Html:
    return server_copy.article(
        server_copy.p(
            author.name,
            " ",
            *((author.badge, " ") if author.badge else ()),
            server_copy.time(row.created_at, _day(row.created_at)),
        ),
        server_copy.cleaned(row.html),
        *replies,
    )


async def _note(db: AsyncSession, ref: refs.Ref) -> server_copy.Html:
    """The form's note to a signed-out reader, or why there's no form."""
    if not ref.open:
        return server_copy.p(CLOSED)
    sign_in = (
        server_copy.link("Sign in", f"/sign-in?next={quote(ref.path, safe='')}")
        if ref.path
        else "Sign in"
    )
    if not (await service.current(db)).guests:
        return server_copy.p(sign_in, " to comment.")
    return server_copy.p(GUEST_NOTE, " ", sign_in)


class ThingComments(server_copy.Part):
    async def words(self, db: AsyncSession, type: str, id: uuid.UUID) -> server_copy.Html | None:
        try:
            ref = (await refs.find(db, type, [id])).get(id)
        except refs.UnknownType:
            return None
        if ref is None or not ref.live:
            return None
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
        replies = list(
            await db.scalars(
                select(Comment)
                .where(
                    Comment.parent_id.in_([each.id for each in tops]),
                    Comment.status == "approved",
                )
                .order_by(Comment.created_at, Comment.id)
            )
            if tops
            else []
        )
        authors = await service.authors(db, tops + replies)
        under: dict[uuid.UUID, list[server_copy.Html]] = {}
        for reply in replies:
            under.setdefault(reply.parent_id, []).append(  # type: ignore[arg-type]
                _one(reply, authors[reply.id], [])
            )
        return server_copy.section(
            server_copy.h2("Comments"),
            await _note(db, ref),
            *[
                (
                    _one(top, authors[top.id], under.get(top.id, []))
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
