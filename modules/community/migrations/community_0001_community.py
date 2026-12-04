"""Community (`dev plans/contracts/community.md` §3): the channels, their
messages, when each person last posted in each (slow mode), and who's online. It makes no channels, and grants
community.channel.manage to admins and editors.

Revision ID: community_0001
Revises:
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "community_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("community",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds four empty tables and the permission's grants.
destructive = False

PERMISSIONS = ("community.channel.manage",)
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)

EMPTY = sa.text("'{}'")


def upgrade() -> None:
    op.create_table(
        "community_channel",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slug", sa.String(length=40), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "read", sa.String(length=8), server_default=sa.text("'everyone'"), nullable=False
        ),
        sa.Column("post", sa.String(length=8), server_default=sa.text("'members'"), nullable=False),
        sa.Column(
            "read_roles",
            postgresql.ARRAY(sa.String(length=64)),
            server_default=EMPTY,
            nullable=False,
        ),
        sa.Column(
            "post_roles",
            postgresql.ARRAY(sa.String(length=64)),
            server_default=EMPTY,
            nullable=False,
        ),
        sa.Column("slow_seconds", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "announces",
            postgresql.ARRAY(sa.String(length=80)),
            server_default=EMPTY,
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_community_channel_slug_shape")
        ),
        sa.CheckConstraint("slug NOT IN ('messages')", name=op.f("ck_community_channel_slug_free")),
        sa.CheckConstraint(
            "read IN ('everyone', 'members', 'roles', 'entitled')",
            name=op.f("ck_community_channel_read_known"),
        ),
        sa.CheckConstraint(
            "post IN ('members', 'roles', 'nobody')", name=op.f("ck_community_channel_post_known")
        ),
        sa.CheckConstraint(
            "slow_seconds BETWEEN 0 AND 21600", name=op.f("ck_community_channel_slow_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_community_channel_version_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_channel")),
        sa.UniqueConstraint("slug", name=op.f("uq_community_channel_slug")),
    )
    op.create_index(op.f("ix_community_channel_position"), "community_channel", ["position"])
    op.create_table(
        "community_message",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("channel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("reply_to_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ref_type", sa.String(length=80), nullable=True),
        sa.Column("ref_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=8), server_default=sa.text("'shown'"), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("told_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("length(body) <= 2000", name=op.f("ck_community_message_body_short")),
        sa.CheckConstraint(
            "status IN ('shown', 'held', 'hidden', 'removed')",
            name=op.f("ck_community_message_status_known"),
        ),
        sa.CheckConstraint(
            "(ref_type IS NULL) = (ref_id IS NULL)", name=op.f("ck_community_message_ref_whole")
        ),
        sa.CheckConstraint(
            "ref_type IS NULL OR body IS NULL", name=op.f("ck_community_message_ref_no_body")
        ),
        sa.CheckConstraint(
            "body IS NOT NULL OR status = 'removed' OR ref_type IS NOT NULL",
            name=op.f("ck_community_message_body_kept"),
        ),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["community_channel.id"],
            name=op.f("fk_community_message_channel_id_community_channel"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["auth_user.id"],
            name=op.f("fk_community_message_author_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reply_to_id"],
            ["community_message.id"],
            name=op.f("fk_community_message_reply_to_id_community_message"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["thread_id"],
            ["community_message.id"],
            name=op.f("fk_community_message_thread_id_community_message"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_message")),
        sa.UniqueConstraint(
            "channel_id", "ref_type", "ref_id", name="uq_community_message_once_per_thing"
        ),
    )
    op.create_index(
        "ix_community_message_page",
        "community_message",
        ["channel_id", "thread_id", "created_at", "id"],
    )
    op.create_index(
        "ix_community_message_author",
        "community_message",
        ["author_id", "channel_id", "created_at"],
    )
    op.create_index(op.f("ix_community_message_reply_to_id"), "community_message", ["reply_to_id"])
    op.create_index(op.f("ix_community_message_thread_id"), "community_message", ["thread_id"])
    op.create_table(
        "community_last_post",
        sa.Column("channel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["community_channel.id"],
            name=op.f("fk_community_last_post_channel_id_community_channel"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_community_last_post_user_id_auth_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("channel_id", "user_id", name=op.f("pk_community_last_post")),
    )
    op.create_index(op.f("ix_community_last_post_user_id"), "community_last_post", ["user_id"])
    op.create_table(
        "community_presence",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_community_presence_user_id_auth_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_community_presence")),
    )
    op.create_index(op.f("ix_community_presence_seen_at"), "community_presence", ["seen_at"])
    op.bulk_insert(
        _grants,
        [{"role_id": role, "permission": key} for key in PERMISSIONS for role in ROLES],
    )


def downgrade() -> None:
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    op.drop_index(op.f("ix_community_presence_seen_at"), table_name="community_presence")
    op.drop_table("community_presence")
    op.drop_index(op.f("ix_community_last_post_user_id"), table_name="community_last_post")
    op.drop_table("community_last_post")
    op.drop_index(op.f("ix_community_message_thread_id"), table_name="community_message")
    op.drop_index(op.f("ix_community_message_reply_to_id"), table_name="community_message")
    op.drop_index("ix_community_message_author", table_name="community_message")
    op.drop_index("ix_community_message_page", table_name="community_message")
    op.drop_table("community_message")
    op.drop_index(op.f("ix_community_channel_position"), table_name="community_channel")
    op.drop_table("community_channel")
