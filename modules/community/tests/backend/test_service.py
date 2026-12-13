"""community's rules on real Postgres (`dev plans/contracts/community.md` §2, §7):
who reads and posts where, the pages and threads, what holds a message, slow
mode, replies, mentions and their notices, editing and deleting, what
moderation does, the announcements, the overview, the picker and the admin's
channels."""

from __future__ import annotations

import asyncio
import dataclasses
import uuid
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from community import moderation as kinds
from community import privacy, server_copy, service
from community.models import Channel, LastPost, Message, Presence
from community.schemas import ChannelIn, NewMessage
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem, clock
from kernel import privacy as kernel_privacy
from kernel import server_copy as kernel_server_copy

from ..conftest import Who, make_person, make_role
from .conftest import Configured, Later, People, Plans, Sent, Things, as_reader, make_channel

pytestmark = [pytest.mark.db, pytest.mark.asyncio(loop_scope="session")]


async def say(
    db: AsyncSession,
    who: Who,
    channel: Channel,
    body: str = "Hello there",
    **extra: Any,
) -> dict[str, Any]:
    found = await service.post(
        db, await as_reader(db, who), channel.slug, NewMessage(body=body, **extra)
    )
    await db.commit()
    return found


async def page_of(db: AsyncSession, who: Who | None, channel: Channel) -> list[dict[str, Any]]:
    return list((await service.page(db, await as_reader(db, who), channel.slug, None))["items"])


async def refused(code: str, call: Any) -> Problem:
    with pytest.raises(Problem) as caught:
        await call
    assert caught.value.code == code, caught.value.code
    return caught.value


def mention(who: Who) -> str:
    return f"<@{who.id}>"


async def blocked_on_a_lock(database: Database) -> None:
    """Waits, up to 5 seconds, until a statement on this database waits on a row lock."""
    async with database.sessions() as probe:
        for _ in range(250):
            waiting = await probe.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
                    " AND wait_event_type = 'Lock'"
                )
            )
            await probe.rollback()
            if waiting:
                return
            await asyncio.sleep(0.02)
    raise AssertionError("Nothing waited on a lock.")


# --- who reads and posts where -----------------------------------------------------------------


async def test_everyone_reads_an_open_channel_and_a_signed_in_member_posts(
    db: AsyncSession,
) -> None:
    channel = await make_channel(db)
    member = await make_person(db, "Ada")
    posted = await say(db, member, channel, "First!")
    assert posted["html"] == "<p>First!</p>"
    assert posted["author"]["name"] == "Ada"
    assert posted["mine"]
    assert not posted["held"]
    seen = await page_of(db, None, channel)
    assert [each["id"] for each in seen] == [posted["id"]]
    assert not seen[0]["mine"]


async def test_a_members_channel_is_refused_to_a_visitor(db: AsyncSession) -> None:
    channel = await make_channel(db, read="members")
    member = await make_person(db)
    await say(db, member, channel)
    await refused("community.members_only", page_of(db, None, channel))
    assert len(await page_of(db, member, channel)) == 1


async def test_a_roles_channel_answers_as_missing_without_the_role(db: AsyncSession) -> None:
    role = await make_role(db)
    channel = await make_channel(
        db, read="roles", read_roles=[role], post="roles", post_roles=[role]
    )
    holder = await make_person(db, roles=[role])
    other = await make_person(db)
    owner = await make_person(db, roles=["owner"])
    await say(db, holder, channel)
    await refused("community.not_found", page_of(db, other, channel))
    await refused("community.not_found", page_of(db, None, channel))
    assert len(await page_of(db, owner, channel)) == 1
    await refused("community.not_found", say(db, other, channel))


async def test_an_entitled_channel_opens_to_whom_hook_9_grants(
    db: AsyncSession, plans: Plans
) -> None:
    channel = await make_channel(db, read="entitled")
    member = await make_person(db)
    paying = await make_person(db)
    plans.allow(paying.id, channel.id)
    await refused("community.no_access", page_of(db, member, channel))
    await refused("community.no_access", page_of(db, None, channel))
    await say(db, paying, channel)
    assert len(await page_of(db, paying, channel)) == 1


async def test_posting_needs_a_verified_address_and_the_channels_scope(db: AsyncSession) -> None:
    role = await make_role(db)
    nobody = await make_channel(db, post="nobody")
    artists = await make_channel(db, post="roles", post_roles=[role])
    unverified = await make_person(db, verified=False)
    member = await make_person(db)
    artist = await make_person(db, roles=[role])
    owner = await make_person(db, roles=["owner"])
    await refused("community.email_unverified", say(db, unverified, artists))
    await refused("community.may_not_post", say(db, member, nobody))
    await refused("community.may_not_post", say(db, member, artists))
    await say(db, artist, artists)
    await say(db, owner, nobody)


async def test_an_archived_channel_is_gone_from_reading_and_posting(db: AsyncSession) -> None:
    channel = await make_channel(db, archived_at=clock.now())
    member = await make_person(db)
    await refused("community.not_found", page_of(db, member, channel))
    await refused("community.not_found", say(db, member, channel))


# --- pages --------------------------------------------------------------------------------------


