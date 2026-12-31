"""An order the buyer's bank has (`dev plans/contracts/chargebacks.md` §2,
decision 0153): `shop_order.held_at`, since when.

Revision ID: shop_0003
Revises: shop_0002
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "shop_0003"
down_revision: str | Sequence[str] | None = "shop_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Upgrading adds an empty column. The one before it reads the table as it did.
destructive = False


def upgrade() -> None:
    op.add_column("shop_order", sa.Column("held_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("shop_order", "held_at")
