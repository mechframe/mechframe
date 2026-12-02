"""The Moderation queue's words (decision 0078; contract
`dev plans/contracts/moderation-queue.md` §3): a case keeps the thing in words
(`what`, "A comment on Catalyst") and a name for an author with no account
(`author_name`), as its module described them when the case opened; the
author's index gains `opened_at`, for each row's count of earlier cases.

`kernel_0018` is the main lane's and isn't written yet, so this follows
`kernel_0017`; whichever comes second follows the other.

Revision ID: kernel_0019
Revises: kernel_0017
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "kernel_0019"
down_revision: str | Sequence[str] | None = "kernel_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty columns. Downgrading drops
# them, and with them only words the queue shows: each case keeps its excerpt.
destructive = False

TABLE = "kernel_moderation_case"
INDEX = "ix_kernel_moderation_case_author"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("what", sa.String(length=200), nullable=True))
    op.add_column(TABLE, sa.Column("author_name", sa.String(length=120), nullable=True))
    op.drop_index(INDEX, table_name=TABLE)
    op.create_index(INDEX, TABLE, ["author_id", "opened_at"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name=TABLE)
    op.create_index(INDEX, TABLE, ["author_id"])
    op.drop_column(TABLE, "author_name")
    op.drop_column(TABLE, "what")
