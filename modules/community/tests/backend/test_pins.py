"""Pinned messages in the channels (`dev plans/contracts/community-pins.md` §2,
§7): what can be pinned and who may, ten at most however many pin at once, what
ends a pin, who the live socket tells, and export and erase."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from community import events as community_events
from community import live, pins, privacy, service
from community.models import MOST_PINS, Channel, Message
from community.refs import Messages
from sqlalchemy import event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem, clock, refs
from kernel import privacy as kernel_privacy

from ..conftest import Who, make_person, make_role
from .conftest import Later, Plans, Sent, Things, as_reader, make_channel
from .test_live import hub, open_socket  # noqa: F401  (hub is a fixture)
from .test_service import blocked_on_a_lock, refused, say

pytestmark = [pytest.mark.db, pytest.mark.asyncio(loop_scope="session")]


async def make_staff(db: AsyncSession, name: str = "Dana") -> Who:
    """Someone who manages the channels, as an admin or an editor does."""
    return await make_person(db, name, roles=[await make_role(db, service.MANAGE)])


async def pin(db: AsyncSession, who: Any, ident: str | uuid.UUID) -> dict[str, Any]:
    found = await pins.pin(db, await as_reader(db, who), uuid.UUID(str(ident)))
    await db.commit()
    return found


async def unpin(db: AsyncSession, who: Any, ident: str | uuid.UUID) -> None:
    await pins.unpin(db, await as_reader(db, who), uuid.UUID(str(ident)))
    await db.commit()


async def listed(db: AsyncSession, who: Who | None, channel: Channel) -> list[dict[str, Any]]:
    return list((await pins.listed(db, await as_reader(db, who), channel.slug))["items"])


async def ids(db: AsyncSession, who: Who | None, channel: Channel) -> list[str]:
    return [each["message"]["id"] for each in await listed(db, who, channel)]


async def card(db: AsyncSession, who: Any, channel: Channel) -> dict[str, Any]:
    """The overview's card of the channel for `who`."""
    found = await service.overview(db, await as_reader(db, who))
    return next(each for each in found["channels"] if each["id"] == str(channel.id))


async def turned_down(db: AsyncSession, code: str, call: Any, *still: Channel) -> Problem:
    """`refused`, then the transaction rolled back as the route's is, and the channels
    `still` looked at read again."""
    problem = await refused(code, call)
    await db.rollback()
    for each in still:
        await db.refresh(each)
    return problem


async def row_of(db: AsyncSession, ident: str) -> Message:
    row = await db.get(Message, uuid.UUID(ident), with_for_update=True)
    assert row is not None
    return row


async def announced(db: AsyncSession, tracks: Things, channel: Channel) -> tuple[uuid.UUID, str]:
    """A thing that's live, and its card in the channel."""
    thing = tracks.add()
    assert await service.announce(db, "music.track", thing)
    await db.commit()
    ident = await db.scalar(
        select(Message.id).where(Message.channel_id == channel.id, Message.ref_id == thing)
    )
    return thing, str(ident)


# --- pinning ---------------------------------------------------------------------------------


async def test_staff_pin_anyones_message_and_everyone_finds_it(
    db: AsyncSession, later: Later
) -> None:
    channel = await make_channel(db)
    staff, author, member = await make_staff(db), await make_person(db), await make_person(db)
    first, second = await say(db, author, channel, "Read me"), await say(db, staff, channel, "Two")
    assert not first["pinned"]
    assert (await card(db, member, channel))["pins"] == 0
    pinned = await pin(db, staff, first["id"])
    assert pinned["by"] == "Dana"
    assert pinned["message"]["id"] == first["id"]
    assert pinned["message"]["pinned"]
    later.by(minutes=1)
    await pin(db, staff, second["id"])
    for who in (None, member, author, staff):  # the newest pin first, for a visitor too
        assert await ids(db, who, channel) == [second["id"], first["id"]]
        assert (await card(db, who, channel))["pins"] == 2
    feed = (await service.page(db, service.VISITOR, channel.slug, None))["items"]
    assert [each["pinned"] for each in feed] == [True, True]


