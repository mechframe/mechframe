"""What other modules may ask of backups:

- `latest`: when the last copy and the last test that worked were, for a page
  that says how the site is doing;
- the database out and in by Postgres's own tools (`dump`, `restore`, `testing`),
  for the `test-copy` module, which makes another kind of copy (decision 0168):
  `begin_reading` and `facts` of one instant, `dump` of it, `load` into an empty
  database, a `scratch` database on the same server, whether another is `ready`
  to take it, `counts` of what's in one, and `empty` to take it all out again.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backups.dump import DumpFailed, Facts, begin_reading, counts, dump, facts, load
from backups.models import Copy
from backups.restore import Refused, Site, empty, ready, this_site
from backups.testing import Unable, connected, scratch

__all__ = [
    "DumpFailed",
    "Facts",
    "Latest",
    "Refused",
    "Site",
    "Unable",
    "begin_reading",
    "connected",
    "counts",
    "dump",
    "empty",
    "facts",
    "latest",
    "load",
    "ready",
    "scratch",
    "this_site",
]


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
