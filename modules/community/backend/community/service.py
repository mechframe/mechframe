"""community's rules (`dev plans/contracts/community.md` §2): who reads and posts
where, a channel's pages and a thread, a new message and what holds it, slow
mode, editing within 15 minutes, deleting, what moderation does to a message,
the announcements, the page's overview, the mention picker and the admin's
channels.

**Who reads:** `everyone`; `members`, anyone signed in; `roles`, holders of
`read_roles`; `entitled`, whoever hook 9 grants the kind `community.channel`.
**Who posts,** among those who read: `members`, `roles` (`post_roles`) or
`nobody`. An owner reads and posts everywhere. A roles-only channel is left out
for anyone without the role: it answers as if it weren't there.

**What one reader sees:** every shown message; their own held (marked) and
hidden ones; a thread's root someone deleted, hid or held as "This message was
deleted." while a shown reply hangs on it; an announcement while its thing is
live. Each change tells the live sockets (`tell`) in the caller's transaction,
so nothing is told before it commits; `live.py` decides per socket what it may
see.
"""

from __future__ import annotations

import json
import math
import os
import uuid
import zlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy import delete, exists, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from community import options, reads
from community import text as words
from community.models import MOST_OPEN, Channel, LastPost, Message, Presence
from community.schemas import ChannelIn, NewMessage, Settings
from community.things import things
from kernel import (
    Problem,
    clock,
    entitlements,
    lifecycle,
    moderation,
    notifications,
    refs,
    server_copy,
    session_live,
)
from kernel import people as kernel_people
from kernel import settings as module_settings

MODULE = "community"
CONTENT_TYPE = "community.message"
#: The kind hook 9 grants for a channel for a paid plan's members.
ENTITLED = "community.channel"
MANAGE = "community.channel.manage"
OWNER = "owner"
RATE_VARIABLE = "COMMUNITY_RATE_LIMIT"
DEFAULT_RATE = "20/1m"
#: A page of a channel, and the most replies a thread reads.
PAGE = 50
#: The most batches of PAGE + 1 rows a page reads looking for what the reader sees.
PAGE_BATCHES = 10
THREAD_MOST = 500
#: An author may edit their message this long after posting it.
EDIT_WINDOW = timedelta(minutes=15)
#: The same words as one of the author's last 3 there within 10 minutes is held.
REPEAT_WITHIN = timedelta(minutes=10)
REPEAT_LAST = 3
#: Seen by a socket within this long is online.
ONLINE_WITHIN = timedelta(seconds=75)
MOST_ONLINE_NAMES = 50
MOST_ARTISTS = 50
#: The mention picker's answers, the names it looks through at a time to find
#: them, and how many times it looks before it answers with what it has.
PICKER = 8
PICKER_LOOKS = 60
PICKER_BATCHES = 5
MAX_QUERY = 60
#: The Postgres channel the live sockets hear.
LIVE = "community_live"
#: The first key of slow mode's lock: pg_advisory_xact_lock(LOCK_CLASS, hashtext(person:channel)).
LOCK_CLASS = zlib.crc32(b"community.slow") - 2**31
#: The badge of what posts by itself.
AUTOMATIC = "Automatic"
#: An announcement's heading, by content type; any other is "New in {label}".
HEADINGS = {
    "discography.release": "New release",
    "blog.post": "New on the blog",
    "shop.product": "New in the Marketplace",
}

#: The kernel's accounts, for a list sorted or searched by name (decision 0105).
_users = kernel_people.accounts


def rate_rule() -> str:
    """COMMUNITY_RATE_LIMIT: the messages one account may post."""
    return (os.environ.get(RATE_VARIABLE) or "").strip() or DEFAULT_RATE


async def current(db: AsyncSession) -> Settings:
    return cast(Settings, await module_settings.for_module(db, MODULE))


def _not_found() -> Problem:
    return Problem("community.not_found", 404, "That isn't here.")


# --- who's asking -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Reader:
    """Who reads or posts: an account, or a visitor (`id` None). `user` is the
    kernel's account, which hook 9 is asked about."""

    id: uuid.UUID | None
    roles: frozenset[str] = frozenset()
    verified: bool = False
    joined: datetime | None = None
    user: Any = field(default=None, compare=False, repr=False)

    @property
    def signed_in(self) -> bool:
        return self.id is not None

    @property
    def owner(self) -> bool:
        return OWNER in self.roles


VISITOR = Reader(None)


async def roles_of(db: AsyncSession, user_id: uuid.UUID) -> frozenset[str]:
    return frozenset((await kernel_people.roles(db, [user_id])).get(user_id, {}))


async def reader(db: AsyncSession, user: Any) -> Reader:
    """The reader a route's account (or None) is."""
    if user is None:
        return VISITOR
    return Reader(
        user.id,
        await roles_of(db, user.id),
        user.email_verified_at is not None,
        getattr(user, "created_at", None),
        user,
    )


async def account(db: AsyncSession, user_id: uuid.UUID) -> Reader | None:
    """The reader an active account is, or None: for a socket, which has no request."""
    found = (await kernel_people.by_ids(db, [user_id])).get(user_id)
    if found is None or not found.active:
        return None
    return Reader(found.id, await roles_of(db, found.id), found.verified, found.created_at, found)


async def session_counts(db: AsyncSession, user_id: uuid.UUID, token_hash: str) -> bool:
    """Whether the account's session with the token `token_hash` (its SHA-256, as
    the kernel keeps it) still counts, by the kernel's own rule
    (`kernel.session_live`, decision 0101): signing out, ending it or every
    session, its end, its idle limit, a staff account's shorter limits or a
    suspension makes it not (SPEC 14.5). It reads; it doesn't keep the session
    alive: the 10-minute ticket over HTTP does."""
    return await session_live(db, user_id, token_hash)


async def manages(db: AsyncSession, who: Reader) -> bool:
    """Whether the reader holds community.channel.manage (an owner holds every permission)."""
    if who.owner:
        return True
    if who.id is None or not who.roles:
        return False
    return await kernel_people.can(db, who.id, MANAGE)


# --- who may read and post where --------------------------------------------------------------


async def readable(
    db: AsyncSession, who: Reader, channels: Sequence[Channel]
) -> dict[uuid.UUID, bool]:
    """Whether the reader may open each channel, by id."""
    entitled = [each for each in channels if each.read == "entitled"]
    granted: set[str] = set()
    if entitled and who.signed_in and not who.owner and who.user is not None:
        granted = await entitlements.granted(
            db, who.user, ENTITLED, [str(each.id) for each in entitled]
        )
    found: dict[uuid.UUID, bool] = {}
    for each in channels:
        if who.owner or each.read == "everyone":
            found[each.id] = True
        elif each.read == "members":
            found[each.id] = who.signed_in
        elif each.read == "roles":
            found[each.id] = bool(who.roles & set(each.read_roles))
        else:
            found[each.id] = str(each.id) in granted
    return found


