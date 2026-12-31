"""hours (`dev plans/contracts/hours.md` §4, decision 0162): each day, or run of days, that
isn't like the week. Admins and editors start with its one permission; an owner holds
every one.

Revision ID: hours_0001
Revises:
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "hours_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("hours",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds one empty table and two grants.
destructive = False

PERMISSION = "hours.hours.manage"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def _words(name: str, most: int) -> sa.Column[str]:
    return sa.Column(name, sa.String(length=most), server_default=sa.text("''"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "hours_day",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("first_on", sa.Date(), nullable=False),
        sa.Column("last_on", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column(
            "hours", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        _words("name", 80),
        _words("note", 200),
        sa.Column("switch", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "made_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("last_on >= first_on", name=op.f("ck_hours_day_run")),
        sa.CheckConstraint("kind IN ('closed', 'hours', 'usual')", name=op.f("ck_hours_day_kind")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hours_day")),
    )
    op.create_index("uq_hours_day_run", "hours_day", ["first_on", "last_on", "switch"], unique=True)
    op.create_index("ix_hours_day_last_on", "hours_day", ["last_on"])
    op.bulk_insert(_grants, [{"role_id": role, "permission": PERMISSION} for role in ROLES])


def downgrade() -> None:
    op.drop_table("hours_day")
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
