"""Export and erase (hook 7, decision 0052): a snag is about the site, and says who
said it. Export lists what a person said; erase takes their name off it."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import made_up, privacy
from snag_list.models import Snag

#: What a test copy makes of each column (hook 21): a snag is staff's, about the site.
MADE_UP: made_up.MadeUp = {
    "snag_list_snag": made_up.kept(
        "state", "words", "path", "query", "title", "selector", "thing", "says", "theme", "device"
    ),
}


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await db.scalars(
        select(Snag).where(Snag.by == subject.user_id).order_by(Snag.made_at, Snag.id)
    )
    return {
        "snags": [
            {
                "page": row.path + row.query,
                "said": row.words,
                "seen_on": f"{row.device}, {row.width} by {row.height}",
                "said_at": row.made_at.isoformat(),
            }
            for row in rows
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await db.execute(update(Snag).where(Snag.by == subject.user_id).values(by=None))
