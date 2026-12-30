"""What other modules may ask of backups: when the last copy and the last test
that worked were, for a page that says how the site is doing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backups.models import Copy


@dataclass(frozen=True)
class Latest:
    """None for what hasn't happened yet."""

    copied_at: datetime | None
    tested_at: datetime | None


async def latest(db: AsyncSession) -> Latest:
    """When the newest copy that worked was made, and when one last passed its test."""
    copied, tested = (
        await db.execute(
            select(
                func.max(Copy.started_at),
                func.max(Copy.tested_at).filter(Copy.test_state == "passed"),
            ).where(Copy.state == "done")
        )
    ).one()
    return Latest(copied, tested)
