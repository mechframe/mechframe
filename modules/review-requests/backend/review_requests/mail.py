"""What became of the module's own emails (the kernel's hook 14, decision 0128).

One that fails, or bounces later, shows why on its request. An address that
will never work goes on the don't-ask list, and so does a person who marked it
as spam. Every other email of the site's is none of this module's business.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import email
from review_requests import service
from review_requests.emails import ASK, REMINDER
from review_requests.models import ReviewRequest


async def _latest(db: AsyncSession, address: str) -> ReviewRequest | None:
    found: ReviewRequest | None = await db.scalar(
        select(ReviewRequest)
        .where(
            ReviewRequest.email_normal == service.normal(address),
            ReviewRequest.asked_at.is_not(None),
        )
        .order_by(ReviewRequest.asked_at.desc())
        .limit(1)
        .with_for_update()
    )
    return found


class _Mail(email.Watch):
    async def ended(self, db: AsyncSession, message: email.Message, ended: email.Ended) -> None:
        if message.kind not in (ASK, REMINDER):
            return
        row = await _latest(db, message.to)
        if row is None:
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
        if state == "delivered":
            return
        row = await db.scalar(
            select(ReviewRequest)
            .where(
                or_(ReviewRequest.message_id == message_id, ReviewRequest.reminder_id == message_id)
            )
            .with_for_update()
        )
        if row is None:
            return
        if state != "complained":
            row.problem = state
            row.remind_on = None
        if state == "failed":
            return
        await db.flush()
        await service.stop(db, row.email_normal, state)


WATCH = _Mail()
