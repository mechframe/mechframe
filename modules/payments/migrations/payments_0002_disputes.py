"""A buyer's bank taking a payment back, as Stripe's notices have it
(`dev plans/contracts/chargebacks.md` §5, decision 0153).

Revision ID: payments_0002
Revises: payments_0001
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "payments_0002"
down_revision: str | Sequence[str] | None = "payments_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Upgrading adds an empty table.
destructive = False


def upgrade() -> None:
    op.create_table(
        "payments_dispute",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("checkout_id", sa.UUID(), nullable=False),
        sa.Column("provider_id", sa.String(length=255), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("reason", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("state", sa.String(length=8), nullable=False),
        sa.Column("due_by", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("heard_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("let_go_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("let_go_by", sa.UUID(), nullable=True),
        sa.CheckConstraint(
            "state IN ('inquiry', 'open', 'lost', 'won', 'over')",
            name=op.f("ck_payments_dispute_state"),
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_payments_dispute_amount")),
        sa.ForeignKeyConstraint(
            ["checkout_id"],
            ["payments_checkout.id"],
            name=op.f("fk_payments_dispute_checkout_id_payments_checkout"),
        ),
        sa.ForeignKeyConstraint(
            ["let_go_by"],
            ["auth_user.id"],
            name=op.f("fk_payments_dispute_let_go_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments_dispute")),
        sa.UniqueConstraint("provider_id", name=op.f("uq_payments_dispute_provider_id")),
    )
    op.create_index(op.f("ix_payments_dispute_checkout_id"), "payments_dispute", ["checkout_id"])
    op.create_index(op.f("ix_payments_dispute_status"), "payments_dispute", ["status"])
    op.create_index(op.f("ix_payments_dispute_let_go_by"), "payments_dispute", ["let_go_by"])
    op.create_index("ix_payments_dispute_opened_at", "payments_dispute", ["opened_at", "id"])


def downgrade() -> None:
    op.drop_table("payments_dispute")
