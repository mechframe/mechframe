"""review-requests' tables (`dev plans/contracts/review-requests.md` §5).

- `review_requests_request`: one customer to ask, or asked, about one piece of
  work. An address has one that's still to go at most, and another module's own
  `key` names one, so asking for the same thing twice is one request. One that
  staff removed after it was asked keeps its address and when that was, and
  nothing else of its person: the email's Stop link has to go on working, and
  nobody is asked again too soon.
- `review_requests_stopped`: the don't-ask list. It holds an address and
  nothing else about its person, and outlives their requests, so someone who
  said stop is never asked again.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

#: One address, as the kernel's mailer takes it (kernel.email.MAX_ADDRESS).
MAX_EMAIL = 254
MAX_NAME = 100
MAX_ABOUT = 120
MAX_SOURCE = 64
MAX_KEY = 100
MAX_PROBLEM = 40
MAX_MESSAGE_ID = 300

STATES = ("waiting", "held", "asked", "reviewed", "stopped", "removed")
#: Still to be asked.
TO_ASK = ("waiting", "held")
#: Asked, and in the list staff read.
ASKED = ("asked", "reviewed", "stopped")
#: Asked, and forgotten by staff but for the address and the day.
REMOVED = "removed"
WHY = ("asked", "staff", "bounced", "complained")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class ReviewRequest(Base):
    __tablename__ = "review_requests_request"
    __table_args__ = (
        CheckConstraint(_in("state", STATES), name="state_known"),
        CheckConstraint("(btrim(name) = '') = (state = 'removed')", name="named"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("(state IN ('waiting', 'held')) = (asked_at IS NULL)", name="asked_when"),
        UniqueConstraint("source", "key"),
        # One still to go an address, whoever added it.
        Index(
            "uq_review_requests_request_to_ask",
            "email_normal",
            unique=True,
            postgresql_where=text(_in("state", TO_ASK)),
        ),
        Index("ix_review_requests_request_state_due_on", "state", "due_on"),
        Index("ix_review_requests_request_email_normal", "email_normal"),
        Index("ix_review_requests_request_asked_at", "asked_at"),
        Index("ix_review_requests_request_message_id", "message_id"),
        Index("ix_review_requests_request_reminder_id", "reminder_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The saves of its fields: one more on each, sent back with the next.
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    #: The address as it was typed, trimmed: the one the mail goes to.
    email: Mapped[str] = mapped_column(String(MAX_EMAIL))
    #: The same, lowercased.
    email_normal: Mapped[str] = mapped_column(String(MAX_EMAIL))
    #: What was done for them: "Kitchen repaint". Empty when nobody said.
    about: Mapped[str] = mapped_column(String(MAX_ABOUT), default="", server_default="")
    #: The day the work was done.
    done_on: Mapped[date] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(16), default="waiting", server_default="waiting")
    #: The day it goes by itself.
    due_on: Mapped[date] = mapped_column(Date)
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: The day of its one reminder; none when there's to be none.
    remind_on: Mapped[date | None] = mapped_column(Date)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Why its last email didn't arrive: one of `kernel.email.REASONS`, or `bounced`.
    problem: Mapped[str | None] = mapped_column(String(MAX_PROBLEM))
    #: The email's id at the provider, and its reminder's: a bounce or a spam mark
    #: on either may come weeks later, and has to find whose it was.
    message_id: Mapped[str | None] = mapped_column(String(MAX_MESSAGE_ID))
    reminder_id: Mapped[str | None] = mapped_column(String(MAX_MESSAGE_ID))
    #: `staff`, or the id of the module that asked.
    source: Mapped[str] = mapped_column(String(MAX_SOURCE), default="staff", server_default="staff")
    #: That module's own name for the work, such as a booking's id.
    key: Mapped[str | None] = mapped_column(String(MAX_KEY))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Stopped(Base):
    __tablename__ = "review_requests_stopped"
    __table_args__ = (
        CheckConstraint(_in("why", WHY), name="why_known"),
        Index("ix_review_requests_stopped_since", "since"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email_normal: Mapped[str] = mapped_column(String(MAX_EMAIL), unique=True)
    #: They asked, staff put them there, the address bounced, or it was marked as spam.
    why: Mapped[str] = mapped_column(String(16))
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True))
