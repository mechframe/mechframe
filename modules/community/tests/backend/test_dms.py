"""Direct messages on real Postgres (`dev plans/contracts/community-dms.md` §2, §7):
one conversation per pair, who may open and write to one, blocking each way
answered the same, the switch, holds, edits and deletes as a channel's, the
first unread message's notice alone, read marks, a reported DM's case, the
departed side, what the live sockets hear and typing under a block, export
and erase."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from community import dms, live, privacy, service
from community import moderation as kinds
from community.models import Block, Conversation, DirectMessage
from community.schemas import NewDm, Settings
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem
from kernel import privacy as kernel_privacy

from ..conftest import Who, make_person
from .conftest import Configured, Later, Sent, as_reader
from .test_live import FakeSocket, open_socket, until
from .test_live import hub as hub  # the hub fixture, shared

pytestmark = [pytest.mark.db, pytest.mark.asyncio(loop_scope="session")]


async def refused(code: str, call: Any) -> Problem:
    with pytest.raises(Problem) as caught:
        await call
    assert caught.value.code == code, caught.value.code
    return caught.value


async def start(db: AsyncSession, who: Who, other: Who) -> dict[str, Any]:
    found = await dms.start(db, await as_reader(db, who), other.id)
    await db.commit()
    return found


async def write(
    db: AsyncSession, who: Who, card: dict[str, Any], body: str = "Hello", **extra: Any
) -> dict[str, Any]:
    found = await dms.send(
        db, await as_reader(db, who), uuid.UUID(card["id"]), NewDm(body=body, **extra)
    )
    await db.commit()
    return found


async def read(db: AsyncSession, who: Who, card: dict[str, Any]) -> list[dict[str, Any]]:
    found = await dms.page(db, await as_reader(db, who), uuid.UUID(card["id"]), None)
    return list(found["items"])


async def inbox(db: AsyncSession, who: Who) -> list[dict[str, Any]]:
    return list((await dms.inbox(db, await as_reader(db, who), None))["items"])


async def unread(db: AsyncSession, who: Who) -> bool:
    return await dms.unread(db, await as_reader(db, who))


async def seen_by(db: AsyncSession, who: Who, card: dict[str, Any]) -> None:
    await dms.mark_read(db, await as_reader(db, who), uuid.UUID(card["id"]))
    await db.commit()


async def block(db: AsyncSession, who: Who, other: Who) -> None:
    await dms.block(db, await as_reader(db, who), other.id)
    await db.commit()


# --- one conversation per pair ------------------------------------------------------------------


async def test_one_conversation_per_pair_whichever_opens_it(db: AsyncSession) -> None:
    ada = await make_person(db, "Ada")
    bo = await make_person(db, "Bo")
    first = await start(db, ada, bo)
    again = await start(db, bo, ada)
    assert first["id"] == again["id"]
    assert first["with"]["id"] == str(bo.id)
    assert first["with"]["name"] == "Bo"
    assert again["with"]["name"] == "Ada"
    assert first["last"] is None
    assert not first["unread"]
    assert not first["blocked"]
    pair = sorted([ada.id, bo.id])
    rows = list(await db.scalars(select(Conversation).where(Conversation.a_id == pair[0])))
    assert [(row.a_id, row.b_id) for row in rows] == [(pair[0], pair[1])]


async def test_two_opening_at_once_make_one_conversation(database: Database) -> None:
    async with database.sessions() as db:
        ada = await make_person(db)
        bo = await make_person(db)

    async def opens(who: Who, other: Who) -> str:
        async with database.sessions() as db:
            found = await dms.start(db, await as_reader(db, who), other.id)
            await db.commit()
            return str(found["id"])

    one, two = await asyncio.gather(opens(ada, bo), opens(bo, ada))
    assert one == two


async def test_no_one_messages_themselves_a_missing_or_inactive_account(db: AsyncSession) -> None:
    ada = await make_person(db)
    gone = await make_person(db)
    await db.execute(
        text("UPDATE auth_user SET status = 'suspended' WHERE id = :id"), {"id": gone.id}
    )
    await db.commit()
    reader = await as_reader(db, ada)
    await refused("community.not_found", dms.start(db, reader, ada.id))
    await refused("community.not_found", dms.start(db, reader, uuid.uuid4()))
    await refused("community.not_found", dms.start(db, reader, gone.id))


async def test_opening_and_writing_need_a_verified_address(db: AsyncSession) -> None:
    unverified = await make_person(db, verified=False)
    other = await make_person(db)
    reader = await as_reader(db, unverified)
    await refused("community.email_unverified", dms.start(db, reader, other.id))
    card = await start(db, other, unverified)
    await refused(
        "community.email_unverified", dms.send(db, reader, uuid.UUID(card["id"]), NewDm(body="Hi"))
    )


# --- each route's access ------------------------------------------------------------------------


async def test_a_stranger_to_the_conversation_gets_404_everywhere(db: AsyncSession) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    stranger = await make_person(db)
    card = await start(db, ada, bo)
    said = await write(db, ada, card, "Just us")
    ident, message = uuid.UUID(card["id"]), uuid.UUID(said["id"])
    who = await as_reader(db, stranger)
    await refused("community.not_found", dms.card(db, who, ident))
    await refused("community.not_found", dms.page(db, who, ident, None))
    await refused("community.not_found", dms.send(db, who, ident, NewDm(body="Me too")))
    await refused("community.not_found", dms.edit(db, who, ident, message, "Changed"))
    await refused("community.not_found", dms.delete_own(db, who, ident, message))
    await refused("community.not_found", dms.mark_read(db, who, ident))
    await refused("community.not_found", dms.card(db, who, uuid.uuid4()))
    assert await inbox(db, stranger) == []


async def test_both_read_and_write_and_the_inbox_is_newest_first(db: AsyncSession) -> None:
    ada = await make_person(db, "Ada")
    bo = await make_person(db, "Bo")
    cy = await make_person(db, "Cy")
    with_bo = await start(db, ada, bo)
    with_cy = await start(db, ada, cy)
    hello = await write(db, ada, with_bo, "Hello Bo")
    back = await write(db, bo, with_bo, "Hi Ada", reply_to=hello["id"])
    assert back["reply_to"] == {"id": hello["id"], "name": "Ada"}
    assert back["author"]["name"] == "Bo"
    assert back["thread"] is None
    assert [each["html"] for each in await read(db, ada, with_bo)] == [
        "<p>Hello Bo</p>",
        "<p>Hi Ada</p>",
    ]
    assert [each["mine"] for each in await read(db, bo, with_bo)] == [False, True]
    await write(db, cy, with_cy, "Hey")
    mine = await inbox(db, ada)
    assert [each["id"] for each in mine] == [with_cy["id"], with_bo["id"]]
    assert mine[1]["last"]["excerpt"] == "Hi Ada"
    assert not mine[1]["last"]["mine"]
    assert (await inbox(db, bo))[0]["last"] == {**mine[1]["last"], "mine": True}


async def test_a_reply_answers_a_shown_message_in_the_same_conversation(db: AsyncSession) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    cy = await make_person(db)
    ours = await start(db, ada, bo)
    theirs = await start(db, ada, cy)
    elsewhere = await write(db, ada, theirs, "Elsewhere")
    await refused(
        "community.bad_reply",
        dms.send(
            db,
            await as_reader(db, ada),
            uuid.UUID(ours["id"]),
            NewDm(body="No", reply_to=elsewhere["id"]),
        ),
    )


async def test_the_inbox_reads_in_pages_of_30(db: AsyncSession) -> None:
    me = await make_person(db)
    for _ in range(dms.INBOX_PAGE + 2):
        await start(db, me, await make_person(db))
    who = await as_reader(db, me)
    first = await dms.inbox(db, who, None)
    assert len(first["items"]) == dms.INBOX_PAGE
    rest = await dms.inbox(db, who, first["next_cursor"])
    assert len(rest["items"]) == 2
    assert rest["next_cursor"] is None
    assert not {each["id"] for each in first["items"]} & {each["id"] for each in rest["items"]}
    await refused("community.bad_cursor", dms.inbox(db, who, "nonsense"))


# --- blocking ----------------------------------------------------------------------------------


async def test_a_block_stops_dms_both_ways_and_reads_the_same_for_both(db: AsyncSession) -> None:
    ada = await make_person(db, "Ada")
    bo = await make_person(db, "Bo")
    card = await start(db, ada, bo)
    await write(db, ada, card, "Hi")
    await block(db, bo, ada)
    for who, other in ((ada, bo), (bo, ada)):
        reader = await as_reader(db, who)
        sent = await refused(
            "community.dm_blocked", dms.send(db, reader, uuid.UUID(card["id"]), NewDm(body="?"))
        )
        assert sent.status == 403
        assert sent.detail == "You can't message this member."
        opened = await refused("community.dm_blocked", dms.start(db, reader, other.id))
        assert opened.detail == sent.detail
        assert (await dms.card(db, reader, uuid.UUID(card["id"])))["blocked"]
    assert [each["name"] for each in await dms.blocks(db, await as_reader(db, bo))] == ["Ada"]
    assert await dms.blocks(db, await as_reader(db, ada)) == []
    await dms.unblock(db, await as_reader(db, bo), ada.id)
    await db.commit()
    assert not (await start(db, ada, bo))["blocked"]
    await write(db, ada, card, "Again")


async def test_blocking_twice_oneself_or_no_one_is_answered_plainly(db: AsyncSession) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    await block(db, ada, bo)
    await block(db, ada, bo)
    reader = await as_reader(db, ada)
    assert len(await dms.blocks(db, reader)) == 1
    await refused("community.not_found", dms.block(db, reader, ada.id))
    await refused("community.not_found", dms.block(db, reader, uuid.uuid4()))
    await dms.unblock(db, reader, uuid.uuid4())  # nothing to take away: no answer but 204


# --- the switch ---------------------------------------------------------------------------------


async def test_with_the_switch_off_every_dm_route_answers_dms_off(
    db: AsyncSession, config: Configured
) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    said = await write(db, ada, card, "Kept")
    config.value = Settings(badges=[], direct_messages=False)
    with pytest.raises(Problem) as caught:
        await dms.switched_on(db)
    assert (caught.value.code, caught.value.status) == ("community.dms_off", 404)
    config.value = Settings(badges=[])
    assert [each["id"] for each in await read(db, bo, card)] == [said["id"]]


# --- holds, edits and deletes ------------------------------------------------------------------


async def test_the_channels_holds_apply_and_a_held_dm_is_its_authors_alone(
    db: AsyncSession, sent: Sent, config: Configured
) -> None:
    sent.held_words = ("spoiler",)
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    held = await write(db, ada, card, "a spoiler")
    assert held["held"]
    assert [each["id"] for each in await read(db, ada, card)] == [held["id"]]
    assert await read(db, bo, card) == []
    assert not await unread(db, bo)
    assert (await inbox(db, bo))[0]["last"] is None
    assert sent.to("community.dm") == []
    repeated = await write(db, ada, card, "Buy my mixtape")
    assert not repeated["held"]
    assert (await write(db, ada, card, "buy my  mixtape"))["held"]
    newcomer = await make_person(db, joined=datetime.now(UTC))
    fresh = await make_person(db)
    theirs = await start(db, newcomer, fresh)
    assert (await write(db, newcomer, theirs, "see https://example.org"))["held"]


async def test_a_dismissal_shows_a_held_dm_and_sends_its_notice(
    db: AsyncSession, sent: Sent
) -> None:
    sent.held_words = ("spoiler",)
    ada = await make_person(db, "Ada")
    bo = await make_person(db)
    card = await start(db, ada, bo)
    held = await write(db, ada, card, "a spoiler")
    await kinds.ReportableDm().dismissed(db, held["id"])
    await db.commit()
    assert [each["id"] for each in await read(db, bo, card)] == [held["id"]]
    assert sent.to("community.dm") == [bo.id]
    assert await unread(db, bo)


async def test_an_edit_within_15_minutes_and_a_delete_any_time(
    db: AsyncSession, later: Later, sent: Sent
) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    said = await write(db, ada, card, "Helo")
    ident, message = uuid.UUID(card["id"]), uuid.UUID(said["id"])
    edited = await dms.edit(db, await as_reader(db, ada), ident, message, "Hello")
    await db.commit()
    assert edited["edited"]
    assert edited["source"] == "Hello"
    await refused(
        "community.not_yours", dms.edit(db, await as_reader(db, bo), ident, message, "Mine")
    )
    await refused(
        "community.not_yours", dms.delete_own(db, await as_reader(db, bo), ident, message)
    )
    sent.held_words = ("spoiler",)
    held = await dms.edit(db, await as_reader(db, ada), ident, message, "a spoiler")
    await db.commit()
    assert held["held"]
    assert await read(db, bo, card) == []
    later.by(minutes=16)
    await refused(
        "community.too_late", dms.edit(db, await as_reader(db, ada), ident, message, "Late")
    )
    await dms.delete_own(db, await as_reader(db, ada), ident, message)
    await db.commit()
    assert await read(db, ada, card) == []
    assert await db.get(DirectMessage, message) is None


async def test_a_dm_mentions_no_one() -> None:
    with pytest.raises(ValueError, match="mention"):
        NewDm(body=f"Hi <@{uuid.uuid4()}>")
    with pytest.raises(ValueError, match="at most 2,000"):
        NewDm(body="x" * 2001)


# --- notices and read marks ---------------------------------------------------------------------


async def test_only_the_first_unread_message_sends_a_notice(db: AsyncSession, sent: Sent) -> None:
    ada = await make_person(db, "Ada")
    bo = await make_person(db)
    card = await start(db, ada, bo)
    await write(db, ada, card, "One")
    await write(db, ada, card, "Two")
    assert sent.to("community.dm") == [bo.id]
    found = next(each for each in sent.notices if each[1] == "community.dm")
    assert found[2] == {"name": "Ada"}
    assert found[3] == f"/community/messages/{card['id']}"
    await seen_by(db, bo, card)
    await write(db, ada, card, "Three")
    assert sent.to("community.dm") == [bo.id, bo.id]
    await write(db, bo, card, "Back")  # their own writing reads nothing of the other's
    assert sent.to("community.dm") == [bo.id, bo.id, ada.id]


async def test_a_released_dm_is_unread_and_told_though_written_before_a_read(
    db: AsyncSession, sent: Sent, later: Later
) -> None:
    """Codex on #233: a held DM written before the other read a later one still
    reaches them as new once it shows: what counts is when it showed."""
    sent.held_words = ("spoiler",)
    ada = await make_person(db, "Ada")
    bo = await make_person(db)
    card = await start(db, ada, bo)
    held = await write(db, ada, card, "a spoiler")
    later.by(seconds=5)
    await write(db, ada, card, "Two")
    later.by(seconds=5)
    await seen_by(db, bo, card)
    assert sent.to("community.dm") == [bo.id]
    assert not await unread(db, bo)
    later.by(seconds=5)
    await kinds.ReportableDm().dismissed(db, held["id"])
    await db.commit()
    assert sent.to("community.dm") == [bo.id, bo.id]
    assert await unread(db, bo)
    assert (await inbox(db, bo))[0]["unread"]


async def test_read_marks_clear_the_unread_and_the_inbox_mark(db: AsyncSession) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    assert not await unread(db, bo)
    await write(db, ada, card, "Hi")
    assert await unread(db, bo)
    assert not await unread(db, ada)
    assert (await inbox(db, bo))[0]["unread"]
    assert not (await inbox(db, ada))[0]["unread"]
    await seen_by(db, bo, card)
    assert not await unread(db, bo)
    assert not (await inbox(db, bo))[0]["unread"]


# --- reports ------------------------------------------------------------------------------------


async def test_a_reported_dm_shows_staff_that_message_alone(db: AsyncSession) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    await write(db, ada, card, "Before it")
    bad = await write(db, bo, card, "The bad one")
    await write(db, ada, card, "After it")
    kind = kinds.ReportableDm()
    item = await kind.describe(db, bad["id"])
    assert item is not None
    assert item.author_id == bo.id
    assert item.excerpt == "The bad one"
    assert item.link is None
    assert item.what == "A direct message"
    await kind.apply(db, bad["id"], "hide")
    await db.commit()
    assert [each["html"] for each in await read(db, ada, card)] == [
        "<p>Before it</p>",
        "<p>After it</p>",
    ]
    assert bad["id"] in [each["id"] for each in await read(db, bo, card)]
    assert await kind.describe(db, bad["id"]) is None
    await kind.apply(db, bad["id"], "delete")
    await db.commit()
    assert await db.get(DirectMessage, uuid.UUID(bad["id"])) is None
    assert await kind.describe(db, "not an id") is None


# --- the departed side --------------------------------------------------------------------------


async def test_a_departed_member_reads_as_a_former_member_and_takes_no_more(
    db: AsyncSession,
) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    await write(db, ada, card, "Still here")
    await write(db, bo, card, "Leaving")
    await privacy.delete_user_data(db, kernel_privacy.Subject(bo.id, bo.email))
    await db.execute(text("DELETE FROM auth_user WHERE id = :id"), {"id": bo.id})
    await db.commit()
    found = await dms.card(db, await as_reader(db, ada), uuid.UUID(card["id"]))
    assert found["with"] is None
    assert found["blocked"]
    assert [each["html"] for each in await read(db, ada, card)] == ["<p>Still here</p>"]
    await refused(
        "community.dm_blocked",
        dms.send(db, await as_reader(db, ada), uuid.UUID(card["id"]), NewDm(body="Hello?")),
    )


# --- export and erase ---------------------------------------------------------------------------


async def test_export_holds_ones_own_dms_and_erase_takes_them(db: AsyncSession) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    cy = await make_person(db)
    with_bo = await start(db, ada, bo)
    with_cy = await start(db, ada, cy)
    await write(db, ada, with_bo, "Mine to Bo")
    await write(db, bo, with_bo, "Bo's words")
    await write(db, ada, with_cy, "Mine to Cy")
    await block(db, ada, cy)
    await block(db, cy, ada)
    subject = kernel_privacy.Subject(ada.id, ada.email)
    exported = await privacy.export_user_data(db, subject)
    assert [each["body"] for each in exported["direct_messages"]] == ["Mine to Bo", "Mine to Cy"]
    assert "Bo's words" not in str(exported)
    assert [each["account"] for each in exported["blocks"]] == [str(cy.id)]
    await privacy.delete_user_data(db, subject)
    await db.commit()
    again = await privacy.export_user_data(db, subject)
    assert again["direct_messages"] == []
    assert again["blocks"] == []
    assert await db.get(Conversation, uuid.UUID(with_bo["id"])) is not None  # Bo's words stay
    assert await db.get(Conversation, uuid.UUID(with_cy["id"])) is None  # nothing left in it
    assert await db.get(Block, (cy.id, ada.id)) is not None  # Cy's block is Cy's


# --- the live socket ----------------------------------------------------------------------------


async def test_a_dm_goes_to_its_participants_sockets_only(db: AsyncSession, hub: live.Hub) -> None:
    ada = await make_person(db, "Ada")
    bo = await make_person(db, "Bo")
    stranger = await make_person(db)
    theirs = await open_socket(hub, bo)
    mine = await open_socket(hub, ada)
    nosy = await open_socket(hub, stranger)
    visitor = await open_socket(hub)
    card = await start(db, ada, bo)
    said = await write(db, ada, card, "Live hello")
    heard = await theirs.message("dm.new", said["id"])
    assert heard["conversation"] == card["id"]
    assert not heard["message"]["mine"]
    assert (await mine.message("dm.new", said["id"]))["message"]["mine"]
    await seen_by(db, bo, card)
    assert (await theirs.heard("dm.read"))["conversation"] == card["id"]
    await asyncio.sleep(0.3)
    assert nosy.about(said["id"]) == []
    assert visitor.about(said["id"]) == []
    assert not [each for each in mine.sent if each["type"] == "dm.read"]


async def test_a_block_or_unblock_tells_both_sides_to_read_the_card_again(
    db: AsyncSession, hub: live.Hub
) -> None:
    """CodeRabbit on #236: a block changes the conversation's card for both (its `blocked`,
    and who's online, CM28), so both sides' sockets hear `dm.card` and read it again; the
    frame names the conversation alone, nothing the card doesn't say."""
    ada = await make_person(db, "Ada")
    bo = await make_person(db, "Bo")
    stranger = await make_person(db)
    theirs = await open_socket(hub, ada)
    mine = await open_socket(hub, bo)
    nosy = await open_socket(hub, stranger)
    card = await start(db, ada, bo)
    await block(db, bo, ada)
    assert await theirs.heard("dm.card") == {"type": "dm.card", "conversation": card["id"]}
    assert (await mine.heard("dm.card"))["conversation"] == card["id"]
    theirs.sent.clear()
    await dms.unblock(db, await as_reader(db, bo), ada.id)
    await db.commit()
    assert (await theirs.heard("dm.card"))["conversation"] == card["id"]
    await asyncio.sleep(0.3)
    assert not [each for each in nosy.sent if each["type"] == "dm.card"]
    # With no conversation between them, there's no card to read: nothing goes.
    await block(db, stranger, ada)
    await asyncio.sleep(0.3)
    assert len([each for each in theirs.sent if each["type"] == "dm.card"]) == 1


