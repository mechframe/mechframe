"""Direct messages (`dev plans/contracts/community-dms.md` §2; community 0.2.0):
the rules and the routes, under /api/community.

**Who:** a signed-in member with a verified address opens the one conversation
between them and another active account (`POST /dms`), and the two write to
each other. A block, either way, stops both from writing or opening it, and
both are answered the same words. Staff never browse DMs: a reported one puts
that message alone in front of them (`moderation.py`).

**What one reader sees:** every shown message, and their own held or hidden
ones (held marked). The words, holds, edits and deletes are a channel's: plain
text to 2,000 characters, the kernel's filters, a new member's link and a
repeat held for a moderator; edited for 15 minutes, deleted any time. No
mentions, threads or reactions.

**Unread:** a shown message from the other after the reader's last read. Only
the first such sends a notice (`community.dm`): none again until they've read.

**Live:** each change tells the participants' sockets (`service.tell`, in the
caller's transaction), naming ids only; `live.py` draws it per reader.

**The switch:** `direct_messages` off, every route here answers
`community.dms_off` 404; the conversations are kept.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Annotated, Any, cast

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import and_, delete, exists, or_, select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession

from community import service
from community import text as words
from community.models import Block, Conversation, DirectMessage, Presence
from community.schemas import (
    BlockedPeople,
    ConversationCard,
    DmEdit,
    Inbox,
    Messages,
    MessageView,
    NewDm,
    StartDm,
    Unread,
)
from kernel import (
    Problem,
    answer,
    clock,
    current_user,
    get_db,
    moderation,
    notifications,
    rate_limit,
)

DM_TYPE = "community.dm"
NOTICE = "community.dm"
#: A page of the inbox, and of a conversation.
INBOX_PAGE = 30
PAGE = 50
#: The inbox's excerpt of the last message.
EXCERPT = 80
BLOCKED = "You can't message this member."

_users = service._users


def _not_found() -> Problem:
    return service._not_found()


def _blocked() -> Problem:
    return Problem("community.dm_blocked", 403, BLOCKED)


async def switched_on(db: AsyncSession) -> None:
    """`community.dms_off` 404 while the site has direct messages off."""
    if not (await service.current(db)).direct_messages:
        raise Problem("community.dms_off", 404, "Direct messages are off on this site.")


def where(conversation: uuid.UUID) -> str:
    return f"/community/messages/{conversation}"


# --- the pair -----------------------------------------------------------------------------------


def other_of(conversation: Conversation, me: uuid.UUID) -> uuid.UUID | None:
    return conversation.b_id if conversation.a_id == me else conversation.a_id


def _read_at(conversation: Conversation, me: uuid.UUID) -> datetime | None:
    return conversation.a_read_at if conversation.a_id == me else conversation.b_read_at


async def _conversation(
    db: AsyncSession, who: service.Reader, ident: uuid.UUID, *, lock: bool = False
) -> Conversation:
    """The conversation, the reader one of its two; 404 for anyone else."""
    found = await db.get(Conversation, ident, with_for_update=lock)
    if found is None or who.id is None or who.id not in (found.a_id, found.b_id):
        raise _not_found()
    return found


async def _active(db: AsyncSession, ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    wanted = list(set(ids))
    if not wanted:
        return set()
    return set(
        await db.scalars(
            select(_users.c.id).where(_users.c.id.in_(wanted), _users.c.status == "active")
        )
    )


def _between(me: uuid.UUID, others: Sequence[uuid.UUID]) -> Any:
    return or_(
        and_(Block.blocker_id == me, Block.blocked_id.in_(others)),
        and_(Block.blocked_id == me, Block.blocker_id.in_(others)),
    )


async def _blocks_with(
    db: AsyncSession, me: uuid.UUID, others: Iterable[uuid.UUID]
) -> set[uuid.UUID]:
    """Those of `others` who blocked the reader, or whom the reader blocked."""
    wanted = list(set(others))
    if not wanted:
        return set()
    found: set[uuid.UUID] = set()
    for blocker, blocked in await db.execute(
        select(Block.blocker_id, Block.blocked_id).where(_between(me, wanted))
    ):
        found.add(blocked if blocker == me else blocker)
    return found


async def may_write(db: AsyncSession, conversation: Conversation, me: uuid.UUID) -> bool:
    """Whether the reader may write there: the other active, no block either way."""
    other = other_of(conversation, me)
    if other is None or other not in await _active(db, [other]):
        return False
    return other not in await _blocks_with(db, me, [other])


# --- drawing ------------------------------------------------------------------------------------


def visible(who: service.Reader) -> Any:
    """The messages the reader sees, as SQL: shown, or their own held or hidden."""
    return or_(
        DirectMessage.status == "shown",
        and_(DirectMessage.author_id == who.id, DirectMessage.status.in_(("held", "hidden"))),
    )


def _sees(row: DirectMessage, who: service.Reader) -> bool:
    return row.status == "shown" or (who.id is not None and row.author_id == who.id)


async def authors(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    """Each account as an `Author`: name, badge and page."""
    wanted = list(set(ids))
    named = await service.names(db, wanted)
    badged = await service.badges(db, wanted)
    paged = await service.pages(db, wanted)
    return {
        each: {
            "id": str(each),
            "name": named.get(each, "A member"),
            "badge": badged.get(each),
            "page": paged.get(each),
        }
        for each in wanted
    }


async def views(
    db: AsyncSession, rows: Sequence[DirectMessage], who: service.Reader
) -> list[dict[str, Any]]:
    """The rows the reader sees, drawn as a channel's messages are, in the order given."""
    rows = [row for row in rows if _sees(row, who)]
    if not rows:
        return []
    replied_ids = {row.reply_to_id for row in rows if row.reply_to_id is not None}
    replied = (
        {
            each.id: each
            for each in await db.scalars(
                select(DirectMessage).where(DirectMessage.id.in_(replied_ids))
            )
        }
        if replied_ids
        else {}
    )
    people = await authors(
        db,
        {row.author_id for row in [*rows, *replied.values()] if row.author_id is not None},
    )
    drawn: list[dict[str, Any]] = []
    for row in rows:
        mine = who.id is not None and row.author_id == who.id
        reply_to = None
        if row.reply_to_id is not None:
            target = replied.get(row.reply_to_id)
            name = None
            if target is not None and target.author_id is not None and _sees(target, who):
                name = people[target.author_id]["name"]
            reply_to = {"id": str(row.reply_to_id), "name": name}
        drawn.append(
            {
                "id": str(row.id),
                "at": row.created_at.isoformat(),
                "edited": row.edited_at is not None,
                "author": people.get(row.author_id) if row.author_id is not None else None,
                "html": words.html_of(row.body, {}),
                "source": row.body if mine else None,
                "reply_to": reply_to,
                "thread": None,
                "thread_id": None,
                "card": None,
                "mentions": [],
                "mine": mine,
                "held": row.status == "held" and mine,
                "pinned": False,
            }
        )
    return drawn


