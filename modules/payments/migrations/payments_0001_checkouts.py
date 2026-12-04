"""Payments (`dev plans/contracts/marketplace.md` §3, decision 0086): each
Stripe Checkout Session, each refund, and each verified notice's id. Its one
permission, `payments.settings.manage`, is the owner's alone, so no role is
granted it: an owner holds every permission.

Revision ID: payments_0001
Revises:
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "payments_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("payments",)
depends_on: str | Sequence[str] | None = "kernel_0019"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds empty tables.
destructive = False

PERMISSIONS = ("payments.settings.manage",)

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "payments_checkout",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("provider_id", sa.String(length=255), nullable=False),
        sa.Column("purpose", sa.String(length=200), nullable=False),
        sa.Column("live", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.BigInteger(), nullable=True),
        sa.Column("shipping", sa.BigInteger(), nullable=True),
        sa.Column("tax", sa.BigInteger(), nullable=True),
        sa.Column("total", sa.BigInteger(), nullable=True),
        sa.Column("payment_ref", sa.String(length=255), nullable=True),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('open', 'paid', 'expired')", name=op.f("ck_payments_checkout_status")
        ),
        sa.CheckConstraint("char_length(currency) = 3", name=op.f("ck_payments_checkout_currency")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_payments_checkout_user_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments_checkout")),
        sa.UniqueConstraint("provider_id", name=op.f("uq_payments_checkout_provider_id")),
        sa.UniqueConstraint("payment_ref", name=op.f("uq_payments_checkout_payment_ref")),
    )
    op.create_index(op.f("ix_payments_checkout_purpose"), "payments_checkout", ["purpose"])
    op.create_index(op.f("ix_payments_checkout_user_id"), "payments_checkout", ["user_id"])
    op.create_index(
        "ix_payments_checkout_open",
        "payments_checkout",
        ["expires_at"],
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "payments_refund",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("checkout_id", sa.UUID(), nullable=False),
        sa.Column("provider_id", sa.String(length=255), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')", name=op.f("ck_payments_refund_status")
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_payments_refund_amount")),
        sa.ForeignKeyConstraint(
            ["checkout_id"],
            ["payments_checkout.id"],
            name=op.f("fk_payments_refund_checkout_id_payments_checkout"),
        ),
        sa.ForeignKeyConstraint(
            ["by"],
            ["auth_user.id"],
            name=op.f("fk_payments_refund_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments_refund")),
        sa.UniqueConstraint("provider_id", name=op.f("uq_payments_refund_provider_id")),
    )
    op.create_index(op.f("ix_payments_refund_checkout_id"), "payments_refund", ["checkout_id"])
    op.create_index(op.f("ix_payments_refund_by"), "payments_refund", ["by"])
    op.create_table(
        "payments_event",
        sa.Column("provider_id", sa.String(length=255), nullable=False),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column("live", sa.Boolean(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("provider_id", name=op.f("pk_payments_event")),
    )
    op.create_index(op.f("ix_payments_event_received_at"), "payments_event", ["received_at"])


def downgrade() -> None:
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    op.drop_index(op.f("ix_payments_event_received_at"), table_name="payments_event")
    op.drop_table("payments_event")
    op.drop_index(op.f("ix_payments_refund_by"), table_name="payments_refund")
    op.drop_index(op.f("ix_payments_refund_checkout_id"), table_name="payments_refund")
    op.drop_table("payments_refund")
    op.drop_index("ix_payments_checkout_open", table_name="payments_checkout")
    op.drop_index(op.f("ix_payments_checkout_user_id"), table_name="payments_checkout")
    op.drop_index(op.f("ix_payments_checkout_purpose"), table_name="payments_checkout")
    op.drop_table("payments_checkout")
