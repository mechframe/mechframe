"""download-codes' tables (contract §5).

- `download_codes_batch`: codes made together: what they're for, the files, how many times
  each person may download, the last day, and whether they were stopped.
- `download_codes_code`: one code: its hash, to look it up by, the code itself sealed, so
  staff can print it again, how many may open it and how many have.
- `download_codes_claim`: one opening. The files it gives are downloads' grants, from the
  source `download-codes.claim:<id>`. It keeps the account, if there was one, and nothing
  else about whoever it was.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Final

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

MAX_NAME: Final = 120
MAX_NOTE: Final = 300
MAX_FILES: Final = 20
#: The most codes made at once, the most people one code may be for, and the most
#: downloads each.
MAX_CODES: Final = 5_000
MAX_PEOPLE: Final = 100_000
MAX_USES: Final = 50


class Batch(Base):
    __tablename__ = "download_codes_batch"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="named"),
        CheckConstraint(f"uses BETWEEN 1 AND {MAX_USES}", name="uses_range"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_download_codes_batch_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: What they're for, for staff and for whoever opens one: "Night Drive, the tape".
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    #: A line for whoever opens one, or blank.
    note: Mapped[str] = mapped_column(String(MAX_NOTE), default="")
    #: downloads' files, by id, in order.
    files: Mapped[list[Any]] = mapped_column(JSONB)
    #: One code that many people open, or a code for each.
    shared: Mapped[bool] = mapped_column(Boolean)
    #: How many times each person may download each file.
    uses: Mapped[int] = mapped_column(Integer)
    #: When the codes stop opening, or never.
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stopped: Mapped[bool] = mapped_column(Boolean, server_default=false(), default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Code(Base):
    __tablename__ = "download_codes_code"
    __table_args__ = (
        CheckConstraint(f"places BETWEEN 1 AND {MAX_PEOPLE}", name="places_range"),
        CheckConstraint("taken BETWEEN 0 AND places", name="taken_range"),
        # In the order they were made, so a list printed twice is the same list.
        Index("uq_download_codes_code_batch_id_number", "batch_id", "number", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("download_codes_batch.id", ondelete="CASCADE")
    )
    number: Mapped[int] = mapped_column(Integer)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    sealed: Mapped[str] = mapped_column(Text)
    #: How many people may open it, and how many have.
    places: Mapped[int] = mapped_column(Integer)
    taken: Mapped[int] = mapped_column(Integer, default=0)


class Claim(Base):
    __tablename__ = "download_codes_claim"
    __table_args__ = (Index("ix_download_codes_claim_code_id", "code_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # RESTRICT: a batch somebody opened a code of is stopped, never deleted.
    code_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("download_codes_code.id", ondelete="RESTRICT")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    #: The hash of the key its browser keeps; none for a code of one's own, which is its own key.
    key_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
