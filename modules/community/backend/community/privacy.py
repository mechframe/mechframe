"""Export and erase (hook 7, decision 0052): a person's messages are those of
their account. Erase takes each away as their own delete does: gone, or "This
message was deleted." where a thread hangs on it, with no author; and their
place on the online list goes (`dev plans/contracts/community.md` §2)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from community import service
from community.models import Channel, Message
from kernel import privacy


def _row(message: Message, slugs: dict[Any, str]) -> dict[str, Any]:
    return {
        "id": str(message.id),
        "channel": slugs.get(message.channel_id),
        "body": message.body,
        "reply_to": str(message.reply_to_id) if message.reply_to_id else None,
        "thread": str(message.thread_id) if message.thread_id else None,
        "status": message.status,
        "created_at": message.created_at.isoformat(),
        "edited_at": message.edited_at.isoformat() if message.edited_at else None,
    }


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await service.theirs(db, subject.user_id)
    slugs: dict[Any, str] = {}
    for channel_id in {row.channel_id for row in rows}:
        channel = await db.get(Channel, channel_id)
        if channel is not None:
            slugs[channel_id] = channel.slug
    return {"messages": [_row(row, slugs) for row in rows]}


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.user_id)
