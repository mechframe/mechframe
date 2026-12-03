"""comments' rules on the database (`dev plans/contracts/comments.md` §2, §7): who
waits and why, what's held and how a guest is answered, the spam memory, one level
of replies, the thread's pages, Top and removal, the queue and its decisions, the
mails and a guest's links, the page part, the references, prune, and export and
erase."""

from __future__ import annotations

import re
import uuid
from datetime import timedelta
from typing import Any

import pytest
from comments import dashboard, moderation, privacy, server_copy, service
from comments.models import Comment, Guest
from comments.refs import Comments
from comments.schemas import NewComment
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, bot, clock
from kernel import privacy as kernel_privacy

from .conftest import Sent, Things, Who, member

pytestmark = pytest.mark.db


def _new(thing: uuid.UUID, body: str = "Loved it.", **given: Any) -> NewComment:
    return NewComment.model_validate(
        {"type": "music.track", "id": str(thing), "body": body, **given}
    )


def _guest(thing: uuid.UUID, body: str = "Loved it.", **given: Any) -> NewComment:
    email = given.pop("email", f"guest-{uuid.uuid4().hex[:10]}@example.test")
    return _new(thing, body, name="Ama", email=email, **given)


async def _refused(code: str, act: Any) -> Problem:
    with pytest.raises(Problem) as raised:
        await act
    assert raised.value.code == code, raised.value.detail
    return raised.value


async def _row(db: AsyncSession, ident: str) -> Comment:
    found = await db.get(Comment, uuid.UUID(ident), populate_existing=True)
    assert found is not None
    return found


async def _approved(
    db: AsyncSession, who: Who, thing: uuid.UUID, body: str = "First.", **given: Any
) -> str:
    """A member's comment, shown: their first approved by staff when it waits."""
    posted = await service.post(db, None, _new(thing, body, **given), who)  # type: ignore[arg-type]
    if not posted["shown"]:
        await service.decide(db, uuid.UUID(posted["id"]), "approve")
    await db.commit()
    return str(posted["id"])


# --- who waits ----------------------------------------------------------------------------


