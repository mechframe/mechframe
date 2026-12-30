"""mail-log's tables (`dev plans/contracts/mail-log.md` §3).

- `mail_log_mail`: one email to one person. Its id is the kernel's for the
  message, so one that staff try again stays the same row. A row goes after
  `keep_days`, and at once when the person's account is erased.
- `mail_log_day`: how many of each kind ended how on a day (UTC), counted as
  their rows go. It holds nobody's address, and stays 13 months.

**Neither has a column for what an email said:** no subject, no words, no link
or code, and none for the provider's own error text, which can quote them.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, email

#: Every standing, in the order the page's filter lists them.
STATES = (
    "waiting",
    "sent",
    "delivered",
    "bounced",
    "complained",
    "failed",
    "skipped",
    "unset",
)
_KNOWN = "state IN ({})".format(", ".join(f"'{state}'" for state in STATES))
#: A key of `email.REASONS`, of a module's `EMAIL_SKIPS`, or of `words.OWN`.
MAX_REASON = 64


class Mail(Base):
    __tablename__ = "mail_log_mail"
    __table_args__ = (
        CheckConstraint(_KNOWN, name="state_known"),
        Index("ix_mail_log_mail_asked_at", "asked_at", "id"),
        Index("ix_mail_log_mail_address", "address_normal", "asked_at"),
        Index(
            "ix_mail_log_mail_message_id",
            "message_id",
            postgresql_where=text("message_id IS NOT NULL"),
        ),
        Index("ix_mail_log_mail_waiting", "asked_at", postgresql_where=text("state = 'waiting'")),
        Index(
            "ix_mail_log_mail_ended_at", "ended_at", postgresql_where=text("ended_at IS NOT NULL")
        ),
        Index("ix_mail_log_mail_bounced", "outcome_at", postgresql_where=text("state = 'bounced'")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    #: `<module>.<name>`, as its template is named; `other` when nobody said.
    kind: Mapped[str] = mapped_column(String(email.MAX_KIND))
    #: As it was asked for. None in the one mail about an account that's gone.
    address: Mapped[str | None] = mapped_column(String(email.MAX_ADDRESS))
    #: The same, as addresses are compared.
    address_normal: Mapped[str | None] = mapped_column(String(email.MAX_ADDRESS))
    state: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str | None] = mapped_column(String(MAX_REASON))
    tries: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: Its id at the provider, which a bounce report names it by.
    message_id: Mapped[str | None] = mapped_column(String(email.MAX_MESSAGE_ID))
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: When the mail server took it, or it failed for good. None for one never tried.
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: When the provider said more: delivered, came back, marked as spam.
    outcome_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Day(Base):
    __tablename__ = "mail_log_day"
    __table_args__ = (
        PrimaryKeyConstraint("day", "kind", "state"),
        CheckConstraint(_KNOWN, name="state_known"),
        CheckConstraint("count > 0", name="count_positive"),
    )

    #: The day it was asked for, UTC.
    day: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(email.MAX_KIND))
    state: Mapped[str] = mapped_column(String(10))
    count: Mapped[int] = mapped_column(Integer)
