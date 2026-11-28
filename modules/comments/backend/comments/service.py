"""comments' logic (`dev plans/contracts/comments.md` §2): a thing's thread, a
new comment and who it waits for, the staff's queue and decisions, a guest's
address confirmed and unsubscribed, and what a removal leaves.

A thing is named by its content type and id, and `kernel.refs.find` says
whether it's there, live and open: comments never reads another module's rows.
A comment's hearts are reactions' `love`, read through reactions' `public.py`
(comments requires reactions, §8, 1).

**Who waits:** every guest's comment (`guest`), and anyone's first (`first`)
until one of theirs has been shown. Held text goes to Spam with its reason,
never dropped: the bot check (a guest's), the kernel's filters, too many links,
or someone whose last decided comment staff marked as spam (`spam_before`,
§8, 3). A guest is answered the same whichever happened.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import os
import re
import secrets
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol, cast

import nh3
import sqlalchemy as sa
from fastapi import Request
from reactions import public as reactions
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from comments.models import DECIDED, WAS_SHOWN, Comment, Guest
from comments.schemas import NewComment, Settings
from kernel import Problem, bot, clock, crypto, email, moderation, notifications, refs
from kernel import settings as module_settings

CONTENT_TYPE = "comments.comment"
FORM = "comments.comment"
RATE_VARIABLE = "COMMENTS_RATE_LIMIT"
DEFAULT_RATE = "5/10m"
#: Top-level comments on a page of a thread.
PAGE = 20
#: The most top-level comments a thread reads, newest first.
MAX_THREAD = 1000
#: A page of the staff's queue.
QUEUE_PAGE = 50
#: Reactions' key a comment's heart is.
HEART = "love"
#: Rejected and spam comments are kept this long, then pruned.
KEEP_DAYS = 30
#: A guest's confirmation is mailed at most this often.
ASK_AGAIN = timedelta(days=1)
CONFIRM_PAGE = "/comments/confirm"
UNSUBSCRIBE_PAGE = "/comments/unsubscribe"
#: Where a mail client's one-click unsubscribe posts (RFC 8058): under `webhooks/`,
#: as the kernel lets another site's writes through only there.
ONE_CLICK_API = "/api/comments/webhooks/unsubscribe"

#: Why a comment waits or was held, as Comments to approve says it.
REASON_WORDS = {
    "guest": "Guests always wait for approval",
    "first": "Their first comment",
    "links": "Too many links",
    "spam_before": "Marked as spam before",
}

_people = sa.table(
    "auth_user", sa.column("id"), sa.column("display_name"), sa.column("email_verified_at")
)
_user_roles = sa.table("auth_user_role", sa.column("user_id"), sa.column("role_id"))
_roles = sa.table("auth_role", sa.column("id"), sa.column("name"))

#: An http(s) link in a comment's words, up to a space or a character that
#: can't end one; a closing bracket or full stop right after it stays outside.
_LINK = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]}]", re.IGNORECASE)


class Person(Protocol):
    @property
    def id(self) -> uuid.UUID: ...

    @property
    def email_verified_at(self) -> datetime | None: ...


def rate_rule() -> str:
    """COMMENTS_RATE_LIMIT: the comments one account, or a guest's IP address, may post."""
    return (os.environ.get(RATE_VARIABLE) or "").strip() or DEFAULT_RATE


def normal(address: str) -> str:
    """An address as export and erase compare it (as `auth_user.email_normal`)."""
    return address.strip().lower()


async def current(db: AsyncSession) -> Settings:
    return cast(Settings, await module_settings.for_module(db, "comments"))


# --- the words --------------------------------------------------------------------------


def links_in(body: str) -> int:
    return len(_LINK.findall(body))


def _linked(text: str) -> str:
    """One paragraph's text escaped, its links made links, `ugc nofollow`."""
    out: list[str] = []
    at = 0
    for found in _LINK.finditer(text):
        out.append(html_lib.escape(text[at : found.start()]))
        href = html_lib.escape(found.group(0), quote=True)
        out.append(f'<a href="{href}" rel="ugc nofollow noopener">{href}</a>')
        at = found.end()
    out.append(html_lib.escape(text[at:]))
    return "<br>".join("".join(out).split("\n"))