async def one(db: AsyncSession, row: DirectMessage, who: service.Reader) -> dict[str, Any] | None:
    found = await views(db, [row], who)
    return found[0] if found else None


def _excerpt(body: str) -> str:
    one_line = " ".join(body.split())
    return one_line if len(one_line) <= EXCERPT else one_line[: EXCERPT - 1].rstrip() + "…"


async def cards(
    db: AsyncSession, who: service.Reader, conversations: Sequence[Conversation]
) -> list[dict[str, Any]]:
    """Each conversation as the reader's inbox shows it, in the order given."""
    if not conversations or who.id is None:
        return []
    me = who.id
    ids = [each.id for each in conversations]
    others = {each.id: other_of(each, me) for each in conversations}
    present = [each for each in others.values() if each is not None]
    people = await authors(db, present)
    active = await _active(db, present)
    blocked = await _blocks_with(db, me, present)
    online = set(
        await db.scalars(
            select(Presence.user_id).where(
                Presence.user_id.in_(present),
                Presence.seen_at > clock.now() - service.ONLINE_WITHIN,
            )
        )
    )
    newest = {
        row.conversation_id: row
        for row in await db.scalars(
            select(DirectMessage)
            .ext(distinct_on(DirectMessage.conversation_id))
            .where(DirectMessage.conversation_id.in_(ids), visible(who))
            .order_by(
                DirectMessage.conversation_id,
                DirectMessage.created_at.desc(),
                DirectMessage.id.desc(),
            )
        )
    }
    read_at = sa.case(
        (Conversation.a_id == me, Conversation.a_read_at), else_=Conversation.b_read_at
    )
    unread = set(
        await db.scalars(
            select(DirectMessage.conversation_id)
            .join(Conversation, Conversation.id == DirectMessage.conversation_id)
            .where(
                DirectMessage.conversation_id.in_(ids),
                DirectMessage.status == "shown",
                DirectMessage.author_id.is_distinct_from(me),
                or_(read_at.is_(None), DirectMessage.shown_at > read_at),
            )
            .distinct()
        )
    )
    found: list[dict[str, Any]] = []
    for conversation in conversations:
        other = others[conversation.id]
        last = newest.get(conversation.id)
        stopped = other is None or other not in active or other in blocked
        found.append(
            {
                "id": str(conversation.id),
                # No one is online across a block, either side's (CM28): both see the same.
                "with": (
                    {**people[other], "online": other in online and not stopped}
                    if other is not None
                    else None
                ),
                "last": (
                    {
                        "at": last.created_at.isoformat(),
                        "excerpt": _excerpt(last.body),
                        "mine": last.author_id == me,
                    }
                    if last is not None
                    else None
                ),
                "unread": conversation.id in unread,
                "blocked": stopped,
            }
        )
    return found


