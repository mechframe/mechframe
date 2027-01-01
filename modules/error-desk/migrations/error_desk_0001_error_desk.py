"""error-desk (`dev plans/contracts/error-desk.md` §5, decision 0166): the errors visitors'
browsers hit, one row each however often it happens. Admins start with the permission; an
owner holds every one.

Revision ID: error_desk_0001
Revises:
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "error_desk_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("error-desk",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an empty table and a grant.
destructive = False

PERMISSION = "error-desk.error.manage"

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def _words(name: str, length: int) -> sa.Column[str]:
    return sa.Column(name, sa.String(length), server_default=sa.text("''"), nullable=False)


def _list(name: str) -> sa.Column[object]:
    return sa.Column(name, postgresql.JSONB(), server_default=sa.text("'[]'"), nullable=False)


def _when(name: str, *, needed: bool = True) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=not needed)


def upgrade() -> None:
    op.create_table(
        "error_desk_error",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("mark", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=7), server_default=sa.text("'open'"), nullable=False),
        sa.Column("saw", sa.String(length=7), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("message", sa.String(length=300), nullable=False),
        _words("part", 120),
        _words("file", 400),
        sa.Column("line", sa.Integer(), nullable=True),
        sa.Column("at_column", sa.Integer(), nullable=True),
        _words("code", 200),
        sa.Column("mapped", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        _list("frames"),
        _list("pages"),
        _list("browsers"),
        sa.Column("times", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("build", sa.String(length=200), nullable=False),
        sa.Column("fixed_build", sa.String(length=200), nullable=True),
        _when("first_at"),
        _when("last_at"),
        _when("back_at", needed=False),
        sa.CheckConstraint(
            "state IN ('open', 'fixed', 'ignored')", name=op.f("ck_error_desk_error_state_known")
        ),
        sa.CheckConstraint(
            "saw IN ('page', 'part', 'nothing')", name=op.f("ck_error_desk_error_saw_known")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_error_desk_error")),
        sa.UniqueConstraint("mark", name="uq_error_desk_error_mark"),
    )
    op.create_index(
        "ix_error_desk_error_state_last_at_id", "error_desk_error", ["state", "last_at", "id"]
    )
    op.bulk_insert(_grants, [{"role_id": "admin", "permission": PERMISSION}])


def downgrade() -> None:
    op.drop_table("error_desk_error")
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
