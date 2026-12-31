"""link-check (`dev plans/contracts/link-check.md` §4, decision 0150): each address
the site's pages point at and how it stands, the pages it's on, and the one row
that says how the last look went. Admins and editors start with both
permissions; an owner holds every one.

Revision ID: link_check_0001
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "link_check_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("link-check",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds three empty tables and four grants.
destructive = False

PERMISSIONS = ("link-check.link.read", "link-check.link.write")
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def _when(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def upgrade() -> None:
    op.create_table(
        "link_check_link",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("inside", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(length=10), server_default=sa.text("'new'"), nullable=False),
        sa.Column("why", sa.String(length=20), nullable=True),
        sa.Column("status", sa.Integer(), nullable=True),
        _when("since"),
        sa.Column("fine_why", sa.String(length=20), nullable=True),
        sa.Column("seen_why", sa.String(length=20), nullable=True),
        _when("seen_from"),
        sa.Column("seen_times", sa.Integer(), server_default=sa.text("0"), nullable=False),
        _when("asked_at"),
        _when("due_at"),
        sa.CheckConstraint(
            "state IN ('new', 'good', 'unsure', 'broken')",
            name=op.f("ck_link_check_link_state_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_link_check_link")),
    )
    op.create_index("uq_link_check_link_address", "link_check_link", ["address"], unique=True)
    op.create_index(
        "ix_link_check_link_due_at",
        "link_check_link",
        ["due_at"],
        postgresql_where=sa.text("NOT inside"),
    )
    op.create_table(
        "link_check_use",
        sa.Column("link_id", sa.UUID(), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("says", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("page_title", sa.Text(), nullable=False),
        sa.Column("owner_name", sa.String(length=200), nullable=False),
        sa.CheckConstraint(
            "kind IN ('link', 'picture', 'share')", name=op.f("ck_link_check_use_kind_known")
        ),
        sa.ForeignKeyConstraint(
            ["link_id"],
            ["link_check_link.id"],
            name=op.f("fk_link_check_use_link_id_link_check_link"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("link_id", "path", "kind", name=op.f("pk_link_check_use")),
    )
    op.create_index("ix_link_check_use_path", "link_check_use", ["path"])
    op.create_table(
        "link_check_look",
        sa.Column("id", sa.UUID(), nullable=False),
        _when("asked_at"),
        _when("started_at"),
        _when("ended_at"),
        _when("looked_at"),
        sa.Column("failed", sa.String(length=10), nullable=True),
        sa.Column("pages", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("pages_over", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("links_over", sa.Integer(), server_default=sa.text("0"), nullable=False),
        _when("asking_at"),
        _when("reached_at"),
        sa.CheckConstraint(
            "failed IS NULL OR failed IN ('not_served', 'error')",
            name=op.f("ck_link_check_look_failed_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_link_check_look")),
    )
    op.create_index(
        "uq_link_check_look_one_row", "link_check_look", [sa.text("(true)")], unique=True
    )
    op.bulk_insert(
        _grants,
        [{"role_id": role, "permission": key} for key in PERMISSIONS for role in ROLES],
    )


def downgrade() -> None:
    op.drop_table("link_check_look")
    op.drop_table("link_check_use")
    op.drop_table("link_check_link")
    # Every grant of either goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
