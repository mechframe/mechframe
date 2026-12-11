"""The accounts due for deletion (decision 0096; contract
`dev plans/contracts/k2-lifecycle.md` §3): a partial index on
`auth_user.deletion_due_at`, set only while an account is `deleting`, so the
hourly `kernel.delete_accounts` finds the due ones without reading every
account. No column is new: `status` and `deletion_due_at` came with
`kernel_0002`.

`kernel_0020` is the side lane's and isn't written yet, so this follows
`kernel_0018`; whichever comes second follows the other.

Revision ID: kernel_0021
Revises: kernel_0018
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "kernel_0021"
down_revision: str | Sequence[str] | None = "kernel_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an index; downgrading drops it, and no data.
destructive = False

TABLE = "auth_user"
INDEX = "ix_auth_user_deletion_due"


def upgrade() -> None:
    op.create_index(
        INDEX,
        TABLE,
        ["deletion_due_at"],
        postgresql_where=sa.text("deletion_due_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(INDEX, table_name=TABLE)
