"""downloads (`dev plans/contracts/marketplace.md` §3, decision 0088): the
private files, the grants to download them, the sources refunded and the
erasures kept a while. The files themselves are in the bucket's private
half, which no migration touches. Admins and editors are granted `downloads.file.manage`, admins
`downloads.access.manage`; an owner holds every permission.

Revision ID: downloads_0001
Revises:
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "downloads_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("downloads",)
# After the kernel's uploads (kernel_0017), whose tickets bring a file to the bucket.
depends_on: str | Sequence[str] | None = "kernel_0017"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds empty tables and three grants.
destructive = False

GRANTS = (
    ("downloads.file.manage", "admin"),
    ("downloads.file.manage", "editor"),
    ("downloads.access.manage", "admin"),
)
PERMISSIONS = ("downloads.file.manage", "downloads.access.manage")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "downloads_file",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("key", sa.String(length=512), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("filename", sa.String(length=150), nullable=False),
        sa.Column("content_type", sa.String(length=255), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("btrim(title) <> ''", name=op.f("ck_downloads_file_titled")),
        sa.CheckConstraint(
            "bytes BETWEEN 1 AND 2147483648", name=op.f("ck_downloads_file_bytes_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_downloads_file_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["auth_user.id"],
            name=op.f("fk_downloads_file_created_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_downloads_file")),
        sa.UniqueConstraint("key", name=op.f("uq_downloads_file_key")),
    )
    op.create_index("ix_downloads_file_created_by", "downloads_file", ["created_by"])
    op.create_index("ix_downloads_file_created_at", "downloads_file", ["created_at"])

    op.create_table(
        "downloads_grant",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("order_number", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("uses_left", sa.Integer(), nullable=False),
        sa.Column("uses", sa.Integer(), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "uses_left BETWEEN 0 AND 1000", name=op.f("ck_downloads_grant_uses_left_range")
        ),
        sa.CheckConstraint("uses >= 0", name=op.f("ck_downloads_grant_uses_positive")),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["downloads_file.id"],
            name=op.f("fk_downloads_grant_file_id_downloads_file"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_downloads_grant_user_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_downloads_grant")),
        sa.UniqueConstraint("file_id", "source", name=op.f("uq_downloads_grant_file_id")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_downloads_grant_key_hash")),
    )
    op.create_index("ix_downloads_grant_source", "downloads_grant", ["source"])
    op.create_index("ix_downloads_grant_user_id", "downloads_grant", ["user_id"])
    op.create_index("ix_downloads_grant_email", "downloads_grant", ["email"])
    op.create_index("ix_downloads_grant_created_at", "downloads_grant", ["created_at"])

    op.create_table(
        "downloads_refund",
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("source", name=op.f("pk_downloads_refund")),
    )
    # An erasure, for 30 days: no name or address, the account's id and the address's SHA-256.
    op.create_table(
        "downloads_forgotten",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("digest", sa.String(length=64), nullable=True),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_downloads_forgotten")),
    )
    op.create_index("ix_downloads_forgotten_user_id", "downloads_forgotten", ["user_id"])
    op.create_index("ix_downloads_forgotten_digest", "downloads_forgotten", ["digest"])
    op.create_index("ix_downloads_forgotten_erased_at", "downloads_forgotten", ["erased_at"])

    op.bulk_insert(_grants, [{"role_id": role, "permission": key} for key, role in GRANTS])


def downgrade() -> None:
    # Every grant of them goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    op.drop_index("ix_downloads_forgotten_erased_at", table_name="downloads_forgotten")
    op.drop_index("ix_downloads_forgotten_digest", table_name="downloads_forgotten")
    op.drop_index("ix_downloads_forgotten_user_id", table_name="downloads_forgotten")
    op.drop_table("downloads_forgotten")
    op.drop_table("downloads_refund")
    op.drop_index("ix_downloads_grant_created_at", table_name="downloads_grant")
    op.drop_index("ix_downloads_grant_email", table_name="downloads_grant")
    op.drop_index("ix_downloads_grant_user_id", table_name="downloads_grant")
    op.drop_index("ix_downloads_grant_source", table_name="downloads_grant")
    op.drop_table("downloads_grant")
    op.drop_index("ix_downloads_file_created_at", table_name="downloads_file")
    op.drop_index("ix_downloads_file_created_by", table_name="downloads_file")
    op.drop_table("downloads_file")
