"""review-requests (`dev plans/contracts/review-requests.md` §5, decision 0152):
the customers to ask or asked, and the don't-ask list. Admins are granted
`review-requests.request.manage`. No role is given
`review-requests.sending.switch`: only an owner, who holds every permission,
can start sending until an owner gives it to someone.

Revision ID: review_requests_0001
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "review_requests_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("review-requests",)
#: The accounts and the roles' permissions.
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty tables and one grant.
destructive = False

PERMISSIONS = ("review-requests.request.manage", "review-requests.sending.switch")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "review_requests_request",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("email_normal", sa.String(length=254), nullable=False),
        sa.Column("about", sa.String(length=120), server_default="", nullable=False),
        sa.Column("done_on", sa.Date(), nullable=False),
        sa.Column("state", sa.String(length=16), server_default="waiting", nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("remind_on", sa.Date(), nullable=True),
        sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("problem", sa.String(length=40), nullable=True),
        sa.Column("message_id", sa.String(length=300), nullable=True),
        sa.Column("reminder_id", sa.String(length=300), nullable=True),
        sa.Column("source", sa.String(length=64), server_default="staff", nullable=False),
        sa.Column("key", sa.String(length=100), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "state IN ('waiting', 'held', 'asked', 'reviewed', 'stopped', 'removed')",
            name=op.f("ck_review_requests_request_state_known"),
        ),
        sa.CheckConstraint(
            "(btrim(name) = '') = (state = 'removed')",
            name=op.f("ck_review_requests_request_named"),
        ),
        sa.CheckConstraint(
            "version >= 1", name=op.f("ck_review_requests_request_version_positive")
        ),
        sa.CheckConstraint(
            "(state IN ('waiting', 'held')) = (asked_at IS NULL)",
            name=op.f("ck_review_requests_request_asked_when"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["auth_user.id"],
            name=op.f("fk_review_requests_request_created_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_requests_request")),
        sa.UniqueConstraint("source", "key", name=op.f("uq_review_requests_request_source")),
    )
    op.create_index(
        "uq_review_requests_request_to_ask",
        "review_requests_request",
        ["email_normal"],
        unique=True,
        postgresql_where=sa.text("state IN ('waiting', 'held')"),
    )
    for name, columns in (
        ("ix_review_requests_request_state_due_on", ["state", "due_on"]),
        ("ix_review_requests_request_email_normal", ["email_normal"]),
        ("ix_review_requests_request_asked_at", ["asked_at"]),
        ("ix_review_requests_request_message_id", ["message_id"]),
        ("ix_review_requests_request_reminder_id", ["reminder_id"]),
        (op.f("ix_review_requests_request_created_by"), ["created_by"]),
    ):
        op.create_index(name, "review_requests_request", columns)
    op.create_table(
        "review_requests_stopped",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email_normal", sa.String(length=254), nullable=False),
        sa.Column("why", sa.String(length=16), nullable=False),
        sa.Column("since", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "why IN ('asked', 'staff', 'bounced', 'complained')",
            name=op.f("ck_review_requests_stopped_why_known"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_requests_stopped")),
        sa.UniqueConstraint("email_normal", name=op.f("uq_review_requests_stopped_email_normal")),
    )
    op.create_index("ix_review_requests_stopped_since", "review_requests_stopped", ["since"])
    op.bulk_insert(_grants, [{"role_id": "admin", "permission": PERMISSIONS[0]}])


def downgrade() -> None:
    op.execute(_grants.delete().where(_grants.c.permission.in_(PERMISSIONS)))
    op.drop_table("review_requests_stopped")
    op.drop_table("review_requests_request")
