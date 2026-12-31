"""feeds (`dev plans/contracts/feeds.md` §2, decision 0161): admins and editors start
with its one permission; an owner holds every one. It keeps no table of its own.

Revision ID: feeds_0001
Revises:
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "feeds_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("feeds",)
depends_on: str | Sequence[str] | None = "kernel_0002"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds two grants.
destructive = False

PERMISSION = "feeds.feed.manage"
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.bulk_insert(_grants, [{"role_id": role, "permission": PERMISSION} for role in ROLES])


def downgrade() -> None:
    # Every grant of it goes, a custom role's too: without the module, nothing declares it.
    op.execute(sa.delete(_grants).where(_grants.c.permission == PERMISSION))
