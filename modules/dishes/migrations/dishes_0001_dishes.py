"""dishes (`dev plans/contracts/dishes.md` §3): `dishes_dish`, one row per
dish, published only once it's signed off; `dishes_part`, what it's made of
and the job each does; `dishes_version`, the versions that exist, each with an
id other modules point at. No column holds an amount (decision 0124). Its
search documents and photos' uses live in the kernel's table (`kernel_0014`)
and media's, so this depends on them. Admins and editors are granted
`dishes.dish.manage`. `dishes.dish.sign_off` is granted to no role: an owner
holds every permission, and gives it to a role on Roles.

Revision ID: dishes_0001
Revises:
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from kernel import lifecycle

revision: str = "dishes_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("dishes",)
#: The accounts and search (kernel_0014) and media: the downgrade takes back
#: what the dishes left in their tables.
depends_on: str | Sequence[str] | None = ("kernel_0014", "media_0001")

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds three empty tables and two grants.
destructive = False

PERMISSIONS = ("dishes.dish.manage", "dishes.dish.sign_off")
ROLES = ("admin", "editor")
ONE_PICTURE = "render IS NULL OR image_id IS NULL"
BLINK_WITH_PHOTO = "blink_image_id IS NULL OR image_id IS NOT NULL"

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "dishes_dish",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("tagline", sa.String(length=160), server_default="", nullable=False),
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
        sa.Column("allergens", sa.Text(), server_default="", nullable=False),
        sa.Column("render", sa.String(length=80), nullable=True),
        sa.Column("image_id", sa.UUID(), nullable=True),
        sa.Column("blink_image_id", sa.UUID(), nullable=True),
        sa.Column("color", sa.String(length=80), nullable=True),
        sa.Column("home", sa.String(length=80), nullable=True),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("signed_off_by", sa.UUID(), nullable=True),
        sa.Column("signed_off_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *lifecycle.columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_dishes_dish_slug_rule")
        ),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_dishes_dish_named")),
        sa.CheckConstraint(
            "char_length(summary) <= 600", name=op.f("ck_dishes_dish_summary_length")
        ),
        sa.CheckConstraint(
            "char_length(allergens) <= 500", name=op.f("ck_dishes_dish_allergens_length")
        ),
        sa.CheckConstraint(ONE_PICTURE, name=op.f("ck_dishes_dish_one_picture")),
        sa.CheckConstraint(BLINK_WITH_PHOTO, name=op.f("ck_dishes_dish_blink_with_photo")),
        sa.CheckConstraint("position >= 0", name=op.f("ck_dishes_dish_position_positive")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_dishes_dish_version_positive")),
        sa.CheckConstraint(
            "status <> 'published' OR signed_off_at IS NOT NULL",
            name=op.f("ck_dishes_dish_signed_off"),
        ),
        sa.CheckConstraint("status <> 'scheduled'", name=op.f("ck_dishes_dish_never_scheduled")),
        sa.CheckConstraint(
            "signed_off_by IS NULL OR signed_off_at IS NOT NULL",
            name=op.f("ck_dishes_dish_sign_off_dated"),
        ),
        sa.ForeignKeyConstraint(
            ["signed_off_by"],
            ["auth_user.id"],
            name=op.f("fk_dishes_dish_signed_off_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dishes_dish")),
        sa.UniqueConstraint("slug", name=op.f("uq_dishes_dish_slug")),
        *lifecycle.table_args("dishes_dish"),
    )
    op.create_index("ix_dishes_dish_position", "dishes_dish", ["position"])
    op.create_index("ix_dishes_dish_updated_at", "dishes_dish", ["updated_at"])
    op.create_index("ix_dishes_dish_signed_off_by", "dishes_dish", ["signed_off_by"])
    op.create_table(
        "dishes_part",
        sa.Column("dish_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("job", sa.String(length=160), server_default="", nullable=False),
        sa.Column("render", sa.String(length=80), nullable=True),
        sa.Column("image_id", sa.UUID(), nullable=True),
        sa.Column("blink_image_id", sa.UUID(), nullable=True),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_dishes_part_named")),
        sa.CheckConstraint(ONE_PICTURE, name=op.f("ck_dishes_part_one_picture")),
        sa.CheckConstraint(BLINK_WITH_PHOTO, name=op.f("ck_dishes_part_blink_with_photo")),
        sa.CheckConstraint("position >= 0", name=op.f("ck_dishes_part_position_positive")),
        sa.ForeignKeyConstraint(
            ["dish_id"],
            ["dishes_dish.id"],
            name=op.f("fk_dishes_part_dish_id_dishes_dish"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("dish_id", "position", name=op.f("pk_dishes_part")),
    )
    op.create_table(
        "dishes_version",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("dish_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("change", sa.String(length=200), server_default="", nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_dishes_version_named")),
        sa.CheckConstraint("position >= 0", name=op.f("ck_dishes_version_position_positive")),
        sa.ForeignKeyConstraint(
            ["dish_id"],
            ["dishes_dish.id"],
            name=op.f("fk_dishes_version_dish_id_dishes_dish"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dishes_version")),
        sa.UniqueConstraint(
            "dish_id",
            "position",
            name="uq_dishes_version_position",
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    op.bulk_insert(
        _grants, [{"role_id": role, "permission": "dishes.dish.manage"} for role in ROLES]
    )


def downgrade() -> None:
    # Every grant of them goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    # What the dishes left in the kernel's table and media's, which hold no
    # foreign key to them: their search documents and their photos' uses.
    op.execute("DELETE FROM kernel_search_document WHERE content_type = 'dishes.dish'")
    op.execute("DELETE FROM media_use WHERE owner LIKE 'dishes.dish:%'")
    op.drop_table("dishes_version")
    op.drop_table("dishes_part")
    op.drop_index("ix_dishes_dish_signed_off_by", table_name="dishes_dish")
    op.drop_index("ix_dishes_dish_updated_at", table_name="dishes_dish")
    op.drop_index("ix_dishes_dish_position", table_name="dishes_dish")
    op.drop_table("dishes_dish")
