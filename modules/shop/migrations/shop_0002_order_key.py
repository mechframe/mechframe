"""A guest's order link (`dev plans/contracts/shop-guest-link.md` §3, VM
Website's SP14): `shop_order_key`, the hash of the key each mail to a guest
carries, so its "See your order" opens that order.

Revision ID: shop_0002
Revises: shop_0001
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "shop_0002"
down_revision: str | Sequence[str] | None = "shop_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an empty table; downgrading drops it, and
# the links in mails sent since then stop.
destructive = False


def upgrade() -> None:
    op.create_table(
        "shop_order_key",
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["shop_order.id"],
            name=op.f("fk_shop_order_key_order_id_shop_order"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("key_hash", name=op.f("pk_shop_order_key")),
    )
    op.create_index("ix_shop_order_key_order_id", "shop_order_key", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_shop_order_key_order_id", table_name="shop_order_key")
    op.drop_table("shop_order_key")
