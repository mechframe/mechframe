"""comments' tables (`dev plans/contracts/comments.md` §3).

`comments_comment`: one comment or reply under a thing, named by its content
type and id with no foreign key, the thing being another module's row (SPEC
10). A reply's `parent_id` is a top-level comment of the same thing: replies go
one level (§8, 2). Its author is an account (`author_id`) or a guest
(`guest_id`, with the name they typed), never both; either may go, the row
kept for the replies that hang on it.

`comments_guest`: a guest's address, once, and whether they've confirmed it
for replies by mail (§8, 4). Its token, stored hashed and sealed as campaigns'
is, confirms the address and then unsubscribes it.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, refs

#: Where a comment stands: waiting for staff, shown, not published, spam, or,
#: once shown, hidden or removed by moderation or an erase.
STATUSES = ("waiting", "approved", "rejected", "spam", "hidden", "removed")
#: The statuses of a comment that was shown: it counts as a member's approved
#: one, and draws "This comment was removed." while replies hang on it.
WAS_SHOWN = ("approved", "hidden", "removed")
#: The statuses staff decided.
DECIDED = ("approved", "rejected", "spam")

MAX_BODY = 2000
MAX_NAME = 80
MAX_EMAIL = 254
MAX_REASON = 40


class Guest(Base):
    __tablename__ = "comments_guest"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(MAX_EMAIL))
    #: As export and erase compare it, lowercased (as `auth_user.email_normal`).
    email_normal: Mapped[str] = mapped_column(String(MAX_EMAIL), unique=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: The live link's token, SHA-256, and sealed so a reply's mail can carry it.
    token_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    token_sealed: Mapped[str | None] = mapped_column(Text)
    #: When the confirmation was last mailed: at most once a day.
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Comment(Base):
    __tablename__ = "comments_comment"
    __table_args__ = (
        CheckConstraint(f"target_type ~ '^{refs.TYPE.pattern}$'", name="target_type_known"),
        CheckConstraint(
            "status IN (" + ", ".join(f"'{each}'" for each in STATUSES) + ")",
            name="status_known",
        ),
        CheckConstraint(f"length(body) <= {MAX_BODY}", name="body_short"),
        CheckConstraint("author_id IS NULL OR guest_id IS NULL", name="one_author"),
        Index("ix_comments_comment_thing", "target_type", "target_id", "status", "created_at"),
        Index("ix_comments_comment_queue", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The thing, as `<module>.<entity>` and its id: no foreign key, it's another module's row.
    target_type: Mapped[str] = mapped_column(String(refs.MAX_TYPE))
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("comments_comment.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    guest_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("comments_guest.id", ondelete="SET NULL"), index=True
    )
    guest_name: Mapped[str | None] = mapped_column(String(MAX_NAME))
    body: Mapped[str] = mapped_column(Text)
    #: The words as HTML, made on the server (`service.html_of`).
    html: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12))
    #: Why it waits, or why it was held: `guest`, `first`, `bot:<why>`,
    #: `filter:<why>`, `links` or `spam_before`.
    reason: Mapped[str | None] = mapped_column(String(MAX_REASON))
    email_replies: Mapped[bool] = mapped_column(Boolean, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