async def card(db: AsyncSession, who: service.Reader, ident: uuid.UUID) -> dict[str, Any]:
    """One of the reader's conversations, as its inbox row."""
    return (await cards(db, who, [await _conversation(db, who, ident)]))[0]


# --- reading ----------------------------------------------------------------------------------


def _mine(who: service.Reader) -> Any:
    return or_(Conversation.a_id == who.id, Conversation.b_id == who.id)


async def inbox(db: AsyncSession, who: service.Reader, cursor: str | None) -> dict[str, Any]:
    """The reader's conversations, newest first, 30 a page from `cursor`."""
    query = select(Conversation).where(_mine(who))
    if cursor is not None:
        query = query.where(
            sa.tuple_(Conversation.last_at, Conversation.id) < service._place(cursor)
        )
    rows = list(
        await db.scalars(
            query.order_by(Conversation.last_at.desc(), Conversation.id.desc()).limit(
                INBOX_PAGE + 1
            )
        )
    )
    more = len(rows) > INBOX_PAGE
    rows = rows[:INBOX_PAGE]
    return {
        "items": await cards(db, who, rows),
        "next_cursor": service._cursor_at(rows[-1].last_at, rows[-1].id) if more else None,
    }


async def unread(db: AsyncSession, who: service.Reader) -> bool:
    """Whether any of the reader's conversations has a shown message from the other
    after their last read."""
    if who.id is None:
        return False
    read_at = sa.case(
        (Conversation.a_id == who.id, Conversation.a_read_at), else_=Conversation.b_read_at
    )
    found = await db.scalar(
        select(
            exists().where(
                Conversation.id == DirectMessage.conversation_id,
                _mine(who),
                DirectMessage.status == "shown",
                DirectMessage.author_id.is_distinct_from(who.id),
                or_(read_at.is_(None), DirectMessage.shown_at > read_at),
            )
        )
    )
    return bool(found)


async def page(
    db: AsyncSession, who: service.Reader, ident: uuid.UUID, before: str | None
) -> dict[str, Any]:
    """A page of the conversation, oldest first: the newest 50 the reader sees, or
    the 50 before the place `before`."""
    conversation = await _conversation(db, who, ident)
    query = select(DirectMessage).where(
        DirectMessage.conversation_id == conversation.id, visible(who)
    )
    if before is not None:
        query = query.where(
            sa.tuple_(DirectMessage.created_at, DirectMessage.id) < service._place(before)
        )
    rows = list(
        await db.scalars(
            query.order_by(DirectMessage.created_at.desc(), DirectMessage.id.desc()).limit(PAGE + 1)
        )
    )
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    return {
        "items": await views(db, list(reversed(rows)), who),
        "before": service._cursor_at(rows[-1].created_at, rows[-1].id) if more else None,
    }


