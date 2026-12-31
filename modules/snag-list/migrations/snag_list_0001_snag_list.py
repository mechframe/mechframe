"""snag-list (`dev plans/contracts/snag-list.md` §4, decision 0160): each thing staff
pointed at on the site's pages, and how it stands. Admins and editors start with its
one permission; an owner holds every one.

Revision ID: snag_list_0001
Revises:
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "snag_list_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("snag-list",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an empty table and two grants.
destructive = False

PERMISSION = "snag-list.snag.manage"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def _words(name: str, kind: sa.types.TypeEngine[str]) -> sa.Column[str]:
    return sa.Column(name, kind, server_default=sa.text("''"), nullable=False)


def _when(name: str) -> sa.Column[object]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "snag_list_snag",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("state", sa.String(length=8), server_default=sa.text("'fix'"), nullable=False),
        sa.Column("words", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        _words("query", sa.Text()),
        _words("title", sa.String(length=200)),
        sa.Column("selector", sa.String(length=1000), nullable=True),
        sa.Column("thing", sa.String(length=16), nullable=False),
        _words("says", sa.String(length=120)),
        sa.Column("at_x", sa.Float(), nullable=True),
        sa.Column("at_y", sa.Float(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        _words("theme", sa.String(length=64)),
        _words("device", sa.String(length=80)),
        sa.Column("by", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        _when("made_at"),
        _when("moved_at"),
        sa.CheckConstraint(
            "state IN ('fix', 'check', 'done')", name=op.f("ck_snag_list_snag_state")
        ),
        sa.ForeignKeyConstraint(
            ["by"],
            ["auth_user.id"],
            name=op.f("fk_snag_list_snag_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_snag_list_snag")),
    )
    op.create_index("ix_snag_list_snag_state", "snag_list_snag", ["state", "made_at", "id"])
    op.create_index("ix_snag_list_snag_path", "snag_list_snag", [sa.text("md5(path)")])
    op.create_index(op.f("ix_snag_list_snag_by"), "snag_list_snag", ["by"])
    op.bulk_insert(_grants, [{"role_id": role, "permission": PERMISSION} for role in ROLES])


def downgrade() -> None:
    op.drop_table("snag_list_snag")
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
