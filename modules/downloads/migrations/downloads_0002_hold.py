"""The purchases a buyer's bank has (`dev plans/contracts/chargebacks.md` §2,
decision 0153): `downloads_hold`, a source, whether it waits, and as of when.

Revision ID: downloads_0002
Revises: downloads_0001
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "downloads_0002"
down_revision: str | Sequence[str] | None = "downloads_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Upgrading adds an empty table.
destructive = False


def upgrade() -> None:
    op.create_table(
        "downloads_hold",
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("held", sa.Boolean(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("source", name=op.f("pk_downloads_hold")),
    )


def downgrade() -> None:
    op.drop_table("downloads_hold")
