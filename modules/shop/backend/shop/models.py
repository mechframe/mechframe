"""shop's tables (`dev plans/contracts/marketplace.md` §3, decision 0087).

- `shop_product`: one product, drafted, scheduled and published through the
  kernel's lifecycle; its words in Markdown and as HTML made on save; what
  it's about (hook 11: the release behind "Listen first", the painting in
  portfolio), both halves or neither. Its category and tags are the kernel's
  taxonomy (`shop_category`, `shop_tag`), its pictures media's.
- `shop_variant`: what's bought, at its price in minor units, with its stock
  (null: unlimited) and how much of it checkouts hold; whether it ships, and
  what it delivers (`[{type, id}]`, things of a module that hears
  `shop.order.paid`).
- `shop_product_image`: a product's pictures in order (media's image ids, no
  foreign key across modules).
- `shop_rate`: a fixed shipping rate for a set of countries.
- `shop_order` and `shop_order_line`: an order as it was bought, its lines
  copied from the variants then, its amounts and buyer from Stripe once paid.
- `shop_order_key`: a key to a guest's order for each mail that links to it
  (`dev plans/contracts/shop-guest-link.md`), its hash alone.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, lifecycle

#: A slug: lowercase letters and digits, single hyphens between them (blog's and portfolio's).
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_SLUG = 120
MAX_TITLE = 200
MAX_LINE = 200
MAX_DESCRIPTION = 20_000
MAX_LABEL = 120
MAX_TYPE = 80
#: Stripe's own limit on an amount: 8 digits.
MAX_AMOUNT = 99_999_999
MAX_STOCK = 1_000_000
MAX_DELIVERS = 10
MAX_QUANTITY = 10
MAX_TRACKING = 200
MAX_EMAIL = 320
MAX_NAME = 200
#: The first order's number.
FIRST_NUMBER = 1001

ORDER_NUMBER = Sequence("shop_order_number", start=FIRST_NUMBER)
STATUSES = ("pending", "paid", "expired", "refunded")
FULFILMENTS = ("none", "to_ship", "shipped")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class Product(lifecycle.Publishable, Base):
    __tablename__ = "shop_product"
    __content_type__ = "shop.product"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_rule"),
        CheckConstraint("btrim(title) <> ''", name="titled"),
        CheckConstraint(
            f"char_length(description_md) <= {MAX_DESCRIPTION}", name="description_length"
        ),
        CheckConstraint("(about_type IS NULL) = (about_id IS NULL)", name="about_whole"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_shop_product_live", "status", "published_at"),
        Index("ix_shop_product_updated_at", "updated_at"),
        Index("ix_shop_product_about", "about_type", "about_id"),
        *lifecycle.table_args("shop_product"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The row's edits: one more on each save, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    #: Where the site shows it: <the shop's path>/product/<slug>.
    slug: Mapped[str] = mapped_column(String(MAX_SLUG), unique=True)
    title: Mapped[str] = mapped_column(String(MAX_TITLE))
    #: The one line under its title on a card ("CD · 12 tracks").
    line: Mapped[str] = mapped_column(String(MAX_LINE), default="", server_default="")
    description_md: Mapped[str] = mapped_column(Text, default="", server_default="")
    description_html: Mapped[str] = mapped_column(Text, default="", server_default="")
    #: What it's about, another module's thing through `kernel.refs`.
    about_type: Mapped[str | None] = mapped_column(String(MAX_TYPE))
    about_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Variant(Base):
    __tablename__ = "shop_variant"
    __table_args__ = (
        CheckConstraint("btrim(label) <> ''", name="labelled"),
        CheckConstraint(f"price > 0 AND price <= {MAX_AMOUNT}", name="price_range"),
        CheckConstraint(f"stock IS NULL OR stock BETWEEN 0 AND {MAX_STOCK}", name="stock_range"),
        CheckConstraint("held >= 0", name="held_positive"),
        CheckConstraint("stock IS NULL OR held <= stock", name="held_in_stock"),
        CheckConstraint(
            f"jsonb_typeof(delivers) = 'array' AND jsonb_array_length(delivers) <= {MAX_DELIVERS}",
            name="delivers_list",
        ),
        Index("ix_shop_variant_product_id", "product_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shop_product.id", ondelete="CASCADE")
    )
    label: Mapped[str] = mapped_column(String(MAX_LABEL))
    price: Mapped[int] = mapped_column(Integer)
    #: How many there are; null for no limit (a file, a print on demand).
    stock: Mapped[int | None] = mapped_column(Integer)
    #: How many of `stock` open checkouts hold, until each is paid or lapses.
    held: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    preorder: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ships: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    #: `[{type, id}]`: the things a paid order hands the modules that deliver them.
    delivers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    position: Mapped[int] = mapped_column(SmallInteger, default=0)


class ProductImage(Base):
    __tablename__ = "shop_product_image"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shop_product.id", ondelete="CASCADE"), primary_key=True
    )
    #: media's image (`media.public`).
    image_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, default=0)


class Rate(Base):
    __tablename__ = "shop_rate"
    __table_args__ = (
        CheckConstraint("btrim(label) <> ''", name="labelled"),
        CheckConstraint(f"amount BETWEEN 0 AND {MAX_AMOUNT}", name="amount_range"),
        CheckConstraint("cardinality(countries) >= 1", name="somewhere"),
        CheckConstraint(
            "min_days BETWEEN 1 AND 90 AND max_days BETWEEN min_days AND 90", name="days_range"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    label: Mapped[str] = mapped_column(String(MAX_LABEL))
    amount: Mapped[int] = mapped_column(Integer)
    #: ISO 3166-1 alpha-2 codes, upper case.
    countries: Mapped[list[str]] = mapped_column(ARRAY(String(2)))
    min_days: Mapped[int] = mapped_column(SmallInteger)
    max_days: Mapped[int] = mapped_column(SmallInteger)
    position: Mapped[int] = mapped_column(SmallInteger, default=0)


class Order(Base):
    __tablename__ = "shop_order"
    __table_args__ = (
        CheckConstraint(_one_of("status", STATUSES), name="status_known"),
        CheckConstraint(_one_of("fulfilment", FULFILMENTS), name="fulfilment_known"),
        CheckConstraint(
            "(status IN ('pending', 'expired')) = (paid_at IS NULL)", name="paid_when_paid"
        ),
        CheckConstraint("(fulfilment = 'shipped') = (shipped_at IS NOT NULL)", name="shipped_when"),
        Index("ix_shop_order_listed", "status", "fulfilment", "created_at"),
        Index("ix_shop_order_user_id", "user_id"),
        Index("ix_shop_order_email", "email"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # The sequence's nextval is the column's default in the migration too; owned by the
    # column, Alembic reads it as a serial's and leaves the default out of its compare.
    number: Mapped[int] = mapped_column(Integer, ORDER_NUMBER, unique=True)
    #: sha256 of the key in Stripe's return address, for the thank-you page.
    view_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    fulfilment: Mapped[str] = mapped_column(String(16), default="none")
    #: payments' checkout (no foreign key across modules).
    checkout_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    #: The buyer as Stripe has them, once paid; forgotten when they're erased.
    email: Mapped[str | None] = mapped_column(String(MAX_EMAIL))
    name: Mapped[str | None] = mapped_column(String(MAX_NAME))
    address: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    rate_label: Mapped[str | None] = mapped_column(String(MAX_LABEL))
    card_last4: Mapped[str | None] = mapped_column(String(4))
    #: The country the cart said it ships to, when it asked.
    country: Mapped[str | None] = mapped_column(String(2))
    live: Mapped[bool] = mapped_column(Boolean, default=False)
    currency: Mapped[str] = mapped_column(String(3))
    subtotal: Mapped[int | None] = mapped_column(Integer)
    shipping: Mapped[int | None] = mapped_column(Integer)
    tax: Mapped[int | None] = mapped_column(Integer)
    total: Mapped[int | None] = mapped_column(Integer)
    tracking: Mapped[str | None] = mapped_column(String(MAX_TRACKING))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    receipt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: When staff refunded it, before payments' event says the money went back:
    #: from then it isn't shipped (Codex on #219).
    refund_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Since when the buyer's bank has had its payment back (decision 0153): it
    #: doesn't ship until payments says that's over.
    held_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: When its buyer was erased (privacy): a payment heard after doesn't bring them back.
    forgotten_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrderKey(Base):
    """A key a mail to a guest carries, which shows their order and does nothing
    else: only the browser's own (`Order.view_hash`) ends a checkout."""

    __tablename__ = "shop_order_key"
    __table_args__ = (Index("ix_shop_order_key_order_id", "order_id"),)

    #: sha256 of the key; the mail alone has the key itself.
    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shop_order.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OrderLine(Base):
    __tablename__ = "shop_order_line"
    __table_args__ = (
        CheckConstraint(f"quantity BETWEEN 1 AND {MAX_QUANTITY}", name="quantity_range"),
        CheckConstraint("unit_price > 0", name="price_positive"),
        Index("ix_shop_order_line_order_id", "order_id"),
        Index("ix_shop_order_line_variant_id", "variant_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shop_order.id", ondelete="CASCADE")
    )
    # RESTRICT: a variant an order names is never deleted, and a delete racing a
    # checkout that names it waits for it, then fails (CodeRabbit on #219).
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shop_variant.id", ondelete="RESTRICT")
    )
    product_title: Mapped[str] = mapped_column(String(MAX_TITLE))
    variant_label: Mapped[str] = mapped_column(String(MAX_LABEL))
    unit_price: Mapped[int] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(SmallInteger)
    ships: Mapped[bool] = mapped_column(Boolean)
    #: Whether checkout held its quantity (the variant's stock was limited then), so
    #: the order's end gives back what it held whatever the stock is by then.
    held: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    #: How many its payment took from the variant's stock, which its refund gives
    #: back: none from a variant with no limit then, though one is set by the refund.
    taken: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    delivers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    position: Mapped[int] = mapped_column(SmallInteger, default=0)
