"""What other modules may ask (SPEC 7): whether the place is open, and when it is.

from hours import public as hours

now = await hours.now(db)                      # None until anybody has said
for each in await hours.openings(db, first, last):
    each.starts, each.ends                     # UTC, the clocks' changes minded
"""

from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from hours import service
from hours.when import Now, Opening
from kernel import clock

__all__ = ["Now", "Opening", "now", "openings", "zone"]


async def now(db: AsyncSession) -> Now | None:
    """Whether it's open, and when that changes."""
    found = await service.calendar(db)
    return None if found is None else found.now(clock.now())


async def openings(db: AsyncSession, first: date, last: date) -> list[Opening]:
    """Each stretch it's open that starts from `first` to `last`, the place's own days, in
    order. None are given for days before yesterday."""
    found = await service.calendar(db)
    return [] if found is None else list(found.openings(first, last))


async def zone(db: AsyncSession) -> ZoneInfo | None:
    """The place's time zone, or None until anybody has said."""
    found = await service.calendar(db)
    return None if found is None else found.zone
