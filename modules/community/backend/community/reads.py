"""What's new to a member in each channel (`dev plans/contracts/community-unread.md`).

A member's mark in a channel is when the last message they read was first shown.
New to them is what showed in the channel's feed after it, from anyone else: a
thread's replies don't count, nor do held, hidden and deleted messages, nor an
announcement whose thing has gone. A message a moderator lets through counts
from then, not from when it was written. A channel never opened has no mark,
and counts nothing."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import and_, delete, func, select, true, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from community.models import Channel, ChannelRead, Message
from community.things import things

#: The most a channel's count reads to: past 99 the page says "99+".
MOST = 100
#: How many unread messages are looked through for the first that still shows.
LOOKS = 50

#: When a message first showed: on posting, or once a moderator let it through.
_FIRST_SHOWN = func.coalesce(Message.told_at, Message.created_at)


def _feed() -> Any:
    """The channel's own shown messages, its threads' replies aside, as the index
    `ix_community_message_unread` has them."""
    return and_(Message.thread_id.is_(None), Message.status == "shown")


async def counts(
    db: AsyncSession, me: uuid.UUID, channels: Iterable[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """How many messages are new to `me` in each of the channels they've opened,
    up to MOST: one they haven't isn't in it. One query however many channels,
    and one a content type for the announcements among them."""
    wanted = list(channels)
    if not wanted:
        return {}
    fresh = (
        select(Message.id, Message.ref_type, Message.ref_id)
        .where(
            Message.channel_id == ChannelRead.channel_id,
            _feed(),
            Message.author_id.is_distinct_from(me),
            ChannelRead.read_at < _FIRST_SHOWN,
        )
        .limit(MOST)
        .lateral("fresh")
    )
    rows = await db.execute(
        select(ChannelRead.channel_id, fresh.c.id, fresh.c.ref_type, fresh.c.ref_id)
        .select_from(ChannelRead)
        .outerjoin(fresh, true())
        .where(ChannelRead.user_id == me, ChannelRead.channel_id.in_(wanted))
    )
    found: dict[uuid.UUID, int] = {}
    announced: list[tuple[uuid.UUID, tuple[str, uuid.UUID]]] = []
    for channel_id, ident, ref_type, ref_id in rows:
        found.setdefault(channel_id, 0)
        if ref_type is not None:
            announced.append((channel_id, (ref_type, ref_id)))
        elif ident is not None:
            found[channel_id] += 1
    there = await things(db, [each for _, each in announced]) if announced else {}
    for channel_id, each in announced:
        ref = there.get(each)
        if ref is not None and ref.live:
            found[channel_id] += 1
    return found


async def first(
    db: AsyncSession, me: uuid.UUID, channel_id: uuid.UUID
) -> tuple[uuid.UUID, datetime] | None:
    """The first message new to `me` in the channel, in the feed's order, and
    when it was posted: where the page draws its "New" line. None with nothing
    new, or no mark."""
    rows = (
        await db.execute(
            select(Message.id, Message.created_at, Message.ref_type, Message.ref_id)
            .join(
                ChannelRead,
                and_(ChannelRead.channel_id == Message.channel_id, ChannelRead.user_id == me),
            )
            .where(
                Message.channel_id == channel_id,
                _feed(),
                Message.author_id.is_distinct_from(me),
                ChannelRead.read_at < _FIRST_SHOWN,
            )
            .order_by(Message.created_at, Message.id)
            .limit(LOOKS)
        )
    ).all()
    announced = [(row.ref_type, row.ref_id) for row in rows if row.ref_type is not None]
    there = await things(db, announced) if announced else {}
    for row in rows:
        ref = there.get((row.ref_type, row.ref_id)) if row.ref_type is not None else None
        if row.ref_type is None or (ref is not None and ref.live):
            return row.id, row.created_at
    return None


async def mark(db: AsyncSession, me: uuid.UUID, channel: Channel, upto: Message | None) -> bool:
    """Marks the channel read up to `upto` in its feed, or as opened with nothing
    in it: whether the mark moved. It never goes back, however late a tab's
    answer comes: the later of the two stays."""
    at: datetime = channel.created_at
    if upto is not None:
        # What shows above it was read too, one let through later included: the
        # latest of when they first showed.
        shown = await db.scalar(
            select(func.max(_FIRST_SHOWN)).where(
                Message.channel_id == channel.id,
                _feed(),
                tuple_(Message.created_at, Message.id) <= (upto.created_at, upto.id),
            )
        )
        at = max(shown or upto.created_at, upto.created_at)
    asked = insert(ChannelRead).values(channel_id=channel.id, user_id=me, read_at=at)
    moved = await db.scalar(
        asked.on_conflict_do_update(
            index_elements=[ChannelRead.channel_id, ChannelRead.user_id],
            set_={"read_at": asked.excluded.read_at},
            where=ChannelRead.read_at < asked.excluded.read_at,
        ).returning(ChannelRead.channel_id)
    )
    return moved is not None


async def theirs(db: AsyncSession, me: uuid.UUID) -> list[ChannelRead]:
    """The account's marks, oldest first (export)."""
    return list(
        await db.scalars(
            select(ChannelRead).where(ChannelRead.user_id == me).order_by(ChannelRead.read_at)
        )
    )


async def forget(db: AsyncSession, me: uuid.UUID) -> None:
    """The account's marks gone (erase)."""
    await db.execute(delete(ChannelRead).where(ChannelRead.user_id == me))
