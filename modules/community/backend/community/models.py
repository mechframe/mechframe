"""community's tables (`dev plans/contracts/community.md` §3).

`community_channel`: a channel, by its slug, in its place on the page, with who
reads it (`everyone`, `members`, `roles` or `entitled`), who posts (`members`,
`roles` or `nobody`), its slow mode and the content types it announces. An
archived one leaves the page and keeps its messages. `version` goes up with
each change staff save, so an editor opened on an older one is refused.

`community_message`: a message, a reply (`reply_to_id`, any shown message in the
channel) or a thread reply (`thread_id`, a channel message). An announcement
names a thing by its content type and id (`ref_type`, `ref_id`) with no foreign
key, the thing being another module's row (SPEC 10), and has no words: it's
drawn per read through `kernel.refs`. A message's words are stored as typed, a
mention as `<@account id>`, and made HTML per read (`text.py`). `told_at` is
when its notices went, the first time it showed: one held, edited and then let
through still tells as a new message would. `pinned_at` is when someone pinned
it and `pinned_by` who (`dev plans/contracts/community-pins.md` §3, 0.4.0):
only a message shown in the channel's own feed is ever pinned.

`community_last_post`: when each account last posted in each channel, which
slow mode counts from; it stays when the message goes, so deleting one doesn't
end the wait.

`community_presence`: when each signed-in account's socket was last seen; online
is seen within the last 75 seconds.

`community_channel_read` (`dev plans/contracts/community-unread.md` §3, 0.3.0):
how far each account has read each channel they've opened, as when the last
message they read was first shown. What showed since is new to them.

Direct messages (`dev plans/contracts/community-dms.md` §3, 0.2.0):
`community_conversation` is one pair's, `a_id` the lower id, each side's last
read and the time of its last shown message, which orders the inbox; a side
whose account is gone is null. `community_dm` is a message in one: shown,
held for a moderator or hidden by one (its author sees those two), replying
to another there or not. `community_block`: who blocked whom, which stops DMs
both ways.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, refs

#: A channel's slug: lowercase words joined by dashes; `messages` is 0.2.0's page.
SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"
RESERVED_SLUGS = ("messages",)
MAX_SLUG = 40
MAX_TOPIC = 200
MAX_ROLE = 64
#: Who reads a channel, and who posts in it.
READS = ("everyone", "members", "roles", "entitled")
POSTS = ("members", "roles", "nobody")
#: Slow mode's longest wait, six hours, in seconds.
MAX_SLOW = 21_600
#: The most channels open at once: the order names each of them.
MOST_OPEN = 200

MAX_BODY = 2000
#: Where a message stands: shown; held for a moderator (its author sees it);
#: hidden by one (its author sees it); removed, its words gone, kept while its
#: thread hangs on it.
STATUSES = ("shown", "held", "hidden", "removed")
MAX_REASON = 16
#: The most pinned messages a channel shows.
MOST_PINS = 10


def _listed(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{each}'" for each in values)


class Channel(Base):
    __tablename__ = "community_channel"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG}'", name="slug_shape"),
        CheckConstraint(f"slug NOT IN ({_listed(RESERVED_SLUGS)})", name="slug_free"),
        CheckConstraint(f"read IN ({_listed(READS)})", name="read_known"),
        CheckConstraint(f"post IN ({_listed(POSTS)})", name="post_known"),
        CheckConstraint(f"slow_seconds BETWEEN 0 AND {MAX_SLOW}", name="slow_range"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(MAX_SLUG), unique=True)
    topic: Mapped[str | None] = mapped_column(String(MAX_TOPIC))
    position: Mapped[int] = mapped_column(Integer, index=True)
    read: Mapped[str] = mapped_column(String(8), server_default=text("'everyone'"))
    post: Mapped[str] = mapped_column(String(8), server_default=text("'members'"))
    read_roles: Mapped[list[str]] = mapped_column(
        ARRAY(String(MAX_ROLE)), server_default=text("'{}'")
    )
    post_roles: Mapped[list[str]] = mapped_column(
        ARRAY(String(MAX_ROLE)), server_default=text("'{}'")
    )
    slow_seconds: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: The content types, `<module>.<entity>`, it posts a card for when one goes live.
    announces: Mapped[list[str]] = mapped_column(
        ARRAY(String(refs.MAX_TYPE)), server_default=text("'{}'")
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(Base):
    __tablename__ = "community_message"
    __table_args__ = (
        CheckConstraint(f"length(body) <= {MAX_BODY}", name="body_short"),
        CheckConstraint(f"status IN ({_listed(STATUSES)})", name="status_known"),
        CheckConstraint("(ref_type IS NULL) = (ref_id IS NULL)", name="ref_whole"),
        CheckConstraint("ref_type IS NULL OR body IS NULL", name="ref_no_body"),
        CheckConstraint(
            "body IS NOT NULL OR status = 'removed' OR ref_type IS NOT NULL", name="body_kept"
        ),
        CheckConstraint(
            "pinned_at IS NULL OR (thread_id IS NULL AND status = 'shown')", name="pin_shown"
        ),
        UniqueConstraint(
            "channel_id", "ref_type", "ref_id", name="uq_community_message_once_per_thing"
        ),
        Index("ix_community_message_page", "channel_id", "thread_id", "created_at", "id"),
        Index("ix_community_message_author", "author_id", "channel_id", "created_at"),
        # The unread counts': a channel's own shown messages by when they first showed.
        Index(
            "ix_community_message_unread",
            "channel_id",
            text("coalesce(told_at, created_at)"),
            postgresql_where=text("thread_id IS NULL AND status = 'shown'"),
        ),
        Index(
            "ix_community_message_pinned",
            "channel_id",
            "pinned_at",
            postgresql_where=text("pinned_at IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("community_channel.id", ondelete="CASCADE")
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    body: Mapped[str | None] = mapped_column(Text)
    reply_to_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("community_message.id", ondelete="SET NULL"), index=True
    )
    thread_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("community_message.id", ondelete="CASCADE"), index=True
    )
    ref_type: Mapped[str | None] = mapped_column(String(refs.MAX_TYPE))
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(8), server_default=text("'shown'"))
    #: Why it's held: one of the kernel's filter reasons (`moderation.FILTER_REASONS`).
    reason: Mapped[str | None] = mapped_column(String(MAX_REASON))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    told_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pinned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Who pinned it; None once they've left.
    pinned_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )


#: Where a direct message stands: shown; held for a moderator; hidden by one.
DM_STATUSES = ("shown", "held", "hidden")


class Conversation(Base):
    __tablename__ = "community_conversation"
    __table_args__ = (
        CheckConstraint("a_id < b_id", name="pair_ordered"),
        UniqueConstraint("a_id", "b_id", name="uq_community_conversation_pair"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    a_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    b_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    a_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    b_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DirectMessage(Base):
    __tablename__ = "community_dm"
    __table_args__ = (
        CheckConstraint(f"length(body) <= {MAX_BODY}", name="body_short"),
        CheckConstraint(f"status IN ({_listed(DM_STATUSES)})", name="status_known"),
        Index("ix_community_dm_page", "conversation_id", "created_at", "id"),
        Index("ix_community_dm_author", "author_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("community_conversation.id", ondelete="CASCADE")
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    body: Mapped[str] = mapped_column(Text)
    reply_to_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("community_dm.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(8), server_default=text("'shown'"))
    reason: Mapped[str | None] = mapped_column(String(MAX_REASON))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: When the other could first read it: on sending, or when a moderator let it through.
    #: What a read mark is held against, so a message let through after a read is unread.
    shown_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Block(Base):
    __tablename__ = "community_block"
    __table_args__ = (CheckConstraint("blocker_id <> blocked_id", name="not_oneself"),)

    blocker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="CASCADE"), primary_key=True
    )
    blocked_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth_user.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LastPost(Base):
    __tablename__ = "community_last_post"

    channel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("community_channel.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth_user.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChannelRead(Base):
    __tablename__ = "community_channel_read"

    channel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("community_channel.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth_user.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    #: When the last message they read was first shown; a channel opened empty, when it was made.
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Presence(Base):
    __tablename__ = "community_presence"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="CASCADE"), primary_key=True
    )
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
