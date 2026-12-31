"""chargebacks (`dev plans/contracts/chargebacks.md` §5, decision 0153): what the
owner wrote about a dispute, what was put in Stripe and which notices went, and
the one row that says whether Stripe tells this site about chargebacks. No role
is granted anything: an owner holds every permission. Going down takes back what
an owner granted since.

Revision ID: chargebacks_0001
Revises:
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "chargebacks_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("chargebacks",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty tables.
destructive = False

PERMISSION = "chargebacks.dispute.manage"


def _when(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def upgrade() -> None:
    op.create_table(
        "chargebacks_case",
        sa.Column("dispute_id", sa.UUID(), nullable=False),
        sa.Column("words", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("sold", sa.Text(), nullable=True),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        _when("staged_at"),
        sa.Column("staged_version", sa.Integer(), nullable=True),
        sa.Column("told_state", sa.String(length=10), nullable=True),
        _when("reminded_at"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_chargebacks_case_user_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("dispute_id", name=op.f("pk_chargebacks_case")),
    )
    op.create_index(op.f("ix_chargebacks_case_user_id"), "chargebacks_case", ["user_id"])
    op.create_table(
        "chargebacks_state",
        sa.Column("id", sa.UUID(), nullable=False),
        _when("asked_at"),
        sa.Column("unheard", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chargebacks_state")),
    )
    op.create_index(
        "uq_chargebacks_state_one_row", "chargebacks_state", [sa.text("(true)")], unique=True
    )


def downgrade() -> None:
    granted = sa.table("auth_role_permission", sa.column("permission", sa.String))
    op.execute(granted.delete().where(granted.c.permission == PERMISSION))
    op.drop_table("chargebacks_state")
    op.drop_table("chargebacks_case")