async def test_a_page_is_the_newest_50_oldest_first_and_before_reads_the_older(
    db: AsyncSession,
) -> None:
    channel = await make_channel(db)
    member = await make_person(db)
    start = clock.now() - timedelta(hours=1)
    rows = [
        Message(
            id=uuid.uuid4(),
            channel_id=channel.id,
            author_id=member.id,
            body=f"number {n}",
            created_at=start + timedelta(seconds=n),
        )
        for n in range(55)
    ]
    # Someone else's held and hidden messages, the newest: no page of this reader's counts them.
    stranger = await make_person(db)
    theirs = [
        Message(
            id=uuid.uuid4(),
            channel_id=channel.id,
            author_id=stranger.id,
            body="kept back",
            status=status,
            created_at=start + timedelta(minutes=5, seconds=n),
        )
        for n, status in enumerate(("held", "hidden", "held"))
    ]
    db.add_all([*rows, *theirs])
    await db.commit()
    who = await as_reader(db, member)
    first = await service.page(db, who, channel.slug, None)
    assert next(each["html"] for each in first["items"]) == "<p>number 5</p>"
    assert len(first["items"]) == 50
    cursor = first["before"]
    assert cursor is not None
    # The message the cursor came from goes: the cursor is a place, and still reads (CodeRabbit on #214).
    await service.delete_own(db, who, rows[5].id)
    await db.commit()
    older = await service.page(db, who, channel.slug, cursor)
    assert [each["html"] for each in older["items"]] == [f"<p>number {n}</p>" for n in range(5)]
    assert older["before"] is None
    for bad in ("nonsense", "12.zz", "1." + "0" * 32 + "1"):
        await refused("community.bad_cursor", service.page(db, who, channel.slug, bad))


async def test_words_are_escaped_linked_and_mentions_drawn_by_name_now(db: AsyncSession) -> None:
    channel = await make_channel(db)
    member = await make_person(db, "Ada")
    friend = await make_person(db, "Grace")
    posted = await say(
        db, member, channel, f"<b>hi</b> {mention(friend)}\nsee https://example.com/a."
    )
    assert posted["html"] == (
        f'<p>&lt;b&gt;hi&lt;/b&gt; <span class="mention" data-account="{friend.id}">@Grace</span><br>see '
        '<a href="https://example.com/a" rel="ugc nofollow noopener">https://example.com/a</a>.</p>'
    )
    await db.execute(
        text("UPDATE auth_user SET display_name = 'Grace H' WHERE id = :id"), {"id": friend.id}
    )
    await db.commit()
    assert "@Grace H</span>" in (await page_of(db, member, channel))[0]["html"]


async def test_a_message_names_whom_it_mentions_for_their_cards(
    db: AsyncSession, config: Configured, pages: People
) -> None:
    """DM2 (community 0.2.1): each account the words mention that's still there, once, in
    the order first mentioned, with its badge and page; the words mark whose each mention
    is. One that's gone is left out, its words "@someone"."""
    artist_role = await make_role(db, name="Artist")
    config.value = config.value.model_copy(update={"badges": [artist_role], "member_badge": "Fan"})
    channel = await make_channel(db)
    member = await make_person(db, "Ada")
    artist = await make_person(db, "J Tone", roles=[artist_role])
    pages.add(artist.id, "/collective/j-tone")
    fan = await make_person(db, "Grace")
    gone = await make_person(db, "Lin")
    body = f"{mention(fan)} {mention(artist)} {mention(gone)} and {mention(fan)} again"
    posted = await say(db, member, channel, body)
    assert posted["mentions"] == [
        {"id": str(fan.id), "name": "Grace", "badge": "Fan", "page": None},
        {"id": str(artist.id), "name": "J Tone", "badge": "Artist", "page": "/collective/j-tone"},
        {"id": str(gone.id), "name": "Lin", "badge": "Fan", "page": None},
    ]
    assert posted["html"] == (
        f'<p><span class="mention" data-account="{fan.id}">@Grace</span> '
        f'<span class="mention" data-account="{artist.id}">@J Tone</span> '
        f'<span class="mention" data-account="{gone.id}">@Lin</span> and '
        f'<span class="mention" data-account="{fan.id}">@Grace</span> again</p>'
    )
    await db.execute(text("DELETE FROM auth_user WHERE id = :id"), {"id": gone.id})
    await db.commit()
    [read] = await page_of(db, member, channel)
    assert [each["id"] for each in read["mentions"]] == [str(fan.id), str(artist.id)]
    assert '<span class="mention">@someone</span> and' in read["html"]
    # Only the account's own id goes in the attribute: a typed `data-account` is words.
    typed = await say(db, member, channel, '<span data-account="x">hi</span>')
    assert typed["html"] == '<p>&lt;span data-account="x"&gt;hi&lt;/span&gt;</p>'
    assert typed["mentions"] == []


# --- held messages ----------------------------------------------------------------------------


async def test_the_kernels_filters_hold_a_message_only_its_author_sees(
    db: AsyncSession, sent: Sent
) -> None:
    sent.held_words = ("spoiler",)
    channel = await make_channel(db)
    author = await make_person(db)
    other = await make_person(db)
    posted = await say(db, author, channel, "a spoiler here")
    assert posted["held"]
    assert [each["held"] for each in await page_of(db, author, channel)] == [True]
    assert await page_of(db, other, channel) == []
    case = (
        await db.execute(
            text(
                "SELECT c.source, r.reason, r.note FROM kernel_moderation_case c"
                " JOIN kernel_moderation_report r ON r.case_id = c.id"
                " WHERE c.target_type = 'community.message' AND c.target_id = :id"
            ),
            {"id": posted["id"]},
        )
    ).one()
    assert case.source == "filter"
    assert case.reason == "filter"
    assert case.note == "term"