async def test_pinned_again_or_unpinned_twice_changes_nothing(
    db: AsyncSession, later: Later, sent: Sent
) -> None:
    channel = await make_channel(db)
    staff, other = await make_staff(db), await make_staff(db, "Eve")
    said = await say(db, staff, channel)
    first = await pin(db, staff, said["id"])
    later.by(minutes=1)
    sent.told.clear()
    again = await pin(db, other, said["id"])
    assert (again["by"], again["pinned_at"]) == (first["by"], first["pinned_at"])
    assert sent.told == []
    await unpin(db, other, said["id"])  # whoever pinned it
    assert await listed(db, None, channel) == []
    sent.told.clear()
    await unpin(db, other, said["id"])
    assert sent.told == []


async def test_only_a_message_in_the_feed_is_pinned(db: AsyncSession, sent: Sent) -> None:
    channel = await make_channel(db)
    staff, author = await make_staff(db), await make_person(db)
    root = await say(db, author, channel)
    reply = await say(db, author, channel, "in the thread", thread=root["id"])
    sent.held_words = ("spoiler",)
    held = await say(db, staff, channel, "a spoiler")
    hidden, removed = await say(db, author, channel, "one"), await say(db, author, channel, "two")
    await service.hide(db, await row_of(db, hidden["id"]))
    await say(db, author, channel, "keeps it", thread=removed["id"])
    await service.delete_own(db, await as_reader(db, author), uuid.UUID(removed["id"]))
    await db.commit()
    for each in (reply, held, hidden, removed, {"id": str(uuid.uuid4())}):
        await turned_down(db, "community.not_found", pin(db, staff, each["id"]), channel)
        await turned_down(db, "community.not_found", unpin(db, staff, each["id"]), channel)
    assert await listed(db, staff, channel) == []


async def test_the_database_itself_refuses_a_pin_outside_the_feed(
    db: AsyncSession, sent: Sent
) -> None:
    channel = await make_channel(db)
    author = await make_person(db)
    root = await say(db, author, channel)
    reply = await say(db, author, channel, "in the thread", thread=root["id"])
    sent.held_words = ("spoiler",)
    held = await say(db, author, channel, "a spoiler")
    for each in (reply, held):
        with pytest.raises(IntegrityError, match="ck_community_message_pin_shown"):
            await db.execute(
                text("UPDATE community_message SET pinned_at = now() WHERE id = :id"),
                {"id": uuid.UUID(each["id"])},
            )
        await db.rollback()


# --- who may ---------------------------------------------------------------------------------


async def test_the_artists_pin_where_only_they_post_and_nowhere_else(db: AsyncSession) -> None:
    role = await make_role(db)
    theirs = await make_channel(db, post="roles", post_roles=[role])
    open_to_all, closed = await make_channel(db), await make_channel(db, post="nobody")
    artist, other = await make_person(db, roles=[role]), await make_person(db, roles=[role])
    member, staff = await make_person(db), await make_staff(db)
    said = await say(db, artist, theirs)
    elsewhere = await say(db, artist, open_to_all)
    for channel, who, may in (
        (theirs, artist, True),
        (theirs, staff, True),
        (theirs, member, False),
        (theirs, None, False),
        (open_to_all, artist, False),
        (open_to_all, staff, True),
        (open_to_all, member, False),
        (closed, artist, False),
        (closed, staff, True),
    ):
        assert (await card(db, who, channel))["can_pin"] is may
    await pin(db, staff, said["id"])
    await unpin(db, other, said["id"])  # they run the channel together
    await pin(db, artist, said["id"])
    for who, ident in ((member, said["id"]), (artist, elsewhere["id"]), (member, elsewhere["id"])):
        await turned_down(db, "community.no_pin", pin(db, who, ident), theirs)
        await turned_down(db, "community.no_pin", unpin(db, who, ident), theirs)
    assert await ids(db, None, theirs) == [said["id"]]


async def test_an_owner_pins_everywhere(db: AsyncSession) -> None:
    channel = await make_channel(db, post="nobody", read="entitled")
    owner = await make_person(db, roles=["owner"])
    said = await say(db, owner, channel)
    assert (await card(db, owner, channel))["can_pin"]
    await pin(db, owner, said["id"])