def html_of(body: str) -> str:
    """The words as HTML: paragraphs at blank lines, line breaks kept, links
    linked; cleaned by nh3 to those three tags all the same."""
    paragraphs = [each.strip("\n") for each in re.split(r"\n\s*\n", body) if each.strip()]
    made = "".join(f"<p>{_linked(each)}</p>" for each in paragraphs)
    return nh3.clean(
        made,
        tags={"p", "br", "a"},
        attributes={"a": {"href", "rel"}},
        url_schemes={"http", "https"},
        link_rel=None,
    )


# --- the thing ----------------------------------------------------------------------------


async def _ref(db: AsyncSession, kind: str, ident: uuid.UUID) -> refs.Ref:
    """The thing, live: `comments.unknown_type` or `comments.not_found` otherwise."""
    try:
        found = await refs.find(db, kind, [ident])
    except refs.UnknownType:
        raise Problem("comments.unknown_type", 404, f"Nothing on this site is a {kind}.") from None
    ref = found.get(ident)
    if ref is None or not ref.live:
        raise Problem("comments.not_found", 404, "That isn't on the site now.")
    return ref


async def things(
    db: AsyncSession, wanted: Sequence[tuple[str, uuid.UUID]]
) -> dict[tuple[str, uuid.UUID], refs.Ref]:
    """The things among `wanted` that are there, by type and id, asked a type at a time."""
    by_type: dict[str, list[uuid.UUID]] = {}
    for kind, ident in dict.fromkeys(wanted):
        by_type.setdefault(kind, []).append(ident)
    found: dict[tuple[str, uuid.UUID], refs.Ref] = {}
    for kind, ids in by_type.items():
        for start in range(0, len(ids), refs.MAX_IDS):
            try:
                there = await refs.find(db, kind, ids[start : start + refs.MAX_IDS])
            except refs.UnknownType:
                break
            found.update({(kind, each): ref for each, ref in there.items()})
    return found


# --- who wrote it ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Author:
    name: str
    badge: str | None


async def _members(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Author]:
    """Each account's shown name ("A member" without one: never its address) and badge."""
    if not ids:
        return {}
    badges = (await current(db)).badges
    names = {
        row.id: row.display_name or "A member"
        for row in await db.execute(
            select(_people.c.id, _people.c.display_name).where(_people.c.id.in_(ids))
        )
    }
    held: dict[uuid.UUID, dict[str, str]] = {}
    if badges:
        rows = await db.execute(
            select(_user_roles.c.user_id, _roles.c.id, _roles.c.name)
            .join(_roles, _roles.c.id == _user_roles.c.role_id)
            .where(_user_roles.c.user_id.in_(ids), _roles.c.id.in_(badges))
        )
        for row in rows:
            held.setdefault(row.user_id, {})[row.id] = row.name
    found: dict[uuid.UUID, Author] = {}
    for ident, name in names.items():
        theirs = held.get(ident, {})
        badge = next((theirs[key] for key in badges if key in theirs), None)
        found[ident] = Author(name, badge)
    return found


async def authors(db: AsyncSession, rows: Sequence[Comment]) -> dict[uuid.UUID, Author]:
    """Each comment's author, by the comment's id."""
    members = await _members(db, list({row.author_id for row in rows if row.author_id}))
    found: dict[uuid.UUID, Author] = {}
    for row in rows:
        if row.author_id is not None and row.author_id in members:
            found[row.id] = members[row.author_id]
        elif row.guest_name:
            found[row.id] = Author(row.guest_name, None)
        else:
            found[row.id] = Author("A member", None)
    return found


# --- the thread -----------------------------------------------------------------------------


def _offset(cursor: str | None) -> int:
    if cursor is None:
        return 0
    if not cursor.isdigit() or len(cursor) > 5:
        raise Problem("comments.bad_cursor", 422, "That isn't a page of these comments.")
    return int(cursor)