def listed(channel: Channel, may_read: bool) -> bool:
    """A roles-only channel is left out for anyone without the role."""
    return may_read or channel.read != "roles"


def post_scope(channel: Channel, who: Reader) -> bool:
    """Whether the channel's posting scope lets the reader post, reading aside."""
    if not who.signed_in:
        return False
    if who.owner:
        return True
    if channel.post == "nobody":
        return False
    if channel.post == "roles":
        return bool(who.roles & set(channel.post_roles))
    return True


def may_pin(channel: Channel, who: Reader, manager: bool) -> bool:
    """Whether the reader may pin and unpin in the channel now, reading aside:
    staff who manage the channels (`manager`) in every one, and in a channel only
    some roles post in, whoever may post there. Each with their address verified
    and no time-out running, as for a message."""
    if not who.verified or timed_out_until(who) is not None:
        return False
    return manager or (channel.post == "roles" and post_scope(channel, who))


def _refused(channel: Channel, who: Reader) -> Problem:
    """Why a reader can't open a channel."""
    if channel.read == "members":
        return Problem("community.members_only", 403, "Sign in to read this channel.")
    if channel.read == "entitled":
        return Problem("community.no_access", 403, "This channel is for members of a plan.")
    return _not_found()


async def open_channel(db: AsyncSession, who: Reader, slug: str) -> Channel:
    """The open channel `slug` the reader may read, or the refusal."""
    channel = await db.scalar(
        select(Channel).where(Channel.slug == slug, Channel.archived_at.is_(None))
    )
    if channel is None:
        raise _not_found()
    if not (await readable(db, who, [channel]))[channel.id]:
        raise _refused(channel, who)
    return channel


# --- who wrote it -----------------------------------------------------------------------------


