"""mail-log (`dev plans/contracts/mail-log.md` §3, decision 0128): one row for each
email the site asked for or chose not to send, with no column for what it said,
and the counts by day that stay once the rows are gone. No role is given either
permission: only an owner, who holds every one, sees who was emailed what until
an owner gives it to someone.

Revision ID: mail_log_0001
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "mail_log_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("mail-log",)
#: The roles' permissions, which taking the module away clears its own from.
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two empty tables.
destructive = False

PERMISSIONS = ("mail-log.mail.read", "mail-log.mail.retry")
STATES = (
    "state IN ('waiting', 'sent', 'delivered', 'bounced', 'complained', 'failed', 'skipped', "
    "'unset')"
)

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "mail_log_mail",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=130), nullable=False),
        sa.Column("address", sa.String(length=254), nullable=True),
        sa.Column("address_normal", sa.String(length=254), nullable=True),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=True),
        sa.Column("tries", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("message_id", sa.String(length=300), nullable=True),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(STATES, name=op.f("ck_mail_log_mail_state_known")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_log_mail")),
    )
    op.create_index("ix_mail_log_mail_asked_at", "mail_log_mail", ["asked_at", "id"])
    op.create_index("ix_mail_log_mail_address", "mail_log_mail", ["address_normal", "asked_at"])
    op.create_index(
        "ix_mail_log_mail_message_id",
        "mail_log_mail",
        ["message_id"],
        postgresql_where=sa.text("message_id IS NOT NULL"),
    )
    op.create_index(
        "ix_mail_log_mail_waiting",
        "mail_log_mail",
        ["asked_at"],
        postgresql_where=sa.text("state = 'waiting'"),
    )
    op.create_index(
        "ix_mail_log_mail_ended_at",
        "mail_log_mail",
        ["ended_at"],
        postgresql_where=sa.text("ended_at IS NOT NULL"),
    )
    op.create_index(
        "ix_mail_log_mail_bounced",
        "mail_log_mail",
        ["outcome_at"],
        postgresql_where=sa.text("state = 'bounced'"),
    )
    op.create_table(
        "mail_log_day",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=130), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.CheckConstraint(STATES, name=op.f("ck_mail_log_day_state_known")),
        sa.CheckConstraint("count > 0", name=op.f("ck_mail_log_day_count_positive")),
        sa.PrimaryKeyConstraint("day", "kind", "state", name=op.f("pk_mail_log_day")),
    )


def downgrade() -> None:
    op.drop_table("mail_log_day")
    op.drop_table("mail_log_mail")
    op.execute(_grants.delete().where(_grants.c.permission.in_(PERMISSIONS)))