async def thread(
    db: AsyncSession,
    kind: str,
    ident: uuid.UUID,
    sort: str,
    cursor: str | None,
    person: Person | None = None,
) -> dict[str, Any]:
    """What `GET` answers: a page of the thing's top-level comments, each with
    all its approved replies. A comment staff hid or removed shows as removed
    while an approved reply hangs on it, and not at all otherwise. Only the
    page's replies are read, and Top's hearts for the top-level comments alone
    (cubic on #175)."""
    ref = await _ref(db, kind, ident)
    start = _offset(cursor)
    reply = aliased(Comment)
    has_reply = (
        select(reply.id).where(reply.parent_id == Comment.id, reply.status == "approved").exists()
    )
    tops = list(
        await db.scalars(
            select(Comment)
            .where(
                Comment.target_type == kind,
                Comment.target_id == ident,
                Comment.parent_id.is_(None),
                sa.or_(
                    Comment.status == "approved",
                    sa.and_(Comment.status.in_(("hidden", "removed")), has_reply),
                ),
            )
            .order_by(Comment.created_at.desc(), Comment.id.desc())
            .limit(MAX_THREAD)
        )
    )
    if sort == "top":
        loved = await reactions.counts(db, CONTENT_TYPE, [each.id for each in tops], HEART)
        tops.sort(key=lambda each: (loved.get(each.id, 0), each.created_at), reverse=True)
    page = tops[start : start + PAGE]
    replies = list(
        await db.scalars(
            select(Comment)
            .where(Comment.parent_id.in_([each.id for each in page]), Comment.status == "approved")
            .order_by(Comment.created_at, Comment.id)
        )
        if page
        else []
    )
    under: dict[uuid.UUID, list[Comment]] = {}
    for each in replies:
        under.setdefault(cast(uuid.UUID, each.parent_id), []).append(each)
    shown = page + replies
    hearts = await reactions.counts(db, CONTENT_TYPE, [each.id for each in shown], HEART)
    by = await authors(db, shown)

    def drawn(row: Comment, replies_of: list[Comment]) -> dict[str, Any]:
        removed = row.status != "approved"
        author = by[row.id]
        return {
            "id": str(row.id),
            "name": None if removed else author.name,
            "badge": None if removed else author.badge,
            "at": row.created_at.isoformat(),
            "html": None if removed else row.html,
            "removed": removed,
            "hearts": 0 if removed else hearts.get(row.id, 0),
            "replies": [drawn(each, []) for each in replies_of],
        }

    settings = await current(db)
    more = start + PAGE < len(tops)
    return {
        "items": [drawn(top, under.get(top.id, [])) for top in page],
        "open": ref.open,
        "guests": settings.guests,
        "waits": person is None or not await _shown_before(db, person.id),
        "next_cursor": str(start + PAGE) if more else None,
    }


# --- a new comment ---------------------------------------------------------------------------


async def _last_decided(db: AsyncSession, who: Any) -> str | None:
    """The status of the person's last comment staff decided, or None."""
    return cast(
        str | None,
        await db.scalar(
            select(Comment.status)
            .where(who, Comment.status.in_(DECIDED), Comment.decided_at.is_not(None))
            .order_by(Comment.decided_at.desc())
            .limit(1)
        ),
    )


async def _shown_before(db: AsyncSession, author_id: uuid.UUID) -> bool:
    found = await db.scalar(
        select(Comment.id)
        .where(Comment.author_id == author_id, Comment.status.in_(WAS_SHOWN))
        .limit(1)
    )
    return found is not None


async def _guest(db: AsyncSession, address: str) -> Guest:
    """The guest row for `address`, made once (two at once make one)."""
    await db.execute(
        insert(Guest)
        .values(id=uuid.uuid4(), email=address, email_normal=normal(address))
        .on_conflict_do_nothing(index_elements=[Guest.email_normal])
    )
    return cast(Guest, await db.scalar(select(Guest).where(Guest.email_normal == normal(address))))


