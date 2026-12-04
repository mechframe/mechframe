"""community's things another module may point at (kernel.refs, hook 11,
decision 0072): its messages, `community.message` ("Messages"), so reactions
can put Fire under each without importing community.

- **A message** is live while it's shown in a channel that isn't archived; its
  title is the start of its words, its line who wrote it, its path the channel
  with `?message=` or `?thread=`. Held, hidden and removed ones, and
  announcements, aren't live and show no words.
- **Never open:** a message is answered in its channel or thread, so comments
  take none, and no comment's notice can carry the words or path of a message
  in a channel its reader can't open (CodeRabbit on #214).
- **The picker** finds nothing: no screen places a message somewhere else.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from community import service
from community import text as words
from community.models import Channel, Message
from kernel import refs

TITLE = 80


def _title(text: str) -> str:
    one = " ".join(text.split())
    return one if len(one) <= TITLE else one[: TITLE - 1].rstrip() + "…"


class Messages(refs.Source):
    type = service.CONTENT_TYPE
    label = "Messages"

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        rows = list(
            await db.execute(
                select(Message, Channel)
                .join(Channel, Channel.id == Message.channel_id)
                .where(Message.id.in_(ids))
            )
        )
        authors = {row.Message.author_id for row in rows if row.Message.author_id is not None}
        mentioned = {
            each
            for row in rows
            if row.Message.body is not None
            for each in words.mentions(row.Message.body)
        }
        named = await service.names(db, authors | mentioned)
        found: dict[uuid.UUID, refs.Ref] = {}
        for message, channel in rows:
            live = (
                message.status == "shown"
                and message.body is not None
                and channel.archived_at is None
            )
            found[message.id] = refs.Ref(
                id=message.id,
                title=(
                    _title(words.plain(message.body, named))
                    if live and message.body
                    else "A message"
                ),
                line=named.get(message.author_id, "A member") if message.author_id else "",
                image=None,
                path=service.where(channel, message) if live else None,
                live=live,
                open=False,
            )
        return found

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        return {"items": [], "next_cursor": None}


REFS = (Messages(),)
