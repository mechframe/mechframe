"""site-watch (`dev plans/contracts/site-watch.md` §6, decision 0165): the sites that
are watched, each thing looked at on one, and each time one broke. Admins start with
the permission; an owner holds every one.

Revision ID: site_watch_0001
Revises:
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "site_watch_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("site-watch",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds three empty tables and a grant.
destructive = False

PERMISSION = "site-watch.site.manage"

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def _when(name: str, *, needed: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=not needed)


def upgrade() -> None:
    op.create_table(
        "site_watch_site",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("paths", postgresql.JSONB(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("is_on", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        _when("created_at", needed=True),
        _when("picked_at"),
        _when("busy_at"),
        _when("looked_at"),
        _when("asked_at"),
        _when("unreached_at"),
        _when("forms_at"),
        sa.Column("has_forms", sa.Boolean(), nullable=True),
        _when("domain_at"),
        _when("told_from"),
        sa.Column("told_times", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_watch_site")),
        sa.UniqueConstraint("address", name="uq_site_watch_site_address"),
    )
    op.create_table(
        "site_watch_check",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("site_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("key", sa.String(length=200), server_default=sa.text("''"), nullable=False),
        sa.Column("label", sa.String(length=100), server_default=sa.text("''"), nullable=False),
        sa.Column("state", sa.String(length=10), server_default=sa.text("'new'"), nullable=False),
        sa.Column("why", sa.String(length=20), nullable=True),
        sa.Column("status", sa.Integer(), nullable=True),
        sa.Column("detail", sa.String(length=200), nullable=True),
        _when("since"),
        _when("checked_at"),
        sa.Column("took_ms", sa.Integer(), nullable=True),
        _when("until"),
        sa.Column("worked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("doubts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        _when("doubt_from"),
        sa.Column("mark", sa.String(length=32), nullable=True),
        sa.CheckConstraint(
            "kind IN ('page', 'files', 'form', 'certificate', 'domain')",
            name=op.f("ck_site_watch_check_kind_known"),
        ),
        sa.CheckConstraint(
            "state IN ('new', 'good', 'unsure', 'soon', 'broken', 'nothing')",
            name=op.f("ck_site_watch_check_state_known"),
        ),
        sa.ForeignKeyConstraint(
            ["site_id"],
            ["site_watch_site.id"],
            name=op.f("fk_site_watch_check_site_id_site_watch_site"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_watch_check")),
        sa.UniqueConstraint("site_id", "kind", "key", name="uq_site_watch_check_site_id_kind_key"),
    )
    op.create_table(
        "site_watch_trouble",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("site_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("key", sa.String(length=200), server_default=sa.text("''"), nullable=False),
        sa.Column("says", sa.String(length=400), nullable=False),
        sa.Column("why", sa.String(length=20), nullable=False),
        _when("began_at", needed=True),
        _when("ended_at"),
        sa.Column("told_why", sa.String(length=20), nullable=True),
        sa.Column("told_over", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["site_id"],
            ["site_watch_site.id"],
            name=op.f("fk_site_watch_trouble_site_id_site_watch_site"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_watch_trouble")),
    )
    op.create_index(
        "ix_site_watch_trouble_site_id_began_at", "site_watch_trouble", ["site_id", "began_at"]
    )
    op.create_index(
        "uq_site_watch_trouble_open",
        "site_watch_trouble",
        ["site_id", "kind", "key"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.bulk_insert(_grants, [{"role_id": "admin", "permission": PERMISSION}])


def downgrade() -> None:
    op.drop_table("site_watch_trouble")
    op.drop_table("site_watch_check")
    op.drop_table("site_watch_site")
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