async def _parent(
    db: AsyncSession, kind: str, ident: uuid.UUID, parent_id: uuid.UUID | None
) -> uuid.UUID | None:
    """The top-level comment a reply goes under: a reply to a reply answers its
    top-level one (§8, 2). `comments.bad_parent` for another thing's, or one not shown."""
    if parent_id is None:
        return None
    row = await db.get(Comment, parent_id)
    if row is None or row.target_type != kind or row.target_id != ident or row.status != "approved":
        raise Problem("comments.bad_parent", 422, "That comment can't be replied to.")
    if row.parent_id is None:
        return row.id
    top = await db.get(Comment, row.parent_id)
    if top is None or top.status not in WAS_SHOWN:
        raise Problem("comments.bad_parent", 422, "That comment can't be replied to.")
    return top.id


async def post(
    db: AsyncSession, request: Request, body: NewComment, person: Person | None
) -> dict[str, Any]:
    """A comment or reply stored: shown now, waiting for staff, or held as spam."""
    settings = await current(db)
    kind, ident = body.type, uuid.UUID(body.id)
    if kind == CONTENT_TYPE:
        # A comment takes replies, never comments of its own (cubic on #175).
        raise Problem("comments.unknown_type", 404, "Reply to a comment instead.")
    if person is not None and person.email_verified_at is None:
        raise Problem("comments.email_unverified", 403, "Verify your email address first.")
    if person is None and not settings.guests:
        raise Problem("comments.guests_off", 403, "Sign in to comment.")
    if person is None and (body.name is None or body.email is None):
        raise Problem("comments.guest_details", 422, "Enter your name and email address.")
    ref = await _ref(db, kind, ident)
    if not ref.open:
        raise Problem("comments.closed", 409, "Comments are closed.")
    parent = await _parent(db, kind, ident, uuid.UUID(body.parent_id) if body.parent_id else None)

    held: str | None = None
    guest: Guest | None = None
    if person is None:
        # The bot check first, before anything is stored (hook 5).
        found = await bot.verify(request, body.bot, form=FORM, db=db)
        if isinstance(found, bot.Held):
            held = f"bot:{found.reason}"[:40]
        guest = await _guest(db, cast(str, body.email))
    if held is None:
        screen = await moderation.screen(db, body.body)
        if screen.hold:
            held = f"filter:{screen.reasons[0]}"[:40]
    if held is None and links_in(body.body) > settings.max_links:
        held = "links"
    who = (
        Comment.author_id == person.id
        if person is not None
        else Comment.guest_id == cast(Guest, guest).id
    )
    if held is None and await _last_decided(db, who) == "spam":
        held = "spam_before"

    if held is not None:
        status, reason = "spam", held
    elif guest is not None:
        status, reason = "waiting", "guest"
    elif person is not None and not await _shown_before(db, person.id):
        status, reason = "waiting", "first"
    else:
        status, reason = "approved", None
    row = Comment(
        id=uuid.uuid4(),
        target_type=kind,
        target_id=ident,
        parent_id=parent,
        author_id=person.id if person is not None else None,
        guest_id=guest.id if guest is not None else None,
        guest_name=body.name if guest is not None else None,
        body=body.body,
        html=html_of(body.body),
        status=status,
        reason=reason,
        email_replies=body.email_replies,
        created_at=clock.now(),
    )
    db.add(row)
    await db.flush()
    if status == "approved":
        await _shown(db, row, ref)
    return {"id": str(row.id), "shown": status == "approved"}


# --- once a comment shows ---------------------------------------------------------------------


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _link(path: str, token: str) -> str:
    return f"{email.site_url()}{path}?token={token}"