async def test_a_held_dm_reaches_its_author_alone_and_an_edit_held_is_gone_for_the_other(
    db: AsyncSession, hub: live.Hub, sent: Sent
) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    theirs = await open_socket(hub, bo)
    mine = await open_socket(hub, ada)
    card = await start(db, ada, bo)
    sent.held_words = ("spoiler",)
    held = await write(db, ada, card, "a spoiler")
    assert (await mine.message("dm.new", held["id"]))["message"]["held"]
    shown = await write(db, ada, card, "fine")
    await theirs.message("dm.new", shown["id"])
    assert theirs.about(held["id"]) == []
    await dms.edit(
        db, await as_reader(db, ada), uuid.UUID(card["id"]), uuid.UUID(shown["id"]), "a spoiler!"
    )
    await db.commit()
    gone = await theirs.heard("dm.gone", id=shown["id"])
    assert gone["conversation"] == card["id"]
    assert (await mine.message("dm.changed", shown["id"]))["message"]["held"]
    await kinds.ReportableDm().dismissed(db, held["id"])
    await db.commit()
    assert not (await theirs.message("dm.new", held["id"]))["message"]["mine"]
    await dms.delete_own(db, await as_reader(db, ada), uuid.UUID(card["id"]), uuid.UUID(held["id"]))
    await db.commit()
    await theirs.heard("dm.gone", id=held["id"])


