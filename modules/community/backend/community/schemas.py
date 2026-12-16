"""community's settings, request bodies and answers (`dev plans/contracts/community.md` §2).

`Settings` is the section `community`, saved through the kernel's settings route
(`kernel.settings.manage`); the Channels screen saves it. Every answer is an
`Answer`; ids in a body are strings, checked here as UUIDs.
"""

from __future__ import annotations

import re
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from community.models import (
    MAX_BODY,
    MAX_SLOW,
    MAX_SLUG,
    MAX_TOPIC,
    MOST_OPEN,
    RESERVED_SLUGS,
    SLUG,
)
from community.text import MENTION
from kernel import Answer, Id, When, refs

#: A role's key, as the kernel's roles have it.
ROLE = re.compile(r"[a-z][a-z0-9-]{1,63}")
MAX_BADGES = 10
MAX_ROLES = 20
MAX_ANNOUNCES = 20
MAX_BADGE_WORDS = 40

#: Paragraph separators, which str.splitlines() reads as line ends.
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))

Read = Literal["everyone", "members", "roles", "entitled"]
Post = Literal["members", "roles", "nobody"]


def one_line(value: str) -> str:
    """`value` on one line, stripped: a control character or a line break is refused."""
    if any(ord(each) < 32 or ord(each) == 127 or each in _BREAKS for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


def an_id(value: str) -> str:
    """`value` as a canonical UUID; ValueError for anything else."""
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise ValueError("That isn't an id.") from None


def _roles(keys: list[str]) -> list[str]:
    if any(not ROLE.fullmatch(key) for key in keys):
        raise ValueError("A role is named by its key, like artist.")
    if len(set(keys)) != len(keys):
        raise ValueError("Each role may be named once.")
    return keys


def _words(value: str) -> str:
    # Postgres's text holds no NUL: refused here, a field's error, not at the flush.
    if chr(0) in value:
        raise ValueError("A message can't hold a NUL character.")
    value = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not value:
        raise ValueError("Write your message.")
    if len(value) > MAX_BODY:
        raise ValueError(f"A message is at most {MAX_BODY:,} characters.")
    return value


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    #: Hold a link from an account younger than `new_member_days` (the owner's 7, 2026-11-18).
    hold_new_member_links: bool = True
    new_member_days: int = Field(default=7, ge=1, le=90)
    #: Hold the same words as one of the author's last 3 there within 10 minutes.
    hold_repeats: bool = True
    #: The roles whose name shows beside a member's; their holders are the Artists.
    badges: list[str] = Field(default_factory=lambda: ["artist"], max_length=MAX_BADGES)
    #: The badge of a member who holds none of them.
    member_badge: str = Field(default="Fan", min_length=1, max_length=MAX_BADGE_WORDS)
    #: Members can message each other (0.2.0); off, the DM routes answer 404, conversations kept.
    direct_messages: bool = True

    _badges = field_validator("badges")(_roles)

    @field_validator("member_badge")
    @classmethod
    def _badge(cls, value: str) -> str:
        value = one_line(value)
        if not value:
            raise ValueError("Name the badge, like Fan.")
        return value


# --- what people send ------------------------------------------------------------------------


class NewMessage(BaseModel):
    """A message: in the channel, or in a thread (`thread`, a channel message's id),
    and replying to one (`reply_to`) or not. A mention is `<@account id>`."""

    model_config = ConfigDict(strict=True, extra="forbid")

    body: str = Field(max_length=MAX_BODY * 2)
    reply_to: str | None = Field(default=None, max_length=36)
    thread: str | None = Field(default=None, max_length=36)

    _body = field_validator("body")(_words)

    @field_validator("reply_to", "thread")
    @classmethod
    def _ids(cls, value: str | None) -> str | None:
        return None if value is None else an_id(value)


def _no_mentions(value: str) -> str:
    value = _words(value)
    if MENTION.search(value):
        raise ValueError("A direct message can't mention anyone.")
    return value


class NewDm(BaseModel):
    """A direct message, replying to one in the conversation (`reply_to`) or not."""

    model_config = ConfigDict(strict=True, extra="forbid")

    body: str = Field(max_length=MAX_BODY * 2)
    reply_to: str | None = Field(default=None, max_length=36)

    _body = field_validator("body")(_no_mentions)

    @field_validator("reply_to")
    @classmethod
    def _id(cls, value: str | None) -> str | None:
        return None if value is None else an_id(value)


class DmEdit(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    body: str = Field(max_length=MAX_BODY * 2)

    _body = field_validator("body")(_no_mentions)


class StartDm(BaseModel):
    """Whom to message: the account's id."""

    model_config = ConfigDict(strict=True, extra="forbid")

    to: str = Field(max_length=36)

    @field_validator("to")
    @classmethod
    def _to(cls, value: str) -> str:
        return an_id(value)


class ReadTo(BaseModel):
    """How far the reader has read a channel: its newest message on their page, or
    null when they opened it with nothing in it."""

    model_config = ConfigDict(strict=True, extra="forbid")

    message: str | None = Field(max_length=36)

    @field_validator("message")
    @classmethod
    def _message(cls, value: str | None) -> str | None:
        return None if value is None else an_id(value)


class Edit(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    body: str = Field(max_length=MAX_BODY * 2)

    _body = field_validator("body")(_words)


class ChannelIn(BaseModel):
    """A channel as staff make or change it on the admin's Channels screen."""

    model_config = ConfigDict(strict=True, extra="forbid")

    slug: str = Field(min_length=1, max_length=MAX_SLUG)
    topic: str | None = Field(default=None, max_length=MAX_TOPIC)
    read: Read = "everyone"
    post: Post = "members"
    read_roles: list[str] = Field(default_factory=list, max_length=MAX_ROLES)
    post_roles: list[str] = Field(default_factory=list, max_length=MAX_ROLES)
    slow_seconds: int = Field(default=0, ge=0, le=MAX_SLOW)
    announces: list[str] = Field(default_factory=list, max_length=MAX_ANNOUNCES)
    #: The version the editor opened, on a change: a newer one saved since is refused.
    version: int | None = Field(default=None, ge=1)

    _read_roles = field_validator("read_roles")(_roles)
    _post_roles = field_validator("post_roles")(_roles)

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str) -> str:
        if not re.fullmatch(SLUG, value):
            raise ValueError(
                "Lowercase letters and digits, words joined by dashes, like new-music."
            )
        if value in RESERVED_SLUGS:
            raise ValueError(f"{value} is kept for the site's own page.")
        return value

    @field_validator("topic")
    @classmethod
    def _topic(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return one_line(value) or None

    @field_validator("announces")
    @classmethod
    def _types(cls, value: list[str]) -> list[str]:
        if any(len(each) > refs.MAX_TYPE or not refs.TYPE.fullmatch(each) for each in value):
            raise ValueError("A content type is <module>.<entity>, like blog.post.")
        if len(set(value)) != len(value):
            raise ValueError("Each content type may be named once.")
        return value


class ChannelOrder(BaseModel):
    """Every open channel's id, in its new order."""

    model_config = ConfigDict(strict=True, extra="forbid")

    ids: list[str] = Field(min_length=1, max_length=MOST_OPEN)

    @field_validator("ids")
    @classmethod
    def _ids(cls, value: list[str]) -> list[str]:
        made = [an_id(each) for each in value]
        if len(set(made)) != len(made):
            raise ValueError("Each channel comes once.")
        return made


# --- what community answers ------------------------------------------------------------------


class Author(Answer):
    #: None for what posts by itself: an announcement's author is the site, badge "Automatic".
    id: Id | None
    name: str
    #: The role's name that shows beside theirs ("Artist"), or the member badge ("Fan").
    badge: str | None
    #: The page the site shows for them, such as roster's (hook 11, decision 0090); None without one.
    page: str | None


class ReplyTo(Answer):
    id: Id
    #: Who wrote the message replied to; None once it's deleted or theirs is gone.
    name: str | None


class ThreadInfo(Answer):
    count: int
    last_at: When


class Card(Answer):
    """An announcement: what went live, drawn through `kernel.refs` per read."""

    heading: str
    title: str
    line: str
    image: str | None
    path: str | None


class MessageView(Answer):
    """A message as one reader sees it. A deleted thread root has no author, words
    or card: "This message was deleted.", its thread kept."""

    id: Id
    at: When
    edited: bool
    author: Author | None
    html: str | None
    #: The reader's own words as stored, mentions as `<@id>`, for editing; None on anyone else's.
    source: str | None
    reply_to: ReplyTo | None
    #: A channel message's thread, once it has one.
    thread: ThreadInfo | None
    #: The channel message a thread reply is in; None in the channel.
    thread_id: Id | None
    card: Card | None
    #: Each account the words mention that's still there, once, in the order first
    #: mentioned: a mention opens their card (DM2). Empty in a direct message.
    mentions: list[Author]
    #: Whether the reader wrote it.
    mine: bool
    #: Held for a moderator: only its author sees it, marked.
    held: bool
    #: Pinned in its channel; never in a direct message.
    pinned: bool


class NewFrom(Answer):
    """The first message new to the reader, and when it was posted: its place in
    the feed, which stays known when it's on an older page, or once it's gone."""

    id: Id
    at: When


class Messages(Answer):
    """A page of a channel, oldest first; `before` reads the page older than it:
    a place in the channel, so it reads though the message it came from went."""

    items: list[MessageView]
    before: str | None
    #: Where the reader's unread messages start, on a channel's newest page: the "New" line goes
    #: over it. None with nothing new, for a visitor, and in a channel they never opened.
    new_from: NewFrom | None = None


class PinView(Answer):
    """A pinned message, when it was pinned and who by."""

    message: MessageView
    pinned_at: When
    #: Their name now; None once they've left.
    by: str | None


class Pins(Answer):
    """A channel's pinned messages, the newest pin first."""

    items: list[PinView]


class ThreadView(Answer):
    root: MessageView
    items: list[MessageView]
    #: The channel it's in, by slug: a page shows a thread only under its own channel.
    channel: str


class Offer(Answer):
    """How to get in to a channel for a paid plan's members (hook 9)."""

    module: str
    label: str
    link: str


class ChannelCard(Answer):
    id: Id
    slug: str
    topic: str | None
    announces: list[str]
    #: Whether the reader may open it; locked otherwise.
    can_read: bool
    #: Whether its scope lets the reader post: their address and a time-out are theirs.
    can_post: bool
    #: Who posts there: members, roles or nobody, so a visitor is asked to join only where members post.
    post: str
    offers: list[Offer]
    slow_seconds: int
    #: Seconds before the reader may post again there.
    wait_seconds: int
    #: How many messages are new to the reader, up to 100: more than 99. None where nothing is
    #: counted: for a visitor, in a channel they can't open, and in one they never opened.
    unread: int | None
    #: How many pinned messages the reader would find there; 0 in a channel they can't open.
    pins: int
    #: Whether the reader may pin and unpin there now.
    can_pin: bool


class Online(Answer):
    #: Who, for a signed-in reader alone (the first 50 by name); empty for a visitor.
    people: list[Author]
    count: int


class Community(Answer):
    channels: list[ChannelCard]
    artists: list[Author]
    fans: int
    online: Online
    #: The kernel's sign-up mode: open, invite or closed.
    sign_up: str
    #: The line under the page's heading, community's own or the site's (`options.py`).
    lead: str
    #: The same, under the Messages page's.
    messages_lead: str
    #: The line under a channel only some roles post in, for a reader who can't.
    some_post: str
    #: When the reader's time-out ends, while one runs; None otherwise.
    timed_out_until: When | None
    #: Whether members can message each other (the switch): the Messages button and the cards.
    direct_messages: bool


class Mentionable(Answer):
    """The mention picker: up to 8 who may read the channel, by name."""

    items: list[Author]


class Ticket(Answer):
    """A ticket for the live socket: `WEBSOCKET /api/community/live?ticket=`."""

    ticket: str
    expires_in: int


class AdminChannel(Answer):
    id: Id
    slug: str
    topic: str | None
    position: int
    read: str
    post: str
    read_roles: list[str]
    post_roles: list[str]
    slow_seconds: int
    announces: list[str]
    archived: bool
    messages: int
    version: int


class Announceable(Answer):
    type: str
    label: str


class AdminChannels(Answer):
    items: list[AdminChannel]
    announceable: list[Announceable]
    #: Who posts in a channel only the artist role does, in the site's words; None names the role.
    artists_only: str | None


# --- direct messages (0.2.0) -----------------------------------------------------------------


class Other(Answer):
    """The other side of a conversation."""

    id: Id
    name: str
    badge: str | None
    page: str | None
    #: Seen by a socket within the last 75 seconds; never across a block, either side's (CM28).
    online: bool


class Last(Answer):
    """A conversation's newest message the reader sees."""

    at: When
    #: Its first words, on one line.
    excerpt: str
    mine: bool


class ConversationCard(Answer):
    model_config = ConfigDict(extra="forbid", serialize_by_alias=True, validate_by_name=True)

    id: Id
    #: None once the other's account is gone: "A former member".
    with_: Other | None = Field(alias="with")
    last: Last | None
    #: Something from the other the reader hasn't read.
    unread: bool
    #: No one may write: a block either way, or the other's account gone or not active.
    blocked: bool


class Inbox(Answer):
    """The reader's conversations, newest first, 30 a page."""

    items: list[ConversationCard]
    next_cursor: str | None


class Unread(Answer):
    """Whether any conversation has something new, for the Messages button's mark."""

    unread: bool


class Blocked(Answer):
    """Someone the reader blocked."""

    id: Id
    name: str


class BlockedPeople(Answer):
    """Whom the reader blocked, by name."""

    items: list[Blocked]