async def _shown(db: AsyncSession, row: Comment, ref: refs.Ref | None = None) -> None:
    """What follows a comment showing: its parent's author told of the reply,
    and a guest who asked for replies by mail asked to confirm their address."""
    if ref is None:
        found = await things(db, [(row.target_type, row.target_id)])
        ref = found.get((row.target_type, row.target_id))
    if ref is None or ref.path is None:
        return
    where = f"{ref.path}#comment-{row.id}"
    if row.guest_id is not None and row.email_replies:
        await _ask_to_confirm(db, row.guest_id)
    if row.parent_id is None:
        return
    parent = await db.get(Comment, row.parent_id)
    if parent is None or parent.status != "approved" or not parent.email_replies:
        return
    replier = (await authors(db, [row]))[row.id].name
    context = {"name": replier, "title": ref.title}
    if parent.author_id is not None:
        if parent.author_id != row.author_id:
            await notifications.notify(db, parent.author_id, "comments.reply", context, link=where)
        return
    if parent.guest_id is None or parent.guest_id == row.guest_id:
        return
    guest = await db.get(Guest, parent.guest_id)
    if guest is None or guest.confirmed_at is None or guest.token_sealed is None:
        return
    token = crypto.open(guest.token_sealed)
    unsubscribe = _link(UNSUBSCRIBE_PAGE, token)
    # RFC 8058's one click posts to the API itself, never the page (Codex and cubic on #175).
    one_click = _link(ONE_CLICK_API, token)
    rendered = email.render(
        "comments.guest_reply",
        {**context, "link": email.site_url() + where, "unsubscribe": unsubscribe},
    )
    await email.queue_message(
        db,
        guest.email,
        rendered.subject,
        rendered.text,
        rendered.html,
        headers={
            "List-Unsubscribe": f"<{one_click}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    )


async def _ask_to_confirm(db: AsyncSession, guest_id: uuid.UUID) -> None:
    """Mails the guest a link confirming their address for replies, unless
    it's confirmed or was asked within a day: a new token each time."""
    guest = await db.get(Guest, guest_id, with_for_update=True)
    now = clock.now()
    if guest is None or guest.confirmed_at is not None:
        return
    if guest.asked_at is not None and now - guest.asked_at < ASK_AGAIN:
        return
    token = secrets.token_urlsafe(32)
    guest.token_hash, guest.token_sealed, guest.asked_at = _hash(token), crypto.seal(token), now
    rendered = email.render("comments.guest_confirm", {"link": _link(CONFIRM_PAGE, token)})
    await email.queue_message(db, guest.email, rendered.subject, rendered.text, rendered.html)


async def _by_token(db: AsyncSession, token: str) -> Guest:
    guest = await db.scalar(select(Guest).where(Guest.token_hash == _hash(token)).with_for_update())
    if guest is None:
        raise Problem("comments.bad_token", 404, "That link doesn't work any more.")
    return guest


async def confirm_guest(db: AsyncSession, token: str) -> None:
    guest = await _by_token(db, token)
    if guest.confirmed_at is None:
        guest.confirmed_at = clock.now()


async def unsubscribe(db: AsyncSession, token: str) -> None:
    """No more replies mailed to the guest, on any of their comments."""
    guest = await _by_token(db, token)
    await db.execute(
        update(Comment).where(Comment.guest_id == guest.id).values(email_replies=False)
    )


# --- the staff's queue ---------------------------------------------------------------------


def reason_words(reason: str | None) -> str | None:
    if reason is None:
        return None
    if reason in REASON_WORDS:
        return REASON_WORDS[reason]
    source, _, why = reason.partition(":")
    if source == "bot":
        return f"Held by the bot check ({why.replace('_', ' ')})"
    if source == "filter":
        return f"Held by the word and link filters ({why})"
    return reason


async def _counts(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(
        select(Comment.status, func.count())
        .where(Comment.status.in_(("waiting", "approved", "spam")))
        .group_by(Comment.status)
    )
    found = {status: int(n) for status, n in rows}
    return {key: found.get(key, 0) for key in ("waiting", "approved", "spam")}


async def queued(db: AsyncSession, rows: Sequence[Comment]) -> list[dict[str, Any]]:
    """Each row as Comments to approve draws it."""
    by = await authors(db, rows)
    found = await things(db, [(row.target_type, row.target_id) for row in rows])
    out: list[dict[str, Any]] = []
    for row in rows:
        ref = found.get((row.target_type, row.target_id))
        out.append(
            {
                "id": str(row.id),
                "name": by[row.id].name,
                "kind": "guest" if row.author_id is None else "member",
                "on": {"title": ref.title, "path": ref.path} if ref is not None else None,
                "at": row.created_at.isoformat(),
                "body": row.body,
                "reason": reason_words(row.reason),
                "status": row.status,
            }
        )
    return out


async def queue(db: AsyncSession, status: str, cursor: str | None) -> dict[str, Any]:
    """A tab of Comments to approve, a page at a time."""
    start = _offset(cursor)
    order = (
        (Comment.created_at, Comment.id)
        if status == "waiting"
        else (Comment.decided_at.desc().nulls_last(), Comment.created_at.desc(), Comment.id)
    )
    rows = list(
        await db.scalars(
            select(Comment)
            .where(Comment.status == status)
            .order_by(*order)
            .offset(start)
            .limit(QUEUE_PAGE + 1)
        )
    )
    oldest = await db.scalar(
        select(func.min(Comment.created_at)).where(Comment.status == "waiting")
    )
    return {
        "items": await queued(db, rows[:QUEUE_PAGE]),
        "counts": await _counts(db),
        "oldest_waiting_at": oldest.isoformat() if oldest is not None else None,
        "next_cursor": str(start + QUEUE_PAGE) if len(rows) > QUEUE_PAGE else None,
    }


async def decide(db: AsyncSession, ident: uuid.UUID, verdict: str) -> dict[str, Any]:
    """Approve, reject or spam a waiting comment: `comments.decided` for one
    already decided, so two moderators at once can't both act on it."""
    row = await db.get(Comment, ident, with_for_update=True)
    if row is None:
        raise Problem("comments.not_found", 404, "That comment isn't here.")
    # Waiting ones take any verdict; one held as spam may still be approved, the way
    # out of the spam memory (cubic on #175).
    if row.status != "waiting" and not (row.status == "spam" and verdict == "approve"):
        raise Problem("comments.decided", 409, "Someone has already handled that comment.")
    row.status = {"approve": "approved", "reject": "rejected", "spam": "spam"}[verdict]
    row.decided_at = clock.now()
    await db.flush()
    if row.status == "approved":
        await _shown(db, row)
    return (await queued(db, [row]))[0]


async def waiting(db: AsyncSession) -> tuple[int, datetime | None]:
    """How many comments wait, and since when the oldest has."""
    n, oldest = (
        await db.execute(
            select(func.count(), func.min(Comment.created_at)).where(Comment.status == "waiting")
        )
    ).one()
    return int(n), oldest


# --- removal -------------------------------------------------------------------------------


async def _has_replies(db: AsyncSession, ident: uuid.UUID) -> bool:
    found = await db.scalar(
        select(Comment.id).where(Comment.parent_id == ident, Comment.status == "approved").limit(1)
    )
    return found is not None


async def remove(db: AsyncSession, row: Comment, *, keep_words: bool) -> None:
    """Takes a comment away: while approved replies hang on it, it stays as
    "This comment was removed." (`hidden` keeping its words, `removed` not);
    otherwise its row goes, any reply waiting under it with it."""
    if row.parent_id is None and await _has_replies(db, row.id):
        row.status = "hidden" if keep_words else "removed"
        if not keep_words:
            row.body, row.html = "", ""
        return
    await db.delete(row)


async def prune(db: AsyncSession) -> int:
    """Rejected and spam comments kept past KEEP_DAYS deleted, and guests left
    with no comment: how many comments."""
    before = clock.now() - timedelta(days=KEEP_DAYS)
    result = await db.execute(
        delete(Comment).where(
            Comment.status.in_(("rejected", "spam")),
            func.coalesce(Comment.decided_at, Comment.created_at) < before,
        )
    )
    await db.execute(
        delete(Guest).where(~select(Comment.id).where(Comment.guest_id == Guest.id).exists())
    )
    return cast(Any, result).rowcount or 0


def as_mapping(row: Comment) -> Mapping[str, Any]:
    """A comment as export lists it."""
    return {
        "thing": f"{row.target_type} {row.target_id}",
        "reply_to": str(row.parent_id) if row.parent_id else None,
        "words": row.body,
        "status": row.status,
        "written_at": row.created_at.isoformat(),
    }
