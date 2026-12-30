"""docs (`dev plans/contracts/docs.md` §3, decision 0146): one row for each guide
the site's code has, with its address, a mark of its file and when that changed.
Its words are in the site's code, and in site search. No role is given anything:
the module has no permission.

Revision ID: docs_0001
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "docs_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("docs",)
#: Site search's table, which taking the module away clears its own from.
depends_on: str | Sequence[str] | None = "kernel_0014"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an empty table.
destructive = False


def upgrade() -> None:
    op.create_table(
        "docs_page",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("address", sa.String(length=500), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_docs_page")),
        sa.UniqueConstraint("address", name=op.f("uq_docs_page_address")),
    )


def downgrade() -> None:
    op.drop_table("docs_page")
    op.execute("DELETE FROM kernel_search_document WHERE content_type = 'docs.page'")
