"""comments' settings, request bodies and answers (`dev plans/contracts/comments.md` §2).

`Settings` is the section `comments`, saved through the kernel's settings route
with no screen of its own, as reactions' is: whether guests may comment, how
many links one comment may hold, and the roles whose name shows as a badge.
Every answer is an `Answer`; ids in a body are strings, checked by the service.
"""

from __future__ import annotations

import re
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from comments.models import MAX_BODY, MAX_EMAIL, MAX_NAME
from kernel import Answer, BotProof, Id, When, email, refs

#: A role's key, as the kernel's roles have it (`kernel.auth.roles.ROLE_ID`).
ROLE = re.compile(r"[a-z][a-z0-9-]{1,63}")
MAX_BADGES = 10

#: Paragraph separators, which str.splitlines() reads as line ends.
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))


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


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    #: Guests may comment, each comment waiting for approval (the owner's Q4).
    guests: bool = True
    #: The links one comment may hold; past it, it's held as spam.
    max_links: int = Field(default=2, ge=0, le=20)
    #: The roles whose name shows beside a commenter's, as a badge.
    badges: list[str] = Field(default_factory=lambda: ["artist"], max_length=MAX_BADGES)

    @field_validator("badges")
    @classmethod
    def _roles(cls, keys: list[str]) -> list[str]:
        if any(not ROLE.fullmatch(key) for key in keys):
            raise ValueError("A badge names a role by its key, like artist.")
        if len(set(keys)) != len(keys):
            raise ValueError("Each role may be named once.")
        return keys


class NewComment(BaseModel):
    """A comment or a reply. A guest gives `name` and `email`; a member's are
    the account's. `bot` is the kit's `useBotProof()` (hook 5)."""

    model_config = ConfigDict(strict=True, extra="forbid")

    type: str = Field(min_length=3, max_length=refs.MAX_TYPE, pattern=f"^{refs.TYPE.pattern}$")
    id: str = Field(max_length=36)
    parent_id: str | None = Field(default=None, max_length=36)
    body: str = Field(max_length=MAX_BODY)
    name: str | None = Field(default=None, max_length=MAX_NAME)
    email: str | None = Field(default=None, max_length=MAX_EMAIL)
    email_replies: bool = False
    bot: BotProof | None = None

    _ids = field_validator("id")(an_id)

    @field_validator("parent_id")
    @classmethod
    def _parent(cls, value: str | None) -> str | None:
        return None if value is None else an_id(value)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str) -> str:
        # Postgres's text holds no NUL: refused here, a field's error, not at the flush.
        if chr(0) in value:
            raise ValueError("A comment can't hold a NUL character.")
        value = value.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not value:
            raise ValueError("Write your comment.")
        return value

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = one_line(value)
        if not value:
            raise ValueError("Enter your name.")
        return value

    @field_validator("email")
    @classmethod
    def _one_address(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not email.is_address(value):
            raise ValueError("Enter one email address, like name@example.com.")
        if len(value.lower()) > MAX_EMAIL:
            raise ValueError("That address is too long.")
        return value


class TokenBody(BaseModel):
    """A guest's link, confirming their address or unsubscribing it."""

    model_config = ConfigDict(strict=True, extra="forbid")

    token: str = Field(min_length=20, max_length=200)


class ThreadComment(Answer):
    """One comment as the thread draws it. A removed one has no name, words or
    badge: "This comment was removed.", its replies kept."""

    id: Id
    name: str | None
    #: The commenter's role, by its name ("Artist"), when the settings list it.
    badge: str | None
    at: When
    html: str | None
    removed: bool
    #: The comment's hearts, reactions' `love`.
    hearts: int
    replies: list[ThreadComment]


ThreadComment.model_rebuild()


class Thread(Answer):
    """A page of a thing's comments, each with all its approved replies."""

    items: list[ThreadComment]
    #: Whether people may comment now: false once the thing's comments are closed.
    open: bool
    #: Whether a guest may comment.
    guests: bool
    #: Whether the reader's comment would wait for staff: a guest's always, a
    #: member's until one of theirs has shown.
    waits: bool
    next_cursor: str | None


class Posted(Answer):
    id: Id
    #: Whether it shows now. A guest's never does: it waits, or was held.
    shown: bool


class CommentOn(Answer):
    """What a queued comment is on."""

    title: str
    path: str | None


class QueuedComment(Answer):
    id: Id
    name: str
    kind: Literal["guest", "member"]
    on: CommentOn | None
    at: When
    body: str
    #: Why it waits, or why it was held, in words.
    reason: str | None
    status: str


class Counts(Answer):
    waiting: int
    approved: int
    spam: int


class Queue(Answer):
    """A tab of Comments to approve: the waiting oldest first, the rest newest decided first."""

    items: list[QueuedComment]
    counts: Counts
    oldest_waiting_at: When | None
    next_cursor: str | None


Status = Literal["waiting", "approved", "spam"]
Sort = Literal["top", "newest"]