async def test_a_guests_comment_waits_and_so_does_a_members_first(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    guest = await service.post(db, None, _guest(thing), None)  # type: ignore[arg-type]
    who = await member(db)
    first = await service.post(db, None, _new(thing), who)  # type: ignore[arg-type]
    await db.commit()
    assert (guest["shown"], first["shown"]) == (False, False)
    assert ((await _row(db, guest["id"])).status, (await _row(db, guest["id"])).reason) == (
        "waiting",
        "guest",
    )
    assert ((await _row(db, first["id"])).status, (await _row(db, first["id"])).reason) == (
        "waiting",
        "first",
    )
    await service.decide(db, uuid.UUID(first["id"]), "approve")
    second = await service.post(db, None, _new(thing, "Again."), who)  # type: ignore[arg-type]
    await db.commit()
    assert second["shown"] is True
    assert (await _row(db, second["id"])).status == "approved"


async def test_the_refusals(
    db: AsyncSession, tracks: Things, sent: Sent, monkeypatch: pytest.MonkeyPatch
) -> None:
    thing, draft = tracks.add(), tracks.add(live=False)
    unverified = await member(db, verified=False)
    await _refused("comments.email_unverified", service.post(db, None, _new(thing), unverified))  # type: ignore[arg-type]
    await _refused("comments.guest_details", service.post(db, None, _new(thing), None))  # type: ignore[arg-type]
    await _refused("comments.not_found", service.post(db, None, _guest(draft), None))  # type: ignore[arg-type]
    await _refused("comments.not_found", service.post(db, None, _guest(uuid.uuid4()), None))  # type: ignore[arg-type]
    # A comment takes replies, never comments of its own (cubic on #175).
    on_a_comment = NewComment.model_validate(
        {
            "type": "comments.comment",
            "id": str(uuid.uuid4()),
            "body": "Hi",
            "name": "A",
            "email": "a@example.test",
        }
    )
    await _refused("comments.unknown_type", service.post(db, None, on_a_comment, None))  # type: ignore[arg-type]
    wrong = NewComment.model_validate(
        {
            "type": "shop.thing",
            "id": str(thing),
            "body": "Hi",
            "name": "A",
            "email": "a@example.test",
        }
    )
    await _refused("comments.unknown_type", service.post(db, None, wrong, None))  # type: ignore[arg-type]
    tracks.close(thing)
    await _refused("comments.closed", service.post(db, None, _guest(thing), None))  # type: ignore[arg-type]
    other = tracks.add()

    async def no_guests(db: AsyncSession) -> Any:
        from comments.schemas import Settings

        return Settings(guests=False)

    monkeypatch.setattr(service, "current", no_guests)
    await _refused("comments.guests_off", service.post(db, None, _guest(other), None))  # type: ignore[arg-type]
    await db.rollback()


# --- what's held ---------------------------------------------------------------------------


async def test_held_text_goes_to_spam_with_its_reason_and_a_guest_hears_the_same(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    sent.verdict = bot.Held("too_fast")
    by_bot = await service.post(db, None, _guest(thing), None)  # type: ignore[arg-type]
    sent.verdict = bot.Pass()
    sent.held_words = ("casino",)
    by_filter = await service.post(db, None, _guest(thing, "Best casino here"), None)  # type: ignore[arg-type]
    links = await service.post(db, None, _guest(thing, "https://a.test https://b.test https://c.test"), None)  # type: ignore[arg-type]
    plain = await service.post(db, None, _guest(thing, "Two links: https://a.test and https://b.test"), None)  # type: ignore[arg-type]
    await db.commit()
    assert [answer["shown"] for answer in (by_bot, by_filter, links, plain)] == [False] * 4
    found = [(await _row(db, each["id"])) for each in (by_bot, by_filter, links, plain)]
    assert [(row.status, row.reason) for row in found] == [
        ("spam", "bot:too_fast"),
        ("spam", "filter:term"),
        ("spam", "links"),
        ("waiting", "guest"),
    ]


async def test_someone_marked_as_spam_goes_to_spam_until_staff_approve_one(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    address = f"spammy-{uuid.uuid4().hex[:8]}@example.test"
    first = await service.post(db, None, _guest(thing, email=address), None)  # type: ignore[arg-type]
    await service.decide(db, uuid.UUID(first["id"]), "spam")
    second = await service.post(db, None, _guest(thing, "Again", email=address), None)  # type: ignore[arg-type]
    await db.commit()
    assert ((await _row(db, second["id"])).status, (await _row(db, second["id"])).reason) == (
        "spam",
        "spam_before",
    )
    # Staff approve the one held as spam, the way out (cubic on #175); it can't be
    # rejected or spammed again from there.
    await _refused("comments.decided", service.decide(db, uuid.UUID(second["id"]), "reject"))
    await service.decide(db, uuid.UUID(second["id"]), "approve")
    third = await service.post(db, None, _guest(thing, "Third", email=address), None)  # type: ignore[arg-type]
    await db.commit()
    assert (await _row(db, third["id"])).reason == "guest"


# --- replies --------------------------------------------------------------------------------


async def test_replies_go_one_level_and_only_under_a_shown_comment_of_the_same_thing(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing, other = tracks.add(), tracks.add()
    who = await member(db)
    top = await _approved(db, who, thing)
    reply = await service.post(db, None, _new(thing, "Reply", parent_id=top), who)  # type: ignore[arg-type]
    deeper = await service.post(db, None, _new(thing, "Deeper", parent_id=reply["id"]), who)  # type: ignore[arg-type]
    await db.commit()
    assert str((await _row(db, deeper["id"])).parent_id) == top
    await _refused("comments.bad_parent", service.post(db, None, _new(other, "Elsewhere", parent_id=top), who))  # type: ignore[arg-type]
    waiting = await service.post(db, None, _guest(thing), None)  # type: ignore[arg-type]
    await _refused("comments.bad_parent", service.post(db, None, _new(thing, "No", parent_id=waiting["id"]), who))  # type: ignore[arg-type]
    await db.rollback()


# --- the thread ------------------------------------------------------------------------------


async def test_the_thread_shows_approved_comments_and_their_replies_newest_first(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    who = await member(db, name="Kofi")
    older = await _approved(db, who, thing, "Older")
    newer = await service.post(db, None, _new(thing, "Newer"), who)  # type: ignore[arg-type]
    reply = await service.post(db, None, _new(thing, "A reply", parent_id=older), who)  # type: ignore[arg-type]
    await service.post(db, None, _guest(thing, "Waiting"), None)  # type: ignore[arg-type]
    await db.commit()
    found = await service.thread(db, "music.track", thing, "newest", None, who)
    assert [each["id"] for each in found["items"]] == [newer["id"], older]
    assert [each["id"] for each in found["items"][1]["replies"]] == [reply["id"]]
    assert found["items"][0]["name"] == "Kofi"
    assert found["items"][0]["html"] == "<p>Newer</p>"
    assert (found["open"], found["guests"], found["waits"]) == (True, True, False)
    assert (await service.thread(db, "music.track", thing, "newest", None, None))["waits"] is True


async def test_top_sorts_by_hearts_then_newest(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    who, fan = await member(db), await member(db)
    loved = await _approved(db, who, thing, "Loved")
    plain = await service.post(db, None, _new(thing, "Plain"), who)  # type: ignore[arg-type]
    await db.execute(
        text(
            "INSERT INTO reactions_reaction (id, target_type, target_id, user_id, key)"
            " VALUES (:id, 'comments.comment', :thing, :user, 'love')"
        ),
        {"id": uuid.uuid4(), "thing": uuid.UUID(loved), "user": fan.id},
    )
    await db.commit()
    top = await service.thread(db, "music.track", thing, "top", None, None)
    assert [(each["id"], each["hearts"]) for each in top["items"]] == [(loved, 1), (plain["id"], 0)]


async def test_twenty_a_page_then_the_next(db: AsyncSession, tracks: Things, sent: Sent) -> None:
    thing = tracks.add()
    who = await member(db)
    await _approved(db, who, thing)
    for n in range(21):
        await service.post(db, None, _new(thing, f"Comment {n}"), who)  # type: ignore[arg-type]
    await db.commit()
    first = await service.thread(db, "music.track", thing, "newest", None, None)
    assert len(first["items"]) == 20
    assert first["next_cursor"] == "20"
    second = await service.thread(db, "music.track", thing, "newest", "20", None)
    assert len(second["items"]) == 2
    assert second["next_cursor"] is None
    await _refused(
        "comments.bad_cursor", service.thread(db, "music.track", thing, "newest", "x", None)
    )


async def test_a_removed_comment_keeps_its_replies_and_goes_without_them(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    who = await member(db)
    kept = await _approved(db, who, thing, "Kept")
    await service.post(db, None, _new(thing, "Reply", parent_id=kept), who)  # type: ignore[arg-type]
    alone = await service.post(db, None, _new(thing, "Alone"), who)  # type: ignore[arg-type]
    await db.commit()
    kind = moderation.Reportable()
    await kind.apply(db, kept, "delete")
    await kind.apply(db, alone["id"], "hide")
    await db.commit()
    found = await service.thread(db, "music.track", thing, "newest", None, None)
    assert [
        (each["id"], each["removed"], each["html"], len(each["replies"])) for each in found["items"]
    ] == [(kept, True, None, 1)]
    assert (await _row(db, kept)).body == ""
    db.expire_all()
    assert await db.get(Comment, uuid.UUID(alone["id"])) is None


# --- the queue and its decisions --------------------------------------------------------------


async def test_the_queue_counts_and_lists_the_waiting_oldest_first(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    first = await service.post(db, None, _guest(thing, "One"), None)  # type: ignore[arg-type]
    second = await service.post(db, None, _guest(thing, "Two"), None)  # type: ignore[arg-type]
    # Times set apart, so oldest first is what's tested, not the ids' order (cubic on #175).
    now = clock.now()
    await db.execute(
        update(Comment)
        .where(Comment.id == uuid.UUID(first["id"]))
        .values(created_at=now - timedelta(minutes=2))
    )
    await db.execute(
        update(Comment)
        .where(Comment.id == uuid.UUID(second["id"]))
        .values(created_at=now - timedelta(minutes=1))
    )
    await db.commit()
    found = await service.queue(db, "waiting", None)
    listed = list(found["items"])
    cursor = found["next_cursor"]
    while cursor is not None:  # other tests' waiting comments come first
        page = await service.queue(db, "waiting", cursor)
        listed += page["items"]
        cursor = page["next_cursor"]
    ours = [each for each in listed if each["id"] in (first["id"], second["id"])]
    assert [each["id"] for each in ours] == [first["id"], second["id"]]
    assert ours[0]["kind"] == "guest"
    assert ours[0]["reason"] == "Guests always wait for approval"
    assert ours[0]["on"] == {"title": "Catalyst", "path": f"/music/{thing.hex[:8]}"}
    assert found["counts"]["waiting"] >= 2
    assert found["oldest_waiting_at"] is not None
    await service.decide(db, uuid.UUID(first["id"]), "reject")
    await db.commit()
    await _refused("comments.decided", service.decide(db, uuid.UUID(first["id"]), "approve"))
    await _refused("comments.not_found", service.decide(db, uuid.uuid4(), "approve"))
    await db.rollback()


async def test_the_dashboard_says_how_many_wait(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    await service.post(db, None, _guest(thing), None)  # type: ignore[arg-type]
    await db.commit()
    (item,) = await dashboard._attention(db, None)
    assert item.key == "comments.waiting"
    assert item.to == "/admin/comments"
    assert item.what.endswith("waiting for approval")
    assert item.permission == "comments.comment.approve"
    assert dashboard.waited(0) == "The oldest came in today."
    assert dashboard.waited(2) == "The oldest has waited 2 days."


# --- mails and a guest's links ------------------------------------------------------------------


async def test_a_reply_tells_the_member_who_asked_and_not_themselves(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    asker, other = await member(db), await member(db, name="Kofi")
    top = await _approved(db, asker, thing, "Tell me", email_replies=True)
    await _approved(db, other, thing, "Mine")
    await service.post(db, None, _new(thing, "Me again", parent_id=top), asker)  # type: ignore[arg-type]
    await service.post(db, None, _new(thing, "Hello", parent_id=top), other)  # type: ignore[arg-type]
    await db.commit()
    assert [(user, key, context["name"]) for user, key, context, _ in sent.notices] == [
        (asker.id, "comments.reply", "Kofi")
    ]
    assert sent.notices[0][3] is not None
    assert sent.notices[0][3].startswith(f"/music/{thing.hex[:8]}#comment-")


async def test_a_guest_confirms_once_then_gets_replies_and_can_unsubscribe(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    address = f"guest-{uuid.uuid4().hex[:8]}@example.test"
    posted = await service.post(db, None, _guest(thing, email=address, email_replies=True), None)  # type: ignore[arg-type]
    await db.commit()
    assert sent.mails == []  # nothing until staff approve it
    await service.decide(db, uuid.UUID(posted["id"]), "approve")
    await db.commit()
    (asked,) = sent.mails
    assert asked["to"] == address
    assert asked["template"] == "comments.guest_confirm"
    token = asked["values"].split("token=")[1].split("'")[0]
    who = await member(db, name="Kofi")
    await service.post(db, None, _new(thing, "Hi", parent_id=posted["id"]), who)  # type: ignore[arg-type]
    await db.commit()
    assert len(sent.mails) == 1  # not confirmed: no reply mailed
    await service.confirm_guest(db, token)
    await db.commit()
    await _approved(db, who, thing, "Mine")  # Kofi's own, so the next reply shows at once
    await service.post(db, None, _new(thing, "Hi again", parent_id=posted["id"]), who)  # type: ignore[arg-type]
    await db.commit()
    reply = sent.mails[-1]
    assert reply["template"] == "comments.guest_reply"
    assert reply["to"] == address
    assert reply["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    # The one click posts to the API, never the page (Codex and cubic on #175).
    # Its whole value, with the guest's own token (cubic on #175).
    assert reply["headers"]["List-Unsubscribe"] == (
        f"<https://mechframe.test/api/comments/webhooks/unsubscribe?token={token}>"
    )
    await service.unsubscribe(db, token)
    await db.commit()
    assert (await _row(db, posted["id"])).email_replies is False
    await _refused("comments.bad_token", service.confirm_guest(db, "not-a-token-we-gave-anyone"))


async def test_a_guest_is_asked_to_confirm_at_most_once_a_day(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    address = f"guest-{uuid.uuid4().hex[:8]}@example.test"
    for body in ("One", "Two"):
        posted = await service.post(db, None, _guest(thing, body, email=address, email_replies=True), None)  # type: ignore[arg-type]
        await service.decide(db, uuid.UUID(posted["id"]), "approve")
    await db.commit()
    assert len(sent.mails) == 1


# --- the words --------------------------------------------------------------------------------


def test_the_words_are_escaped_and_their_links_are_ugc() -> None:
    made = service.html_of("<b>Hi</b> & see https://example.test/a?b=1.\n\nNext line\nand one more")
    assert made == (
        "<p>&lt;b&gt;Hi&lt;/b&gt; &amp; see "
        '<a href="https://example.test/a?b=1" rel="ugc nofollow noopener">https://example.test/a?b=1</a>.</p>'
        "<p>Next line<br>and one more</p>"
    )
    assert service.links_in("https://a.test and http://b.test, not ftp://c.test") == 2


# --- references, the page part, prune ------------------------------------------------------------


async def test_a_comment_is_live_while_approved_on_a_live_thing(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    who = await member(db)
    shown = await _approved(db, who, thing, "Shown")
    waiting = await service.post(db, None, _guest(thing), None)  # type: ignore[arg-type]
    await db.commit()
    found = await Comments().find(db, [uuid.UUID(shown), uuid.UUID(waiting["id"])])
    assert found[uuid.UUID(shown)].live
    assert found[uuid.UUID(shown)].path == f"/music/{thing.hex[:8]}#comment-{shown}"
    assert not found[uuid.UUID(waiting["id"])].live
    tracks.close(thing)
    assert not (await Comments().find(db, [uuid.UUID(shown)]))[uuid.UUID(shown)].open


async def test_the_page_part_holds_the_approved_comments(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing, empty = tracks.add(), tracks.add()
    who = await member(db, name="Kofi")
    top = await _approved(db, who, thing, "Great <track>")
    await service.post(db, None, _new(thing, "Agreed", parent_id=top), who)  # type: ignore[arg-type]
    await service.post(db, None, _guest(thing, "Still waiting"), None)  # type: ignore[arg-type]
    await db.commit()
    words = await server_copy.ThingComments().words(db, "music.track", thing)
    assert words is not None
    assert "<h2>Comments</h2>" in words
    assert "Kofi" in words
    assert "Great &lt;track&gt;" in words
    assert "Agreed" in words
    assert "Still waiting" not in words
    # S1: each commenter's name and the date in one p, as the page draws them.
    assert "<h3>" not in words
    assert re.search(r'<p>Kofi <time datetime="[^"]+">[A-Z][a-z]+ \d{1,2}, \d{4}</time></p>', words)
    # With none shown, the section's heading and its form's note, as a signed-out reader sees them.
    bare = await server_copy.ThingComments().words(db, "music.track", empty)
    assert bare is not None
    assert "<h2>Comments</h2>" in bare
    assert "show once a moderator approves them." in bare
    assert f'<a href="/sign-in?next=%2Fmusic%2F{empty.hex[:8]}">Sign in</a>' in bare


async def test_the_page_part_says_comments_are_closed_or_need_an_account(
    db: AsyncSession, tracks: Things, sent: Sent, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S1: what the section says to a signed-out reader when it takes no comment of theirs;
    nothing for a thing that isn't on the site."""
    closed, members_only, gone = tracks.add(), tracks.add(), tracks.add(live=False)
    tracks.close(closed)
    words = await server_copy.ThingComments().words(db, "music.track", closed)
    assert words is not None
    assert "<p>Comments are closed.</p>" in words
    assert "Sign in" not in words
    assert await server_copy.ThingComments().words(db, "music.track", gone) is None

    async def no_guests(db: AsyncSession) -> Any:
        from comments.schemas import Settings

        return Settings(guests=False)

    monkeypatch.setattr(service, "current", no_guests)
    words = await server_copy.ThingComments().words(db, "music.track", members_only)
    assert words is not None
    assert (
        f'<p><a href="/sign-in?next=%2Fmusic%2F{members_only.hex[:8]}">Sign in</a> to comment.</p>'
        in words
    )


async def test_prune_takes_old_rejected_and_spam_and_lone_guests(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    old = await service.post(db, None, _guest(thing, "Old"), None)  # type: ignore[arg-type]
    old_spam = await service.post(db, None, _guest(thing, "Old spam"), None)  # type: ignore[arg-type]
    recent = await service.post(db, None, _guest(thing, "Recent"), None)  # type: ignore[arg-type]
    await service.decide(db, uuid.UUID(old["id"]), "reject")
    await service.decide(db, uuid.UUID(old_spam["id"]), "spam")
    await service.decide(db, uuid.UUID(recent["id"]), "spam")
    long_ago = clock.now() - timedelta(days=31)
    await db.execute(
        update(Comment)
        .where(Comment.id.in_([uuid.UUID(old["id"]), uuid.UUID(old_spam["id"])]))
        .values(decided_at=long_ago)
    )
    await db.commit()
    guest_id = (await _row(db, old["id"])).guest_id
    assert await service.prune(db) >= 1
    await db.commit()
    db.expire_all()
    assert await db.get(Comment, uuid.UUID(old["id"])) is None
    assert await db.get(Comment, uuid.UUID(old_spam["id"])) is None
    assert await db.get(Comment, uuid.UUID(recent["id"])) is not None
    assert await db.get(Guest, guest_id) is None


# --- export and erase ---------------------------------------------------------------------------


async def test_export_and_erase_cover_the_account_and_its_address_as_a_guest(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    thing = tracks.add()
    who, other = await member(db), await member(db)
    top = await _approved(db, who, thing, "Mine")
    await _approved(db, other, thing, "Under it", parent_id=top)
    as_guest = await service.post(db, None, _guest(thing, "As a guest", email=who.email.upper()), None)  # type: ignore[arg-type]
    await db.commit()
    subject = kernel_privacy.Subject(user_id=who.id, email=who.email)
    exported = await privacy.export_user_data(db, subject)
    assert sorted(each["words"] for each in exported["comments"]) == ["As a guest", "Mine"]
    await privacy.delete_user_data(db, subject)
    await db.commit()
    kept = await _row(db, top)
    assert (kept.status, kept.body, kept.author_id) == ("removed", "", None)
    db.expire_all()
    assert await db.get(Comment, uuid.UUID(as_guest["id"])) is None
    assert (await db.scalar(select(Guest).where(Guest.email_normal == who.email.lower()))) is None


async def test_a_removed_comment_keeps_its_place_in_the_copy_and_its_words_out_of_sight(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    """The crawlers' page draws it as the thread does, and its reference names no words
    (cubic on #175); reporting it once its thing is gone opens nothing."""
    thing = tracks.add()
    who, other = await member(db), await member(db, name="Kofi")
    top = await _approved(db, who, thing, "Secret words")
    await _approved(db, other, thing, "A reply that stays", parent_id=top)
    await moderation.Reportable().apply(db, top, "hide")
    await db.commit()
    words = await server_copy.ThingComments().words(db, "music.track", thing)
    assert words is not None
    assert "This comment was removed." in words
    assert "A reply that stays" in words
    assert "Secret words" not in words
    found = await Comments().find(db, [uuid.UUID(top)])
    assert found[uuid.UUID(top)].title == "A removed comment"
    shown = await _approved(db, who, thing, "Shown")
    tracks.items.pop(thing)
    assert await moderation.Reportable().describe(db, shown) is None


async def test_a_reported_comment_says_what_it_is_and_a_guest_s_name(
    db: AsyncSession, tracks: Things, sent: Sent
) -> None:
    """The kernel's Moderation queue draws a case by these words (comments 0.1.4,
    decision 0078): what it's on, and a guest's name, since a guest has no account."""
    thing = tracks.add()
    who = await member(db, name="Kofi")
    mine = await _approved(db, who, thing, "Mine.")
    item = await moderation.Reportable().describe(db, mine)
    assert item is not None
    assert (item.what, item.author_name, item.author_id) == ("A comment on Catalyst", None, who.id)
    guest = await service.post(db, None, _guest(thing, "As a guest."), None)  # type: ignore[arg-type]
    await service.decide(db, uuid.UUID(guest["id"]), "approve")
    await db.commit()
    item = await moderation.Reportable().describe(db, guest["id"])
    assert item is not None
    assert (item.what, item.author_name, item.author_id) == ("A comment on Catalyst", "Ama", None)