# --- telling the live sockets -----------------------------------------------------------------


async def _told(db: AsyncSession, row: DirectMessage, event: str) -> None:
    await service.tell(db, {"k": "dm", "e": event, "m": str(row.id), "v": str(row.conversation_id)})


async def _gone(db: AsyncSession, row: DirectMessage, conversation: Conversation) -> None:
    people = [str(each) for each in (conversation.a_id, conversation.b_id) if each is not None]
    await service.tell(
        db, {"k": "dm_gone", "m": str(row.id), "v": str(conversation.id), "p": people}
    )


# --- writing ------------------------------------------------------------------------------------


async def start(db: AsyncSession, who: service.Reader, to: uuid.UUID) -> dict[str, Any]:
    """The one conversation between the reader and `to`, made the first time."""
    if who.id is None:
        raise Problem("kernel.not_signed_in", 401, "Sign in to continue.")
    if not who.verified:
        raise Problem("community.email_unverified", 403, "Verify your email address first.")
    if to == who.id or to not in await _active(db, [to]):
        raise _not_found()
    if to in await _blocks_with(db, who.id, [to]):
        raise _blocked()
    a, b = sorted((who.id, to))
    now = clock.now()
    made = await db.scalar(
        insert(Conversation)
        .values(id=uuid.uuid4(), a_id=a, b_id=b, last_at=now, created_at=now)
        .on_conflict_do_nothing(constraint="uq_community_conversation_pair")
        .returning(Conversation.id)
    )
    if made is None:  # theirs, or one made at the same moment
        made = await db.scalar(
            select(Conversation.id).where(Conversation.a_id == a, Conversation.b_id == b)
        )
    return await card(db, who, cast(uuid.UUID, made))


def _same(body: str) -> str:
    return " ".join(body.casefold().split())


async def screen(
    db: AsyncSession,
    who: service.Reader,
    conversation: Conversation,
    body: str,
    but: uuid.UUID | None = None,
) -> tuple[str, ...]:
    """Why the words are held, or nothing: the channels' reasons, a repeat being
    one of the author's last 3 in this conversation within 10 minutes."""
    settings = await service.current(db)
    reasons = list((await moderation.screen(db, body)).reasons)
    if (
        settings.hold_new_member_links
        and words.links_in(body)
        and who.joined is not None
        and clock.now() - who.joined < timedelta(days=settings.new_member_days)
    ):
        reasons.append("new_member")
    if settings.hold_repeats:
        query = (
            select(DirectMessage.body)
            .where(
                DirectMessage.author_id == who.id,
                DirectMessage.conversation_id == conversation.id,
                DirectMessage.created_at > clock.now() - service.REPEAT_WITHIN,
            )
            .order_by(DirectMessage.created_at.desc())
            .limit(service.REPEAT_LAST)
        )
        if but is not None:
            query = query.where(DirectMessage.id != but)
        wanted = _same(body)
        if any(_same(each) == wanted for each in await db.scalars(query)):
            reasons.append("repeat")
    return tuple(reasons)


async def shown(db: AsyncSession, conversation: Conversation, row: DirectMessage) -> None:
    """What follows a message showing: the conversation comes first in the inbox,
    and the other gets a notice when it's the first they haven't read."""
    conversation.last_at = max(conversation.last_at, clock.now())
    if row.author_id is None:
        return
    other = other_of(conversation, row.author_id)
    if other is None:
        return
    read_at = _read_at(conversation, other)
    if read_at is not None and row.shown_at is not None and row.shown_at <= read_at:
        return
    earlier = [
        DirectMessage.conversation_id == conversation.id,
        DirectMessage.id != row.id,
        DirectMessage.status == "shown",
        DirectMessage.author_id.is_distinct_from(other),
    ]
    if read_at is not None:
        earlier.append(DirectMessage.shown_at > read_at)
    if await db.scalar(select(exists().where(*earlier))):
        return  # they have one unread already: told once till they read
    name = (await service.names(db, [row.author_id])).get(row.author_id, "A member")
    await notifications.notify(db, other, NOTICE, {"name": name}, link=where(conversation.id))


