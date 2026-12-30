"""backups (`dev plans/contracts/backups.md` §3, decision 0127): each copy of the
database and how its test went, each file as it was last copied, the accounts
erased since the oldest copy, and since when copying has been failing. Admins
are granted both permissions; an owner holds all.

Revision ID: backups_0001
Revises:
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "backups_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("backups",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds tables and two grants.
destructive = False

PERMISSIONS = ("backups.backup.read", "backups.backup.manage")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "backups_copy",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("again_of", sa.UUID(), nullable=True),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("bytes", sa.BigInteger(), nullable=True),
        sa.Column("tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("test_state", sa.String(length=10), nullable=True),
        sa.Column("test_reason", sa.String(length=300), nullable=True),
        sa.Column("files_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("files_reason", sa.String(length=300), nullable=True),
        sa.CheckConstraint(
            "state IN ('running', 'done', 'failed')", name=op.f("ck_backups_copy_state_known")
        ),
        sa.CheckConstraint(
            "test_state IN ('running', 'passed', 'failed', 'unable')",
            name=op.f("ck_backups_copy_test_state_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backups_copy")),
        sa.UniqueConstraint("name", name=op.f("uq_backups_copy_name")),
    )
    op.create_index("ix_backups_copy_started_at", "backups_copy", ["started_at", "id"])
    # One at a time: a second copy can't begin while one is running.
    op.create_index(
        "uq_backups_copy_running",
        "backups_copy",
        ["state"],
        unique=True,
        postgresql_where=sa.text("state = 'running'"),
    )
    op.create_table(
        "backups_file",
        sa.Column("bucket", sa.String(length=7), nullable=False),
        sa.Column("key", sa.Text(collation="C"), nullable=False),
        sa.Column("etag", sa.Text(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("copied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stored_as", sa.Text(collation="C"), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("missing_since", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "bucket IN ('private', 'public')", name=op.f("ck_backups_file_bucket_known")
        ),
        sa.CheckConstraint("size >= 0", name=op.f("ck_backups_file_size_positive")),
        sa.PrimaryKeyConstraint("bucket", "key", name=op.f("pk_backups_file")),
        sa.UniqueConstraint("stored_as", name=op.f("uq_backups_file_stored_as")),
    )
    op.create_table(
        "backups_erased",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stored_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_backups_erased")),
    )
    op.create_table(
        "backups_health",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("failing_since", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_backups_health_one_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backups_health")),
    )
    op.bulk_insert(_grants, [{"role_id": "admin", "permission": key} for key in PERMISSIONS])


def downgrade() -> None:
    # Every grant of them goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    op.drop_table("backups_health")
    op.drop_table("backups_erased")
    op.drop_table("backups_file")
    op.drop_index("uq_backups_copy_running", table_name="backups_copy")
    op.drop_index("ix_backups_copy_started_at", table_name="backups_copy")
    op.drop_table("backups_copy")
