"""Pinned messages in the channels (`dev plans/contracts/community-pins.md`,
decision 0108): a channel's list, pinning and unpinning.

Who may is `service.may_pin`: staff in every channel, and whoever posts in a
channel only some roles post in. A pin is two columns on its message, so it
goes with it, and ends when the message leaves the feed (`service.end_pin`).
At most MOST_PINS show in a channel, held under the channel's row lock. An
announcement whose thing has gone keeps its pin, isn't counted or listed, and
comes back with its thing."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from community import service
from community.models import MOST_PINS, Channel, Message
from kernel import Problem, clock


async def _views(
    db: AsyncSession, rows: Sequence[Message], who: service.Reader
) -> list[dict[str, Any]]:
    """The pinned rows the reader sees, in the order given."""
    found = await service.drawn_rows(db, rows, who)
    names = await service.names(db, [row.pinned_by for row, _ in found if row.pinned_by])
    return [
        {
            "message": view,
            "pinned_at": row.pinned_at.isoformat() if row.pinned_at else None,
            "by": names.get(row.pinned_by) if row.pinned_by else None,
        }
        for row, view in found
    ]


async def listed(db: AsyncSession, who: service.Reader, slug: str) -> dict[str, Any]:
    """The channel's pinned messages, the newest pin first."""
    channel = await service.open_channel(db, who, slug)
    rows = list(
        await db.scalars(
            select(Message)
            .where(Message.channel_id == channel.id, Message.pinned_at.is_not(None))
            .order_by(Message.pinned_at.desc(), Message.id.desc())
        )
    )
    return {"items": await _views(db, rows, who)}


async def _theirs(db: AsyncSession, who: service.Reader, ident: uuid.UUID) -> Message:
    """The message in a channel's feed, for someone who may pin there: the channel
    and then the message locked, so two people at once go one after the other,
    and one being hidden or deleted is seen as it ends up. The channel's lock
    leaves people posting there alone."""
    missing = Problem("community.not_found", 404, "That isn't here.")
    where = await db.scalar(select(Message.channel_id).where(Message.id == ident))
    channel = await db.scalar(
        select(Channel)
        .where(Channel.id == where, Channel.archived_at.is_(None))
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    # One they can't read answers as a missing one does.
    if channel is None or not (await service.readable(db, who, [channel]))[channel.id]:
        raise missing
    row = await db.scalar(
        select(Message)
        .where(Message.id == ident)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or row.thread_id is not None or row.status != "shown":
        raise missing
    if not service.may_pin(channel, who, await service.manages(db, who)):
        raise Problem("community.no_pin", 403, "You can't pin messages in this channel.")
    return row


async def pin(db: AsyncSession, who: service.Reader, ident: uuid.UUID) -> dict[str, Any]:
    """Pins the message; one pinned already stays as it is, whoever pinned it."""
    row = await _theirs(db, who, ident)
    if not await service.still_there(db, row):
        raise Problem("community.not_found", 404, "That isn't here.")
    if row.pinned_at is None:
        there = (await service.pin_counts(db, [row.channel_id])).get(row.channel_id, 0)
        if there >= MOST_PINS:
            raise Problem(
                "community.pins_full",
                409,
                f"This channel has {MOST_PINS} pinned messages, the most it can have. "
                "Unpin one first.",
            )
        row.pinned_at, row.pinned_by = clock.now(), who.id
        await db.flush()
        await service.pins_changed(db, row)
    found = await _views(db, [row], who)
    if not found:  # its thing went a moment ago
        raise Problem("community.not_found", 404, "That isn't here.")
    return found[0]


async def unpin(db: AsyncSession, who: service.Reader, ident: uuid.UUID) -> None:
    """Takes the pin off, whoever put it there; one that isn't pinned stays so."""
    row = await _theirs(db, who, ident)
    if row.pinned_at is not None:
        row.pinned_at = row.pinned_by = None
        await db.flush()
        await service.pins_changed(db, row)
