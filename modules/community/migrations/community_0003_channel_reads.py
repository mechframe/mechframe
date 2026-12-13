"""Unread counts in the channels (`dev plans/contracts/community-unread.md` §3):
how far each account has read each channel, an empty table, and the index the
counts read a channel's messages by.

Revision ID: community_0003
Revises: community_0002
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "community_0003"
down_revision: str | Sequence[str] | None = "community_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an empty table and an index.
destructive = False


def upgrade() -> None:
    op.create_table(
        "community_channel_read",
        sa.Column("channel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["community_channel.id"],
            name=op.f("fk_community_channel_read_channel_id_community_channel"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_community_channel_read_user_id_auth_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("channel_id", "user_id", name=op.f("pk_community_channel_read")),
    )
    op.create_index(
        op.f("ix_community_channel_read_user_id"), "community_channel_read", ["user_id"]
    )
    op.create_index(
        "ix_community_message_unread",
        "community_message",
        ["channel_id", sa.text("coalesce(told_at, created_at)")],
        postgresql_where=sa.text("thread_id IS NULL AND status = 'shown'"),
    )


def downgrade() -> None:
    op.drop_index("ix_community_message_unread", table_name="community_message")
    op.drop_index(op.f("ix_community_channel_read_user_id"), table_name="community_channel_read")
    op.drop_table("community_channel_read")