async def test_typing_reaches_the_other_and_is_dropped_under_a_block_either_way(
    db: AsyncSession, hub: live.Hub, later: Later
) -> None:
    ada = await make_person(db, "Ada")
    bo = await make_person(db, "Bo")
    stranger = await make_person(db)
    card = await start(db, ada, bo)
    mine = await open_socket(hub, ada)
    theirs = await open_socket(hub, bo)
    nosy = await open_socket(hub, stranger)
    mine.say({"typing": "dm", "conversation": card["id"]})
    heard = await theirs.heard("typing", conversation=card["id"])
    assert heard == {"type": "typing", "conversation": card["id"], "id": str(ada.id), "name": "Ada"}
    nosy.say({"typing": "dm", "conversation": card["id"]})  # not theirs: dropped, no answer
    for blocker, typist, other in ((bo, mine, theirs), (ada, theirs, mine)):
        await block(db, blocker, ada if blocker is bo else bo)
        later.by(seconds=4)
        before = len([each for each in other.sent if each["type"] == "typing"])
        typist.say({"typing": "dm", "conversation": card["id"]})
        await asyncio.sleep(0.3)
        assert len([each for each in other.sent if each["type"] == "typing"]) == before
        assert typist.closed is None
        await dms.unblock(db, await as_reader(db, blocker), ada.id if blocker is bo else bo.id)
        await db.commit()
    assert nosy.closed is None
    assert not [each for each in mine.sent if each["type"] == "typing"]