async def send(
    db: AsyncSession, who: service.Reader, ident: uuid.UUID, body: NewDm
) -> dict[str, Any]:
    """A message, shown now or held for a moderator. The route has checked the
    account may post now (`moderation.can_post`) and spent its budget."""
    conversation = await _conversation(db, who, ident, lock=True)
    if not who.verified:
        raise Problem("community.email_unverified", 403, "Verify your email address first.")
    me = cast(uuid.UUID, who.id)
    if not await may_write(db, conversation, me):
        raise _blocked()
    reply_to: DirectMessage | None = None
    if body.reply_to is not None:
        reply_to = await db.get(DirectMessage, uuid.UUID(body.reply_to))
        if (
            reply_to is None
            or reply_to.conversation_id != conversation.id
            or not _sees(reply_to, who)
        ):
            raise Problem("community.bad_reply", 422, "That message can't be answered.")
    reasons = await screen(db, who, conversation, body.body)
    row = DirectMessage(
        id=uuid.uuid4(),
        conversation_id=conversation.id,
        author_id=me,
        body=body.body,
        reply_to_id=reply_to.id if reply_to else None,
        status="held" if reasons else "shown",
        reason=reasons[0] if reasons else None,
        created_at=clock.now(),
        shown_at=None if reasons else clock.now(),
    )
    db.add(row)
    await db.flush()
    if reasons:
        await moderation.hold(db, (DM_TYPE, row.id), reasons=reasons)
    else:
        await shown(db, conversation, row)
    await _told(db, row, "new")
    return cast(dict[str, Any], await one(db, row, who))


async def _own(
    db: AsyncSession, who: service.Reader, ident: uuid.UUID, message: uuid.UUID
) -> tuple[DirectMessage, Conversation]:
    """The reader's own message there, locked."""
    conversation = await _conversation(db, who, ident)
    row = await db.get(DirectMessage, message, with_for_update=True)
    if row is None or row.conversation_id != conversation.id:
        raise _not_found()
    if row.author_id != who.id:
        if not _sees(row, who):
            raise _not_found()
        raise Problem("community.not_yours", 403, "That's someone else's message.")
    return row, conversation


async def edit(
    db: AsyncSession, who: service.Reader, ident: uuid.UUID, message: uuid.UUID, body: str
) -> dict[str, Any]:
    """The author's new words within 15 minutes, marked edited and screened again:
    an edit that's held leaves the other's view."""
    row, conversation = await _own(db, who, ident, message)
    if row.status not in ("shown", "held"):
        raise _not_found()
    if clock.now() - row.created_at > service.EDIT_WINDOW:
        raise Problem("community.too_late", 409, "A message can be edited for 15 minutes.")
    if not await may_write(db, conversation, cast(uuid.UUID, who.id)):
        raise _blocked()
    reasons = await screen(db, who, conversation, body, but=row.id)
    row.body = body
    row.edited_at = clock.now()
    if reasons and row.status == "shown":
        row.status, row.reason = "held", reasons[0]
    await db.flush()
    if reasons:
        await moderation.hold(db, (DM_TYPE, row.id), reasons=reasons)
    await _told(db, row, "changed")
    return cast(dict[str, Any], await one(db, row, who))


async def remove(db: AsyncSession, row: DirectMessage) -> None:
    """Takes a message away, for its author, a moderator's delete or an erase; a
    reply to it loses its "Replying to"."""
    conversation = await db.get(Conversation, row.conversation_id)
    if conversation is not None:
        await _gone(db, row, conversation)
    await db.delete(row)
    await db.flush()


async def delete_own(
    db: AsyncSession, who: service.Reader, ident: uuid.UUID, message: uuid.UUID
) -> None:
    row, _ = await _own(db, who, ident, message)
    await remove(db, row)


async def mark_read(db: AsyncSession, who: service.Reader, ident: uuid.UUID) -> None:
    """Read up to now: the reader's other sockets hear so."""
    conversation = await _conversation(db, who, ident, lock=True)
    now = clock.now()
    if conversation.a_id == who.id:
        conversation.a_read_at = now
    else:
        conversation.b_read_at = now
    await db.flush()
    await service.tell(db, {"k": "dm_read", "v": str(conversation.id), "u": str(who.id)})


# --- what moderation does ----------------------------------------------------------------------


