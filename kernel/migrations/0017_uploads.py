"""Uploads straight to the bucket (decision 0080, amending 0054; contract
`dev plans/contracts/video-and-players.md` §3): one ticket for each file a
browser is sending to the bucket through a signed PUT to the ticket's own
key, spent by `uploads.finish` (which copies the file to the module's key) or
`cancel`, and deleted with what its own key holds by `kernel.prune_uploads`
once `expires_at` passes. An account deleted meanwhile leaves the ticket, its
`uploaded_by` null, so the prune still finds the file.

Revision ID: kernel_0017
Revises: kernel_0016
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "kernel_0017"
down_revision: str | Sequence[str] | None = "kernel_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an empty table. Downgrading drops tickets
# that last a day at most: a file a browser sent and nobody finished stays in
# the bucket under its module's prefix.
destructive = False


def upgrade() -> None:
    op.create_table(
        "kernel_upload",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("module", sa.String(length=40), nullable=False),
        sa.Column("key", sa.String(length=512), nullable=False),
        sa.Column("content_type", sa.String(length=127), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("public", sa.Boolean(), nullable=False),
        sa.Column("uploaded_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("size > 0", name=op.f("ck_kernel_upload_size_positive")),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["auth_user.id"],
            name=op.f("fk_kernel_upload_uploaded_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kernel_upload")),
        sa.UniqueConstraint("key", name=op.f("uq_kernel_upload_key")),
    )
    op.create_index("ix_kernel_upload_expires_at", "kernel_upload", ["expires_at"])
    op.create_index("ix_kernel_upload_uploaded_by", "kernel_upload", ["uploaded_by"])


def downgrade() -> None:
    op.drop_index("ix_kernel_upload_uploaded_by", table_name="kernel_upload")
    op.drop_index("ix_kernel_upload_expires_at", table_name="kernel_upload")
    op.drop_table("kernel_upload")
