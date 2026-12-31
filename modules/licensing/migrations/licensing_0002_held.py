"""A license the buyer's bank has (`dev plans/contracts/chargebacks.md` §2,
decision 0153): `licensing_license.held_at`, since when.

Revision ID: licensing_0002
Revises: licensing_0001
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "licensing_0002"
down_revision: str | Sequence[str] | None = "licensing_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Upgrading adds an empty column. The one before it reads the table as it did.
destructive = False


def upgrade() -> None:
    op.add_column(
        "licensing_license", sa.Column("held_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("licensing_license", "held_at")
