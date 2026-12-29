"""swap-picker (`dev plans/contracts/swap-picker.md` §3): `swap_picker_picker`,
one row per place with the kernel's lifecycle columns, and
`swap_picker_choice`, its choices. Admins and editors are granted
`swap-picker.picker.manage`; no role is given `swap-picker.picker.publish`, so
only owners, who hold every permission, put a picker live until an owner gives
it to someone.

Revision ID: swap_picker_0001
Revises:
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from kernel import lifecycle

revision: str = "swap_picker_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("swap-picker",)
#: The roles' permissions, which this grants one of.
depends_on: str | Sequence[str] | None = ("kernel_0014",)

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty tables and two grants.
destructive = False

MANAGE = "swap-picker.picker.manage"
PUBLISH = "swap-picker.picker.publish"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "swap_picker_picker",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("place", sa.String(length=80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), server_default="", nullable=False),
        sa.Column("lead", sa.String(length=300), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *lifecycle.columns(),
        sa.CheckConstraint("version >= 1", name=op.f("ck_swap_picker_picker_version_positive")),
        sa.CheckConstraint(
            "status <> 'scheduled'", name=op.f("ck_swap_picker_picker_never_scheduled")
        ),
        sa.CheckConstraint(lifecycle.RULE, name=op.f("ck_swap_picker_picker_lifecycle")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_swap_picker_picker")),
        sa.UniqueConstraint("place", name=op.f("uq_swap_picker_picker_place")),
    )
    op.create_index(
        "ix_swap_picker_picker_due",
        "swap_picker_picker",
        ["publish_at"],
        postgresql_where=sa.text("status = 'scheduled'"),
    )
    op.create_table(
        "swap_picker_choice",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("picker_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("render", sa.String(length=80), nullable=True),
        sa.Column("image_id", sa.UUID(), nullable=True),
        sa.Column("blink_image_id", sa.UUID(), nullable=True),
        sa.Column("color", sa.String(length=80), nullable=True),
        sa.Column("notes", postgresql.JSONB(), nullable=False),
        sa.Column("allergens_heading", sa.String(length=40), server_default="", nullable=False),
        sa.Column("allergens", sa.Text(), server_default="", nullable=False),
        sa.Column("about_type", sa.String(length=80), nullable=True),
        sa.Column("about_id", sa.UUID(), nullable=True),
        sa.Column("about_seen", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_swap_picker_choice_named")),
        sa.CheckConstraint(
            "char_length(allergens) <= 500", name=op.f("ck_swap_picker_choice_allergens_length")
        ),
        sa.CheckConstraint(
            "render IS NULL OR image_id IS NULL", name=op.f("ck_swap_picker_choice_one_picture")
        ),
        sa.CheckConstraint(
            "blink_image_id IS NULL OR image_id IS NOT NULL",
            name=op.f("ck_swap_picker_choice_blink_with_photo"),
        ),
        sa.CheckConstraint("position >= 0", name=op.f("ck_swap_picker_choice_position_positive")),
        sa.CheckConstraint(
            "jsonb_typeof(notes) = 'array'", name=op.f("ck_swap_picker_choice_notes_list")
        ),
        sa.CheckConstraint(
            "(about_type IS NULL) = (about_id IS NULL)",
            name=op.f("ck_swap_picker_choice_about_whole"),
        ),
        sa.ForeignKeyConstraint(
            ["picker_id"],
            ["swap_picker_picker.id"],
            name=op.f("fk_swap_picker_choice_picker_id_swap_picker_picker"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_swap_picker_choice")),
        sa.UniqueConstraint(
            "picker_id",
            "position",
            name="uq_swap_picker_choice_position",
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    op.bulk_insert(_grants, [{"role_id": role, "permission": MANAGE} for role in ROLES])


def downgrade() -> None:
    # Every grant of either goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_([MANAGE, PUBLISH])))
    op.drop_table("swap_picker_choice")
    op.drop_index("ix_swap_picker_picker_due", table_name="swap_picker_picker")
    op.drop_table("swap_picker_picker")
