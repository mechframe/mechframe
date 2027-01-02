"""Whether a buyer's bank gave them the money (`dev plans/contracts/chargebacks.md`
§2, decision 0164): `downloads_hold.lost`, for the words a closed purchase has.

Revision ID: downloads_0003
Revises: downloads_0002
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "downloads_0003"
down_revision: str | Sequence[str] | None = "downloads_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Upgrading adds a column, false for every source.
destructive = False


def upgrade() -> None:
    op.add_column(
        "downloads_hold",
        sa.Column("lost", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("downloads_hold", "lost")