async def badges(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Each account's badge: the first of the settings' roles it holds, by the
    role's name, else the member badge."""
    wanted = list(set(ids))
    if not wanted:
        return {}
    settings = await current(db)
    held = await kernel_people.roles(db, wanted) if settings.badges else {}
    found: dict[uuid.UUID, str] = {}
    for ident in wanted:
        theirs = held.get(ident, {})
        found[ident] = next(
            (theirs[key] for key in settings.badges if key in theirs), settings.member_badge
        )
    return found


async def names(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Each account's shown name, "A member" without one (never its address)."""
    found = await kernel_people.by_ids(db, ids)
    return {each.id: each.display_name or "A member" for each in found.values()}


async def pages(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """The page the site shows for each account that has one, such as roster's
    (hook 11's account pages, decision 0090): an Artist's name links it (DM1)."""
    wanted = list(dict.fromkeys(ids))
    found: dict[uuid.UUID, str] = {}
    for start in range(0, len(wanted), refs.MAX_IDS):
        for ident, ref in (await refs.pages(db, wanted[start : start + refs.MAX_IDS])).items():
            if ref.path:
                found[ident] = ref.path
    return found


def site_name() -> str:
    """The site's name: who posts an announcement."""
    return server_copy.named().name


# --- what one reader sees ---------------------------------------------------------------------


def _mine(row: Message, who: Reader) -> bool:
    return who.id is not None and row.author_id == who.id


def _shown_reply() -> Any:
    reply = sa.orm.aliased(Message)
    return select(reply.id).where(reply.thread_id == Message.id, reply.status == "shown").exists()


def visible(who: Reader) -> Any:
    """The messages the reader sees, as SQL (an announcement's thing is checked per read)."""
    theirs = (
        sa.and_(Message.author_id == who.id, Message.status.in_(("held", "hidden")))
        if who.id is not None
        else sa.false()
    )
    placeholder = sa.and_(Message.status.in_(("removed", "hidden", "held")), _shown_reply())
    return or_(Message.status == "shown", theirs, placeholder)


def placeholder(row: Message, who: Reader) -> bool:
    """Whether the reader sees the row as "This message was deleted."."""
    return row.status == "removed" or (row.status in ("held", "hidden") and not _mine(row, who))


def may_see(row: Message, who: Reader, threaded: bool) -> bool:
    """Whether the reader sees the row at all; `threaded`, whether a shown reply hangs on it."""
    if row.status == "shown":
        return True
    if row.status in ("held", "hidden") and _mine(row, who):
        return True
    return threaded


@dataclass(frozen=True)
class Seen:
    """What drawing some rows for a reader needs, read once."""

    names: dict[uuid.UUID, str]
    badges: dict[uuid.UUID, str]
    pages: dict[uuid.UUID, str]
    threads: dict[uuid.UUID, tuple[int, datetime]]
    replied: dict[uuid.UUID, Message]
    cards: dict[tuple[str, uuid.UUID], refs.Ref]
    site: str


async def threads(
    db: AsyncSession, roots: Iterable[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, datetime]]:
    """Each root's shown replies: how many, and when the last came."""
    wanted = list(set(roots))
    if not wanted:
        return {}
    rows = await db.execute(
        select(Message.thread_id, func.count(), func.max(Message.created_at))
        .where(Message.thread_id.in_(wanted), Message.status == "shown")
        .group_by(Message.thread_id)
    )
    return {cast(uuid.UUID, row[0]): (int(row[1]), row[2]) for row in rows}


async def seen(db: AsyncSession, rows: Sequence[Message]) -> Seen:
    replied_ids = {row.reply_to_id for row in rows if row.reply_to_id is not None}
    replied = (
        {
            each.id: each
            for each in await db.scalars(select(Message).where(Message.id.in_(replied_ids)))
        }
        if replied_ids
        else {}
    )
    authors = {row.author_id for row in [*rows, *replied.values()] if row.author_id is not None}
    mentioned = {each for row in rows if row.body is not None for each in words.mentions(row.body)}
    roots = [row.id for row in rows if row.thread_id is None and row.ref_type is None]
    announced = [
        (row.ref_type, row.ref_id)
        for row in rows
        if row.ref_type is not None and row.ref_id is not None
    ]
    people = authors | mentioned
    return Seen(
        names=await names(db, people),
        badges=await badges(db, people),
        pages=await pages(db, people),
        threads=await threads(db, roots),
        replied=replied,
        cards=await things(db, announced),
        site=site_name(),
    )


def heading(kind: str, label: str | None = None) -> str:
    return HEADINGS.get(kind) or f"New in {label or kind.partition('.')[2].replace('_', ' ')}"


def person(ident: uuid.UUID, found: Seen) -> dict[str, Any]:
    """An account as an author or a mention: its name, badge and page."""
    return {
        "id": str(ident),
        "name": found.names.get(ident, "A member"),
        "badge": found.badges.get(ident),
        "page": found.pages.get(ident),
    }


def drawn(
    row: Message, who: Reader, found: Seen, labels: Mapping[str, str] | None = None
) -> dict[str, Any] | None:
    """The row as the reader sees it, or None when they don't."""
    thread = found.threads.get(row.id)
    if not may_see(row, who, thread is not None):
        return None
    card = None
    author: dict[str, Any] | None = None
    html: str | None = None
    mentioned: list[dict[str, Any]] = []
    if row.ref_type is not None and row.ref_id is not None:
        ref = found.cards.get((row.ref_type, row.ref_id))
        if ref is None or not ref.live:
            return None
        card = {
            "heading": heading(row.ref_type, (labels or {}).get(row.ref_type)),
            "title": ref.title,
            "line": ref.line,
            "image": ref.image,
            "path": ref.path,
        }
        author = {"id": None, "name": found.site, "badge": AUTOMATIC, "page": None}
    elif not placeholder(row, who) and row.body is not None:
        html = words.html_of(row.body, found.names)
        if row.author_id is not None:
            author = person(row.author_id, found)
        mentioned = [
            person(each, found) for each in words.mentions(row.body) if each in found.names
        ]
    reply_to = None
    if row.reply_to_id is not None:
        target = found.replied.get(row.reply_to_id)
        name = None
        if target is not None and target.author_id is not None and not placeholder(target, who):
            name = found.names.get(target.author_id)
        reply_to = {"id": str(row.reply_to_id), "name": name}
    return {
        "id": str(row.id),
        "at": row.created_at.isoformat(),
        "edited": row.edited_at is not None,
        "author": author,
        "html": html,
        "source": row.body if html is not None and _mine(row, who) else None,
        "reply_to": reply_to,
        "thread": (
            {"count": thread[0], "last_at": thread[1].isoformat()} if thread is not None else None
        ),
        "thread_id": str(row.thread_id) if row.thread_id is not None else None,
        "card": card,
        "mentions": mentioned,
        "mine": _mine(row, who),
        "held": row.status == "held" and _mine(row, who),
        "pinned": row.pinned_at is not None,
    }


async def drawn_rows(
    db: AsyncSession, rows: Sequence[Message], who: Reader
) -> list[tuple[Message, dict[str, Any]]]:
    """The rows the reader sees, each with its drawing, in the order given."""
    if not rows:
        return []
    found = await seen(db, rows)
    labels = await refs.types(db) if found.cards else {}
    return [(row, each) for row in rows if (each := drawn(row, who, found, labels)) is not None]


async def views(db: AsyncSession, rows: Sequence[Message], who: Reader) -> list[dict[str, Any]]:
    """The rows the reader sees, drawn, in the order given."""
    return [view for _, view in await drawn_rows(db, rows, who)]


# --- reading ----------------------------------------------------------------------------------


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _cursor_at(when: datetime, which: uuid.UUID) -> str:
    """Where a page starts, as a place in the channel: when and which message, so
    it still reads once that message goes (CodeRabbit on #214)."""
    return f"{(when - _EPOCH) // timedelta(microseconds=1)}.{which.hex}"


def _place(cursor: str) -> tuple[datetime, uuid.UUID]:
    when, _, which = cursor.partition(".")
    try:
        if not when.lstrip("-").isdigit() or len(which) != 32:
            raise ValueError(cursor)
        return _EPOCH + timedelta(microseconds=int(when)), uuid.UUID(hex=which)
    except (ValueError, OverflowError):
        raise Problem("community.bad_cursor", 422, "That isn't a page of this channel.") from None


async def page(db: AsyncSession, who: Reader, slug: str, before: str | None) -> dict[str, Any]:
    """A page of the channel, oldest first, thread replies left out: the newest
    50 the reader sees, or the 50 before the place `before`. An announcement
    whose thing has gone isn't seen, so the page reads on past it, a batch at a
    time and at most PAGE_BATCHES of them (CodeRabbit on #214); a page cut short
    there still says where the next starts. The newest page says where the
    reader's unread messages start (`new_from`)."""
    channel = await open_channel(db, who, slug)
    query = select(Message).where(
        Message.channel_id == channel.id, Message.thread_id.is_(None), visible(who)
    )
    place = _place(before) if before is not None else None
    shown: list[tuple[Message, dict[str, Any]]] = []  # newest first
    after: tuple[datetime, uuid.UUID] | None = None  # where the next page starts, if any
    for _ in range(PAGE_BATCHES):
        batch = query
        if place is not None:
            batch = batch.where(sa.tuple_(Message.created_at, Message.id) < place)
        rows = list(
            await db.scalars(
                batch.order_by(Message.created_at.desc(), Message.id.desc()).limit(PAGE + 1)
            )
        )
        found = await drawn_rows(db, rows, who)
        if len(shown) + len(found) > PAGE:  # one past the page: there's more
            shown += found[: PAGE - len(shown)]
            after = (shown[-1][0].created_at, shown[-1][0].id)
            break
        shown += found
        if len(rows) <= PAGE:  # the channel ran out
            after = None
            break
        place = after = (rows[-1].created_at, rows[-1].id)  # read this far
    start = await reads.first(db, who.id, channel.id) if who.id and before is None else None
    return {
        "items": [view for _, view in reversed(shown)],
        "before": _cursor_at(*after) if after is not None else None,
        "new_from": (
            {"id": str(start[0]), "at": start[1].isoformat()} if start is not None else None
        ),
    }


async def still_there(db: AsyncSession, row: Message) -> bool:
    """Whether the thing an announcement names still shows; any other message does."""
    if row.ref_type is None or row.ref_id is None:
        return True
    thing = (row.ref_type, row.ref_id)
    ref = (await things(db, [thing])).get(thing)
    return ref is not None and ref.live


async def read(db: AsyncSession, who: Reader, slug: str, upto: uuid.UUID | None) -> None:
    """Marks the channel read by the reader up to the message `upto`, one in its
    feed they see, or opened with nothing in it. Their other tabs are told when
    the mark moves."""
    channel = await open_channel(db, who, slug)
    row: Message | None = None
    if upto is not None:
        row = await db.scalar(
            select(Message).where(
                Message.id == upto,
                Message.channel_id == channel.id,
                Message.thread_id.is_(None),
                visible(who),
            )
        )
        if row is None or not await still_there(db, row):
            raise _not_found()
    me = cast(uuid.UUID, who.id)
    if await reads.mark(db, me, channel, row):
        await tell(db, {"k": "recount", "c": str(channel.id), "u": str(me)})


async def thread(db: AsyncSession, who: Reader, ident: uuid.UUID) -> dict[str, Any]:
    """A channel message and its thread, oldest first (the newest THREAD_MOST)."""
    root = await db.get(Message, ident)
    if root is None or root.thread_id is not None or root.ref_type is not None:
        raise _not_found()
    channel = await db.get(Channel, root.channel_id)
    if channel is None or channel.archived_at is not None:
        raise _not_found()
    await open_channel(db, who, channel.slug)
    replies = list(
        await db.scalars(
            select(Message)
            .where(Message.thread_id == root.id, visible(who))
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(THREAD_MOST)
        )
    )
    drawn_all = await views(db, [root, *reversed(replies)], who)
    if not drawn_all or drawn_all[0]["id"] != str(root.id):
        raise _not_found()
    return {"root": drawn_all[0], "items": drawn_all[1:], "channel": channel.slug}


async def one(db: AsyncSession, row: Message, who: Reader) -> dict[str, Any] | None:
    """One message as the reader sees it, or None."""
    found = await views(db, [row], who)
    return found[0] if found else None


# --- telling the live sockets -----------------------------------------------------------------


async def tell(db: AsyncSession, what: Mapping[str, Any]) -> None:
    """Tells every web process's sockets, once the caller's transaction commits."""
    await db.execute(
        text("SELECT pg_notify(:channel, :what)"),
        {"channel": LIVE, "what": json.dumps(what, separators=(",", ":"))},
    )


async def _changed(db: AsyncSession, row: Message, event: str = "changed") -> None:
    await tell(db, {"k": "message", "e": event, "m": str(row.id), "c": str(row.channel_id)})


async def _thread_changed(db: AsyncSession, root_id: uuid.UUID, channel_id: uuid.UUID) -> None:
    await tell(db, {"k": "thread", "r": str(root_id), "c": str(channel_id)})


async def _gone(db: AsyncSession, row: Message) -> None:
    await tell(db, {"k": "gone", "m": str(row.id), "c": str(row.channel_id)})


async def _new_in(db: AsyncSession, channel_id: uuid.UUID, author: uuid.UUID | None) -> None:
    """A message first shows in a channel's feed: it's new to everyone who has opened it
    but its author, and their counts are told."""
    await tell(db, {"k": "recount", "c": str(channel_id), "but": str(author) if author else None})


async def _recount(db: AsyncSession, row: Message) -> None:
    """A message that showed in a channel's feed no longer does, or shows again:
    its members' unread counts are told as they are now (Codex on #259). A
    thread's reply was never in them."""
    if row.thread_id is None:
        await tell(db, {"k": "recount", "c": str(row.channel_id)})


async def pins_changed(db: AsyncSession, row: Message) -> None:
    """A message was pinned or unpinned: its channel's count goes to everyone who may
    read the channel, and the message to those watching it."""
    await tell(db, {"k": "pins", "c": str(row.channel_id)})
    await _changed(db, row)


async def end_pin(db: AsyncSession, row: Message) -> None:
    """Takes the pin off a message leaving the feed, before it does. The caller
    holds its lock, so what's read here is how it stands. Its own change is told
    by the caller, whatever it is."""
    await db.refresh(row, ["pinned_at", "pinned_by"])
    if row.pinned_at is not None:
        row.pinned_at = row.pinned_by = None
        await tell(db, {"k": "pins", "c": str(row.channel_id)})


async def thing_moved(db: AsyncSession, kind: str, ident: uuid.UUID) -> bool:
    """An announcement's thing went, or came back: each channel where its card is
    pinned says how many are now. Whether any is."""
    channels = list(
        await db.scalars(
            select(Message.channel_id).where(
                Message.ref_type == kind, Message.ref_id == ident, Message.pinned_at.is_not(None)
            )
        )
    )
    for each in channels:
        await tell(db, {"k": "pins", "c": str(each)})
    return bool(channels)


async def channels_changed(db: AsyncSession) -> None:
    await tell(db, {"k": "channels"})


async def close_sockets(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Closes the account's sockets on every process: suspended, roles changed, deleted."""
    await tell(db, {"k": "close", "u": str(user_id)})


# --- writing ----------------------------------------------------------------------------------


def where(channel: Channel, row: Message) -> str:
    """A message's place on the site: its thread, or the channel at it."""
    if row.thread_id is not None:
        return f"/community/{channel.slug}?thread={row.thread_id}"
    return f"/community/{channel.slug}?message={row.id}"


def _same(body: str) -> str:
    return " ".join(body.casefold().split())


async def _repeats(
    db: AsyncSession, who: Reader, channel: Channel, body: str, but: uuid.UUID | None = None
) -> bool:
    """Whether `body` is the same words as one of the author's last 3 there within 10 minutes."""
    query = (
        select(Message.body)
        .where(
            Message.author_id == who.id,
            Message.channel_id == channel.id,
            Message.body.is_not(None),
            Message.created_at > clock.now() - REPEAT_WITHIN,
        )
        .order_by(Message.created_at.desc())
        .limit(REPEAT_LAST)
    )
    if but is not None:
        query = query.where(Message.id != but)
    wanted = _same(body)
    return any(each is not None and _same(each) == wanted for each in await db.scalars(query))


async def screen(
    db: AsyncSession, who: Reader, channel: Channel, body: str, but: uuid.UUID | None = None
) -> tuple[str, ...]:
    """Why the words are held, or nothing: the kernel's filters, a new member's link,
    a repeat."""
    settings = await current(db)
    reasons = list((await moderation.screen(db, body)).reasons)
    if (
        settings.hold_new_member_links
        and words.links_in(body)
        and who.joined is not None
        and clock.now() - who.joined < timedelta(days=settings.new_member_days)
    ):
        reasons.append("new_member")
    if settings.hold_repeats and await _repeats(db, who, channel, body, but):
        reasons.append("repeat")
    return tuple(reasons)


async def _may_read_all(
    db: AsyncSession, channel: Channel, people: Sequence[uuid.UUID]
) -> set[uuid.UUID]:
    """Those of `people` who are active accounts and may read the channel."""
    active = [each for each in (await kernel_people.by_ids(db, people)).values() if each.active]
    held = await kernel_people.roles(db, [each.id for each in active])
    found: set[uuid.UUID] = set()
    for each in active:
        roles = set(held.get(each.id, {}))
        if OWNER in roles or channel.read in ("everyone", "members"):
            found.add(each.id)
        elif channel.read == "roles":
            if roles & set(channel.read_roles):
                found.add(each.id)
        else:
            subject = entitlements.Subject(each.id, each.email if each.verified else None)
            if await entitlements.check(db, ENTITLED, str(channel.id), subject) is not None:
                found.add(each.id)
    return found


async def _check_mentions(db: AsyncSession, channel: Channel, body: str) -> None:
    mentioned = words.mentions(body)
    if len(mentioned) > words.MAX_MENTIONS:
        raise Problem("community.bad_mention", 422, f"Mention at most {words.MAX_MENTIONS} people.")
    if set(mentioned) - await _may_read_all(db, channel, mentioned):
        raise Problem(
            "community.bad_mention", 422, "Mention only people who can read this channel."
        )


async def _wait(db: AsyncSession, who: Reader, channel: Channel) -> int:
    """Seconds before the reader may post in the channel again (slow mode)."""
    if not channel.slow_seconds or who.id is None:
        return 0
    last = await db.scalar(
        select(LastPost.posted_at).where(
            LastPost.user_id == who.id, LastPost.channel_id == channel.id
        )
    )
    if last is None:
        return 0
    left = channel.slow_seconds - (clock.now() - last).total_seconds()
    return max(0, math.ceil(left))


async def _slow(db: AsyncSession, who: Reader, channel: Channel) -> None:
    """429 `community.slow` while the person's slow mode runs there, read under a
    lock per person and channel, so two posts at once can't both pass."""
    if not channel.slow_seconds or await manages(db, who):
        return
    await db.execute(
        text("SELECT pg_advisory_xact_lock(:kind, hashtext(:key))"),
        {"kind": LOCK_CLASS, "key": f"{who.id}:{channel.id}"},
    )
    wait = await _wait(db, who, channel)
    if wait:
        raise Problem(
            "community.slow",
            429,
            f"Slow mode is on: wait {wait} seconds.",
            extra={"wait_seconds": wait},
            headers={"Retry-After": str(wait)},
        )


async def _target(db: AsyncSession, channel: Channel, ident: uuid.UUID, who: Reader) -> Message:
    row = await db.get(Message, ident)
    if (
        row is None
        or row.channel_id != channel.id
        or row.status != "shown"
        or row.ref_type is not None
    ):
        raise Problem("community.bad_reply", 422, "That message can't be answered.")
    return row


async def post(db: AsyncSession, who: Reader, slug: str, body: NewMessage) -> dict[str, Any]:
    """A message, a reply or a thread reply: shown now, or held for a moderator.
    The route has checked the account may post now (`moderation.can_post`)."""
    channel = await open_channel(db, who, slug)
    if not who.verified:
        raise Problem("community.email_unverified", 403, "Verify your email address first.")
    if not post_scope(channel, who):
        raise Problem("community.may_not_post", 403, "You can't post in this channel.")
    root: Message | None = None
    if body.thread is not None:
        root = await _target(db, channel, uuid.UUID(body.thread), who)
        if root.thread_id is not None:
            raise Problem("community.bad_reply", 422, "A thread starts from a channel message.")
    reply_to: Message | None = None
    if body.reply_to is not None:
        reply_to = await _target(db, channel, uuid.UUID(body.reply_to), who)
        # A reply stays where it's written: in the thread, or in the channel.
        in_thread = reply_to.id == (root.id if root else None) or (
            root is not None and reply_to.thread_id == root.id
        )
        if (root is None and reply_to.thread_id is not None) or (
            root is not None and not in_thread
        ):
            raise Problem("community.bad_reply", 422, "That message is somewhere else.")
    await _check_mentions(db, channel, body.body)
    await _slow(db, who, channel)
    reasons = await screen(db, who, channel, body.body)
    row = Message(
        id=uuid.uuid4(),
        channel_id=channel.id,
        author_id=who.id,
        body=body.body,
        reply_to_id=reply_to.id if reply_to else None,
        thread_id=root.id if root else None,
        status="held" if reasons else "shown",
        reason=reasons[0] if reasons else None,
        created_at=clock.now(),
    )
    db.add(row)
    await db.flush()
    # Slow mode counts from here, kept apart from the message so deleting it doesn't end the wait.
    posted = insert(LastPost).values(
        channel_id=channel.id, user_id=who.id, posted_at=row.created_at
    )
    await db.execute(
        posted.on_conflict_do_update(
            index_elements=[LastPost.channel_id, LastPost.user_id],
            set_={"posted_at": posted.excluded.posted_at},
        )
    )
    if reasons:
        await moderation.hold(db, (CONTENT_TYPE, row.id), reasons=reasons)
    else:
        await shown(db, row, channel)
    await _changed(db, row, "new")
    return cast(dict[str, Any], await one(db, row, who))


async def shown(
    db: AsyncSession,
    row: Message,
    channel: Channel,
    *,
    mentioned: Iterable[uuid.UUID] | None = None,
    answered: bool = True,
) -> None:
    """What follows a message showing: the thread's count, a reply's notice and
    the mentions' (`mentioned`, when only some are new), each person once. An
    edit (`answered` False) tells only the mentions it added."""
    if answered and row.thread_id is not None:
        await _thread_changed(db, row.thread_id, row.channel_id)
    if row.author_id is None or row.body is None:
        return
    if answered:
        row.told_at = clock.now()
        if row.thread_id is None:
            await _new_in(db, row.channel_id, row.author_id)
    told = {row.author_id}
    name = (await names(db, [row.author_id])).get(row.author_id, "A member")
    place = where(channel, row)
    context = {"name": name, "channel": channel.slug}
    repliers: list[uuid.UUID] = []
    for ident in (row.reply_to_id, row.thread_id) if answered else ():
        if ident is None:
            continue
        target = await db.get(Message, ident)
        if target is not None and target.status == "shown" and target.author_id is not None:
            repliers.append(target.author_id)
    # Only those who still read the channel: a notice names it (CodeRabbit on #214).
    readers = await _may_read_all(db, channel, repliers)
    for person in dict.fromkeys(repliers):
        if person in readers and person not in told:
            told.add(person)
            await notifications.notify(db, person, "community.reply", context, link=place)
    wanted = words.mentions(row.body) if mentioned is None else list(mentioned)
    for person in await _may_read_all(db, channel, wanted):
        if person not in told:
            told.add(person)
            await notifications.notify(db, person, "community.mention", context, link=place)


async def _own(db: AsyncSession, who: Reader, ident: uuid.UUID) -> tuple[Message, Channel]:
    """The reader's own message, locked, in a channel they may read."""
    row = await db.get(Message, ident, with_for_update=True)
    if row is None or row.body is None:
        raise _not_found()
    channel = await db.get(Channel, row.channel_id)
    if channel is None or channel.archived_at is not None:
        raise _not_found()
    if row.author_id != who.id:
        threaded = row.id in await threads(db, [row.id])
        # One in a channel they can't open answers as a missing one does (CodeRabbit on #214).
        if not may_see(row, who, threaded) or not (await readable(db, who, [channel]))[channel.id]:
            raise _not_found()
        raise Problem("community.not_yours", 403, "That's someone else's message.")
    return row, channel


async def edit(db: AsyncSession, who: Reader, ident: uuid.UUID, body: str) -> dict[str, Any]:
    """The author's new words within 15 minutes, marked edited and screened
    again: an edit that's held leaves every other reader's view."""
    row, channel = await _own(db, who, ident)
    if row.status not in ("shown", "held"):
        raise _not_found()
    await open_channel(db, who, channel.slug)
    if clock.now() - row.created_at > EDIT_WINDOW:
        raise Problem("community.too_late", 409, "A message can be edited for 15 minutes.")
    await _check_mentions(db, channel, body)
    before = set(words.mentions(cast(str, row.body)))
    reasons = await screen(db, who, channel, body, but=row.id)
    row.body = body
    row.edited_at = clock.now()
    if reasons:
        if row.status == "shown":
            await end_pin(db, row)
            row.status, row.reason = "held", reasons[0]
            await _recount(db, row)
        await db.flush()
        await moderation.hold(db, (CONTENT_TYPE, row.id), reasons=reasons)
        if row.thread_id is not None:
            await _thread_changed(db, row.thread_id, row.channel_id)
    else:
        await db.flush()
        if row.status == "shown":
            added = [each for each in words.mentions(body) if each not in before]
            if added:  # a mention the edit added is told once, as a new message's is
                await shown(db, row, channel, mentioned=added, answered=False)
    await _changed(db, row)
    return cast(dict[str, Any], await one(db, row, who))


async def remove(db: AsyncSession, row: Message) -> None:
    """Takes a message away, for its author, a moderator's delete or an erase: a
    channel message its thread hangs on stays as "This message was deleted.";
    any other row goes, a reply to it losing its "Replying to"."""
    if row.thread_id is None and row.ref_type is None:
        # Locked first: a reply being written to it waits, or is counted here once
        # it commits, never cascaded away with a root this took for bare.
        if (
            await db.scalar(select(Message.id).where(Message.id == row.id).with_for_update())
            is None
        ):
            return
        await end_pin(db, row)
        if row.status == "shown":
            await _recount(db, row)
        hangs = await db.scalar(select(exists().where(Message.thread_id == row.id)))
        if hangs:
            row.status, row.body, row.reason = "removed", None, None
            await db.flush()
            await _changed(db, row)
            return
    root_id, channel_id = row.thread_id, row.channel_id
    await _gone(db, row)
    await db.delete(row)
    await db.flush()
    if root_id is None:
        return
    await _thread_changed(db, root_id, channel_id)
    root = await db.get(Message, root_id, with_for_update=True)
    left = await db.scalar(select(exists().where(Message.thread_id == root_id)))
    if root is not None and root.status == "removed" and not left:
        # The last reply under a deleted message: nothing is left to keep it for.
        await _gone(db, root)
        await db.delete(root)
        await db.flush()


async def delete_own(db: AsyncSession, who: Reader, ident: uuid.UUID) -> None:
    row, _ = await _own(db, who, ident)
    await remove(db, row)


# --- what moderation does ----------------------------------------------------------------------


async def hide(db: AsyncSession, row: Message) -> None:
    """A moderator's hide: gone from every other reader's view, its author still sees it."""
    if row.status in ("shown", "held"):
        await end_pin(db, row)
        if row.status == "shown":
            await _recount(db, row)
        row.status = "hidden"
        await db.flush()
        if row.thread_id is not None:
            await _thread_changed(db, row.thread_id, row.channel_id)
        await _changed(db, row)


async def release(db: AsyncSession, row: Message) -> None:
    """A dismissal: a held message shows, sent again as new to everyone else."""
    if row.status != "held":
        return
    row.status, row.reason = "shown", None
    await db.flush()
    channel = await db.get(Channel, row.channel_id)
    if channel is not None and row.told_at is None:
        # Never shown before, edited while held or not: its notices go now, as a new message's would.
        await shown(db, row, channel)
    elif row.thread_id is not None:
        await _thread_changed(db, row.thread_id, row.channel_id)
    else:
        await _recount(db, row)
    await _changed(db, row, "again")


# --- announcements ---------------------------------------------------------------------------


async def announce(db: AsyncSession, kind: str, ident: uuid.UUID) -> int:
    """A card in each open channel that announces `kind`, once per channel and
    thing (a second delivery adds none): how many."""
    channels = list(
        await db.scalars(
            select(Channel).where(Channel.archived_at.is_(None), Channel.announces.contains([kind]))
        )
    )
    made = 0
    # Run after its thing went back to a draft, it shows nothing, so it's new to no one.
    ref = (await things(db, [(kind, ident)])).get((kind, ident)) if channels else None
    for channel in channels:
        added = await db.scalar(
            insert(Message)
            .values(
                id=uuid.uuid4(),
                channel_id=channel.id,
                ref_type=kind,
                ref_id=ident,
                status="shown",
                created_at=clock.now(),
            )
            .on_conflict_do_nothing(constraint="uq_community_message_once_per_thing")
            .returning(Message.id)
        )
        if added is not None:
            made += 1
            await tell(db, {"k": "message", "e": "new", "m": str(added), "c": str(channel.id)})
            if ref is not None and ref.live:
                await _new_in(db, channel.id, None)
    return made


async def announceable(db: AsyncSession) -> list[dict[str, str]]:
    """The content types a channel may announce: the things another module
    gives (`kernel.refs`) that it publishes (`kernel.lifecycle`)."""
    return [
        {"type": kind, "label": label}
        for kind, label in (await refs.types(db)).items()
        if lifecycle.model_of(kind) is not None
    ]


# --- the page ---------------------------------------------------------------------------------


async def pin_counts(db: AsyncSession, channels: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    """How many pinned messages show in each of the channels with any. A pinned
    announcement whose thing has gone isn't among them."""
    wanted = list(channels)
    if not wanted:
        return {}
    rows = (
        await db.execute(
            select(Message.channel_id, Message.ref_type, Message.ref_id).where(
                Message.channel_id.in_(wanted), Message.pinned_at.is_not(None)
            )
        )
    ).all()
    there = await things(db, [(row.ref_type, row.ref_id) for row in rows if row.ref_type])
    found: dict[uuid.UUID, int] = {}
    for row in rows:
        if row.ref_type is not None:
            ref = there.get((row.ref_type, row.ref_id))
            if ref is None or not ref.live:
                continue
        found[row.channel_id] = found.get(row.channel_id, 0) + 1
    return found


async def online(db: AsyncSession) -> list[tuple[uuid.UUID, str]]:
    """Who's online now, by name."""
    rows = await db.execute(
        select(Presence.user_id, _users.c.display_name)
        .join(_users, _users.c.id == Presence.user_id)
        .where(Presence.seen_at > clock.now() - ONLINE_WITHIN, _users.c.status == "active")
        .order_by(_users.c.display_name, Presence.user_id)
    )
    return [(row.user_id, row.display_name or "A member") for row in rows]


@dataclass(frozen=True)
class OnlineNow:
    """Who's online: the first 50 by name as authors (badge and page), and how many."""

    people: tuple[dict[str, Any], ...]
    count: int


async def online_now(db: AsyncSession) -> OnlineNow:
    found = await online(db)
    first = found[:MOST_ONLINE_NAMES]
    ids = [each for each, _ in first]
    held = await badges(db, ids)
    paged = await pages(db, ids)
    return OnlineNow(
        tuple(
            {"id": str(each), "name": name, "badge": held.get(each), "page": paged.get(each)}
            for each, name in first
        ),
        len(found),
    )


def online_for(found: OnlineNow, who: Reader) -> dict[str, Any]:
    """Who's online as the reader sees it: people for a signed-in reader alone."""
    return {"people": list(found.people) if who.signed_in else [], "count": found.count}


async def _artists(db: AsyncSession) -> tuple[list[dict[str, Any]], int]:
    """The badge roles' holders (the Artists), and how many other active accounts there are."""
    settings = await current(db)
    badged = kernel_people.holders(*settings.badges)
    rows = list(
        await db.execute(
            select(_users.c.id, _users.c.display_name)
            .where(_users.c.status == "active", _users.c.id.in_(badged))
            .order_by(_users.c.display_name, _users.c.id)
            .limit(MOST_ARTISTS)
        )
    )
    held = await badges(db, [row.id for row in rows])
    paged = await pages(db, [row.id for row in rows])
    artists = [
        {
            "id": str(row.id),
            "name": row.display_name or "A member",
            "badge": held.get(row.id),
            "page": paged.get(row.id),
        }
        for row in rows
    ]
    fans = await db.scalar(
        select(func.count()).where(_users.c.status == "active", _users.c.id.not_in(badged))
    )
    return artists, int(fans or 0)


async def _sign_up(db: AsyncSession) -> str:
    try:
        saved: Any = await module_settings.for_module(db, "kernel.auth")
        return str(saved.sign_up_mode)
    except Problem:  # a test's app without the kernel's sections
        return "closed"


async def overview(db: AsyncSession, who: Reader) -> dict[str, Any]:
    """What the Community page reads first: the channels, the artists, how many
    fans, who's online, the site's sign-up mode and when the reader's time-out
    ends."""
    channels = list(
        await db.scalars(
            select(Channel)
            .where(Channel.archived_at.is_(None))
            .order_by(Channel.position, Channel.created_at)
        )
    )
    may = await readable(db, who, channels)
    new = await reads.counts(db, who.id, [each for each in may if may[each]]) if who.id else {}
    pinned = await pin_counts(db, [each for each in may if may[each]])
    manager = await manages(db, who)  # slow mode doesn't hold them back (`_slow`)
    cards: list[dict[str, Any]] = []
    for channel in channels:
        if not listed(channel, may[channel.id]):
            continue
        offers: list[dict[str, str]] = []
        if channel.read == "entitled" and not may[channel.id]:
            offers = [
                {"module": each.module, "label": each.label, "link": each.link}
                for each in await entitlements.offers(db, ENTITLED, str(channel.id))
            ]
        cards.append(
            {
                "id": str(channel.id),
                "slug": channel.slug,
                "topic": channel.topic,
                "announces": list(channel.announces),
                "can_read": may[channel.id],
                "can_post": may[channel.id] and post_scope(channel, who),
                "post": channel.post,
                "offers": offers,
                "slow_seconds": channel.slow_seconds,
                "wait_seconds": (
                    await _wait(db, who, channel) if may[channel.id] and not manager else 0
                ),
                "unread": new.get(channel.id),
                "pins": pinned.get(channel.id, 0),
                "can_pin": may[channel.id] and may_pin(channel, who, manager),
            }
        )
    artists, fans = await _artists(db)
    said = options.given()
    return {
        "channels": cards,
        "artists": artists,
        "fans": fans,
        "online": online_for(await online_now(db), who),
        "sign_up": await _sign_up(db),
        "lead": said.lead,
        "messages_lead": said.messages_lead,
        "some_post": said.some_post,
        "timed_out_until": timed_out_until(who),
        "direct_messages": (await current(db)).direct_messages,
    }


def timed_out_until(who: Reader) -> datetime | None:
    """When the reader's time-out ends, while one runs (the kernel's `can_post`
    refuses them till then): the page says it in the composer's place."""
    until = getattr(who.user, "timed_out_until", None)
    return until if isinstance(until, datetime) and until > clock.now() else None


async def people(db: AsyncSession, who: Reader, slug: str, q: str | None) -> list[dict[str, Any]]:
    """The mention picker: up to 8 active accounts who may read the channel,
    whose name starts with `q` (or any word of it does), by name."""
    channel = await open_channel(db, who, slug)
    words_ = (q or "").strip()[:MAX_QUERY]
    query = select(_users.c.id, _users.c.display_name).where(
        _users.c.status == "active", _users.c.display_name.is_not(None)
    )
    if who.id is not None:
        query = query.where(_users.c.id != who.id)
    if (
        channel.read == "roles"
    ):  # those holding a role it names, or the owner's (CodeRabbit on #214)
        query = query.where(_users.c.id.in_(kernel_people.holders(*channel.read_roles, OWNER)))
    if words_:
        escaped = words_.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(
            or_(
                _users.c.display_name.ilike(f"{escaped}%", escape="\\"),
                _users.c.display_name.ilike(f"% {escaped}%", escape="\\"),
            )
        )
    # In batches, until 8 who may read the channel are found or the names run out (CodeRabbit on #214).
    chosen: list[Any] = []
    after: tuple[str, uuid.UUID] | None = None
    for _ in range(PICKER_BATCHES):
        if len(chosen) >= PICKER:
            break
        batch = query
        if after is not None:
            batch = batch.where(sa.tuple_(_users.c.display_name, _users.c.id) > after)
        rows = list(
            await db.execute(batch.order_by(_users.c.display_name, _users.c.id).limit(PICKER_LOOKS))
        )
        if not rows:
            break
        allowed = await _may_read_all(db, channel, [row.id for row in rows])
        chosen += [row for row in rows if row.id in allowed][: PICKER - len(chosen)]
        if len(rows) < PICKER_LOOKS:
            break
        after = (rows[-1].display_name, rows[-1].id)
    held = await badges(db, [row.id for row in chosen])
    paged = await pages(db, [row.id for row in chosen])
    return [
        {
            "id": str(row.id),
            "name": row.display_name,
            "badge": held.get(row.id),
            "page": paged.get(row.id),
        }
        for row in chosen
    ]


# --- the admin's channels --------------------------------------------------------------------


def admin_view(channel: Channel, count: int) -> dict[str, Any]:
    return {
        "id": str(channel.id),
        "slug": channel.slug,
        "topic": channel.topic,
        "position": channel.position,
        "read": channel.read,
        "post": channel.post,
        "read_roles": list(channel.read_roles),
        "post_roles": list(channel.post_roles),
        "slow_seconds": channel.slow_seconds,
        "announces": list(channel.announces),
        "archived": channel.archived_at is not None,
        "version": channel.version,
        "messages": count,
    }


async def admin_channels(db: AsyncSession) -> dict[str, Any]:
    """Every channel, open ones in order then the archived, with what may be announced."""
    rows = list(
        await db.scalars(
            select(Channel).order_by(
                Channel.archived_at.is_not(None), Channel.position, Channel.created_at
            )
        )
    )
    counts = {
        row[0]: int(row[1])
        for row in await db.execute(
            select(Message.channel_id, func.count())
            .where(Message.ref_type.is_(None))
            .group_by(Message.channel_id)
        )
    }
    return {
        "items": [admin_view(row, counts.get(row.id, 0)) for row in rows],
        "announceable": await announceable(db),
        "artists_only": options.given().artists_only,
    }


def _taken() -> Problem:
    return Problem(
        "community.slug_taken",
        409,
        "Another channel has that name.",
        errors={"slug": ["Another channel has that name."]},
    )


async def _apply(db: AsyncSession, channel: Channel, given: ChannelIn) -> None:
    clash = await db.scalar(
        select(Channel.id).where(Channel.slug == given.slug, Channel.id != channel.id)
    )
    if clash is not None:
        raise _taken()
    channel.slug = given.slug
    channel.topic = given.topic
    channel.read = given.read
    channel.post = given.post
    channel.read_roles = list(given.read_roles) if given.read == "roles" else []
    channel.post_roles = list(given.post_roles) if given.post == "roles" else []
    channel.slow_seconds = given.slow_seconds
    channel.announces = list(given.announces)


async def _lock_channels(db: AsyncSession) -> None:
    """One change to the channels' order at a time."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:kind, 0)"), {"kind": LOCK_CLASS})


async def _room(db: AsyncSession) -> None:
    """409 once MOST_OPEN channels are open: the order names every open one."""
    open_now = await db.scalar(
        select(func.count()).select_from(Channel).where(Channel.archived_at.is_(None))
    )
    if int(open_now or 0) >= MOST_OPEN:
        raise Problem(
            "community.too_many_channels",
            409,
            f"At most {MOST_OPEN} channels can be open: archive one first.",
        )


async def create_channel(db: AsyncSession, given: ChannelIn) -> dict[str, Any]:
    await _lock_channels(db)
    await _room(db)
    last = await db.scalar(select(func.max(Channel.position)))
    channel = Channel(id=uuid.uuid4(), position=(last + 1) if last is not None else 0)
    await _apply(db, channel, given)
    channel.created_at = clock.now()
    db.add(channel)
    await db.flush()
    await channels_changed(db)
    return admin_view(channel, 0)


async def _channel(db: AsyncSession, ident: uuid.UUID) -> Channel:
    channel = await db.get(Channel, ident, with_for_update=True)
    if channel is None:
        raise _not_found()
    return channel


async def _count(db: AsyncSession, channel: Channel) -> int:
    return int(
        await db.scalar(
            select(func.count()).where(Message.channel_id == channel.id, Message.ref_type.is_(None))
        )
        or 0
    )


async def update_channel(db: AsyncSession, ident: uuid.UUID, given: ChannelIn) -> dict[str, Any]:
    """Saves staff's change; 409 `community.channel_changed` on a `version` older
    than the channel's, with the channel as it is now (CodeRabbit on #214)."""
    channel = await _channel(db, ident)
    if given.version is None:
        raise Problem(
            "community.version_needed", 422, "Send the version of the channel you opened."
        )
    if given.version != channel.version:
        raise Problem(
            "community.channel_changed",
            409,
            "Someone saved this channel since you opened it.",
            extra={"channel": admin_view(channel, await _count(db, channel))},
        )
    await _apply(db, channel, given)
    channel.version += 1
    await db.flush()
    await channels_changed(db)
    return admin_view(channel, await _count(db, channel))


async def order_channels(db: AsyncSession, ids: Sequence[str]) -> dict[str, Any]:
    """The open channels in the order given, which names each once."""
    await _lock_channels(db)
    open_ids = set(await db.scalars(select(Channel.id).where(Channel.archived_at.is_(None))))
    wanted = [uuid.UUID(each) for each in ids]
    if set(wanted) != open_ids:
        raise Problem("community.bad_order", 422, "Send every open channel once, in its new order.")
    for position, ident in enumerate(wanted):
        await db.execute(update(Channel).where(Channel.id == ident).values(position=position))
    await db.flush()
    await channels_changed(db)
    return await admin_channels(db)


async def archive(db: AsyncSession, ident: uuid.UUID, *, archived: bool) -> dict[str, Any]:
    """Archives a channel (it leaves the page and keeps its messages), or restores
    it to the end of the order."""
    await _lock_channels(db)
    channel = await _channel(db, ident)
    if archived and channel.archived_at is None:
        channel.archived_at = clock.now()
        channel.version += 1
    elif not archived and channel.archived_at is not None:
        await _room(db)
        channel.version += 1
        last = await db.scalar(
            select(func.max(Channel.position)).where(Channel.archived_at.is_(None))
        )
        channel.archived_at = None
        channel.position = (last + 1) if last is not None else 0
    await db.flush()
    await channels_changed(db)
    return admin_view(channel, await _count(db, channel))


# --- presence ---------------------------------------------------------------------------------


async def mark_seen(db: AsyncSession, people: Iterable[uuid.UUID]) -> None:
    """The accounts' sockets were open just now. A time never moves back: a mark
    read a moment earlier and committed later (another round, another process)
    leaves the later one, so no one drops off the online list (the gate's
    flaky `test_who_is_online_goes_out_when_it_changes_and_expires`)."""
    wanted = sorted(set(people))
    if not wanted:
        return
    now = clock.now()
    statement = insert(Presence).values([{"user_id": each, "seen_at": now} for each in wanted])
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=[Presence.user_id],
            set_={"seen_at": func.greatest(Presence.seen_at, statement.excluded.seen_at)},
        )
    )


# --- export and erase ------------------------------------------------------------------------


async def pinned_by(db: AsyncSession, user_id: uuid.UUID) -> list[Message]:
    """The messages the account pinned, pinned still, oldest pin first."""
    return list(
        await db.scalars(
            select(Message)
            .where(Message.pinned_by == user_id)
            .order_by(Message.pinned_at, Message.id)
        )
    )


async def theirs(db: AsyncSession, user_id: uuid.UUID) -> list[Message]:
    return list(
        await db.scalars(
            select(Message)
            .where(Message.author_id == user_id, Message.body.is_not(None))
            .order_by(Message.created_at, Message.id)
        )
    )


async def forget(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Every message of the person's taken away as their delete does; their
    presence, slow mode's times and what they've read gone. What they pinned
    stays pinned, by no one."""
    rows = await theirs(db, user_id)
    # Thread replies first, so a channel message knows whether any reply stayed.
    for row in sorted(rows, key=lambda each: each.thread_id is None):
        if row in db:
            await remove(db, row)
    await db.execute(update(Message).where(Message.author_id == user_id).values(author_id=None))
    await db.execute(update(Message).where(Message.pinned_by == user_id).values(pinned_by=None))
    await db.execute(delete(Presence).where(Presence.user_id == user_id))
    await db.execute(delete(LastPost).where(LastPost.user_id == user_id))
    await reads.forget(db, user_id)