async def test_a_typing_frame_for_a_dm_it_cant_read_closes_the_socket(hub: live.Hub) -> None:
    fake = await open_socket(hub)
    fake.say({"typing": "dm", "conversation": "not an id"})
    assert await fake.closes() == live.CANT_READ


# --- who wrote it: the page link (DM1) and who's online -------------------------------------


async def test_an_author_and_the_other_side_carry_their_page(db: AsyncSession, pages: Any) -> None:
    ada = await make_person(db, "Ada")
    bo = await make_person(db, "Bo")
    pages.add(bo.id, "/roster/bo")
    card = await start(db, ada, bo)
    assert card["with"]["page"] == "/roster/bo"
    said = await write(db, bo, card, "From my page")
    assert said["author"]["page"] == "/roster/bo"
    assert said["mentions"] == []  # a direct message mentions no one (DM2's field, 0.2.1)
    assert (await start(db, bo, ada))["with"]["page"] is None


async def test_the_other_side_is_online_when_seen_within_75_seconds(
    db: AsyncSession, later: Later
) -> None:
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    assert not card["with"]["online"]
    await service.mark_seen(db, [bo.id])
    await db.commit()
    assert (await start(db, ada, bo))["with"]["online"]
    later.by(seconds=76)
    assert not (await start(db, ada, bo))["with"]["online"]


