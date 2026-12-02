"""Kinds on items (`dev plans/contracts/video-and-players.md` §2 G and §3,
decision 0084): a placement of another module's item may carry one of its
player's kinds too, as a link does, so Media's videos are Music video, Rap
battle or Poetry. Only `featured_placement`'s check changes.

Revision ID: featured_0003
Revises: featured_0002
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "featured_0003"
down_revision: str | Sequence[str] | None = "featured_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading only widens a check. Downgrading clears the
# kinds of items, which featured 0.2.0's check refuses; links keep theirs.
destructive = False

_NAME = "ck_featured_placement_an_item_or_a_link"
_LINK = (
    "(ref_type IS NULL AND ref_id IS NULL "
    "AND url IS NOT NULL AND video_id IS NOT NULL AND title IS NOT NULL)"
)
_ITEM = "ref_type IS NOT NULL AND ref_id IS NOT NULL AND url IS NULL AND video_id IS NULL"


def _check(sql: str) -> None:
    op.drop_constraint(op.f(_NAME), "featured_placement", type_="check")
    op.create_check_constraint(op.f(_NAME), "featured_placement", sql)


def upgrade() -> None:
    _check(f"({_ITEM} AND title IS NULL) OR {_LINK}")


def downgrade() -> None:
    op.execute("UPDATE featured_placement SET kind = NULL WHERE ref_type IS NOT NULL")
    _check(f"({_ITEM} AND title IS NULL AND kind IS NULL) OR {_LINK}")
