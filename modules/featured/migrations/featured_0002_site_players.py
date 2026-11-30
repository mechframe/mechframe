"""Players the site names (`dev plans/contracts/video-and-players.md` §2 G and
§3, decision 0082): where each shows, `featured_slot.shows_on`, set only while
the site's code names the player. A player made on Players has none.

Revision ID: featured_0002
Revises: featured_0001
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "featured_0002"
down_revision: str | Sequence[str] | None = "featured_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds an empty column; downgrading drops it,
# which featured 0.1.0 never reads, and the players' rows stay.
destructive = False


def upgrade() -> None:
    op.add_column("featured_slot", sa.Column("shows_on", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("featured_slot", "shows_on")
