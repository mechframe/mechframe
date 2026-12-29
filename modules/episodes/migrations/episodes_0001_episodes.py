"""episodes (`dev plans/contracts/episodes.md` §3): `episodes_episode`, one
row per episode with the kernel's lifecycle columns. Its search documents and
its picture's use live in the kernel's table (`kernel_0014`) and media's, so
this depends on them. Admins and editors are granted
`episodes.episode.manage`; an owner holds every permission.

Revision ID: episodes_0001
Revises:
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from kernel import lifecycle

revision: str = "episodes_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("episodes",)
#: Search (kernel_0014) and media: the downgrade takes back what the episodes
#: left in their tables.
depends_on: str | Sequence[str] | None = ("kernel_0014", "media_0001")

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds one empty table and two grants.
destructive = False

PERMISSION = "episodes.episode.manage"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "episodes_episode",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("video_id", sa.String(length=11), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
        sa.Column("about_type", sa.String(length=80), nullable=True),
        sa.Column("about_id", sa.UUID(), nullable=True),
        sa.Column("image_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *lifecycle.columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_episodes_episode_slug_rule")
        ),
        sa.CheckConstraint("btrim(title) <> ''", name=op.f("ck_episodes_episode_titled")),
        sa.CheckConstraint(
            "char_length(summary) <= 2000", name=op.f("ck_episodes_episode_summary_length")
        ),
        sa.CheckConstraint(
            "video_id ~ '^[A-Za-z0-9_-]{11}$'", name=op.f("ck_episodes_episode_video_id_shape")
        ),
        sa.CheckConstraint(
            "(about_type IS NULL) = (about_id IS NULL)",
            name=op.f("ck_episodes_episode_about_whole"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_episodes_episode_version_positive")),
        sa.CheckConstraint(lifecycle.RULE, name=op.f("ck_episodes_episode_lifecycle")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_episodes_episode")),
        sa.UniqueConstraint("slug", name=op.f("uq_episodes_episode_slug")),
    )
    op.create_index("ix_episodes_episode_live", "episodes_episode", ["status", "date"])
    op.create_index("ix_episodes_episode_about", "episodes_episode", ["about_type", "about_id"])
    op.create_index("ix_episodes_episode_updated_at", "episodes_episode", ["updated_at"])
    op.create_index(
        "ix_episodes_episode_due",
        "episodes_episode",
        ["publish_at"],
        postgresql_where=sa.text("status = 'scheduled'"),
    )
    op.bulk_insert(_grants, [{"role_id": role, "permission": PERMISSION} for role in ROLES])


def downgrade() -> None:
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
    # What the episodes left in the kernel's table and media's, which hold no
    # foreign key to them: their search documents and their pictures' uses.
    op.execute("DELETE FROM kernel_search_document WHERE content_type = 'episodes.episode'")
    op.execute("DELETE FROM media_use WHERE owner LIKE 'episodes.episode:%'")
    op.drop_index("ix_episodes_episode_due", table_name="episodes_episode")
    op.drop_index("ix_episodes_episode_updated_at", table_name="episodes_episode")
    op.drop_index("ix_episodes_episode_about", table_name="episodes_episode")
    op.drop_index("ix_episodes_episode_live", table_name="episodes_episode")
    op.drop_table("episodes_episode")
