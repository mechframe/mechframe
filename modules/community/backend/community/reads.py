"""What's new to a member in each channel (`dev plans/contracts/community-unread.md`).

A member's mark in a channel is when the last message they read was first shown.
New to them is what showed in the channel's feed after it, from anyone else: a
thread's replies don't count, nor do held, hidden and deleted messages, nor an
announcement whose thing has gone. A message a moderator lets through counts
from then, not from when it was written. A channel never opened has no mark,
and counts nothing."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import and_, delete, func, or_, select, true, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from community.models import Channel, ChannelRead, Message
from community.things import things

#: The most a channel's count reads to: past 99 the page says "99+".
MOST = 100
#: How many unread messages are looked through at a time for those that still show.
LOOKS = 200

#: When a message first showed: on posting, or once a moderator let it through.
_FIRST_SHOWN = func.coalesce(Message.told_at, Message.created_at)


def _feed() -> Any:
    """The channel's own shown messages, its threads' replies aside, as the index
    `ix_community_message_unread` has them."""
    return and_(Message.thread_id.is_(None), Message.status == "shown")


async def _showing(
    db: AsyncSession, me: uuid.UUID, channel_id: uuid.UUID
) -> AsyncIterator[list[tuple[uuid.UUID, datetime]]]:
    """The messages new to `me` in the channel that still show, LOOKS looked through
    at a time, in the feed's order: id and when posted. An announcement whose thing
    has gone isn't among them, however many there are (CodeRabbit on #259)."""
    last: tuple[datetime, uuid.UUID] | None = None
    while True:
        asked = (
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
        if last is not None:
            asked = asked.where(tuple_(Message.created_at, Message.id) > last)
        rows = (await db.execute(asked)).all()
        named = [(row.ref_type, row.ref_id) for row in rows if row.ref_type is not None]
        there = await things(db, named) if named else {}
        live = {each for each, ref in there.items() if ref.live}
        yield [
            (row.id, row.created_at)
            for row in rows
            if row.ref_type is None or (row.ref_type, row.ref_id) in live
        ]
        if len(rows) < LOOKS:
            return
        last = (rows[-1].created_at, rows[-1].id)


async def _tally(db: AsyncSession, *which: Any) -> dict[tuple[uuid.UUID, uuid.UUID], int]:
    """How many messages are new to each reader in each channel among the marks
    `which` picks, up to MOST, by reader and channel. One query however many
    marks, and one a content type for the announcements among them."""
    fresh = (
        select(Message.id, Message.ref_type, Message.ref_id)
        .where(
            Message.channel_id == ChannelRead.channel_id,
            _feed(),
            Message.author_id.is_distinct_from(ChannelRead.user_id),
            ChannelRead.read_at < _FIRST_SHOWN,
        )
        .limit(MOST)
        .lateral("fresh")
    )
    rows = await db.execute(
        select(
            ChannelRead.user_id,
            ChannelRead.channel_id,
            fresh.c.id,
            fresh.c.ref_type,
            fresh.c.ref_id,
        )
        .select_from(ChannelRead)
        .outerjoin(fresh, true())
        .where(*which)
    )
    found: dict[tuple[uuid.UUID, uuid.UUID], int] = {}
    looked: dict[tuple[uuid.UUID, uuid.UUID], int] = {}
    announced: list[tuple[tuple[uuid.UUID, uuid.UUID], tuple[str, uuid.UUID]]] = []
    for reader, channel_id, ident, ref_type, ref_id in rows:
        place = (reader, channel_id)
        found.setdefault(place, 0)
        looked[place] = looked.get(place, 0) + 1
        if ref_type is not None:
            announced.append((place, (ref_type, ref_id)))
        elif ident is not None:
            found[place] += 1
    there = await things(db, [each for _, each in announced]) if announced else {}
    for place, each in announced:
        ref = there.get(each)
        if ref is not None and ref.live:
            found[place] += 1
    for place, many in looked.items():
        # As many as it looks at, some of them of things gone: there may be more.
        if many == MOST and found[place] < MOST:
            count = 0
            async for showing in _showing(db, *place):
                count += len(showing)
                if count >= MOST:
                    break
            found[place] = min(count, MOST)
    return found


async def counts(
    db: AsyncSession, me: uuid.UUID, channels: Iterable[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """How many messages are new to `me` in each of the channels they've opened,
    up to MOST: one they haven't isn't in it."""
    wanted = list(channels)
    if not wanted:
        return {}
    found = await _tally(db, ChannelRead.user_id == me, ChannelRead.channel_id.in_(wanted))
    return {channel_id: count for (_, channel_id), count in found.items()}


async def counts_in(
    db: AsyncSession, channel_id: uuid.UUID, people: Iterable[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """How many messages in the channel are new to each of `people` who has
    opened it, up to MOST."""
    wanted = list(people)
    if not wanted:
        return {}
    found = await _tally(db, ChannelRead.channel_id == channel_id, ChannelRead.user_id.in_(wanted))
    return {reader: count for (reader, _), count in found.items()}


async def first(
    db: AsyncSession, me: uuid.UUID, channel_id: uuid.UUID
) -> tuple[uuid.UUID, datetime] | None:
    """The first message new to `me` in the channel, in the feed's order, and
    when it was posted: where the page draws its "New" line. None with nothing
    new, or no mark."""
    async for showing in _showing(db, me, channel_id):
        if showing:
            return showing[0]
    return None


async def mark(db: AsyncSession, me: uuid.UUID, channel: Channel, upto: Message | None) -> bool:
    """Marks the channel read up to `upto` in its feed, or as opened with nothing
    in it: whether the mark moved. It never goes back, however late a tab's
    answer comes: the later of the two stays."""
    at: datetime = channel.created_at
    if upto is not None:
        # What shows above it was read too, one let through later included: the
        # latest of when they first showed. Short of the first that shows below
        # it, though, which a page read before it came never had: one let through
        # after that stays new with it. One query, so both see the channel at one
        # moment, whatever commits meanwhile (CodeRabbit on #259).
        place = tuple_(Message.created_at, Message.id)
        below = (
            select(func.min(_FIRST_SHOWN))
            .where(
                Message.channel_id == channel.id,
                _feed(),
                upto.created_at <= _FIRST_SHOWN,
                place > (upto.created_at, upto.id),
                Message.author_id.is_distinct_from(me),
            )
            .correlate(None)
            .scalar_subquery()
        )
        above = select(func.max(_FIRST_SHOWN)).where(
            Message.channel_id == channel.id,
            _feed(),
            place <= (upto.created_at, upto.id),
            or_(below.is_(None), below > _FIRST_SHOWN),
        )
        at = max(await db.scalar(above) or upto.created_at, upto.created_at)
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
