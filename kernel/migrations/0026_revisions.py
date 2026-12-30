"""Versions of what staff write, and a trash (hook 15, decision 0134; contract
`dev plans/contracts/revisions.md` §3): `kernel_revision` holds each thing as a
save left it, and `kernel_trash` a deleted one for 30 days.

Revision ID: kernel_0026
Revises: kernel_0023
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "kernel_0026"
down_revision: str | Sequence[str] | None = "kernel_0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two tables. Downgrading drops them: the
# versions kept go, and what's in the trash can't be brought back.
destructive = False

REVISION = "kernel_revision"
TRASH = "kernel_trash"


def _person(name: str) -> sa.Column[object]:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=True)


def _people(table: str) -> list[sa.ForeignKeyConstraint]:
    return [
        sa.ForeignKeyConstraint(
            [name],
            ["auth_user.id"],
            name=op.f(f"fk_{table}_{name}_auth_user"),
            ondelete="SET NULL",
        )
        for name in ("owner_id", "by_id")
    ]


def upgrade() -> None:
    op.create_table(
        REVISION,
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("type", sa.String(80), nullable=False),
        sa.Column("thing_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("fields", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("live", sa.Boolean(), nullable=False),
        _person("owner_id"),
        _person("by_id"),
        sa.Column("began_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kernel_revision")),
        sa.UniqueConstraint("type", "thing_id", "number", name=op.f("uq_kernel_revision_type")),
        sa.CheckConstraint("number > 0", name=op.f("ck_kernel_revision_number_positive")),
        *_people(REVISION),
    )
    op.create_index("ix_kernel_revision_owner_id", REVISION, ["owner_id"])
    op.create_index("ix_kernel_revision_by_id", REVISION, ["by_id"])
    op.create_table(
        TRASH,
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("type", sa.String(80), nullable=False),
        sa.Column("thing_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("fields", postgresql.JSONB(), nullable=False),
        sa.Column(
            "aside", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("holds", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("live", sa.Boolean(), nullable=False),
        _person("owner_id"),
        _person("by_id"),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kernel_trash")),
        sa.UniqueConstraint("type", "thing_id", name=op.f("uq_kernel_trash_type")),
        *_people(TRASH),
    )
    op.create_index("ix_kernel_trash_until", TRASH, ["until"])
    op.create_index("ix_kernel_trash_at", TRASH, ["at", "id"])
    op.create_index("ix_kernel_trash_holds", TRASH, ["holds"], postgresql_using="gin")
    op.create_index("ix_kernel_trash_owner_id", TRASH, ["owner_id"])
    op.create_index("ix_kernel_trash_by_id", TRASH, ["by_id"])


def downgrade() -> None:
    op.drop_table(TRASH)
    op.drop_table(REVISION)
