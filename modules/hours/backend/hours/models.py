"""hours' one table (`dev plans/contracts/hours.md` §4). Nothing in it is about a person."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base


class Day(Base):
    """A day, or a run of them, that isn't like the week."""

    __tablename__ = "hours_day"
    __table_args__ = (
        CheckConstraint("last_on >= first_on", name="run"),
        CheckConstraint("kind IN ('closed', 'hours', 'usual')", name="kind"),
        # One answer for the same days, and one switch a day.
        Index("uq_hours_day_run", "first_on", "last_on", "switch", unique=True),
        Index("ix_hours_day_last_on", "last_on"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    first_on: Mapped[date] = mapped_column(Date)
    last_on: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(10))
    #: `[["09:00", "12:00"], …]`, for `kind` "hours".
    hours: Mapped[list[list[str]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    name: Mapped[str] = mapped_column(String(80), server_default=text("''"))
    note: Mapped[str] = mapped_column(String(200), server_default=text("''"))
    #: "Closed today", pressed that day.
    switch: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