async def test_no_one_is_online_across_a_block(db: AsyncSession) -> None:
    """CM28 (VM Website's measure of 0.2.0, the owner's answer): a block either way shows
    both sides the same, with no "Online now" and no dot, in the card and the inbox."""
    ada = await make_person(db)
    bo = await make_person(db)
    card = await start(db, ada, bo)
    await service.mark_seen(db, [ada.id, bo.id])
    await db.commit()
    ident = uuid.UUID(card["id"])
    assert (await dms.card(db, await as_reader(db, ada), ident))["with"]["online"]
    await block(db, bo, ada)  # the other's block
    assert not (await dms.card(db, await as_reader(db, ada), ident))["with"]["online"]
    assert not (await dms.card(db, await as_reader(db, bo), ident))["with"]["online"]
    assert [each["with"]["online"] for each in await inbox(db, ada)] == [False]
    await dms.unblock(db, await as_reader(db, bo), ada.id)
    await db.commit()
    assert (await dms.card(db, await as_reader(db, ada), ident))["with"]["online"]
    await block(db, ada, bo)  # the reader's own
    assert not (await dms.card(db, await as_reader(db, ada), ident))["with"]["online"]


async def until_closed(socket: FakeSocket) -> None:
    await until(lambda: socket.closed is not None)
