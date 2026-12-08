"""What people may report (kernel.moderation, decision 0039): a message,
`community.message`, through the kernel's `POST /api/kernel/moderation/reports`
(`dev plans/contracts/community.md` §2, Reports). Staff's hide keeps it from
every reader but its author; delete takes it away as its author's delete does.
A message the filters held waits here too (`moderation.hold`), and a dismissal
shows it (`dismissed`). An announcement can't be reported: it has no words.

A direct message, `community.dm` (0.2.0), is reported the same way. Staff
never browse DMs: its case shows that message alone, with no link, since a
conversation opens only to its two; hide keeps it from the other, delete takes
it for both, and a dismissal shows a held one."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from community import dms, service
from community import text as words
from community.models import Channel, DirectMessage, Message
from kernel import moderation

EXCERPT = 1000


def _ident(id: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(id)
    except ValueError:
        return None


async def _message(db: AsyncSession, id: str, *, lock: bool = False) -> Message | None:
    ident = _ident(id)
    if ident is None:
        return None
    row = await db.get(Message, ident, with_for_update=lock)
    if row is None or row.ref_type is not None or row.body is None:
        return None
    return row


@moderation.kind(service.CONTENT_TYPE, actions=("hide", "delete"))
class Reportable(moderation.Kind):
    label = "A message"

    async def describe(self, db: AsyncSession, id: str) -> moderation.Item | None:
        row = await _message(db, id)
        if row is None or row.status not in ("shown", "held"):
            return None
        channel = await db.get(Channel, row.channel_id)
        if channel is None:
            return None
        named = await service.names(db, words.mentions(row.body or ""))
        return moderation.Item(
            author_id=row.author_id,
            excerpt=words.plain(row.body or "", named)[:EXCERPT],
            link=service.where(channel, row),
            what=f"A message in #{channel.slug}",
        )

    async def apply(self, db: AsyncSession, id: str, action: str) -> None:
        row = await _message(db, id, lock=True)
        if row is None or row.status not in ("shown", "held", "hidden"):
            return
        if action == "hide":
            await service.hide(db, row)
        else:
            await service.remove(db, row)

    async def dismissed(self, db: AsyncSession, id: str) -> None:
        row = await _message(db, id, lock=True)
        if row is not None:
            await service.release(db, row)


async def _dm(db: AsyncSession, id: str, *, lock: bool = False) -> DirectMessage | None:
    ident = _ident(id)
    if ident is None:
        return None
    return await db.get(DirectMessage, ident, with_for_update=lock)


@moderation.kind(dms.DM_TYPE, actions=("hide", "delete"))
class ReportableDm(moderation.Kind):
    label = "A direct message"

    async def describe(self, db: AsyncSession, id: str) -> moderation.Item | None:
        row = await _dm(db, id)
        if row is None or row.status not in ("shown", "held"):
            return None
        return moderation.Item(
            author_id=row.author_id,
            excerpt=row.body[:EXCERPT],
            link=None,
            what="A direct message",
        )

    async def apply(self, db: AsyncSession, id: str, action: str) -> None:
        row = await _dm(db, id, lock=True)
        if row is None:
            return
        if action == "hide":
            await dms.hide(db, row)
        else:
            await dms.remove(db, row)

    async def dismissed(self, db: AsyncSession, id: str) -> None:
        row = await _dm(db, id, lock=True)
        if row is not None:
            await dms.release(db, row)


REPORTABLE = (Reportable, ReportableDm)
