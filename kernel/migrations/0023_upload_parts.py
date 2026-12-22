"""A big file sent to the bucket in parts (decision 0115; contract
`dev plans/contracts/uploads-in-parts.md` §3): the store's id for the file and
the size of each part but the last, on its ticket (`kernel_upload`). Both are
null for a file that goes in one PUT, as every ticket until now.

Revision ID: kernel_0023
Revises: kernel_0022
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "kernel_0023"
down_revision: str | Sequence[str] | None = "kernel_0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two nullable columns. Downgrading drops
# them: a file being sent in parts then can't be finished and is chosen again,
# and the bucket clears its parts by its own rule (R2's, after seven days).
destructive = False

TABLE = "kernel_upload"
CHECK = "ck_kernel_upload_parts_whole"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("parts_id", sa.Text(), nullable=True))
    op.add_column(TABLE, sa.Column("part_size", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(CHECK),
        TABLE,
        "(parts_id IS NULL AND part_size IS NULL)"
        " OR (parts_id IS NOT NULL AND part_size IS NOT NULL AND part_size > 0)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(CHECK), TABLE, type_="check")
    op.drop_column(TABLE, "part_size")
    op.drop_column(TABLE, "parts_id")
