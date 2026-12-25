"""A title from the file's tags (`dev plans/contracts/masters-in-parts.md` §3):
`discography_track.file_named`, the title and slug an uploaded file's name gave
its new track, for the job that reads the tags to better. Kept on the track, so
Try again knows it too.

Revision ID: discography_0004
Revises: discography_0003
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "discography_0004"
down_revision: str | Sequence[str] | None = "discography_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds a column, empty on every track there;
# downgrading drops it, and a track still waiting for its tags' title keeps its
# file's name.
destructive = False


def upgrade() -> None:
    op.add_column(
        "discography_track",
        sa.Column("file_named", postgresql.JSONB(none_as_null=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("discography_track", "file_named")