async def test_an_address_not_confirmed_or_a_time_out_stops_it(db: AsyncSession) -> None:
    role = await make_role(db, service.MANAGE)
    channel = await make_channel(db)
    said = await say(db, await make_person(db), channel)
    unverified = await make_person(db, roles=[role], verified=False)
    staff = await make_person(db, roles=[role])
    timed_out = SimpleNamespace(
        **staff.__dict__, timed_out_until=clock.now() + timedelta(minutes=5)
    )
    for who in (unverified, timed_out):
        assert not (await card(db, who, channel))["can_pin"]
        await turned_down(db, "community.no_pin", pin(db, who, said["id"]), channel)
    over = SimpleNamespace(**staff.__dict__, timed_out_until=clock.now() - timedelta(minutes=5))
    assert (await card(db, over, channel))["can_pin"]
    await pin(db, over, said["id"])


async def test_a_channel_they_cant_open_shows_nothing(db: AsyncSession, plans: Plans) -> None:
    role = await make_role(db)
    private = await make_channel(db, read="roles", read_roles=[role])
    members = await make_channel(db, read="members")
    plan = await make_channel(db, read="entitled")
    author, member = await make_person(db, roles=[role]), await make_person(db)
    staff = await make_person(db, roles=[role, await make_role(db, service.MANAGE)])
    outside = await make_staff(db)
    for who in (author, staff):
        plans.allow(who.id, plan.id)
    said = [await say(db, author, each) for each in (private, members, plan)]
    for each in said:
        await pin(db, staff, each["id"])
    await refused("community.not_found", listed(db, member, private))
    await refused("community.members_only", listed(db, None, members))
    await refused("community.no_access", listed(db, member, plan))
    for who, channel in ((None, members), (member, plan), (outside, plan)):
        found = await card(db, who, channel)
        assert (found["pins"], found["can_pin"]) == (0, False)
    assert (await card(db, member, members))["pins"] == 1
    # Staff who can't read it either: as a message that isn't there.
    for each in (said[0], said[2]):
        await turned_down(db, "community.not_found", pin(db, outside, each["id"]))
        await turned_down(db, "community.not_found", unpin(db, outside, each["id"]))


async def test_an_archived_channel_takes_no_pin(db: AsyncSession) -> None:
    channel = await make_channel(db)
    staff = await make_staff(db)
    said = await say(db, staff, channel)
    channel.archived_at = clock.now()
    await db.commit()
    await turned_down(db, "community.not_found", pin(db, staff, said["id"]), channel)


# --- ten at most -----------------------------------------------------------------------------


async def test_the_eleventh_is_refused_until_one_goes(db: AsyncSession, tracks: Things) -> None:
    channel = await make_channel(db, announces=["music.track"])
    staff = await make_staff(db)
    said = [await say(db, staff, channel, f"message {k}") for k in range(MOST_PINS)]
    thing, announcement = await announced(db, tracks, channel)
    for each in said[:-1]:
        await pin(db, staff, each["id"])
    await pin(db, staff, announcement)
    problem = await turned_down(db, "community.pins_full", pin(db, staff, said[-1]["id"]), channel)
    assert problem.status == 409
    assert problem.detail == (
        "This channel has 10 pinned messages, the most it can have. Unpin one first."
    )
    # One pinned already isn't an eleventh.
    await pin(db, staff, said[0]["id"])
    # A thing that went holds no place: nobody would find what to unpin.
    del tracks.items[thing]
    await pin(db, staff, said[-1]["id"])
    assert len(await listed(db, None, channel)) == MOST_PINS


async def test_two_at_once_never_pass_ten(db: AsyncSession, database: Database) -> None:
    channel = await make_channel(db)
    staff, other = await make_staff(db), await make_staff(db)
    said = [await say(db, staff, channel, f"message {k}") for k in range(MOST_PINS + 1)]
    for each in said[: MOST_PINS - 1]:
        await pin(db, staff, each["id"])
    async with database.sessions() as one, database.sessions() as two:
        await pins.pin(one, await as_reader(one, staff), uuid.UUID(said[-2]["id"]))
        second = asyncio.create_task(
            pins.pin(two, await as_reader(two, other), uuid.UUID(said[-1]["id"]))
        )
        await blocked_on_a_lock(database)
        # Posting there doesn't wait for a pin.
        await asyncio.wait_for(say(db, other, channel, "meanwhile"), 5)
        await one.commit()
        await turned_down(db, "community.pins_full", second)
        await two.rollback()
    assert (await card(db, None, channel))["pins"] == MOST_PINS