async def hide(db: AsyncSession, row: DirectMessage) -> None:
    """A moderator's hide: gone from the other's view, its author still sees it."""
    if row.status in ("shown", "held"):
        row.status = "hidden"
        await db.flush()
        await _told(db, row, "changed")


async def release(db: AsyncSession, row: DirectMessage) -> None:
    """A dismissal: a held message shows, sent to the other as new, with its notice."""
    if row.status != "held":
        return
    # Shown now, whenever it was written: unread for the other if they read since (Codex on #233).
    row.status, row.reason, row.shown_at = "shown", None, clock.now()
    await db.flush()
    conversation = await db.get(Conversation, row.conversation_id, with_for_update=True)
    if conversation is not None:
        await shown(db, conversation, row)
    await _told(db, row, "again")


# --- blocks -------------------------------------------------------------------------------------


async def blocks(db: AsyncSession, who: service.Reader) -> list[dict[str, Any]]:
    """Whom the reader blocked, by name."""
    rows = await db.execute(
        select(Block.blocked_id, _users.c.display_name)
        .join(_users, _users.c.id == Block.blocked_id)
        .where(Block.blocker_id == who.id)
        .order_by(_users.c.display_name, Block.blocked_id)
    )
    return [{"id": str(row.blocked_id), "name": row.display_name or "A member"} for row in rows]


async def _card_changed(db: AsyncSession, me: uuid.UUID | None, other: uuid.UUID) -> None:
    """Both sides' sockets read the pair's conversation card again, once the caller commits:
    a block or an unblock changes it for both (`blocked`, and who's online: CM28). The frame
    names the conversation alone (CodeRabbit on #236). No conversation, no card, nothing sent."""
    if me is None:
        return
    a, b = sorted((me, other))
    conversation = await db.scalar(
        select(Conversation.id).where(Conversation.a_id == a, Conversation.b_id == b)
    )
    if conversation is not None:
        await service.tell(db, {"k": "dm_card", "v": str(conversation), "p": [str(a), str(b)]})


async def block(db: AsyncSession, who: service.Reader, other: uuid.UUID) -> None:
    there = await db.scalar(select(exists().where(_users.c.id == other)))
    if other == who.id or not there:
        raise _not_found()
    await db.execute(
        insert(Block)
        .values(blocker_id=who.id, blocked_id=other, created_at=clock.now())
        .on_conflict_do_nothing()
    )
    await _card_changed(db, who.id, other)


async def unblock(db: AsyncSession, who: service.Reader, other: uuid.UUID) -> None:
    await db.execute(delete(Block).where(Block.blocker_id == who.id, Block.blocked_id == other))
    await _card_changed(db, who.id, other)


# --- export and erase ------------------------------------------------------------------------


async def theirs(db: AsyncSession, user_id: uuid.UUID) -> list[DirectMessage]:
    return list(
        await db.scalars(
            select(DirectMessage)
            .where(DirectMessage.author_id == user_id)
            .order_by(DirectMessage.created_at, DirectMessage.id)
        )
    )


async def blocked_by(db: AsyncSession, user_id: uuid.UUID) -> list[Block]:
    return list(
        await db.scalars(
            select(Block).where(Block.blocker_id == user_id).order_by(Block.created_at)
        )
    )


async def forget(db: AsyncSession, user_id: uuid.UUID) -> None:
    """The person's messages taken away, their blocks gone, and each of their
    conversations with no message left in it."""
    for row in await theirs(db, user_id):
        await remove(db, row)
    await db.execute(delete(Block).where(Block.blocker_id == user_id))
    left = select(DirectMessage.id).where(DirectMessage.conversation_id == Conversation.id)
    await db.execute(
        delete(Conversation).where(
            or_(Conversation.a_id == user_id, Conversation.b_id == user_id), ~left.exists()
        )
    )


# --- the routes ---------------------------------------------------------------------------------

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


async def on(db: AsyncSession = Depends(get_db)) -> None:
    await switched_on(db)


async def budget(request: Request) -> None:
    """One message against COMMUNITY_RATE_LIMIT, the channels' budget, per account."""
    await rate_limit(service.rate_rule(), key="account", scope="community.post")(request)


