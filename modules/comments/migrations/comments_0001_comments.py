"""Comments (`dev plans/contracts/comments.md` §3): each comment and reply under
a thing, named by its content type and id, and the guests' addresses.

Revision ID: comments_0001
Revises:
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "comments_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("comments",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty tables and the permission's grants.
destructive = False

PERMISSIONS = ("comments.comment.approve",)
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)

STATUSES = "'waiting', 'approved', 'rejected', 'spam', 'hidden', 'removed'"


def upgrade() -> None:
    op.create_table(
        "comments_guest",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("email_normal", sa.String(length=254), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("token_sealed", sa.Text(), nullable=True),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comments_guest")),
        sa.UniqueConstraint("email_normal", name=op.f("uq_comments_guest_email_normal")),
    )
    op.create_index(op.f("ix_comments_guest_token_hash"), "comments_guest", ["token_hash"])
    op.create_table(
        "comments_comment",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_type", sa.String(length=80), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("guest_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("guest_name", sa.String(length=80), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("html", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("reason", sa.String(length=40), nullable=True),
        sa.Column("email_replies", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "target_type ~ '^[a-z][a-z0-9-]*\\.[a-z][a-z0-9_]*$'",
            name=op.f("ck_comments_comment_target_type_known"),
        ),
        sa.CheckConstraint(
            f"status IN ({STATUSES})", name=op.f("ck_comments_comment_status_known")
        ),
        sa.CheckConstraint("length(body) <= 2000", name=op.f("ck_comments_comment_body_short")),
        sa.CheckConstraint(
            "author_id IS NULL OR guest_id IS NULL", name=op.f("ck_comments_comment_one_author")
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["comments_comment.id"],
            name=op.f("fk_comments_comment_parent_id_comments_comment"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["auth_user.id"],
            name=op.f("fk_comments_comment_author_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["guest_id"],
            ["comments_guest.id"],
            name=op.f("fk_comments_comment_guest_id_comments_guest"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comments_comment")),
    )
    op.create_index(op.f("ix_comments_comment_parent_id"), "comments_comment", ["parent_id"])
    op.create_index(op.f("ix_comments_comment_author_id"), "comments_comment", ["author_id"])
    op.create_index(op.f("ix_comments_comment_guest_id"), "comments_comment", ["guest_id"])
    op.create_index(
        "ix_comments_comment_thing",
        "comments_comment",
        ["target_type", "target_id", "status", "created_at"],
    )
    op.create_index("ix_comments_comment_queue", "comments_comment", ["status", "created_at"])
    op.bulk_insert(
        _grants,
        [{"role_id": role, "permission": key} for key in PERMISSIONS for role in ROLES],
    )


def downgrade() -> None:
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    op.drop_index("ix_comments_comment_queue", table_name="comments_comment")
    op.drop_index("ix_comments_comment_thing", table_name="comments_comment")
    op.drop_index(op.f("ix_comments_comment_guest_id"), table_name="comments_comment")
    op.drop_index(op.f("ix_comments_comment_author_id"), table_name="comments_comment")
    op.drop_index(op.f("ix_comments_comment_parent_id"), table_name="comments_comment")
    op.drop_table("comments_comment")
    op.drop_index(op.f("ix_comments_guest_token_hash"), table_name="comments_guest")
    op.drop_table("comments_guest")
