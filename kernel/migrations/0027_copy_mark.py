"""A test copy's mark (hook 21, decision 0168; contract `dev plans/contracts/test-copy.md`
§2): `kernel_copy_mark` holds one row in a test copy's database, and none in a live site's.

Revision ID: kernel_0027
Revises: kernel_0026
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "kernel_0027"
down_revision: str | Sequence[str] | None = "kernel_0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds a table. Downgrading drops it, and a test copy
# then takes itself for a live site: never downgrade one.
destructive = False

MARK = "kernel_copy_mark"


def upgrade() -> None:
    op.create_table(
        MARK,
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("of", sa.String(255), nullable=False),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("buckets", postgresql.ARRAY(sa.String(64)), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kernel_copy_mark")),
    )
    op.create_index(f"uq_{MARK}_one_row", MARK, [sa.text("(true)")], unique=True)


def downgrade() -> None:
    op.drop_table(MARK)