async def writer(person: Any = Depends(moderation.can_post)) -> Any:
    """The account writing, checked as `can_post` does, before the budget."""
    return person


Cursor = Annotated[str | None, Query(max_length=80)]


@router.get("/dms", response_model=Inbox)
async def inbox_route(
    _: None = Depends(on),
    cursor: Cursor = None,
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The reader's conversations, newest first, 30 a page."""
    who = await service.reader(db, person)
    return answer(Inbox, await inbox(db, who, cursor), headers=NO_STORE)


@router.get("/dms/unread", response_model=Unread)
async def unread_route(
    _: None = Depends(on), person: Any = Depends(current_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """Whether any conversation has something new: the Messages button's mark."""
    who = await service.reader(db, person)
    return answer(Unread, {"unread": await unread(db, who)}, headers=NO_STORE)


@router.post("/dms", response_model=ConversationCard)
async def start_route(
    body: StartDm,
    _: None = Depends(on),
    person: Any = Depends(writer),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The one conversation between the reader and `to`, made the first time."""
    who = await service.reader(db, person)
    found = await start(db, who, uuid.UUID(body.to))
    await db.commit()
    return answer(ConversationCard, found, headers=NO_STORE)


@router.get("/dms/{id}", response_model=ConversationCard)
async def card_route(
    id: uuid.UUID,
    _: None = Depends(on),
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """One of the reader's conversations, as its inbox row."""
    who = await service.reader(db, person)
    return answer(ConversationCard, await card(db, who, id), headers=NO_STORE)


@router.get("/dms/{id}/messages", response_model=Messages)
async def messages_route(
    id: uuid.UUID,
    _: None = Depends(on),
    before: Cursor = None,
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A page of the conversation, oldest first."""
    who = await service.reader(db, person)
    return answer(Messages, await page(db, who, id, before), headers=NO_STORE)


@router.post("/dms/{id}/messages", status_code=201, response_model=MessageView)
async def send_route(
    id: uuid.UUID,
    body: NewDm,
    _: None = Depends(on),
    person: Any = Depends(writer),
    __: None = Depends(budget),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A message to the other: shown now, or held for a moderator."""
    who = await service.reader(db, person)
    found = await send(db, who, id, body)
    await db.commit()
    return found


@router.patch("/dms/{id}/messages/{message}", response_model=MessageView)
async def edit_route(
    id: uuid.UUID,
    message: uuid.UUID,
    body: DmEdit,
    _: None = Depends(on),
    person: Any = Depends(writer),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The author's new words, within 15 minutes of writing them."""
    who = await service.reader(db, person)
    found = await edit(db, who, id, message, body.body)
    await db.commit()
    return found


@router.delete("/dms/{id}/messages/{message}", status_code=204)
async def delete_route(
    id: uuid.UUID,
    message: uuid.UUID,
    _: None = Depends(on),
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The author's own message, any time: it goes for both."""
    who = await service.reader(db, person)
    await delete_own(db, who, id, message)
    await db.commit()
    return Response(status_code=204)


@router.post("/dms/{id}/read", status_code=204)
async def read_route(
    id: uuid.UUID,
    _: None = Depends(on),
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Read up to now."""
    who = await service.reader(db, person)
    await mark_read(db, who, id)
    await db.commit()
    return Response(status_code=204)


@router.get("/blocks", response_model=BlockedPeople)
async def blocks_route(
    _: None = Depends(on), person: Any = Depends(current_user), db: AsyncSession = Depends(get_db)
) -> Response:
    """Whom the reader blocked."""
    who = await service.reader(db, person)
    return answer(BlockedPeople, {"items": await blocks(db, who)}, headers=NO_STORE)


@router.put("/blocks/{account}", status_code=204)
async def block_route(
    account: uuid.UUID,
    _: None = Depends(on),
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Neither may message the other while it stands."""
    who = await service.reader(db, person)
    await block(db, who, account)
    await db.commit()
    return Response(status_code=204)


@router.delete("/blocks/{account}", status_code=204)
async def unblock_route(
    account: uuid.UUID,
    _: None = Depends(on),
    person: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    who = await service.reader(db, person)
    await unblock(db, who, account)
    await db.commit()
    return Response(status_code=204)