async def test_a_new_members_link_is_held_and_an_older_members_isnt(
    db: AsyncSession, config: Configured
) -> None:
    channel = await make_channel(db)
    new = await make_person(db, joined=clock.now() - timedelta(days=6))
    older = await make_person(db, joined=clock.now() - timedelta(days=8))
    assert (await say(db, new, channel, "see https://example.com"))["held"]
    assert not (await say(db, new, channel, "no link at all"))["held"]
    assert not (await say(db, older, channel, "see https://example.com"))["held"]
    config.value = config.value.model_copy(update={"hold_new_member_links": False})
    assert not (await say(db, new, channel, "and https://example.org"))["held"]


async def test_the_same_words_again_within_10_minutes_are_held(
    db: AsyncSession, config: Configured, later: Later
) -> None:
    channel = await make_channel(db)
    author = await make_person(db)
    assert not (await say(db, author, channel, "Buy my  mixtape"))["held"]
    assert (await say(db, author, channel, "buy my mixtape"))["held"]
    later.by(minutes=11)
    assert not (await say(db, author, channel, "buy my mixtape"))["held"]
    config.value = config.value.model_copy(update={"hold_repeats": False})
    assert not (await say(db, author, channel, "buy my mixtape"))["held"]


async def test_a_dismissal_shows_a_held_message_and_sends_its_notices(
    db: AsyncSession, sent: Sent
) -> None:
    sent.held_words = ("spoiler",)
    channel = await make_channel(db)
    author = await make_person(db)
    friend = await make_person(db)
    posted = await say(db, author, channel, f"a spoiler {mention(friend)}")
    assert sent.to("community.mention") == []
    await kinds.Reportable().dismissed(db, posted["id"])
    await db.commit()
    assert [each["id"] for each in await page_of(db, friend, channel)] == [posted["id"]]
    assert sent.to("community.mention") == [friend.id]
    assert {"k": "message", "e": "again", "m": posted["id"], "c": str(channel.id)} in sent.told


# --- slow mode --------------------------------------------------------------------------------


async def test_slow_mode_makes_a_member_wait_and_not_a_manager(
    db: AsyncSession, later: Later
) -> None:
    channel = await make_channel(db, slow_seconds=30)
    member = await make_person(db)
    manager = await make_person(db, roles=["editor"])
    await say(db, member, channel, "one")
    problem = await refused("community.slow", say(db, member, channel, "two"))
    assert problem.status == 429
    assert 0 < problem.extra["wait_seconds"] <= 30
    overview = await service.overview(db, await as_reader(db, member))
    card = next(each for each in overview["channels"] if each["id"] == str(channel.id))
    assert 0 < card["wait_seconds"] <= 30
    await say(db, manager, channel, "one")
    await say(db, manager, channel, "two")
    overview = await service.overview(db, await as_reader(db, manager))
    card = next(each for each in overview["channels"] if each["id"] == str(channel.id))
    assert card["wait_seconds"] == 0  # the server lets a manager post: the page does too
    later.by(seconds=31)
    await say(db, member, channel, "three")


async def test_deleting_a_message_doesnt_end_slow_mode(db: AsyncSession) -> None:
    channel = await make_channel(db, slow_seconds=600)
    member = await make_person(db)
    posted = await say(db, member, channel, "one")
    await service.delete_own(db, await as_reader(db, member), uuid.UUID(posted["id"]))
    await db.commit()
    problem = await refused("community.slow", say(db, member, channel, "two"))
    assert 590 < problem.extra["wait_seconds"] <= 600


async def test_two_posts_at_once_in_separate_sessions_pass_slow_mode_once(
    database: Database, db: AsyncSession
) -> None:
    channel = await make_channel(db, slow_seconds=60)
    member = await make_person(db)
    async with database.sessions() as first, database.sessions() as second:
        who = await as_reader(first, member)
        await service.post(first, who, channel.slug, NewMessage(body="first"))
        # The first holds slow mode's lock until it commits: the second waits on it.
        racing = asyncio.create_task(
            service.post(
                second, await as_reader(second, member), channel.slug, NewMessage(body="b")
            )
        )
        await asyncio.sleep(0.5)
        assert not racing.done()
        await first.commit()
        with pytest.raises(Problem) as caught:
            await racing
        assert caught.value.code == "community.slow"
        await second.rollback()
    assert len(await page_of(db, member, channel)) == 1


# --- replies, threads and notices -------------------------------------------------------------


async def test_a_reply_and_a_thread_reply_tell_whom_they_answer_once(
    db: AsyncSession, sent: Sent
) -> None:
    channel = await make_channel(db)
    root_author = await make_person(db, "Root")
    replier = await make_person(db, "Replier")
    root = await say(db, root_author, channel, "Root message")
    reply = await say(db, replier, channel, "A reply", reply_to=root["id"])
    assert reply["reply_to"] == {"id": root["id"], "name": "Root"}
    in_thread = await say(db, replier, channel, "In the thread", thread=root["id"])
    assert in_thread["thread_id"] == root["id"]
    assert sent.to("community.reply") == [root_author.id, root_author.id]
    _, _, context, link = sent.notices[-1]
    assert context == {"name": "Replier", "channel": channel.slug}
    assert link == f"/community/{channel.slug}?thread={root['id']}"
    shown = await page_of(db, None, channel)
    assert [each["id"] for each in shown] == [root["id"], reply["id"]]
    assert shown[0]["thread"]["count"] == 1
    found = await service.thread(db, await as_reader(db, None), uuid.UUID(root["id"]))
    assert [each["id"] for each in found["items"]] == [in_thread["id"]]
    # Their own reply tells nobody.
    await say(db, root_author, channel, "Mine", thread=root["id"])
    assert sent.to("community.reply") == [root_author.id, root_author.id]


