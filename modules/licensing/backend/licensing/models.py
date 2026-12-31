"""licensing's tables (`dev plans/contracts/licensing.md` §3, decision 0118).

- `licensing_work`: a beat, drafted, scheduled and published through the
  kernel's lifecycle; its genre and mood are the kernel's taxonomy, its cover
  media's. `sold_exclusive_at` keeps it off sale while that license stands, and
  `held_until` with `held_by` (a sale) while someone is paying for one.
- `licensing_file`: a beat's files, one a format. `preview` is the tagged one
  the site plays, in the public bucket; the rest are private.
- `licensing_tier` and `licensing_template`: versioned, never edited: a save
  makes the next version and the last one stays for what it sold. A tier has
  no field for a cap on use: the owner's licenses have none (2026-12-28).
- `licensing_price`: a beat's own price for a tier.
- `licensing_split`: who made the beat, their shares of the producers' part.
- `licensing_sale`: a checkout begun: what was accepted, by whom, and when.
- `licensing_license`: what was sold, frozen: a later edit changes none of it.
- `licensing_request`: a license asked for (film, TV, ads, games). It sells
  nothing and holds nothing.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, lifecycle

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_SLUG = 120
MAX_TITLE = 200
MAX_KEY = 20
MAX_NAME = 200
MAX_EMAIL = 320
MAX_TEXT = 60_000
MAX_MESSAGE = 5_000
#: Stripe's own limit on an amount: 8 digits.
MAX_AMOUNT = 99_999_999
MAX_BYTES = 2 * 1024**3
MIN_BPM, MAX_BPM = 20, 400

PREVIEW = "preview"
#: What a license may come with, in the order it's shown.
FORMATS = ("wav", "stems", "mp3")
#: `lost`: paid, but someone else had the exclusive first, so it's refunded.
SALE_STATUSES = ("pending", "issued", "expired", "lost", "refunded")
LICENSE_STATUSES = ("active", "revoked")
USES = ("film", "tv", "ad", "game", "other")
REQUEST_STATUSES = ("new", "answered", "closed")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _account() -> Mapped[uuid.UUID | None]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"))


class Work(lifecycle.Publishable, Base):
    __tablename__ = "licensing_work"
    __content_type__ = "licensing.work"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_rule"),
        CheckConstraint("btrim(title) <> ''", name="titled"),
        CheckConstraint(f"bpm BETWEEN {MIN_BPM} AND {MAX_BPM}", name="bpm_range"),
        CheckConstraint("(held_until IS NULL) = (held_by IS NULL)", name="hold_whole"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_licensing_work_live", "status", "published_at"),
        Index("ix_licensing_work_owner_id", "owner_id"),
        *lifecycle.table_args("licensing_work"),
    )

    id: Mapped[uuid.UUID] = _id()
    version: Mapped[int] = mapped_column(Integer, default=1)
    slug: Mapped[str] = mapped_column(String(MAX_SLUG), unique=True)
    title: Mapped[str] = mapped_column(String(MAX_TITLE))
    bpm: Mapped[int | None] = mapped_column(SmallInteger)
    #: The musical key, "A minor".
    key: Mapped[str | None] = mapped_column(String(MAX_KEY))
    #: media's image, with no foreign key across modules.
    cover_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    #: Whose beat it is: `licensing.work.add` lets them edit their own.
    owner_id: Mapped[uuid.UUID | None] = _account()
    sold_exclusive_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    held_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    held_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class File(Base):
    __tablename__ = "licensing_file"
    __table_args__ = (
        UniqueConstraint("work_id", "format"),
        CheckConstraint(_one_of("format", (PREVIEW, *FORMATS)), name="format_known"),
        CheckConstraint(f"bytes BETWEEN 1 AND {MAX_BYTES}", name="bytes_range"),
    )

    id: Mapped[uuid.UUID] = _id()
    work_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_work.id", ondelete="CASCADE")
    )
    format: Mapped[str] = mapped_column(String(10))
    #: Where it is in its bucket: the public one for `preview`, the private one for the rest.
    storage_key: Mapped[str] = mapped_column(String(512), unique=True)
    filename: Mapped[str] = mapped_column(String(150))
    content_type: Mapped[str] = mapped_column(String(255))
    bytes: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Template(Base):
    __tablename__ = "licensing_template"
    __table_args__ = (
        UniqueConstraint("key", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(f"char_length(body) <= {MAX_TEXT}", name="body_length"),
        Index("ix_licensing_template_created_by", "created_by"),
        Index("uq_licensing_template_active", "key", unique=True, postgresql_where=text("active")),
    )

    id: Mapped[uuid.UUID] = _id()
    #: `lease` or `exclusive`: which licenses use it.
    key: Mapped[str] = mapped_column(String(40))
    version: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[uuid.UUID | None] = _account()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Tier(Base):
    __tablename__ = "licensing_tier"
    __table_args__ = (
        UniqueConstraint("key", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(f"price BETWEEN 1 AND {MAX_AMOUNT}", name="price_range"),
        CheckConstraint("cardinality(files) >= 1", name="has_files"),
        CheckConstraint("buyer_share BETWEEN 0 AND 100", name="buyer_share_range"),
        Index("ix_licensing_tier_created_by", "created_by"),
        Index("uq_licensing_tier_active", "key", unique=True, postgresql_where=text("active")),
    )

    id: Mapped[uuid.UUID] = _id()
    key: Mapped[str] = mapped_column(String(40))
    version: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(60))
    #: In minor units. With `per_work`, the least a beat may ask.
    price: Mapped[int] = mapped_column(Integer)
    #: Each beat sets its own price, and isn't sold under this tier until it does.
    per_work: Mapped[bool] = mapped_column(Boolean, default=False)
    files: Mapped[list[str]] = mapped_column(ARRAY(String(10)))
    exclusive: Mapped[bool] = mapped_column(Boolean, default=False)
    #: The buyer's share of the writing, in percent; the beat's makers split the rest.
    buyer_share: Mapped[int] = mapped_column(SmallInteger, default=50)
    template_key: Mapped[str] = mapped_column(String(40))
    position: Mapped[int] = mapped_column(SmallInteger, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = _account()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Price(Base):
    __tablename__ = "licensing_price"
    __table_args__ = (CheckConstraint(f"amount BETWEEN 1 AND {MAX_AMOUNT}", name="amount_range"),)

    work_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_work.id", ondelete="CASCADE"), primary_key=True
    )
    tier_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    amount: Mapped[int] = mapped_column(Integer)


class Split(Base):
    __tablename__ = "licensing_split"
    __table_args__ = (
        CheckConstraint("share BETWEEN 1 AND 100", name="share_range"),
        CheckConstraint("btrim(name) <> ''", name="named"),
    )

    work_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_work.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    #: In percent; a beat's add up to 100 (`service`).
    share: Mapped[int] = mapped_column(SmallInteger)


class Sale(Base):
    __tablename__ = "licensing_sale"
    __table_args__ = (
        CheckConstraint(_one_of("status", SALE_STATUSES), name="status_known"),
        Index("ix_licensing_sale_work_id", "work_id"),
        Index("ix_licensing_sale_tier_id", "tier_id"),
        Index("ix_licensing_sale_template_id", "template_id"),
        Index("ix_licensing_sale_user_id", "user_id"),
        Index("ix_licensing_sale_email", "email"),
    )

    id: Mapped[uuid.UUID] = _id()
    status: Mapped[str] = mapped_column(String(10), default="pending")
    checkout_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True)
    #: SHA-256 of the key in Stripe's Back link, which ends the checkout. It opens no file.
    back_hash: Mapped[str] = mapped_column(String(64), unique=True)
    work_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_work.id", ondelete="RESTRICT")
    )
    tier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_tier.id", ondelete="RESTRICT")
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_template.id", ondelete="RESTRICT")
    )
    user_id: Mapped[uuid.UUID | None] = _account()
    #: Lowercased. None, with the names, once its buyer is erased (hook 7).
    email: Mapped[str | None] = mapped_column(String(MAX_EMAIL))
    legal_name: Mapped[str | None] = mapped_column(String(MAX_NAME))
    artist_name: Mapped[str | None] = mapped_column(String(MAX_NAME))
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    live: Mapped[bool] = mapped_column(Boolean)
    #: The words accepted and their hash: the license is issued with these, never rendered again.
    body: Mapped[str | None] = mapped_column(Text)
    body_hash: Mapped[str] = mapped_column(String(64))
    #: The beat's title, the tier and the shares as they were accepted.
    terms: Mapped[dict[str, Any]] = mapped_column(JSONB)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_ip: Mapped[str | None] = mapped_column(String(64))
    accepted_agent: Mapped[str | None] = mapped_column(String(400))
    forgotten_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class License(Base):
    __tablename__ = "licensing_license"
    __table_args__ = (
        CheckConstraint(_one_of("status", LICENSE_STATUSES), name="status_known"),
        Index("ix_licensing_license_user_id", "user_id"),
        Index("ix_licensing_license_email", "email"),
        Index("ix_licensing_license_issued_at", "issued_at"),
        # The last guard: two exclusives of one beat can't both stand.
        Index(
            "uq_licensing_license_one_exclusive",
            "work_id",
            unique=True,
            postgresql_where=text("exclusive AND status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    #: `LIC-XXXX-XXXX-XXXX-XXXX`: on the agreement, and what anyone checks.
    public_id: Mapped[str] = mapped_column(String(24), unique=True)
    sale_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_sale.id", ondelete="RESTRICT"), unique=True
    )
    work_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_work.id", ondelete="RESTRICT")
    )
    work_title: Mapped[str] = mapped_column(String(MAX_TITLE))
    user_id: Mapped[uuid.UUID | None] = _account()
    email: Mapped[str | None] = mapped_column(String(MAX_EMAIL))
    legal_name: Mapped[str | None] = mapped_column(String(MAX_NAME))
    artist_name: Mapped[str | None] = mapped_column(String(MAX_NAME))
    terms: Mapped[dict[str, Any]] = mapped_column(JSONB)
    files: Mapped[list[str]] = mapped_column(ARRAY(String(10)))
    exclusive: Mapped[bool] = mapped_column(Boolean)
    body: Mapped[str | None] = mapped_column(Text)
    body_hash: Mapped[str] = mapped_column(String(64))
    #: The agreement in the private bucket; None until its job has made it.
    pdf_key: Mapped[str | None] = mapped_column(String(512))
    #: SHA-256 of the key mailed for it; a resend makes a new one.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(10), default="active")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Since when the buyer's bank has had its payment back (decision 0153): it
    #: stands, with its files closed, until payments says that's over.
    held_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Request(Base):
    __tablename__ = "licensing_request"
    __table_args__ = (
        CheckConstraint(_one_of("use", USES), name="use_known"),
        CheckConstraint(_one_of("status", REQUEST_STATUSES), name="status_known"),
        CheckConstraint(f"char_length(message) <= {MAX_MESSAGE}", name="message_length"),
        Index("ix_licensing_request_status", "status", "created_at"),
        Index("ix_licensing_request_work_id", "work_id"),
        Index("ix_licensing_request_email", "email"),
    )

    id: Mapped[uuid.UUID] = _id()
    work_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licensing_work.id", ondelete="SET NULL")
    )
    work_title: Mapped[str] = mapped_column(String(MAX_TITLE))
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    email: Mapped[str] = mapped_column(String(MAX_EMAIL))
    company: Mapped[str] = mapped_column(String(MAX_NAME), default="", server_default="")
    use: Mapped[str] = mapped_column(String(10))
    project: Mapped[str] = mapped_column(String(MAX_NAME), default="", server_default="")
    budget: Mapped[str] = mapped_column(String(100), default="", server_default="")
    message: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(10), default="new", server_default="new")
    #: Why it was held as spam: kept and listed, and nobody was told. None for one that passed.
    held: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
