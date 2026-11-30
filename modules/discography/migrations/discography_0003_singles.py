"""A single from a file (`dev plans/contracts/video-and-players.md` §2 F and §3):
`discography_release.publish_when_ready`, set on a single made from an uploaded
file, so the job that makes its stream file publishes it and clears the flag.

Revision ID: discography_0003
Revises: discography_0002
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "discography_0003"
down_revision: str | Sequence[str] | None = "discography_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds a column, false on every release there;
# downgrading drops it, and a single still waiting for its stream file then
# stays a draft until someone publishes it.
destructive = False


def upgrade() -> None:
    op.add_column(
        "discography_release",
        sa.Column("publish_when_ready", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("discography_release", "publish_when_ready")
