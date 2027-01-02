"""site-watch's tables (`dev plans/contracts/site-watch.md` §6). Nothing in them is
about a person.

- `site_watch_site`: each site that's watched, and what the last look left to know.
- `site_watch_check`: each thing looked at on one: a page, its files, a form, the
  certificate, the domain.
- `site_watch_trouble`: each time one of them broke, and when it worked again.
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
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

MAX_ADDRESS = 300
MAX_NAME = 80
MAX_PATH = 200
MAX_LABEL = 100
#: A check's key: a page's path, or a form's own key.
MAX_KEY = 200


class Site(Base):
    __tablename__ = "site_watch_site"
    __table_args__ = (UniqueConstraint("address", name="uq_site_watch_site_address"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: Where it is, with no path: `https://example.com`.
    address: Mapped[str] = mapped_column(String(MAX_ADDRESS))
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    #: The pages opened beside the home page.
    paths: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'"))
    on: Mapped[bool] = mapped_column("is_on", Boolean, server_default=text("true"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: The first look chose its pages, or somebody did.
    picked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: A look at it is going on since then, and the last one ended. Two never overlap.
    busy_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    looked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: A person asked for one then.
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Nothing at all answered from here then, so nothing was said of it.
    unreached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Its forms and its domain were last asked about. Forms are None until it has any.
    forms_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    has_forms: Mapped[bool | None] = mapped_column(Boolean)
    domain_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: The notices about it in the day that began then.
    told_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    told_times: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class Check(Base):
    __tablename__ = "site_watch_check"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('page', 'files', 'form', 'certificate', 'domain')", name="kind_known"
        ),
        CheckConstraint(
            "state IN ('new', 'good', 'unsure', 'soon', 'broken', 'nothing')", name="state_known"
        ),
        UniqueConstraint("site_id", "kind", "key", name="uq_site_watch_check_site_id_kind_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("site_watch_site.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(12))
    key: Mapped[str] = mapped_column(String(MAX_KEY), server_default=text("''"))
    #: The page's title, the form's name, or the domain.
    label: Mapped[str] = mapped_column(String(MAX_LABEL), server_default=text("''"))
    #: `new` until it's been looked at. `unsure`: nobody can tell from here. `soon`: it
    #: works, and runs out soon. `nothing`: there's nothing to look at just now.
    state: Mapped[str] = mapped_column(String(10), server_default=text("'new'"))
    why: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[str | None] = mapped_column(String(200))
    since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    took_ms: Mapped[int | None] = mapped_column(Integer)
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: It has worked at least once, so turning the check away from now on is news.
    worked: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    #: The looks that say otherwise than `state`, running, and when the first of them was.
    doubts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    doubt_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: A page's scripts and styles as one word (`asking.mark`).
    mark: Mapped[str | None] = mapped_column(String(32))


class Trouble(Base):
    __tablename__ = "site_watch_trouble"
    __table_args__ = (
        Index("ix_site_watch_trouble_site_id_began_at", "site_id", "began_at"),
        Index(
            "uq_site_watch_trouble_open",
            "site_id",
            "kind",
            "key",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("site_watch_site.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(12))
    key: Mapped[str] = mapped_column(String(MAX_KEY), server_default=text("''"))
    #: What it was called then, and what was wrong, in words (`words.says`).
    says: Mapped[str] = mapped_column(String(400))
    why: Mapped[str] = mapped_column(String(20))
    began_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: People were told of `told_why`, and that it works again.
    told_why: Mapped[str | None] = mapped_column(String(20))
    told_over: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
