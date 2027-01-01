"""error-desk's table (`dev plans/contracts/error-desk.md` §5): one row an error, however
often it happens. Nothing in it is about a person."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

MAX_FILE = 400


class Fault(Base):
    __tablename__ = "error_desk_error"
    __table_args__ = (
        CheckConstraint("state IN ('open', 'fixed', 'ignored')", name="state_known"),
        CheckConstraint("saw IN ('page', 'part', 'nothing')", name="saw_known"),
        UniqueConstraint("mark", name="uq_error_desk_error_mark"),
        Index("ix_error_desk_error_state_last_at_id", "state", "last_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: What makes two the same one (`service.mark`).
    mark: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(7), server_default=text("'open'"))
    #: The worst a visitor saw of it.
    saw: Mapped[str] = mapped_column(String(7))
    #: Its name and words, the part that failed and its place, as it was last seen.
    name: Mapped[str] = mapped_column(String(80))
    message: Mapped[str] = mapped_column(String(300))
    part: Mapped[str] = mapped_column(String(120), server_default=text("''"))
    file: Mapped[str] = mapped_column(String(MAX_FILE), server_default=text("''"))
    line: Mapped[int | None] = mapped_column(Integer)
    column: Mapped[int | None] = mapped_column("at_column", Integer)
    code: Mapped[str] = mapped_column(String(200), server_default=text("''"))
    #: `file` is a source's: the site's build has source maps.
    mapped: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    #: What led there: each a file, a line and a column, and whether it's the site's own.
    frames: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    #: The pages and the browsers it happened on, each with how often, the most first.
    pages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    browsers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    times: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: The build it was last seen in, and the one it was when somebody said it's fixed.
    build: Mapped[str] = mapped_column(String(200))
    fixed_build: Mapped[str | None] = mapped_column(String(200))
    first_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: It was fixed, and was seen again in a newer build then.
    back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
