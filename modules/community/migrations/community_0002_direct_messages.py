"""Direct messages (`dev plans/contracts/community-dms.md` §3): one conversation
per pair of accounts, its messages, and who blocked whom. Three empty tables.

Revision ID: community_0002
Revises: community_0001
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "community_0002"
down_revision: str | Sequence[str] | None = "community_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds three empty tables; downgrading drops them.
destructive = False


def upgrade() -> None:
    op.create_table(
        "community_conversation",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("a_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("b_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("a_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("b_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("a_id < b_id", name=op.f("ck_community_conversation_pair_ordered")),
        sa.ForeignKeyConstraint(
            ["a_id"],
            ["auth_user.id"],
            name=op.f("fk_community_conversation_a_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["b_id"],
            ["auth_user.id"],
            name=op.f("fk_community_conversation_b_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_conversation")),
        sa.UniqueConstraint("a_id", "b_id", name="uq_community_conversation_pair"),
    )
    op.create_index(op.f("ix_community_conversation_b_id"), "community_conversation", ["b_id"])
    op.create_index(
        op.f("ix_community_conversation_last_at"), "community_conversation", ["last_at"]
    )
    op.create_table(
        "community_dm",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("reply_to_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=8), server_default=sa.text("'shown'"), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("shown_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("length(body) <= 2000", name=op.f("ck_community_dm_body_short")),
        sa.CheckConstraint(
            "status IN ('shown', 'held', 'hidden')", name=op.f("ck_community_dm_status_known")
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["community_conversation.id"],
            name=op.f("fk_community_dm_conversation_id_community_conversation"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["auth_user.id"],
            name=op.f("fk_community_dm_author_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reply_to_id"],
            ["community_dm.id"],
            name=op.f("fk_community_dm_reply_to_id_community_dm"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_dm")),
    )
    op.create_index("ix_community_dm_page", "community_dm", ["conversation_id", "created_at", "id"])
    op.create_index("ix_community_dm_author", "community_dm", ["author_id", "created_at"])
    op.create_index(op.f("ix_community_dm_reply_to_id"), "community_dm", ["reply_to_id"])
    op.create_table(
        "community_block",
        sa.Column("blocker_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("blocked_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("blocker_id <> blocked_id", name=op.f("ck_community_block_not_oneself")),
        sa.ForeignKeyConstraint(
            ["blocker_id"],
            ["auth_user.id"],
            name=op.f("fk_community_block_blocker_id_auth_user"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["blocked_id"],
            ["auth_user.id"],
            name=op.f("fk_community_block_blocked_id_auth_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("blocker_id", "blocked_id", name=op.f("pk_community_block")),
    )
    op.create_index(op.f("ix_community_block_blocked_id"), "community_block", ["blocked_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_community_block_blocked_id"), table_name="community_block")
    op.drop_table("community_block")
    op.drop_index(op.f("ix_community_dm_reply_to_id"), table_name="community_dm")
    op.drop_index("ix_community_dm_author", table_name="community_dm")
    op.drop_index("ix_community_dm_page", table_name="community_dm")
    op.drop_table("community_dm")
    op.drop_index(op.f("ix_community_conversation_last_at"), table_name="community_conversation")
    op.drop_index(op.f("ix_community_conversation_b_id"), table_name="community_conversation")
    op.drop_table("community_conversation")
