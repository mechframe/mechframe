"""Export and erase (hook 7, decision 0052): a snag is about the site, and says who
said it. Export lists what a person said; erase takes their name off it."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import privacy
from snag_list.models import Snag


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
