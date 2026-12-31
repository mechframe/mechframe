"""redirects (`dev plans/contracts/redirects.md` §4, decision 0154): each old address
and where it goes, and each address asked for that leads nowhere. Admins and
editors start with its one permission; an owner holds every one.

Revision ID: redirects_0001
Revises:
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "redirects_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("redirects",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty tables and two grants.
destructive = False

PERMISSION = "redirects.redirect.manage"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def _count(name: str, start: str = "0") -> sa.Column[int]:
    return sa.Column(name, sa.Integer(), server_default=sa.text(start), nullable=False)


def _flag(name: str) -> sa.Column[bool]:
    return sa.Column(name, sa.Boolean(), server_default=sa.text("false"), nullable=False)


def _when(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False)


def upgrade() -> None:
    op.create_table(
        "redirects_redirect",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("old", sa.String(length=500), nullable=False),
        sa.Column("key", sa.String(length=500), nullable=False),
        _flag("under"),
        _flag("rest"),
        sa.Column("to", sa.Text(), nullable=False),
        _count("used"),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        _count("version", "1"),
        sa.Column(
            "made_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_redirects_redirect")),
    )
    op.create_index("uq_redirects_redirect_key", "redirects_redirect", ["key"], unique=True)
    op.create_index("ix_redirects_redirect_made_at", "redirects_redirect", ["made_at", "id"])
    op.create_table(
        "redirects_missed",
        sa.Column("path", sa.String(length=500), nullable=False),
        _count("people"),
        _count("searches"),
        _when("first_at"),
        _when("last_at"),
        _count("week", "1"),
        _when("week_from"),
        _flag("left"),
        sa.PrimaryKeyConstraint("path", name=op.f("pk_redirects_missed")),
    )
    op.bulk_insert(_grants, [{"role_id": role, "permission": PERMISSION} for role in ROLES])


def downgrade() -> None:
    op.drop_table("redirects_missed")
    op.drop_table("redirects_redirect")
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
