"""roster (`dev plans/contracts/roster.md` §3): `roster_profile`, one row per
member; `roster_work`, the things of other modules a profile points at, in
order; `roster_slug_move`, the slugs a shown profile left. Its disciplines,
search documents and photos' uses live in the kernel's tables (`kernel_0013`,
`kernel_0014`) and media's, so this depends on them. Admins and editors are
granted `roster.profile.edit` and `roster.profile.manage`; an owner holds
every permission.

Revision ID: roster_0001
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "roster_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("roster",)
#: The taxonomy (kernel_0013) and search (kernel_0014), and media: the
#: downgrade takes back what the profiles left in their tables.
depends_on: str | Sequence[str] | None = ("kernel_0014", "media_0001")

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds three empty tables and four grants.
destructive = False

PERMISSIONS = ("roster.profile.edit", "roster.profile.manage")
ROLES = ("admin", "editor")
SLUG_RULE = "~ '^[a-z0-9]+(-[a-z0-9]+)*$'"

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "roster_profile",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("line", sa.String(length=80), server_default="", nullable=False),
        sa.Column("bio", sa.Text(), server_default="", nullable=False),
        sa.Column("badge", sa.String(length=30), server_default="", nullable=False),
        sa.Column("photo_id", sa.UUID(), nullable=True),
        sa.Column(
            "links", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("shown", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("on_ring", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"slug {SLUG_RULE}", name=op.f("ck_roster_profile_slug_rule")),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_roster_profile_named")),
        sa.CheckConstraint("char_length(bio) <= 2000", name=op.f("ck_roster_profile_bio_length")),
        sa.CheckConstraint(
            "jsonb_typeof(links) = 'array'", name=op.f("ck_roster_profile_links_list")
        ),
        sa.CheckConstraint("position >= 0", name=op.f("ck_roster_profile_position_positive")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_roster_profile_version_positive")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_roster_profile_user_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roster_profile")),
        sa.UniqueConstraint("slug", name=op.f("uq_roster_profile_slug")),
        sa.UniqueConstraint("user_id", name=op.f("uq_roster_profile_user_id")),
    )
    op.create_index("ix_roster_profile_position", "roster_profile", ["position"])
    op.create_index("ix_roster_profile_updated_at", "roster_profile", ["updated_at"])
    op.create_table(
        "roster_work",
        sa.Column("profile_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("ref_type", sa.String(length=80), nullable=False),
        sa.Column("ref_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("position >= 0", name=op.f("ck_roster_work_position_positive")),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["roster_profile.id"],
            name=op.f("fk_roster_work_profile_id_roster_profile"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("profile_id", "position", name=op.f("pk_roster_work")),
        sa.UniqueConstraint("profile_id", "ref_type", "ref_id", name="uq_roster_work_ref"),
    )
    op.create_index("ix_roster_work_ref", "roster_work", ["ref_type", "ref_id"])
    op.create_table(
        "roster_slug_move",
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("profile_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"slug {SLUG_RULE}", name=op.f("ck_roster_slug_move_slug_rule")),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["roster_profile.id"],
            name=op.f("fk_roster_slug_move_profile_id_roster_profile"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("slug", name=op.f("pk_roster_slug_move")),
    )
    op.create_index(op.f("ix_roster_slug_move_profile_id"), "roster_slug_move", ["profile_id"])
    op.bulk_insert(
        _grants,
        [{"role_id": role, "permission": key} for key in PERMISSIONS for role in ROLES],
    )


def downgrade() -> None:
    # Every grant of them goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    # What the profiles left in the kernel's tables and media's, which hold no
    # foreign key to them: their disciplines, their search documents and their
    # photos' uses.
    op.execute("DELETE FROM kernel_term_link WHERE content_type = 'roster.profile'")
    op.execute("DELETE FROM kernel_search_document WHERE content_type = 'roster.profile'")
    op.execute("DELETE FROM media_use WHERE owner LIKE 'roster.profile:%'")
    op.drop_index(op.f("ix_roster_slug_move_profile_id"), table_name="roster_slug_move")
    op.drop_table("roster_slug_move")
    op.drop_index("ix_roster_work_ref", table_name="roster_work")
    op.drop_table("roster_work")
    op.drop_index("ix_roster_profile_updated_at", table_name="roster_profile")
    op.drop_index("ix_roster_profile_position", table_name="roster_profile")
    op.drop_table("roster_profile")