async def test_a_reply_tells_an_author_only_while_they_read_the_channel(
    db: AsyncSession, sent: Sent
) -> None:
    role = await make_role(db)
    channel = await make_channel(db, read="roles", read_roles=[role], post="members")
    author = await make_person(db, "Author", roles=[role])
    replier = await make_person(db, "Replier", roles=[role])
    root = await say(db, author, channel, "Root message")
    await db.execute(text("DELETE FROM auth_user_role WHERE user_id = :id"), {"id": author.id})
    await db.commit()
    await say(db, replier, channel, "A reply", reply_to=root["id"])
    await say(db, replier, channel, "In the thread", thread=root["id"])
    assert sent.to("community.reply") == []  # it would name the channel they can't open (#214)


async def test_a_reply_names_a_shown_message_in_the_same_place(db: AsyncSession) -> None:
    channel = await make_channel(db)
    other = await make_channel(db)
    member = await make_person(db)
    root = await say(db, member, channel, "root")
    elsewhere = await say(db, member, other, "elsewhere")
    in_thread = await say(db, member, channel, "threaded", thread=root["id"])
    await refused("community.bad_reply", say(db, member, channel, "x", reply_to=elsewhere["id"]))
    await refused("community.bad_reply", say(db, member, channel, "x", thread=in_thread["id"]))
    await refused("community.bad_reply", say(db, member, channel, "x", reply_to=in_thread["id"]))
    second = await make_person(db)
    await say(db, second, channel, "fine", thread=root["id"], reply_to=in_thread["id"])
    await refused("community.bad_reply", say(db, second, channel, "x", reply_to=str(uuid.uuid4())))


async def test_mentions_are_told_once_and_only_of_people_who_read_the_channel(
    db: AsyncSession, sent: Sent
) -> None:
    role = await make_role(db)
    channel = await make_channel(
        db, read="roles", read_roles=[role], post="roles", post_roles=[role]
    )
    author = await make_person(db, roles=[role])
    friend = await make_person(db, roles=[role])
    outsider = await make_person(db)
    await say(db, author, channel, f"{mention(friend)} and {mention(friend)} {mention(author)}")
    assert sent.to("community.mention") == [friend.id]
    await refused("community.bad_mention", say(db, author, channel, f"hi {mention(outsider)}"))
    many = " ".join(f"<@{uuid.uuid4()}>" for _ in range(11))
    await refused("community.bad_mention", say(db, author, channel, many))


# --- editing and deleting -----------------------------------------------------------------------


async def test_an_author_edits_within_15_minutes_and_only_their_own(
    db: AsyncSession, later: Later, sent: Sent
) -> None:
    channel = await make_channel(db)
    author = await make_person(db)
    other = await make_person(db)
    friend = await make_person(db)
    posted = await say(db, author, channel, "frist")
    ident = uuid.UUID(posted["id"])
    edited = await service.edit(db, await as_reader(db, author), ident, f"first {mention(friend)}")
    await db.commit()
    assert edited["edited"]
    assert edited["html"].startswith("<p>first")
    assert sent.to("community.mention") == [friend.id]
    await service.edit(db, await as_reader(db, author), ident, f"first! {mention(friend)}")
    await db.commit()
    assert sent.to("community.mention") == [friend.id]
    await refused("community.not_yours", service.edit(db, await as_reader(db, other), ident, "x"))
    later.by(minutes=16)
    await refused("community.too_late", service.edit(db, await as_reader(db, author), ident, "x"))


async def test_an_edit_the_filters_hold_leaves_every_other_readers_view(
    db: AsyncSession, sent: Sent
) -> None:
    channel = await make_channel(db)
    author = await make_person(db)
    other = await make_person(db)
    posted = await say(db, author, channel, "fine words")
    sent.held_words = ("spoiler",)
    found = await service.edit(db, await as_reader(db, author), uuid.UUID(posted["id"]), "spoiler")
    await db.commit()
    assert found["held"]
    assert await page_of(db, other, channel) == []
    assert [each["held"] for each in await page_of(db, author, channel)] == [True]


async def test_a_held_message_edited_then_let_through_tells_as_a_new_one_would(
    db: AsyncSession, sent: Sent
) -> None:
    channel = await make_channel(db)
    author = await make_person(db, "Author")
    replier = await make_person(db, "Replier")
    root = await say(db, author, channel, "Root message")
    sent.held_words = ("spoiler",)
    held = await say(db, replier, channel, "a spoiler", reply_to=root["id"])
    assert held["held"]
    sent.held_words = ()
    await service.edit(db, await as_reader(db, replier), uuid.UUID(held["id"]), "fixed words")
    await db.commit()
    row = await db.get(Message, uuid.UUID(held["id"]))
    assert row is not None
    assert row.status == "held"
    await service.release(db, row)
    await db.commit()
    assert sent.to("community.reply") == [
        author.id
    ]  # never shown before: its notice goes now (#214)


