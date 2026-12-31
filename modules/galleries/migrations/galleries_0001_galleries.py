"""galleries (`dev plans/contracts/galleries.md` §3): `galleries_album`, one
row per album with the kernel's lifecycle columns, and `galleries_photo`, one
per photo of one. The albums' search documents and their photos' uses live in
the kernel's table (`kernel_0014`) and media's, so this depends on them.
Admins and editors are granted `galleries.album.manage`; an owner holds every
permission.

Revision ID: galleries_0001
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from kernel import lifecycle

revision: str = "galleries_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("galleries",)
#: Search (kernel_0014) and media: the downgrade takes back what the albums
#: left in their tables.
depends_on: str | Sequence[str] | None = ("kernel_0014", "media_0001")

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty tables and two grants.
destructive = False

PERMISSION = "galleries.album.manage"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "galleries_album",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("place", sa.String(length=120), server_default="", nullable=False),
        sa.Column("credit", sa.String(length=120), server_default="", nullable=False),
        sa.Column("about", sa.Text(), server_default="", nullable=False),
        sa.Column("cover_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *lifecycle.columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_galleries_album_slug_rule")
        ),
        sa.CheckConstraint("btrim(title) <> ''", name=op.f("ck_galleries_album_titled")),
        sa.CheckConstraint(
            "char_length(about) <= 2000", name=op.f("ck_galleries_album_about_length")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_galleries_album_version_positive")),
        sa.CheckConstraint(lifecycle.RULE, name=op.f("ck_galleries_album_lifecycle")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_galleries_album")),
        sa.UniqueConstraint("slug", name=op.f("uq_galleries_album_slug")),
    )
    op.create_index("ix_galleries_album_live", "galleries_album", ["status", "date"])
    op.create_index("ix_galleries_album_updated_at", "galleries_album", ["updated_at"])
    op.create_index(
        "ix_galleries_album_due",
        "galleries_album",
        ["publish_at"],
        postgresql_where=sa.text("status = 'scheduled'"),
    )
    op.create_table(
        "galleries_photo",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("album_id", sa.UUID(), nullable=False),
        sa.Column("image_id", sa.UUID(), nullable=False),
        sa.Column("caption", sa.String(length=300), server_default="", nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("position >= 1", name=op.f("ck_galleries_photo_position_from_one")),
        sa.ForeignKeyConstraint(
            ["album_id"],
            ["galleries_album.id"],
            name=op.f("fk_galleries_photo_album_id_galleries_album"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_galleries_photo")),
        sa.UniqueConstraint("album_id", "image_id", name="uq_galleries_photo_image"),
        sa.UniqueConstraint(
            "album_id",
            "position",
            name="uq_galleries_photo_position",
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    op.bulk_insert(_grants, [{"role_id": role, "permission": PERMISSION} for role in ROLES])


def downgrade() -> None:
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
    # What the albums left in the kernel's table and media's, which hold no
    # foreign key to them: their search documents and their photos' uses.
    op.execute("DELETE FROM kernel_search_document WHERE content_type = 'galleries.album'")
    op.execute("DELETE FROM media_use WHERE owner LIKE 'galleries.album:%'")
    op.drop_table("galleries_photo")
    op.drop_index("ix_galleries_album_due", table_name="galleries_album")
    op.drop_index("ix_galleries_album_updated_at", table_name="galleries_album")
    op.drop_index("ix_galleries_album_live", table_name="galleries_album")
    op.drop_table("galleries_album")
