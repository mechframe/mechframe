"""seo (`dev plans/contracts/seo.md` §3, decision 0149): the site's pages as the
last look found them, the share pictures made for them, and the one row that
says how that look went. Admins and editors start with both permissions; an
owner holds every one.

Revision ID: seo_0001
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "seo_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("seo",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds three empty tables and four grants.
destructive = False

PERMISSIONS = ("seo.page.read", "seo.picture.write")
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "seo_page",
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("owner_name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("status", sa.Integer(), nullable=False),
        sa.Column("moved_to", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image", sa.Text(), nullable=True),
        sa.Column("image_from", sa.String(length=5), nullable=True),
        sa.Column("words", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("unsaid", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("says", sa.Text(), nullable=True),
        sa.Column(
            "faults",
            postgresql.ARRAY(sa.String(length=20)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("same_title", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "same_description", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("weight", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("no_picture", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("looked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('page', 'file', 'closed', 'moved', 'none', 'failed')",
            name=op.f("ck_seo_page_kind_known"),
        ),
        sa.CheckConstraint(
            "image_from IS NULL OR image_from IN ('page', 'made', 'site')",
            name=op.f("ck_seo_page_image_from_known"),
        ),
        sa.PrimaryKeyConstraint("path", name=op.f("pk_seo_page")),
    )
    op.create_index("ix_seo_page_weight", "seo_page", [sa.text("weight DESC"), "path"])
    op.create_index("ix_seo_page_title", "seo_page", [sa.text("lower(title)")])
    op.create_index("ix_seo_page_description", "seo_page", [sa.text("md5(lower(description))")])
    op.create_table(
        "seo_picture",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("storage_key", sa.String(length=200), nullable=False),
        sa.Column("says", sa.Text(), nullable=False),
        sa.Column("colours", postgresql.JSONB(), nullable=False),
        sa.Column("by_rule", sa.Boolean(), nullable=False),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("replaced_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_seo_picture")),
    )
    op.create_index(
        "uq_seo_picture_in_use",
        "seo_picture",
        ["path"],
        unique=True,
        postgresql_where=sa.text("replaced_at IS NULL"),
    )
    op.create_index("ix_seo_picture_replaced_at", "seo_picture", ["replaced_at"])
    op.create_table(
        "seo_look",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("looked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_out", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("failed", sa.String(length=10), nullable=True),
        sa.CheckConstraint(
            "failed IS NULL OR failed IN ('not_served', 'error')",
            name=op.f("ck_seo_look_failed_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_seo_look")),
    )
    op.create_index("uq_seo_look_one_row", "seo_look", [sa.text("(true)")], unique=True)
    op.bulk_insert(
        _grants,
        [{"role_id": role, "permission": key} for key in PERMISSIONS for role in ROLES],
    )


def downgrade() -> None:
    op.drop_table("seo_look")
    op.drop_table("seo_picture")
    op.drop_table("seo_page")
    # Every grant of either goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
