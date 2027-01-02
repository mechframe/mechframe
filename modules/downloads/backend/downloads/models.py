"""downloads' tables (`dev plans/contracts/marketplace.md` §3, decision 0088).

- `downloads_file`: one private file in the bucket's private half, at
  `downloads/<id>/<uuid>`, uploaded straight from the browser
  (`kernel.uploads`, `public=False`); never public, only ever handed out
  by a signed link that downloads it.
- `downloads_grant`: one way to download one file, made by one source
  (`shop.order:<id>`, unique per file): whose it is (an account, an address,
  or both), how many uses are left and how many were spent, the hash of the
  key emailed for it, and when it was revoked.
- `downloads_refund`: the sources refunded, kept so a delivery heard after
  its refund makes no grant (each event's delivery retries alone).
- `downloads_hold`: the sources a buyer's bank has, and as of when, so a
  notice heard late changes nothing and one heard first holds what's
  delivered after it (decision 0153).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

MAX_TITLE = 200
MAX_FILENAME = 150
MAX_TYPE = 255
MAX_KEY = 512
MAX_SOURCE = 120
MAX_EMAIL = 320
MAX_NAME = 200
#: The most uses one grant may hold.
MAX_USES = 1000
#: The biggest file: the most `kernel.uploads` takes in one PUT.
MAX_BYTES = 2 * 1024**3


class File(Base):
    __tablename__ = "downloads_file"
    __table_args__ = (
        CheckConstraint("btrim(title) <> ''", name="titled"),
        CheckConstraint(f"bytes BETWEEN 1 AND {MAX_BYTES}", name="bytes_range"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_downloads_file_created_by", "created_by"),
        Index("ix_downloads_file_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: Where it is in the private bucket: `downloads/<id>/<uuid>`.
    key: Mapped[str] = mapped_column(String(MAX_KEY), unique=True)
    title: Mapped[str] = mapped_column(String(MAX_TITLE))
    #: The name it downloads as.
    filename: Mapped[str] = mapped_column(String(MAX_FILENAME))
    content_type: Mapped[str] = mapped_column(String(MAX_TYPE))
    bytes: Mapped[int] = mapped_column(BigInteger)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Grant(Base):
    __tablename__ = "downloads_grant"
    __table_args__ = (
        # One grant a file a source: a delivery heard twice makes none the second time.
        UniqueConstraint("file_id", "source"),
        CheckConstraint(f"uses_left BETWEEN 0 AND {MAX_USES}", name="uses_left_range"),
        CheckConstraint("uses >= 0", name="uses_positive"),
        Index("ix_downloads_grant_source", "source"),
        Index("ix_downloads_grant_user_id", "user_id"),
        Index("ix_downloads_grant_email", "email"),
        Index("ix_downloads_grant_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # RESTRICT: a file someone may download is never deleted from under them.
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("downloads_file.id", ondelete="RESTRICT")
    )
    #: What made it: `shop.order:<order id>`.
    source: Mapped[str] = mapped_column(String(MAX_SOURCE))
    #: The order's number, for "Bought [date], order [number]".
    order_number: Mapped[int | None] = mapped_column(Integer)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    #: The buyer's address, lowercased: it opens the grant for an account
    #: only once that account has confirmed it.
    email: Mapped[str | None] = mapped_column(String(MAX_EMAIL))
    #: The buyer's name, as the source gave it, for staff.
    name: Mapped[str | None] = mapped_column(String(MAX_NAME))
    uses_left: Mapped[int] = mapped_column(Integer)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    #: sha256 of the key emailed for it; a resend makes a new one.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Its last download.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Refund(Base):
    """A source refunded: its grants revoked, and a delivery heard after makes none."""

    __tablename__ = "downloads_refund"

    source: Mapped[str] = mapped_column(String(MAX_SOURCE), primary_key=True)
    refunded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Hold(Base):
    """A source the buyer's bank has, or had: its grants wait while `held`."""

    __tablename__ = "downloads_hold"

    source: Mapped[str] = mapped_column(String(MAX_SOURCE), primary_key=True)
    held: Mapped[bool] = mapped_column(Boolean)
    #: Held, and the bank gave the buyer the money: for the words alone.
    lost: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    #: When the event that said so was emitted: an older one changes nothing.
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Forgotten(Base):
    """An erasure (hook 7), kept for `FORGOTTEN_DAYS`: a purchase paid before it
    and heard after it makes nothing (CodeRabbit on #221). It keeps no name or
    address: the account's id, gone with it, and the address's SHA-256."""

    __tablename__ = "downloads_forgotten"
    __table_args__ = (
        Index("ix_downloads_forgotten_user_id", "user_id"),
        Index("ix_downloads_forgotten_digest", "digest"),
        Index("ix_downloads_forgotten_erased_at", "erased_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    digest: Mapped[str | None] = mapped_column(String(64))
    erased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
