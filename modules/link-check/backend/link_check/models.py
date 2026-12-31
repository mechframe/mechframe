"""link-check's tables (`dev plans/contracts/link-check.md` §4). Nothing in them is
about a person.

- `link_check_link`: each address the site's pages point at, once, and how it stands.
- `link_check_use`: each page an address is on.
- `link_check_look`: one row, when the site was last looked at and how it went.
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
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, one_row_only

#: The longest page address read. A longer one is counted as left out.
MAX_PATH = 500
#: The longest address checked, in bytes: what an index can hold.
MAX_ADDRESS = 2000


class Link(Base):
    __tablename__ = "link_check_link"
    __table_args__ = (
        CheckConstraint("state IN ('new', 'good', 'unsure', 'broken')", name="state_known"),
        Index("uq_link_check_link_address", "address", unique=True),
        Index("ix_link_check_link_due_at", "due_at", postgresql_where=text("NOT inside")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: A path on this site, decoded and with no query, or another site's whole address.
    address: Mapped[str] = mapped_column(Text)
    inside: Mapped[bool] = mapped_column(Boolean)
    #: `new` until it's been asked. `unsure` when nobody can tell from here.
    state: Mapped[str] = mapped_column(String(10), server_default=text("'new'"))
    #: What's wrong (`asking.WHY`), what it answered, and since when.
    why: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[int | None] = mapped_column(Integer)
    since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: The trouble somebody said is fine as it is: it isn't said again until it changes.
    fine_why: Mapped[str | None] = mapped_column(String(20))
    #: The trouble the last asks found, from when and how many times running: one
    #: that isn't sure to be true the first time is asked about again.
    seen_why: Mapped[str | None] = mapped_column(String(20))
    seen_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seen_times: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: When another site's address is asked next. This site's own are read at each look.
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Use(Base):
    __tablename__ = "link_check_use"
    __table_args__ = (
        CheckConstraint("kind IN ('link', 'picture', 'share')", name="kind_known"),
        Index("ix_link_check_use_path", "path"),
    )

    link_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("link_check_link.id", ondelete="CASCADE"),
        primary_key=True,
    )
    path: Mapped[str] = mapped_column(String(MAX_PATH), primary_key=True)
    #: A link, a picture among its words, or the picture it's shared with.
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)
    #: The words a link is under, or a picture's `alt`.
    says: Mapped[str] = mapped_column(Text, server_default=text("''"))
    page_title: Mapped[str] = mapped_column(Text)
    #: Whose page it is: "Blog", or the site's name for its own.
    owner_name: Mapped[str] = mapped_column(String(200))


class Look(Base):
    __tablename__ = "link_check_look"
    __table_args__ = (
        one_row_only("link_check_look"),
        CheckConstraint("failed IS NULL OR failed IN ('not_served', 'error')", name="failed_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: Asked for, begun and ended, each the newest.
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: The last one that got through the whole site, and why the newest one didn't.
    looked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed: Mapped[str | None] = mapped_column(String(10))
    #: The pages it read; those, and the other sites' addresses, past what a look takes.
    pages: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    pages_over: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    links_over: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: The job asking other sites began then, and is still at it.
    asking_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Another site last answered anything at all: with no network here, every one is silent.
    reached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