# --- what ends a pin -------------------------------------------------------------------------


@pytest.mark.parametrize("threaded", [False, True])
async def test_a_delete_takes_the_pin_with_it(db: AsyncSession, sent: Sent, threaded: bool) -> None:
    channel = await make_channel(db)
    staff, author = await make_staff(db), await make_person(db)
    said = await say(db, author, channel)
    if threaded:  # the message stays as "This message was deleted."
        await say(db, staff, channel, "a reply", thread=said["id"])
    await pin(db, staff, said["id"])
    sent.told.clear()
    await service.delete_own(db, await as_reader(db, author), uuid.UUID(said["id"]))
    await db.commit()
    assert await listed(db, staff, channel) == []
    assert (await card(db, staff, channel))["pins"] == 0
    assert {"k": "pins", "c": str(channel.id)} in sent.told


async def test_hidden_or_held_by_an_edit_ends_it_for_good(db: AsyncSession, sent: Sent) -> None:
    channel = await make_channel(db)
    staff, author = await make_staff(db), await make_person(db)
    hidden, edited = await say(db, author, channel, "one"), await say(db, author, channel, "two")
    for each in (hidden, edited):
        await pin(db, staff, each["id"])
    sent.told.clear()
    await service.hide(db, await row_of(db, hidden["id"]))
    await db.commit()
    assert await ids(db, None, channel) == [edited["id"]]
    assert {"k": "pins", "c": str(channel.id)} in sent.told
    sent.held_words = ("spoiler",)
    mine = await service.edit(
        db, await as_reader(db, author), uuid.UUID(edited["id"]), "two, a spoiler"
    )
    await db.commit()
    assert mine["held"]
    assert not mine["pinned"]
    assert await listed(db, author, channel) == []
    # Let through again, it shows and isn't pinned: whoever pinned it saw other words.
    await service.release(db, await row_of(db, edited["id"]))
    await db.commit()
    assert await listed(db, None, channel) == []
    row = await row_of(db, edited["id"])
    assert (row.status, row.pinned_at, row.pinned_by) == ("shown", None, None)


async def test_an_edit_that_shows_keeps_it_with_its_new_words(db: AsyncSession) -> None:
    channel = await make_channel(db)
    staff, author = await make_staff(db), await make_person(db)
    said = await say(db, author, channel, "Doors at 8")
    await pin(db, staff, said["id"])
    await service.edit(db, await as_reader(db, author), uuid.UUID(said["id"]), "Doors at 9")
    await db.commit()
    (found,) = await listed(db, None, channel)
    assert found["message"]["html"] == "<p>Doors at 9</p>"
    assert found["message"]["edited"]


async def test_a_pin_made_after_an_erase_read_the_message_ends_too(
    db: AsyncSession, database: Database
) -> None:
    """An erase reads the person's messages before it takes each away: one pinned in
    between is looked at again, or the row kept for its thread would stay pinned,
    which the database refuses."""
    channel = await make_channel(db)
    staff, author = await make_staff(db), await make_person(db)
    said = await say(db, author, channel)
    await say(db, staff, channel, "a reply", thread=said["id"])
    async with database.sessions() as other:
        (row,) = await service.theirs(other, author.id)
        await pin(db, staff, said["id"])
        await service.remove(other, row)
        await other.commit()
        assert (row.status, row.pinned_at, row.pinned_by) == ("removed", None, None)
    assert (await card(db, None, channel))["pins"] == 0


async def test_an_announcement_is_listed_while_its_thing_is_live(
    db: AsyncSession, tracks: Things
) -> None:
    role = await make_role(db)
    channel = await make_channel(db, announces=["music.track"], post="roles", post_roles=[role])
    artist = await make_person(db, "J Tone", roles=[role])
    thing, announcement = await announced(db, tracks, channel)
    await pin(db, artist, announcement)
    (found,) = await listed(db, None, channel)
    assert found["message"]["card"]["title"] == "Catalyst"
    assert found["by"] == "J Tone"
    tracks.hide(thing)
    assert await listed(db, None, channel) == []
    assert (await card(db, None, channel))["pins"] == 0
    await turned_down(db, "community.not_found", pin(db, artist, announcement), channel)
    tracks.items[thing] = replace(tracks.items[thing], live=True)
    assert await ids(db, None, channel) == [announcement]
    assert (await card(db, None, channel))["pins"] == 1
    tracks.hide(thing)
    await unpin(db, artist, announcement)  # one can still be taken off while it's away
    tracks.items[thing] = replace(tracks.items[thing], live=True)
    assert await listed(db, None, channel) == []


