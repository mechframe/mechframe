"""Unread counts in the channels (`dev plans/contracts/community-unread.md` §2,
§7): what counts and what doesn't, a mark that never goes back, where the
"New" line goes, who the live socket tells, and export and erase."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

import pytest
from community import live, privacy, reads, service
from community.models import Channel, ChannelRead, Message
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, clock
from kernel import privacy as kernel_privacy

from ..conftest import Who, make_person, make_role
from .conftest import Plans, Sent, Things, as_reader, make_channel
from .test_live import hub, open_socket  # noqa: F401  (hub is a fixture)
from .test_service import refused, say

pytestmark = [pytest.mark.db, pytest.mark.asyncio(loop_scope="session")]


async def unread(db: AsyncSession, who: Who | None, channel: Channel) -> int | None:
    """What the overview says is new to `who` in the channel."""
    found = await service.overview(db, await as_reader(db, who))
    card = next(each for each in found["channels"] if each["id"] == str(channel.id))
    count: int | None = card["unread"]
    return count


async def read(db: AsyncSession, who: Who, channel: Channel, upto: str | None) -> None:
    ident = uuid.UUID(upto) if upto else None
    await service.read(db, await as_reader(db, who), channel.slug, ident)
    await db.commit()


async def new_from(db: AsyncSession, who: Who | None, channel: Channel) -> str | None:
    """The message the page's "New" line goes over, whose time is the message's own."""
    found = await service.page(db, await as_reader(db, who), channel.slug, None)
    start = found["new_from"]
    if start is None:
        return None
    row = await db.get(Message, uuid.UUID(start["id"]))
    assert row is not None
    assert start["at"] == row.created_at.isoformat()
    ident: str = start["id"]
    return ident


async def announced(db: AsyncSession, tracks: Things) -> uuid.UUID:
    """A thing that's live, and its card in each channel that announces it: the thing's id."""
    thing = tracks.add()
    assert await service.announce(db, "music.track", thing)
    await db.commit()
    return thing


# --- what counts -----------------------------------------------------------------------------


async def test_a_channel_never_opened_counts_nothing(db: AsyncSession) -> None:
    channel = await make_channel(db)
    plan = await make_channel(db, read="entitled")
    author, reader = await make_person(db), await make_person(db)
    said = await say(db, author, channel)
    assert await unread(db, None, channel) is None
    assert await unread(db, reader, channel) is None
    assert await new_from(db, reader, channel) is None
    assert await unread(db, reader, plan) is None  # locked: nothing to count
    await read(db, reader, channel, said["id"])
    assert await unread(db, reader, channel) == 0


async def test_opening_an_empty_channel_makes_its_mark_and_the_next_message_counts(
    db: AsyncSession,
) -> None:
    channel = await make_channel(db)
    author, reader = await make_person(db), await make_person(db)
    await read(db, reader, channel, None)
    assert await unread(db, reader, channel) == 0
    first = await say(db, author, channel)
    # The same empty page, sent late: what came meanwhile stays unread.
    await read(db, reader, channel, None)
    assert await unread(db, reader, channel) == 1
    assert await new_from(db, reader, channel) == first["id"]


async def test_only_others_shown_messages_in_the_feed_count(db: AsyncSession, sent: Sent) -> None:
    channel = await make_channel(db)
    author, reader = await make_person(db), await make_person(db)
    root = await say(db, author, channel, "root")
    await read(db, reader, channel, root["id"])
    await say(db, reader, channel, "my own")
    await say(db, author, channel, "in the thread", thread=root["id"])
    sent.held_words = ("spoiler",)
    await say(db, author, channel, "a spoiler")
    assert await unread(db, reader, channel) == 0
    assert await new_from(db, reader, channel) is None
    first = await say(db, author, channel, "one")
    second = await say(db, author, channel, "two")
    assert await unread(db, reader, channel) == 2
    assert await new_from(db, reader, channel) == first["id"]
    await service.delete_own(db, await as_reader(db, author), uuid.UUID(first["id"]))
    hidden = await db.get(Message, uuid.UUID(second["id"]))
    assert hidden is not None
    await service.hide(db, hidden)
    await db.commit()
    assert await unread(db, reader, channel) == 0
    # The author has read nothing new of their own.
    assert await unread(db, author, channel) is None


async def test_a_message_let_through_after_a_read_counts(db: AsyncSession, sent: Sent) -> None:
    channel = await make_channel(db)
    author, reader = await make_person(db), await make_person(db)
    sent.held_words = ("spoiler",)
    held = await say(db, author, channel, "a spoiler")
    after = await say(db, author, channel, "after it")
    await read(db, reader, channel, after["id"])
    assert await unread(db, reader, channel) == 0
    row = await db.get(Message, uuid.UUID(held["id"]))
    assert row is not None
    await service.release(db, row)
    await db.commit()
    assert await unread(db, reader, channel) == 1
    assert await new_from(db, reader, channel) == held["id"]
    # Read to the same newest message again: the one let through is above it, and read too.
    await read(db, reader, channel, after["id"])
    assert await unread(db, reader, channel) == 0


async def test_an_announcement_counts_while_its_thing_is_live(
    db: AsyncSession, tracks: Things
) -> None:
    channel = await make_channel(db, announces=["music.track"], post="nobody")
    reader = await make_person(db)
    await read(db, reader, channel, None)
    gone, draft, live_one = [await announced(db, tracks) for _ in range(3)]
    assert await unread(db, reader, channel) == 3
    del tracks.items[gone]
    tracks.hide(draft)
    assert await unread(db, reader, channel) == 1
    kept = await db.scalar(
        select(Message.id).where(Message.channel_id == channel.id, Message.ref_id == live_one)
    )
    assert await new_from(db, reader, channel) == str(kept)


async def test_past_99_it_says_100(db: AsyncSession) -> None:
    channel = await make_channel(db)
    author, reader = await make_person(db), await make_person(db)
    await read(db, reader, channel, None)
    start = clock.now()
    db.add_all(
        Message(
            id=uuid.uuid4(),
            channel_id=channel.id,
            author_id=author.id,
            body=str(k),
            created_at=start + timedelta(milliseconds=k),
        )
        for k in range(130)
    )
    await db.commit()
    assert await unread(db, reader, channel) == reads.MOST == 100


# --- the mark --------------------------------------------------------------------------------


async def test_the_mark_never_goes_back(db: AsyncSession, database: Database) -> None:
    channel = await make_channel(db)
    author, reader = await make_person(db), await make_person(db)
    said = [await say(db, author, channel, f"message {k}") for k in range(3)]
    await read(db, reader, channel, said[2]["id"])
    await read(db, reader, channel, said[0]["id"])  # a slower tab
    assert await unread(db, reader, channel) == 0

    another = await make_person(db)

    async def tab(upto: str) -> None:
        async with database.sessions() as session:
            await read(session, another, channel, upto)

    await asyncio.gather(*(tab(each["id"]) for each in said * 3))
    assert await unread(db, another, channel) == 0


async def test_it_names_a_message_of_that_channel_the_reader_sees(
    db: AsyncSession, sent: Sent
) -> None:
    channel, other = await make_channel(db), await make_channel(db)
    members = await make_channel(db, read="roles", read_roles=["nobody-holds-this"])
    author, reader = await make_person(db), await make_person(db)
    root = await say(db, author, channel, "root")
    reply = await say(db, author, channel, "reply", thread=root["id"])
    elsewhere = await say(db, author, other)
    sent.held_words = ("spoiler",)
    held = await say(db, author, channel, "a spoiler")
    for ident in (reply["id"], elsewhere["id"], held["id"], str(uuid.uuid4())):
        await refused("community.not_found", read(db, reader, channel, ident))
    await refused("community.not_found", read(db, reader, members, None))
    assert await unread(db, reader, channel) is None
    # Their own held message is one they see, so it's a place to read to.
    await read(db, author, channel, held["id"])
    assert await unread(db, author, channel) == 0


async def test_the_overview_asks_once_however_many_channels(
    db: AsyncSession, database: Database
) -> None:
    reader = await make_person(db)

    @contextmanager
    def counted() -> Iterator[list[str]]:
        asked: list[str] = []

        def note(_c: Any, _u: Any, statement: str, *_: Any) -> None:
            if "community_channel_read" in statement:
                asked.append(statement)

        engine = database.engine.sync_engine
        event.listen(engine, "before_cursor_execute", note)
        try:
            yield asked
        finally:
            event.remove(engine, "before_cursor_execute", note)

    for _ in range(4):
        await read(db, reader, await make_channel(db), None)
    with counted() as asked:
        await service.overview(db, await as_reader(db, reader))
    assert len(asked) == 1
    with counted() as asked:
        await service.overview(db, service.VISITOR)
    assert asked == []


# --- live ------------------------------------------------------------------------------------


async def test_a_message_tells_each_member_who_may_read_it_but_its_author(
    db: AsyncSession, hub: live.Hub, plans: Plans  # noqa: F811
) -> None:
    role = await make_role(db)
    channel = await make_channel(db, read="roles", read_roles=[role])
    plan = await make_channel(db, read="entitled")
    elsewhere = await make_channel(db)
    author = await make_person(db, roles=[role])
    holder, other = await make_person(db, roles=[role]), await make_person(db)
    plans.allow(holder.id, plan.id)
    plans.allow(author.id, plan.id)

    visitor = await open_socket(hub, watch=elsewhere)
    mine = await open_socket(hub, author, watch=elsewhere)
    away = await open_socket(hub, holder, watch=elsewhere)
    watching = await open_socket(hub, holder, watch=channel)
    stranger = await open_socket(hub, other, watch=elsewhere)

    said = await say(db, author, channel)
    await away.heard("channel.unread", channel=channel.slug)
    await watching.message("message.new", said["id"])
    await say(db, author, plan)
    await away.heard("channel.unread", channel=plan.slug)
    # A thread reply doesn't count, so it tells nobody elsewhere.
    await say(db, author, channel, "in the thread", thread=said["id"])
    # Everyone may read this one: by the time it has told, the ones above have too.
    await say(db, author, public := await make_channel(db))
    for each in (away, stranger, watching):
        await each.heard("channel.unread", channel=public.slug)

    def told(fake: Any) -> list[str]:
        return [each["channel"] for each in fake.sent if each["type"] == "channel.unread"]

    assert told(away) == [channel.slug, plan.slug, public.slug]
    # Where they're watching too: scrolled up, or in another tab, it's unread there as well.
    assert told(watching) == [channel.slug, plan.slug, public.slug]
    assert told(stranger) == [public.slug]
    assert told(mine) == []
    assert told(visitor) == []


async def test_a_held_message_tells_once_its_let_through_and_an_announcement_at_once(
    db: AsyncSession, hub: live.Hub, sent: Sent, tracks: Things  # noqa: F811
) -> None:
    channel = await make_channel(db, announces=["music.track"])
    elsewhere = await make_channel(db)
    author, reader = await make_person(db), await make_person(db)
    away = await open_socket(hub, reader, watch=elsewhere)
    sent.held_words = ("spoiler",)
    held = await say(db, author, channel, "a spoiler")
    await announced(db, tracks)
    await away.heard("channel.unread", channel=channel.slug)
    told = {"type": "channel.unread", "channel": channel.slug}
    assert away.sent.count(told) == 1  # the announcement's: nothing yet for the held one
    away.sent.clear()
    row = await db.get(Message, uuid.UUID(held["id"]))
    assert row is not None
    await service.release(db, row)
    await db.commit()
    await away.heard("channel.unread", channel=channel.slug)


async def test_reading_in_one_tab_tells_the_readers_other_tabs_alone(
    db: AsyncSession, hub: live.Hub  # noqa: F811
) -> None:
    channel, elsewhere = await make_channel(db), await make_channel(db)
    author, reader, other = [await make_person(db) for _ in range(3)]
    said = [await say(db, author, channel, f"message {k}") for k in range(2)]
    tab = await open_socket(hub, reader, watch=elsewhere)
    someone = await open_socket(hub, other, watch=channel)
    await read(db, reader, channel, said[0]["id"])
    assert (await tab.heard("channel.read", channel=channel.slug))["unread"] == 1
    tab.sent.clear()
    await read(db, reader, channel, said[1]["id"])
    assert (await tab.heard("channel.read", channel=channel.slug))["unread"] == 0
    tab.sent.clear()
    await read(db, reader, channel, said[1]["id"])  # nothing moved: nobody's told
    await read(db, other, channel, said[1]["id"])
    assert (await someone.heard("channel.read"))["unread"] == 0
    assert [each for each in tab.sent if each["type"] == "channel.read"] == []
    assert len([each for each in someone.sent if each["type"] == "channel.read"]) == 1


# --- export and erase -------------------------------------------------------------------------


async def test_export_lists_the_marks_and_erase_takes_them(db: AsyncSession) -> None:
    channel = await make_channel(db)
    person = await make_person(db)
    await read(db, person, channel, None)
    subject = kernel_privacy.Subject(person.id, person.email)
    exported = await privacy.export_user_data(db, subject)
    (mark,) = exported["channel_reads"]
    assert mark["channel"] == channel.slug
    assert mark["read_at"] == channel.created_at.isoformat()
    await privacy.delete_user_data(db, subject)
    await db.commit()
    assert await db.get(ChannelRead, (channel.id, person.id)) is None
    assert (await privacy.export_user_data(db, subject))["channel_reads"] == []
