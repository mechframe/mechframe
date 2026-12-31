"""What became of the module's own emails (the kernel's hook 14, decision 0128).

One that fails, or bounces later, shows why on its request. An address that
will never work goes on the don't-ask list, and so does a person who marked it
as spam. Every other email of the site's is none of this module's business.

A provider can say an email bounced before the worker that sent it has written
down its id, and says so once. So a word on an email nobody here knows is looked
at again a minute later (`EARLY`), then let go.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, email, jobs
from review_requests import service
from review_requests.emails import ASK, REMINDER, SWITCHED_OFF
from review_requests.models import ReviewRequest

#: The job that looks again at what a provider said early.
LOOK_AGAIN = "review-requests.outcome"
EARLY = timedelta(minutes=1)


async def _of(db: AsyncSession, message: email.Message) -> ReviewRequest | None:
    """The request an email was for: its address's last one asked, or reminded, by
    the time the email was queued. One added since is somebody's next, and an old
    email tried again is none of it."""
    when = ReviewRequest.reminded_at if message.kind == REMINDER else ReviewRequest.asked_at
    found: ReviewRequest | None = await db.scalar(
        select(ReviewRequest)
        .where(ReviewRequest.email_normal == service.normal(message.to), when <= message.asked_at)
        .order_by(when.desc())
        .limit(1)
        .with_for_update()
    )
    return found


async def said(db: AsyncSession, message_id: str, state: email.Outcome) -> bool:
    """What the provider says of an email it took: False when it's none of ours.
    One delivered needs nothing done, whoever's it is."""
    if state == "delivered":
        return True
    row = await db.scalar(
        select(ReviewRequest)
        .where(or_(ReviewRequest.message_id == message_id, ReviewRequest.reminder_id == message_id))
        .with_for_update()
    )
    if row is None:
        return False
    if state != "complained":
        row.problem = state
        row.remind_on = None
    if state != "failed":
        await db.flush()
        await service.stop(db, row.email_normal, state)
    return True


class _Mail(email.Watch):
    async def ended(self, db: AsyncSession, message: email.Message, ended: email.Ended) -> None:
        if message.kind not in (ASK, REMINDER):
            return
        if ended.state == "skipped" and ended.reason != SWITCHED_OFF:
            return  # no problem of the request's: Stop ended it
        row = await _of(db, message)
        if row is None:
            return
        if ended.state == "skipped":
            service.never_went(row, reminder=message.kind == REMINDER)
            return
        if ended.state == "sent":
            row.problem = None
            if message.kind == REMINDER:
                row.reminder_id = ended.message_id
            else:
                row.message_id = ended.message_id
            return
        row.problem = ended.reason or "unknown"
        row.remind_on = None
        if row.problem in service.DEAD:
            await db.flush()
            await service.stop(db, row.email_normal, "bounced")

    async def outcome(self, db: AsyncSession, message_id: str, state: email.Outcome) -> None:
        if await said(db, message_id, state):
            return
        early = {"message_id": message_id, "state": state}
        await jobs.enqueue(db, LOOK_AGAIN, early, run_at=clock.now() + EARLY)


WATCH = _Mail()
