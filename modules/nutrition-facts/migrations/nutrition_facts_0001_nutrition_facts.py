"""nutrition-facts (`dev plans/contracts/nutrition-facts.md` §3):
`nutrition_facts_panel`, one row per panel with the kernel's lifecycle
columns. Admins and editors are granted `nutrition-facts.panel.manage`; no
role is given `nutrition-facts.panel.publish`, so only owners, who hold every
permission, put a panel live until an owner gives it to someone.

Revision ID: nutrition_facts_0001
Revises:
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from kernel import lifecycle

revision: str = "nutrition_facts_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("nutrition-facts",)
#: The roles' permissions, which this grants one of.
depends_on: str | Sequence[str] | None = ("kernel_0014",)

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds one empty table and two grants.
destructive = False

MANAGE = "nutrition-facts.panel.manage"
PUBLISH = "nutrition-facts.panel.publish"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "nutrition_facts_panel",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("about_type", sa.String(length=80), nullable=False),
        sa.Column("about_id", sa.UUID(), nullable=False),
        sa.Column("about_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("serving", sa.String(length=80), server_default="", nullable=False),
        sa.Column("sources", postgresql.JSONB(), nullable=False),
        sa.Column("amounts", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *lifecycle.columns(),
        sa.CheckConstraint(
            "jsonb_typeof(sources) = 'array'", name=op.f("ck_nutrition_facts_panel_sources_list")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(amounts) = 'object'",
            name=op.f("ck_nutrition_facts_panel_amounts_object"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_nutrition_facts_panel_version_positive")),
        sa.CheckConstraint(lifecycle.RULE, name=op.f("ck_nutrition_facts_panel_lifecycle")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_nutrition_facts_panel")),
        sa.UniqueConstraint("about_type", "about_id", name="uq_nutrition_facts_panel_about"),
    )
    op.create_index(
        "ix_nutrition_facts_panel_due",
        "nutrition_facts_panel",
        ["publish_at"],
        postgresql_where=sa.text("status = 'scheduled'"),
    )
    op.bulk_insert(_grants, [{"role_id": role, "permission": MANAGE} for role in ROLES])


def downgrade() -> None:
    # Every grant of either goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_([MANAGE, PUBLISH])))
    op.drop_index("ix_nutrition_facts_panel_due", table_name="nutrition_facts_panel")
    op.drop_table("nutrition_facts_panel")
