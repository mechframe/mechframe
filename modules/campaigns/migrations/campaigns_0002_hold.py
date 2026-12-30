"""Sending on hold after a restore (decision 0126): `campaigns_hold`, one row
while a restored site's newsletters wait for staff to press Go on, none
otherwise.

Revision ID: campaigns_0002
Revises: campaigns_0001
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "campaigns_0002"
down_revision: str | Sequence[str] | None = "campaigns_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). It adds one empty table.
destructive = False


def upgrade() -> None:
    op.create_table(
        "campaigns_hold",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("copied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("since", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_campaigns_hold_one_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campaigns_hold")),
    )


def downgrade() -> None:
    op.drop_table("campaigns_hold")
