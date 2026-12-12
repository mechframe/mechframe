"""One waiting invite per address (decision 0099; contract
`dev plans/contracts/k2-invites-and-keys.md` §3): a partial unique index on
`auth_token.email_normal`, over invites neither accepted nor revoked, so two
staff inviting one address at once can't both be written. An invite is an
`auth_token` row, whose purpose `invite` came with `kernel_0002`; nothing
wrote one until now, so no row can break the index.

Revision ID: kernel_0022
Revises: kernel_0021
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "kernel_0022"
down_revision: str | Sequence[str] | None = "kernel_0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an index; downgrading drops it, and no data.
destructive = False

TABLE = "auth_token"
INDEX = "uq_auth_token_live_invite"


def upgrade() -> None:
    op.create_index(
        INDEX,
        TABLE,
        ["email_normal"],
        unique=True,
        postgresql_where=sa.text("purpose = 'invite' AND used_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(INDEX, table_name=TABLE)