async def test_deleting_a_thread_root_leaves_a_placeholder_until_its_last_reply_goes(
    db: AsyncSession,
) -> None:
    channel = await make_channel(db)
    author = await make_person(db)
    replier = await make_person(db)
    root = await say(db, author, channel, "root")
    reply = await say(db, replier, channel, "reply", thread=root["id"])
    lone = await say(db, author, channel, "lone")
    answer = await say(db, replier, channel, "answer", reply_to=lone["id"])
    who = await as_reader(db, author)
    await refused(
        "community.not_yours",
        service.delete_own(db, await as_reader(db, replier), uuid.UUID(root["id"])),
    )
    await service.delete_own(db, who, uuid.UUID(root["id"]))
    await service.delete_own(db, who, uuid.UUID(lone["id"]))
    await db.commit()
    shown = {each["id"]: each for each in await page_of(db, None, channel)}
    assert shown[root["id"]]["author"] is None
    assert shown[root["id"]]["html"] is None
    assert shown[root["id"]]["thread"]["count"] == 1
    assert lone["id"] not in shown
    assert shown[answer["id"]]["reply_to"] is None
    await service.delete_own(db, await as_reader(db, replier), uuid.UUID(reply["id"]))
    await db.commit()
    assert await db.get(Message, uuid.UUID(root["id"])) is None


async def test_erasing_a_root_while_a_reply_is_written_keeps_the_reply(
    database: Database, db: AsyncSession
) -> None:
    """An erase takes a root with no replies yet while someone's reply to it
    commits: the erase waits for it and leaves the placeholder, never the
    reply cascaded away with the root (CodeRabbit on #214)."""
    channel = await make_channel(db)
    author = await make_person(db)
    replier = await make_person(db)
    root = await say(db, author, channel, "root")
    async with database.sessions() as writing, database.sessions() as erasing:
        reply = await service.post(
            writing,
            await as_reader(writing, replier),
            channel.slug,
            NewMessage(body="reply", thread=root["id"]),
        )
        row = await erasing.get(Message, uuid.UUID(root["id"]))
        assert row is not None
        taking = asyncio.create_task(service.remove(erasing, row))
        await blocked_on_a_lock(database)  # the erase waits on the writer: then the reply commits
        await writing.commit()
        await taking
        await erasing.commit()
    kept = await db.get(Message, uuid.UUID(root["id"]), populate_existing=True)
    assert kept is not None
    assert kept.status == "removed"
    assert await db.get(Message, uuid.UUID(reply["id"]), populate_existing=True) is not None


async def test_someone_elses_message_in_a_channel_one_cant_read_is_missing(
    db: AsyncSession,
) -> None:
    role = await make_role(db)
    channel = await make_channel(db, read="roles", read_roles=[role], post="members")
    author = await make_person(db, roles=[role])
    outsider = await make_person(db)
    posted = await say(db, author, channel, "for the role")
    who = await as_reader(db, outsider)
    await refused("community.not_found", service.delete_own(db, who, uuid.UUID(posted["id"])))
    await db.rollback()


# --- moderation ---------------------------------------------------------------------------------


async def test_a_moderators_hide_keeps_it_for_its_author_and_delete_takes_it(
    db: AsyncSession,
) -> None:
    channel = await make_channel(db)
    author = await make_person(db)
    other = await make_person(db, "Other")
    first = await say(db, author, channel, f"one {mention(other)}")
    second = await say(db, author, channel, "two")
    kind = kinds.Reportable()
    item = await kind.describe(db, first["id"])
    assert item is not None
    assert item.author_id == author.id
    assert item.excerpt == "one @Other"
    assert item.what == f"A message in #{channel.slug}"
    assert item.link == f"/community/{channel.slug}?message={first['id']}"
    await kind.apply(db, first["id"], "hide")
    await kind.apply(db, second["id"], "delete")
    await db.commit()
    assert await page_of(db, other, channel) == []
    assert [each["id"] for each in await page_of(db, author, channel)] == [first["id"]]
    assert await kind.describe(db, first["id"]) is None
    assert await kind.describe(db, "not an id") is None


# --- announcements ------------------------------------------------------------------------------


async def test_a_published_thing_is_announced_once_in_each_channel_that_announces_it(
    db: AsyncSession, tracks: Things
) -> None:
    announcing = await make_channel(db, announces=["music.track"])
    also = await make_channel(db, announces=["music.track", "blog.post"])
    quiet = await make_channel(db)
    track = tracks.add(title="Catalyst")
    made = await service.announce(db, "music.track", track)
    await db.commit()
    assert made >= 2
    assert await service.announce(db, "music.track", track) == 0
    await db.commit()
    shown = await page_of(db, None, announcing)
    assert len(shown) == 1
    assert shown[0]["card"]["title"] == "Catalyst"
    assert shown[0]["card"]["heading"] == "New in Tracks"
    assert shown[0]["author"] == {
        "id": None,
        "name": service.site_name(),
        "badge": "Automatic",
        "page": None,
    }
    assert len(await page_of(db, None, also)) == 1
    assert await page_of(db, None, quiet) == []
    tracks.hide(track)
    assert await page_of(db, None, announcing) == []


