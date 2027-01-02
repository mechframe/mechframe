"""Export and erase (hook 7, decision 0052): a person's messages are those of
their account. Erase takes each away as their own delete does: gone, or "This
message was deleted." where a thread hangs on it, with no author; and their
place on the online list, when they last posted in each channel and how far
they've read each go (`dev plans/contracts/community.md` §2). A message they
pinned stays pinned, by no one (0.4.0).

Direct messages (0.2.0): a person's own, never the other's words, and whom
they blocked. Erase deletes their messages and blocks, and each of their
conversations with no message left in it; the other's words stay, from "A
former member" once the account goes."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from community import dms, reads, service
from community.models import Channel, DirectMessage, LastPost, Message
from kernel import made_up, privacy

#: What a test copy makes of each column (hook 21): nobody's words, in a channel or a
#: direct message, and every conversation where it was.
MADE_UP: made_up.MadeUp = {
    "community_channel": made_up.kept(
        "slug", "topic", "read", "post", "read_roles", "post_roles", "announces"
    ),
    "community_message": {
        "body": made_up.WORDS,
        **made_up.kept("ref_type", "status", "reason"),
    },
    "community_dm": {"body": made_up.WORDS, **made_up.kept("status", "reason")},
    "community_conversation": {},
    "community_block": {},
    "community_channel_read": {},
    "community_last_post": {},
    "community_presence": {},
}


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
        "pinned_at": message.pinned_at.isoformat() if message.pinned_at else None,
    }


def _dm(message: DirectMessage) -> dict[str, Any]:
    return {
        "id": str(message.id),
        "conversation": str(message.conversation_id),
        "body": message.body,
        "reply_to": str(message.reply_to_id) if message.reply_to_id else None,
        "status": message.status,
        "created_at": message.created_at.isoformat(),
        "edited_at": message.edited_at.isoformat() if message.edited_at else None,
    }


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await service.theirs(db, subject.user_id)
    posted = list(
        await db.scalars(
            select(LastPost).where(LastPost.user_id == subject.user_id).order_by(LastPost.posted_at)
        )
    )
    marks = await reads.theirs(db, subject.user_id)
    pinned = await service.pinned_by(db, subject.user_id)
    slugs: dict[Any, str] = {}
    for channel_id in (
        {row.channel_id for row in rows}
        | {each.channel_id for each in posted}
        | {each.channel_id for each in marks}
        | {each.channel_id for each in pinned}
    ):
        channel = await db.get(Channel, channel_id)
        if channel is not None:
            slugs[channel_id] = channel.slug
    return {
        "messages": [_row(row, slugs) for row in rows],
        "last_posts": [
            {"channel": slugs.get(each.channel_id), "posted_at": each.posted_at.isoformat()}
            for each in posted
        ],
        "channel_reads": [
            {"channel": slugs.get(each.channel_id), "read_at": each.read_at.isoformat()}
            for each in marks
        ],
        "pins": [
            {
                "channel": slugs.get(each.channel_id),
                "message": str(each.id),
                "pinned_at": each.pinned_at.isoformat() if each.pinned_at else None,
            }
            for each in pinned
        ],
        "direct_messages": [_dm(each) for each in await dms.theirs(db, subject.user_id)],
        "blocks": [
            {"account": str(each.blocked_id), "created_at": each.created_at.isoformat()}
            for each in await dms.blocked_by(db, subject.user_id)
        ],
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.user_id)
    await dms.forget(db, subject.user_id)
