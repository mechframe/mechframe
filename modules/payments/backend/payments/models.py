"""payments' tables (`dev plans/contracts/marketplace.md` §3).

- `payments_checkout`: one Stripe Checkout Session, made by `start` in the
  seller's transaction, so a start that's rolled back keeps none. Its amounts
  are null until Stripe's notice says it was paid, then Stripe's own. It keeps
  no one's name or address: `details` reads them from Stripe when asked.
- `payments_refund`: a refund of a whole payment, made here or in Stripe's
  dashboard; it's `succeeded` once Stripe says so, and that's when its event goes.
- `payments_dispute`: a buyer's bank taking a payment back, or only asking
  (`payments.disputes`, decision 0153), as Stripe's newest notice has it. It
  names no one: whose it is, the checkout says.
- `payments_event`: each verified notice's id, so a repeat changes nothing.
  Kept 30 days (`payments.prune_events`), the newest of each mode longer: the
  page's "last verified notice".
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

MAX_PROVIDER_ID = 255
MAX_PURPOSE = 200
MAX_TYPE = 100

STATUSES = ("open", "paid", "expired")
REFUND_STATUSES = ("pending", "succeeded", "failed")
DISPUTE_STATES = ("inquiry", "open", "lost", "won", "over")


class Checkout(Base):
    __tablename__ = "payments_checkout"
    __table_args__ = (
        CheckConstraint(f"status IN {STATUSES}", name="status"),
        CheckConstraint("char_length(currency) = 3", name="currency"),
        Index("ix_payments_checkout_open", "expires_at", postgresql_where="status = 'open'"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    #: Stripe's session id, `cs_test_…`.
    provider_id: Mapped[str] = mapped_column(String(MAX_PROVIDER_ID), unique=True)
    purpose: Mapped[str] = mapped_column(String(MAX_PURPOSE), index=True)
    live: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(8), default="open")
    currency: Mapped[str] = mapped_column(String(3))
    subtotal: Mapped[int | None] = mapped_column(BigInteger)
    shipping: Mapped[int | None] = mapped_column(BigInteger)
    tax: Mapped[int | None] = mapped_column(BigInteger)
    total: Mapped[int | None] = mapped_column(BigInteger)
    #: Stripe's payment, `pi_…`, once paid: what a refund names.
    payment_ref: Mapped[str | None] = mapped_column(String(MAX_PROVIDER_ID), unique=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Refund(Base):
    __tablename__ = "payments_refund"
    __table_args__ = (
        CheckConstraint(f"status IN {REFUND_STATUSES}", name="status"),
        CheckConstraint("amount > 0", name="amount"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    checkout_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments_checkout.id"), index=True
    )
    #: Stripe's refund id, `re_…`.
    provider_id: Mapped[str] = mapped_column(String(MAX_PROVIDER_ID), unique=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(10))
    #: Who refunded it here; None for one made in Stripe's dashboard.
    by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Dispute(Base):
    __tablename__ = "payments_dispute"
    __table_args__ = (
        CheckConstraint(f"state IN {DISPUTE_STATES}", name="state"),
        CheckConstraint("amount >= 0", name="amount"),
        Index("ix_payments_dispute_opened_at", "opened_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    checkout_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments_checkout.id"), index=True
    )
    #: Stripe's dispute id, `du_…` or `dp_…`.
    provider_id: Mapped[str] = mapped_column(String(MAX_PROVIDER_ID), unique=True)
    #: What the bank took or asks about: a part of the payment, or more than it.
    amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    #: Stripe's own words for why and how it stands; `state` is what they mean here.
    reason: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(40), index=True)
    state: Mapped[str] = mapped_column(String(8))
    due_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: When Stripe made the newest notice kept here: an older one changes nothing.
    heard_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: A person opened what was bought again, whatever the bank says.
    let_go_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    let_go_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )


class Event(Base):
    __tablename__ = "payments_event"

    #: Stripe's event id, `evt_…`: a second delivery of it is a repeat.
    provider_id: Mapped[str] = mapped_column(String(MAX_PROVIDER_ID), primary_key=True)
    type: Mapped[str] = mapped_column(String(MAX_TYPE))
    live: Mapped[bool] = mapped_column(Boolean)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
