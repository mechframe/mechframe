"""After a restore (hook 13, decision 0126): sending is switched off, and
everyone still to be asked is held.

The copy may have forgotten that someone was asked, or that they pressed Stop,
so nothing here may go by itself. The owner switches it on again, and staff
press Ask now for the customers they know weren't asked.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import settings
from review_requests import service
from review_requests.models import ReviewRequest


async def settle(db: AsyncSession, copied_at: datetime) -> list[str] | None:
    waiting = await db.scalar(select(exists().where(ReviewRequest.state == "waiting")))
    # `before` a day no request can be due after: every one of them, and every reminder.
    await service.hold(db, before=datetime.max.date())
    form = await settings.form(db, service.MODULE)
    if not form["values"]["on"]:
        return None
    await settings.save(
        db, service.MODULE, {"on": False}, version=form["version"], via="restore", commit=False
    )
    left = [
        "Review requests are switched off: on their page, put anyone who has asked you to stop "
        "since the copy on the Don't ask list, then switch them on again."
    ]
    if waiting:
        left.append(
            "Customers who were waiting to be asked are held, since some may have been asked "
            "since the copy: press Ask now for the ones who weren't."
        )
    return left