async def test_one_whose_thing_goes_as_its_pinned_is_not_there(
    db: AsyncSession, tracks: Things, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unpublished between the check and the answer: the documented 404, and no pin
    (CodeRabbit on #261)."""
    channel = await make_channel(db, announces=["music.track"])
    staff = await make_staff(db)
    thing, announcement = await announced(db, tracks, channel)
    asked = service.still_there

    async def then_gone(db: AsyncSession, row: Message) -> bool:
        there = await asked(db, row)
        tracks.hide(thing)
        return there

    monkeypatch.setattr(service, "still_there", then_gone)
    await turned_down(db, "community.not_found", pin(db, staff, announcement), channel)
    tracks.items[thing] = replace(tracks.items[thing], live=True)
    assert await listed(db, None, channel) == []


# --- the overview ----------------------------------------------------------------------------


async def test_the_overview_asks_once_however_many_channels(
    db: AsyncSession, database: Database
) -> None:
    @contextmanager
    def counted() -> Iterator[list[str]]:
        asked: list[str] = []

        def note(_c: Any, _u: Any, statement: str, *_: Any) -> None:
            if "pinned_at IS NOT NULL" in statement:
                asked.append(statement)

        engine = database.engine.sync_engine
        event.listen(engine, "before_cursor_execute", note)
        try:
            yield asked
        finally:
            event.remove(engine, "before_cursor_execute", note)

    staff = await make_staff(db)
    for _ in range(3):
        await pin(db, staff, (await say(db, staff, await make_channel(db)))["id"])
    with counted() as asked:
        await service.overview(db, await as_reader(db, staff))
    assert len(asked) == 1


# --- live ------------------------------------------------------------------------------------


async def test_each_reader_who_may_open_the_channel_hears_the_count(
    db: AsyncSession, hub: live.Hub, plans: Plans  # noqa: F811
) -> None:
    role = await make_role(db)
    private = await make_channel(db, read="roles", read_roles=[role])
    plan = await make_channel(db, read="entitled")
    public, elsewhere = await make_channel(db), await make_channel(db)
    staff = await make_person(db, roles=[role, await make_role(db, service.MANAGE)])
    holder, other = await make_person(db, roles=[role]), await make_person(db)
    for who in (staff, holder):
        plans.allow(who.id, plan.id)
    said = [await say(db, staff, each) for each in (private, plan, public)]
    visitor = await open_socket(hub, watch=public)
    away = await open_socket(hub, holder, watch=elsewhere)
    stranger = await open_socket(hub, other, watch=elsewhere)

    # Not before it commits.
    await pins.pin(db, await as_reader(db, staff), uuid.UUID(said[0]["id"]))
    await asyncio.sleep(0.2)
    assert [each for each in away.sent if each["type"] == "channel.pins"] == []
    await db.commit()
    await pin(db, staff, said[1]["id"])
    await pin(db, staff, said[2]["id"])
    for fake in (visitor, away, stranger):  # the last told: the two before it have been too
        await fake.heard("channel.pins", channel=public.slug)

    def told(fake: Any) -> list[tuple[str, int]]:
        heard = [each for each in fake.sent if each["type"] == "channel.pins"]
        return [(each["channel"], each["pins"]) for each in heard]

    assert told(away) == [(private.slug, 1), (plan.slug, 1), (public.slug, 1)]
    assert told(stranger) == told(visitor) == [(public.slug, 1)]
    # The message itself to those watching it, marked.
    changed = await visitor.message("message.changed", said[2]["id"])
    assert changed["message"]["pinned"]
    assert away.about(said[2]["id"]) == []
    visitor.sent.clear()
    await unpin(db, staff, said[2]["id"])
    assert (await visitor.heard("channel.pins"))["pins"] == 0
    assert not (await visitor.message("message.changed", said[2]["id"]))["message"]["pinned"]
    visitor.sent.clear()
    await pin(db, staff, said[2]["id"])
    assert (await visitor.heard("channel.pins"))["pins"] == 1
    visitor.sent.clear()
    await service.delete_own(db, await as_reader(db, staff), uuid.UUID(said[2]["id"]))
    await db.commit()
    assert (await visitor.heard("channel.pins"))["pins"] == 0


@pytest.mark.parametrize("kind", ["music.track", "blog.post"])
async def test_the_count_is_told_as_a_pinned_things_goes_and_comes_back(
    db: AsyncSession,
    database: Database,
    hub: live.Hub,  # noqa: F811
    tracks: Things,
    kind: str,
) -> None:
    """A thing unpublished takes its pinned card off the count, and published again
    puts it back, with no new message (CodeRabbit on #261). A blog post's too, which
    only blog's own event announces."""
    tracks.type = kind
    refs.install({kind: tracks, "community.message": Messages()}, None)  # `tracks` puts back
    channel = await make_channel(db, announces=[kind])
    staff = await make_staff(db)
    thing = tracks.add()
    assert await service.announce(db, kind, thing)
    await db.commit()
    announcement = await db.scalar(
        select(Message.id).where(Message.channel_id == channel.id, Message.ref_id == thing)
    )
    assert announcement is not None
    await pin(db, staff, announcement)
    visitor = await open_socket(hub, watch=channel)
    other = tracks.add()  # nothing pinned: nothing to tell

    async def hears(name: str, ident: uuid.UUID) -> None:
        listener = {
            "published": community_events.ANNOUNCE,
            "unpublished": community_events.UNPUBLISHED,
        }[name]
        payload = {"type": kind, "id": str(ident)}
        body = {
            "id": str(uuid.uuid4()),
            "name": f"kernel.content.{name}",
            "v": 1,
            "emitted_at": clock.now().isoformat(),
            "payload": payload,
        }
        await listener.job.run(SimpleNamespace(sessions=database.sessions), body)

    visitor.sent.clear()
    tracks.hide(thing)
    await hears("unpublished", other)
    await hears("unpublished", thing)
    assert (await visitor.heard("channel.pins"))["pins"] == 0
    assert len([each for each in visitor.sent if each["type"] == "channel.pins"]) == 1
    visitor.sent.clear()
    tracks.items[thing] = replace(tracks.items[thing], live=True)
    await hears("published", thing)
    assert (await visitor.heard("channel.pins"))["pins"] == 1
    assert [each for each in visitor.sent if each["type"] == "message.new"] == []


# --- export and erase -------------------------------------------------------------------------


async def test_export_says_what_was_pinned_and_a_pinner_who_leaves_leaves_the_pin(
    db: AsyncSession,
) -> None:
    channel = await make_channel(db)
    staff, author = await make_staff(db), await make_person(db)
    said = await say(db, author, channel)
    pinned = await pin(db, staff, said["id"])
    theirs = kernel_privacy.Subject(author.id, author.email)
    (message,) = (await privacy.export_user_data(db, theirs))["messages"]
    assert message["pinned_at"] == pinned["pinned_at"]
    subject = kernel_privacy.Subject(staff.id, staff.email)
    assert (await privacy.export_user_data(db, subject))["pins"] == [
        {"channel": channel.slug, "message": said["id"], "pinned_at": pinned["pinned_at"]}
    ]
    await privacy.delete_user_data(db, subject)
    await db.commit()
    (found,) = await listed(db, None, channel)
    assert found["by"] is None
    # The author's own leaves with their words.
    await privacy.delete_user_data(db, theirs)
    await db.commit()
    assert await listed(db, None, channel) == []


async def test_a_pinners_account_deleted_outright_leaves_the_pin(db: AsyncSession) -> None:
    channel = await make_channel(db)
    staff = await make_staff(db)
    said = await say(db, await make_person(db), channel)
    await pin(db, staff, said["id"])
    await db.execute(text("DELETE FROM auth_user WHERE id = :id"), {"id": staff.id})
    await db.commit()
    await db.refresh(await row_of(db, said["id"]))
    (found,) = await listed(db, None, channel)
    assert found["by"] is None
