"""snag-list's one table (`dev plans/contracts/snag-list.md` §4): each thing somebody
pointed at, what they said of it, and how it stands."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

#: What's said of one, and what's kept of its page and its spot.
MAX_WORDS = 2000
MAX_PATH = 2000
MAX_SELECTOR = 1000
MAX_TITLE = 200
MAX_SAYS = 120
MAX_THEME = 64


class Snag(Base):
    __tablename__ = "snag_list_snag"
    __table_args__ = (
        CheckConstraint("state IN ('fix', 'check', 'done')", name="state"),
        Index("ix_snag_list_snag_state", "state", "made_at", "id"),
        # An address is longer than an index takes, so its hash is what's kept in one.
        Index("ix_snag_list_snag_path", func.md5(text("path"))),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: `fix`, then `check` once somebody fixed it, then `done` once it's been looked at.
    state: Mapped[str] = mapped_column(String(8), server_default=text("'fix'"))
    #: What's wrong, as it was said.
    words: Mapped[str] = mapped_column(Text)
    #: The page, as the browser writes its address, and what followed the `?`, that mark too.
    path: Mapped[str] = mapped_column(Text)
    query: Mapped[str] = mapped_column(Text, server_default=text("''"))
    title: Mapped[str] = mapped_column(String(MAX_TITLE), server_default=text("''"))
    #: The spot: a CSS selector, or none for the whole page; what kind of thing is there,
    #: its own words, and where in it the click landed, from 0 to 1.
    selector: Mapped[str | None] = mapped_column(String(MAX_SELECTOR))
    thing: Mapped[str] = mapped_column(String(16))
    says: Mapped[str] = mapped_column(String(MAX_SAYS), server_default=text("''"))
    at_x: Mapped[float | None] = mapped_column(Float)
    at_y: Mapped[float | None] = mapped_column(Float)
    #: What it was seen on: the window, the theme that showed and the browser in words.
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    theme: Mapped[str] = mapped_column(String(MAX_THEME), server_default=text("''"))
    device: Mapped[str] = mapped_column(String(80), server_default=text("''"))
    #: Who said it; nobody once their account is erased.
    by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    #: When it last went from one state to another.
    moved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