async def test_a_page_reads_past_announcements_of_things_gone(
    db: AsyncSession, tracks: Things, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The newest rows are announcements whose things went: the page reads on
    until it has a page of what the reader sees (CodeRabbit on #214)."""
    channel = await make_channel(db, announces=["music.track"])
    member = await make_person(db)
    await say(db, member, channel, "Still here")
    gone = [tracks.add(title=f"Gone {n}") for n in range(3)]
    for each in gone:
        await service.announce(db, "music.track", each)
    await db.commit()
    for each in gone:
        tracks.hide(each)
    monkeypatch.setattr(service, "PAGE", 2)
    found = await service.page(db, await as_reader(db, None), channel.slug, None)
    assert [each["html"] for each in found["items"]] == ["<p>Still here</p>"]
    assert found["before"] is None


async def test_announceable_is_what_refs_gives_that_lifecycle_publishes(
    tracks: Things, monkeypatch: pytest.MonkeyPatch, db: AsyncSession
) -> None:
    monkeypatch.setattr(
        service.lifecycle, "model_of", lambda kind: object if kind == "music.track" else None
    )
    assert await service.announceable(db) == [{"type": "music.track", "label": "Tracks"}]
    assert service.heading("discography.release") == "New release"
    assert service.heading("blog.post") == "New on the blog"
    assert service.heading("shop.product") == "New in the Marketplace"


# --- the page, the picker and presence ----------------------------------------------------------


async def test_the_overview_locks_what_a_reader_cant_open_and_leaves_out_roles_only(
    db: AsyncSession, plans: Plans
) -> None:
    role = await make_role(db)
    open_ = await make_channel(db)
    members = await make_channel(db, read="members")
    roles = await make_channel(db, read="roles", read_roles=[role])
    paid = await make_channel(db, read="entitled")
    visitor = await service.overview(db, await as_reader(db, None))
    cards = {each["id"]: each for each in visitor["channels"]}
    assert cards[str(open_.id)]["can_read"]
    assert not cards[str(open_.id)]["can_post"]
    assert not cards[str(members.id)]["can_read"]
    assert str(roles.id) not in cards
    assert cards[str(paid.id)]["offers"] == [
        {"module": "plans", "label": "Join Gold", "link": "/plans/gold"}
    ]
    holder = await make_person(db, roles=[role])
    mine = {
        each["id"]: each
        for each in (await service.overview(db, await as_reader(db, holder)))["channels"]
    }
    assert mine[str(roles.id)]["can_read"]
    assert mine[str(open_.id)]["can_post"]
    assert visitor["sign_up"] in ("open", "invite", "closed")


async def test_the_overview_says_when_a_readers_time_out_ends(db: AsyncSession) -> None:
    """CW3 (VM Website's Community board): a reader timed out sees when they may post
    again; one whose time-out has ended, and a visitor, see none."""
    person = await make_person(db)
    base = await as_reader(db, person)
    until = clock.now() + timedelta(hours=2)
    running = dataclasses.replace(
        base, user=SimpleNamespace(**vars(base.user), timed_out_until=until)
    )
    assert (await service.overview(db, running))["timed_out_until"] == until
    over = clock.now() - timedelta(minutes=1)
    ended = dataclasses.replace(base, user=SimpleNamespace(**vars(base.user), timed_out_until=over))
    assert (await service.overview(db, ended))["timed_out_until"] is None
    assert (await service.overview(db, base))["timed_out_until"] is None
    assert (await service.overview(db, await as_reader(db, None)))["timed_out_until"] is None


async def test_artists_carry_their_badge_and_fans_are_counted(
    db: AsyncSession, config: Configured
) -> None:
    artist_role = await make_role(db, name="Artist")
    config.value = config.value.model_copy(update={"badges": [artist_role], "member_badge": "Fan"})
    before = (await service.overview(db, await as_reader(db, None)))["fans"]
    artist = await make_person(db, "An artist", roles=[artist_role])
    await make_person(db, "A fan")
    found = await service.overview(db, await as_reader(db, None))
    assert {
        "id": str(artist.id),
        "name": "An artist",
        "badge": "Artist",
        "page": None,
    } in found["artists"]
    assert found["fans"] == before + 1
    channel = await make_channel(db)
    posted = await say(db, artist, channel)
    assert posted["author"]["badge"] == "Artist"


async def test_online_is_seen_within_75_seconds_and_people_only_for_the_signed_in(
    db: AsyncSession, later: Later, pages: People
) -> None:
    # "0" sorts first: the people are the first 50 by name, and other tests' are online too.
    person = await make_person(db, "0 Online one")
    pages.add(person.id, "/roster/online-one")
    await service.mark_seen(db, [person.id])
    await db.commit()
    now = await service.online_now(db)
    signed_in = service.online_for(now, await as_reader(db, person))
    assert {
        "id": str(person.id),
        "name": "0 Online one",
        "badge": "Fan",
        "page": "/roster/online-one",
    } in signed_in["people"]
    visitor = service.online_for(now, await as_reader(db, None))
    assert visitor["people"] == []
    assert visitor["count"] == signed_in["count"]
    later.by(seconds=76)
    assert person.id not in [each for each, _ in await service.online(db)]


async def test_a_mark_seen_never_moves_a_time_back(db: AsyncSession, later: Later) -> None:
    """Two rounds of who's online at once (the hub's own and another's): the older
    read committing last leaves the newer time, so no one drops off the list (the
    v1.0 gate's flaky `test_who_is_online_goes_out_when_it_changes_and_expires`)."""
    person = await make_person(db)
    later.by(seconds=76)
    await service.mark_seen(db, [person.id])
    await db.commit()
    later.by(seconds=-76)
    await service.mark_seen(db, [person.id])  # read a moment earlier, committed later
    await db.commit()
    later.by(seconds=76)
    assert person.id in [each for each, _ in await service.online(db)]


async def test_the_picker_finds_who_may_read_by_name(db: AsyncSession) -> None:
    role = await make_role(db)
    channel = await make_channel(
        db, read="roles", read_roles=[role], post="roles", post_roles=[role]
    )
    asking = await make_person(db, "Zed Asker", roles=[role])
    tag = uuid.uuid4().hex[:6]
    reader = await make_person(db, f"Zq{tag} Reader", roles=[role])
    await make_person(db, f"Zq{tag} Outsider")
    found = await service.people(db, await as_reader(db, asking), channel.slug, f"zq{tag}")
    assert [each["id"] for each in found] == [str(reader.id)]
    by_word = await service.people(db, await as_reader(db, asking), channel.slug, "Reader")
    assert str(reader.id) in [each["id"] for each in by_word]
    assert str(asking.id) not in [
        each["id"]
        for each in await service.people(db, await as_reader(db, asking), channel.slug, "Zed")
    ]


async def test_the_picker_looks_past_people_who_cant_read_the_channel(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch, plans: Plans
) -> None:
    """The first names it finds can't read a plan's channel: it keeps looking
    for ones who can (CodeRabbit on #214)."""
    channel = await make_channel(db, read="entitled", post="members")
    asking = await make_person(db)
    plans.allow(asking.id, channel.id)
    prefix = f"Q{uuid.uuid4().hex[:6]}"
    await make_person(db, f"{prefix} a")
    await make_person(db, f"{prefix} b")
    reader = await make_person(db, f"{prefix} c")
    plans.allow(reader.id, channel.id)
    monkeypatch.setattr(service, "PICKER_LOOKS", 2)
    found = await service.people(db, await as_reader(db, asking), channel.slug, prefix)
    assert [each["id"] for each in found] == [str(reader.id)]


async def test_the_picker_asks_only_for_a_roles_channels_readers(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A roles channel's picker asks Postgres for those with a role it names,
    not every name to check one by one (CodeRabbit on #214)."""
    role = await make_role(db)
    channel = await make_channel(db, read="roles", read_roles=[role], post="members")
    asking = await make_person(db, roles=[role])
    prefix = f"Q{uuid.uuid4().hex[:6]}"
    await make_person(db, f"{prefix} a")
    await make_person(db, f"{prefix} b")
    reader = await make_person(db, f"{prefix} c", roles=[role])
    monkeypatch.setattr(service, "PICKER_LOOKS", 2)
    monkeypatch.setattr(service, "PICKER_BATCHES", 1, raising=False)
    found = await service.people(db, await as_reader(db, asking), channel.slug, prefix)
    assert [each["id"] for each in found] == [str(reader.id)]


# --- the admin's channels -----------------------------------------------------------------------


async def test_no_more_channels_open_than_the_order_can_name(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One limit both ways: past MOST_OPEN open channels, a new one or a restore
    is refused, so the order can always name each (CodeRabbit on #214)."""
    open_now = int(
        await db.scalar(text("SELECT count(*) FROM community_channel WHERE archived_at IS NULL"))
        or 0
    )
    monkeypatch.setattr(service, "MOST_OPEN", open_now + 1)
    last = await service.create_channel(db, ChannelIn(slug=f"z-{uuid.uuid4().hex[:8]}"))
    await db.commit()
    await refused(
        "community.too_many_channels",
        service.create_channel(db, ChannelIn(slug=f"z-{uuid.uuid4().hex[:8]}")),
    )
    await db.rollback()
    await service.archive(db, uuid.UUID(last["id"]), archived=True)
    await db.commit()
    other = await service.create_channel(db, ChannelIn(slug=f"z-{uuid.uuid4().hex[:8]}"))
    await db.commit()
    await refused(
        "community.too_many_channels", service.archive(db, uuid.UUID(last["id"]), archived=False)
    )
    await db.rollback()
    await service.archive(db, uuid.UUID(other["id"]), archived=True)
    await db.commit()


async def test_staff_make_change_order_archive_and_restore_channels(db: AsyncSession) -> None:
    name = f"a-{uuid.uuid4().hex[:8]}"
    made = await service.create_channel(
        db, ChannelIn(slug=name, topic="Talk", read="roles", read_roles=["artist"], post="members")
    )
    await db.commit()
    assert made["read_roles"] == ["artist"]
    assert made["messages"] == 0
    with pytest.raises(Problem) as caught:
        await service.create_channel(db, ChannelIn(slug=name))
    assert caught.value.code == "community.slug_taken"
    await db.rollback()
    assert made["version"] == 1
    changed = await service.update_channel(
        db,
        uuid.UUID(made["id"]),
        ChannelIn(slug=name, read="everyone", read_roles=["artist"], version=1),
    )
    await db.commit()
    assert changed["read"] == "everyone"
    assert changed["read_roles"] == []
    assert changed["version"] == 2
    # Another admin's save from the version before: refused, with the channel as it is (#214).
    stale = await refused(
        "community.channel_changed",
        service.update_channel(db, uuid.UUID(made["id"]), ChannelIn(slug=name, version=1)),
    )
    assert stale.status == 409
    assert stale.extra["channel"]["version"] == 2
    await db.rollback()
    await refused(
        "community.version_needed",
        service.update_channel(db, uuid.UUID(made["id"]), ChannelIn(slug=name)),
    )
    await db.rollback()
    listed = await service.admin_channels(db)
    open_ids = [each["id"] for each in listed["items"] if not each["archived"]]
    reordered = await service.order_channels(
        db, [made["id"], *[i for i in open_ids if i != made["id"]]]
    )
    await db.commit()
    assert reordered["items"][0]["id"] == made["id"]
    await make_channel(
        db
    )  # another open channel, so naming one isn't every one (CodeRabbit on #214)
    await refused("community.bad_order", service.order_channels(db, [made["id"]]))
    await db.rollback()
    archived = await service.archive(db, uuid.UUID(made["id"]), archived=True)
    await db.commit()
    assert archived["archived"]
    restored = await service.archive(db, uuid.UUID(made["id"]), archived=False)
    await db.commit()
    assert not restored["archived"]
    assert restored["position"] >= len(open_ids) - 1


# --- references, server copy, export and erase -------------------------------------------------


async def test_a_message_is_a_reference_while_its_shown(db: AsyncSession, tracks: Things) -> None:
    from community.refs import Messages

    channel = await make_channel(db)
    author = await make_person(db, "Ada")
    posted = await say(db, author, channel, "Worth a fire")
    ident = uuid.UUID(posted["id"])
    found = (await Messages().find(db, [ident]))[ident]
    assert found.live
    assert not found.open  # answered in its channel or thread: no comments under it (#214)
    assert found.title == "Worth a fire"
    assert found.line == "Ada"
    assert found.path == f"/community/{channel.slug}?message={ident}"
    await kinds.Reportable().apply(db, posted["id"], "hide")
    await db.commit()
    hidden = (await Messages().find(db, [ident]))[ident]
    assert not hidden.live
    assert hidden.title == "A message"
    assert hidden.path is None


async def test_crawlers_read_channels_and_cards_and_no_members_words(
    db: AsyncSession, tracks: Things
) -> None:
    role = await make_role(db)
    channel = await make_channel(db, topic="Talk about anything", announces=["music.track"])
    hidden = await make_channel(db, read="roles", read_roles=[role])
    member = await make_person(db)
    await say(db, member, channel, "a private thought")
    track = tracks.add(title="Catalyst")
    await service.announce(db, "music.track", track)
    await db.commit()
    pages = server_copy.CommunityPages()
    hub = await pages.page(db, "/community", {})
    one = await pages.page(db, f"/community/{channel.slug}", {"slug": channel.slug})
    assert hub is not None
    assert one is not None
    words = str(hub.words) + str(one.words)
    # CM6: the page's line is the board's lead, as the page says it.
    lead = "Talk music, art and battles with the collective and other fans. Free to join."
    assert hub.description == lead
    assert lead in str(hub.words)
    assert "Talk about anything" in words
    assert "Catalyst" in words
    assert "private thought" not in words
    assert await pages.page(db, f"/community/{hidden.slug}", {"slug": hidden.slug}) is None
    entries = [each.path for each in await pages.sitemap(db)]
    assert f"/community/{channel.slug}" in entries
    assert f"/community/{hidden.slug}" not in entries


async def test_crawlers_read_json_ld_on_the_page_and_each_open_channel(db: AsyncSession) -> None:
    """SPEC 16's Public pages row (the v1.0 gate): `/community` is a CollectionPage
    listing the channels anyone reads; a channel one, part of it. A members' channel
    keeps its JSON-LD to its heading and line, as its words."""
    channel = await make_channel(db, topic="Talk about anything")
    members = await make_channel(db, read="members", topic="For members")
    pages = server_copy.CommunityPages()
    hub = await pages.page(db, "/community", {})
    assert isinstance(hub, kernel_server_copy.Page)
    (found,) = hub.data
    assert found["@context"] == "https://schema.org"
    assert found["@type"] == "CollectionPage"
    assert found["name"] == "Community"
    assert found["url"].endswith("/community")
    listed = {each["url"].rpartition("/")[2]: each for each in found["hasPart"]}
    assert listed[channel.slug]["@type"] == "CollectionPage"
    assert listed[channel.slug]["name"] == f"#{channel.slug}"
    assert listed[channel.slug]["description"] == "Talk about anything"
    assert members.slug not in listed
    for each in (channel, members):
        one = await pages.page(db, f"/community/{each.slug}", {"slug": each.slug})
        assert isinstance(one, kernel_server_copy.Page)
        (data,) = one.data
        assert data["@type"] == "CollectionPage"
        assert data["name"] == f"#{each.slug}"
        assert data["url"].endswith(f"/community/{each.slug}")
        assert data["isPartOf"]["url"] == found["url"]
        assert data["description"] == one.description


async def test_export_lists_a_persons_messages_and_erase_takes_them(db: AsyncSession) -> None:
    channel = await make_channel(db)
    person = await make_person(db)
    other = await make_person(db)
    root = await say(db, person, channel, "root")
    await say(db, other, channel, "reply", thread=root["id"])
    alone = await say(db, person, channel, "alone")
    await service.mark_seen(db, [person.id])
    await db.commit()
    subject = kernel_privacy.Subject(person.id, person.email)
    exported = await privacy.export_user_data(db, subject)
    assert [each["body"] for each in exported["messages"]] == ["root", "alone"]
    assert exported["messages"][0]["channel"] == channel.slug
    assert [each["channel"] for each in exported["last_posts"]] == [channel.slug]
    await privacy.delete_user_data(db, subject)
    await db.commit()
    assert await db.get(Message, uuid.UUID(alone["id"])) is None
    kept = await db.get(Message, uuid.UUID(root["id"]))
    assert kept is not None
    assert kept.status == "removed"
    assert kept.body is None
    assert kept.author_id is None
    assert await db.get(Presence, person.id) is None
    assert await db.get(LastPost, (channel.id, person.id)) is None
    assert (await privacy.export_user_data(db, subject)) == {
        "messages": [],
        "last_posts": [],
        "channel_reads": [],
        "direct_messages": [],
        "blocks": [],
    }


async def test_seed_makes_the_boards_five_channels_once(db: AsyncSession) -> None:
    from community import seed

    class Context:
        now = clock.now()

    await seed.seed(db, Context())  # type: ignore[arg-type]
    await db.commit()
    await seed.seed(db, Context())  # type: ignore[arg-type]
    await db.commit()
    slugs = set(
        await db.scalars(
            select(Channel.slug).where(Channel.slug.in_([each[0] for each in seed.CHANNELS]))
        )
    )
    assert slugs == {each[0] for each in seed.CHANNELS}
