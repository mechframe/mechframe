"""Pinned messages in the channels (`dev plans/contracts/community-pins.md` §3):
when a message was pinned and by whom, both null until someone pins it, and the
index a channel's pins are read by.

Revision ID: community_0004
Revises: community_0003
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "community_0004"
down_revision: str | Sequence[str] | None = "community_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty columns, a check and two indexes.
destructive = False


def upgrade() -> None:
    op.add_column(
        "community_message", sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "community_message", sa.Column("pinned_by", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_community_message_pinned_by_auth_user"),
        "community_message",
        "auth_user",
        ["pinned_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_community_message_pin_shown"),
        "community_message",
        "pinned_at IS NULL OR (thread_id IS NULL AND status = 'shown')",
    )
    op.create_index(op.f("ix_community_message_pinned_by"), "community_message", ["pinned_by"])
    op.create_index(
        "ix_community_message_pinned",
        "community_message",
        ["channel_id", "pinned_at"],
        postgresql_where=sa.text("pinned_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_community_message_pinned", table_name="community_message")
    op.drop_index(op.f("ix_community_message_pinned_by"), table_name="community_message")
    op.drop_constraint(op.f("ck_community_message_pin_shown"), "community_message", type_="check")
    op.drop_constraint(
        op.f("fk_community_message_pinned_by_auth_user"), "community_message", type_="foreignkey"
    )
    op.drop_column("community_message", "pinned_by")
    op.drop_column("community_message", "pinned_at")
