"""After a restore (hook 13, decision 0126): nothing goes out until staff say so.

A copy remembers the newsletter as it was. An email scheduled or half sent
then may have gone out since, and someone who unsubscribed since is on the
list again. So both kinds of email are drafts again, and all sending is on
hold (`campaigns_hold`) until staff press Go on, on the Newsletter page.

The copies an email had already queued stay as its rows, past the daily prune
too, so sent again it skips those people. Tests to oneself and sign-ups' confirmations still go: a
person asks for each of those now.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from campaigns.models import Delivery, Email, Hold, Subscriber
from kernel import clock


async def settle(db: AsyncSession, copied_at: datetime) -> list[str] | None:
    now = clock.now()
    # A site nobody signed up to and that wrote nothing has nothing to hold.
    if not await db.scalar(select(exists(select(Subscriber.id)) | exists(select(Email.id)))):
        return None
    stopped = list(
        await db.scalars(
            select(Email).where(Email.status.in_(("scheduled", "sending"))).with_for_update()
        )
    )
    if stopped:
        await db.execute(
            delete(Delivery).where(
                Delivery.email_id.in_([row.id for row in stopped]), Delivery.queued_at.is_(None)
            )
        )
    for row in stopped:
        row.status, row.send_at, row.started_at = "draft", None, None
        row.version += 1
        row.updated_at = now
    # A copy made while an earlier restore's hold was still on brings that hold back:
    # the older copy's time stands, since what was forgotten then still is.
    hold = insert(Hold).values(id=1, copied_at=copied_at, since=now)
    await db.execute(
        hold.on_conflict_do_update(
            index_elements=[Hold.id],
            set_={"copied_at": func.least(Hold.copied_at, hold.excluded.copied_at), "since": now},
        )
    )
    left = [
        "Newsletters are on hold: on the Newsletter page, set aside anyone who unsubscribed "
        "since the copy, then press Go on."
    ]
    if stopped:
        what = (
            "1 newsletter is a draft"
            if len(stopped) == 1
            else f"{len(stopped)} newsletters are drafts"
        )
        left.append(
            f"{what} again: what was scheduled or half sent when the copy was made may have gone "
            "out since, so send again only what didn't."
        )
    return left
