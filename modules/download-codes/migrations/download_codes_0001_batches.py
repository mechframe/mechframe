"""download-codes (`dev plans/contracts/download-codes.md` §5, decision 0163): the batches,
their codes and who opened them, and the admin role's permission to make them. Going down
takes back every grant of it, a custom role's too.

Revision ID: download_codes_0001
Revises:
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "download_codes_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("download-codes",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds three empty tables.
destructive = False

PERMISSION = "download-codes.batch.manage"
_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def _when(name: str, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _account(table: str, column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        ["auth_user.id"],
        name=op.f(f"fk_{table}_{column}_auth_user"),
        ondelete="SET NULL",
    )


def upgrade() -> None:
    batch, code, claim = "download_codes_batch", "download_codes_code", "download_codes_claim"
    op.create_table(
        batch,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=False),
        sa.Column("files", postgresql.JSONB(), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("uses", sa.Integer(), nullable=False),
        _when("ends_at", nullable=True),
        sa.Column("stopped", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        _when("created_at"),
        _when("updated_at"),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f(f"ck_{batch}_named")),
        sa.CheckConstraint("uses BETWEEN 1 AND 50", name=op.f(f"ck_{batch}_uses_range")),
        sa.CheckConstraint("version >= 1", name=op.f(f"ck_{batch}_version_positive")),
        _account(batch, "created_by"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{batch}")),
    )
    op.create_index(f"ix_{batch}_created_at", batch, ["created_at"])
    op.create_index(op.f(f"ix_{batch}_created_by"), batch, ["created_by"])
    op.create_table(
        code,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("batch_id", sa.UUID(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("sealed", sa.Text(), nullable=False),
        sa.Column("places", sa.Integer(), nullable=False),
        sa.Column("taken", sa.Integer(), nullable=False),
        sa.CheckConstraint("places BETWEEN 1 AND 100000", name=op.f(f"ck_{code}_places_range")),
        sa.CheckConstraint("taken BETWEEN 0 AND places", name=op.f(f"ck_{code}_taken_range")),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            [f"{batch}.id"],
            name=op.f(f"fk_{code}_batch_id_{batch}"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{code}")),
        sa.UniqueConstraint("digest", name=op.f(f"uq_{code}_digest")),
    )
    op.create_index(f"uq_{code}_batch_id_number", code, ["batch_id", "number"], unique=True)
    op.create_table(
        claim,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("key_digest", sa.String(length=64), nullable=True),
        _when("opened_at"),
        sa.ForeignKeyConstraint(
            ["code_id"],
            [f"{code}.id"],
            name=op.f(f"fk_{claim}_code_id_{code}"),
            ondelete="RESTRICT",
        ),
        _account(claim, "user_id"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{claim}")),
        sa.UniqueConstraint("key_digest", name=op.f(f"uq_{claim}_key_digest")),
    )
    op.create_index(f"ix_{claim}_code_id", claim, ["code_id"])
    op.create_index(op.f(f"ix_{claim}_user_id"), claim, ["user_id"])
    op.bulk_insert(_grants, [{"role_id": "admin", "permission": PERMISSION}])


def downgrade() -> None:
    op.drop_table("download_codes_claim")
    op.drop_table("download_codes_code")
    op.drop_table("download_codes_batch")
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
