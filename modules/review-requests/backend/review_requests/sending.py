"""What goes out, and when (`dev plans/contracts/review-requests.md` §4).

`run` is the job's work, every 15 minutes. It does nothing unless the owner has
switched sending on, nothing is missing, and it's within `WINDOW` hours of the
day's `send_hour`. Then it:

1. holds every request more than `service.LATE` days past its own day, for a
   site whose worker, mail or module was off, and drops reminders as late;
2. asks those due, the oldest first, then reminds, `batch` a run and `per_day`
   in any 24 hours;
3. queues each email in the transaction that marks it sent, so a run that dies
   sends nothing and the next one finds nothing sent twice.

Each address is checked against the don't-ask list, and for an ask in the last
180 days, again as its email is queued. An advisory lock keeps two runs from spending the same allowance.
"""

from __future__ import annotations

import logging
import math
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, audit, clock, email, server_copy
from review_requests import render, service
from review_requests.emails import ASK, REMINDER, TEST
from review_requests.models import TO_ASK, ReviewRequest
from review_requests.schemas import Settings

log = logging.getLogger(__name__)

LOCK = 7_301_552_664_109_318_274
#: What one run sends at least, when that many are due.
BATCH = 10
#: How many hours from `send_hour` a day's emails may still go, so none leaves at night.
WINDOW = 8
#: The job's runs in an hour (`jobs.send`).
RUNS = 4
DAY = timedelta(hours=24)


def sending_day(cfg: Settings, now: datetime) -> date | None:
    """The day whose emails may go now, or None outside the day's hours. Hours
    that run past midnight UTC still belong to the day they started on."""
    if (now.hour - cfg.send_hour) % 24 >= WINDOW:
        return None
    return (now - timedelta(hours=cfg.send_hour)).date()


def batch(cfg: Settings) -> int:
    """The most one run sends: enough for a whole day's `per_day` to go in the
    first half of its hours, so a day always gets through what's due on it."""
    return max(BATCH, math.ceil(cfg.per_day / (WINDOW * RUNS // 2)))


async def run(db: AsyncSession) -> int:
    """One run, in the caller's transaction: how many emails it queued."""
    if not await db.scalar(select(func.pg_try_advisory_xact_lock(LOCK))):
        return 0
    cfg = await service.current(db)
    if not cfg.on or service.missing(cfg):
        return 0
    now = clock.now()
    await service.hold(db, before=now.date() - timedelta(days=service.LATE))
    day = sending_day(cfg, now)
    if day is None:
        return 0
    room = min(batch(cfg), cfg.per_day - await _sent_since(db, now - DAY))
    if room <= 0:
        return 0
    due = list(
        await db.scalars(
            select(ReviewRequest)
            .where(ReviewRequest.state == "waiting", ReviewRequest.due_on <= day)
            .order_by(ReviewRequest.due_on, ReviewRequest.created_at, ReviewRequest.id)
            .limit(room)
            .with_for_update(skip_locked=True)
        )
    )
    sent = 0
    for row in due:
        sent += await _send(db, cfg, row, now)
    if cfg.remind and sent < room:
        again = list(
            await db.scalars(
                select(ReviewRequest)
                .where(
                    ReviewRequest.state == "asked",
                    ReviewRequest.remind_on <= day,
                    ReviewRequest.reminded_at.is_(None),
                    ReviewRequest.problem.is_(None),
                )
                .order_by(ReviewRequest.remind_on, ReviewRequest.id)
                .limit(room - sent)
                .with_for_update(skip_locked=True)
            )
        )
        for row in again:
            sent += await _send(db, cfg, row, now, reminder=True)
    return sent


async def _sent_since(db: AsyncSession, when: datetime) -> int:
    asked, reminded = (
        await db.execute(
            select(
                func.count().filter(ReviewRequest.asked_at > when),
                func.count().filter(ReviewRequest.reminded_at > when),
            ).select_from(ReviewRequest)
        )
    ).one()
    return int(asked) + int(reminded)


async def _send(
    db: AsyncSession, cfg: Settings, row: ReviewRequest, now: datetime, *, reminder: bool = False
) -> bool:
    """Queues one email and marks its row, or lets the row go when its address
    is on the list by now, or was asked for something else as this one was
    added. The row is locked by the caller."""
    kind = REMINDER if reminder else ASK
    why = None
    if await service.is_stopped(db, row.email_normal):
        why = "stopped"
    elif not reminder and await service.asked_lately(db, row.email_normal):
        why = "asked_lately"
    if why is not None:
        await email.skipped(db, kind, row.email, why)
        await db.delete(row) if row.state in TO_ASK else _end(row, now)
        return False
    site = await server_copy.identity(db)
    mail = render.parts(
        cfg,
        site_name=site.name,
        name=row.name,
        about=row.about,
        done_on=row.done_on,
        reminder=reminder,
    )
    site_url = email.site_url()
    token = render.token(row.id)
    link = render.stop_page(site_url, token)
    if reminder:
        row.reminded_at = now
        row.remind_on = None
    else:
        row.state = "asked"
        row.asked_at = now
        row.remind_on = now.date() + timedelta(days=cfg.remind_days) if cfg.remind else None
    row.problem = None
    row.version += 1
    row.updated_at = now
    await email.queue_message(
        db,
        row.email,
        mail.subject,
        render.text(mail, link),
        render.html(mail, link),
        render.headers(site_url, token),
        kind=kind,
    )
    return True


def _end(row: ReviewRequest, now: datetime) -> None:
    row.state = "stopped"
    row.remind_on = None
    row.version += 1
    row.updated_at = now


# --- staff send ------------------------------------------------------------------------------


async def _ready(db: AsyncSession) -> Settings:
    cfg = await service.current(db)
    if not cfg.on:
        raise Problem(
            "review-requests.off", 409, "Review requests are switched off, so nothing can be sent."
        )
    needs = service.missing(cfg)
    if needs:
        raise service.not_ready(needs)
    return cfg


async def ask_now(db: AsyncSession, request_id: uuid.UUID, *, by: uuid.UUID) -> ReviewRequest:
    """One customer, at once, whatever their day. It counts in the day's most,
    and isn't stopped by it: a person chose this one."""
    cfg = await _ready(db)
    row = await service.get(db, request_id, lock=True)
    if row.state not in TO_ASK:
        raise Problem(
            "review-requests.already_asked", 409, "They've been asked already. Reload the page."
        )
    if await service.is_stopped(db, row.email_normal):
        raise Problem("review-requests.stopped", 409, "They're on the don't-ask list.")
    lately = await service.asked_lately(db, row.email_normal)
    if lately is not None:
        raise Problem("review-requests.asked_lately", 409, lately)
    await _send(db, cfg, row, clock.now())
    audit.record(db, "review-requests.request.asked", actor=by, target=(service.TYPE, str(row.id)))
    return row


async def ask_held(db: AsyncSession, *, by: uuid.UUID) -> int:
    """Every held customer waits again, `per_day` to a day from today, so a
    long list goes out over days and none of it turns late on the way."""
    cfg = await _ready(db)
    rows = list(
        await db.scalars(
            select(ReviewRequest)
            .where(ReviewRequest.state == "held")
            .order_by(ReviewRequest.due_on, ReviewRequest.id)
            .with_for_update()
        )
    )
    now = clock.now()
    for number, row in enumerate(rows):
        row.state = "waiting"
        row.due_on = now.date() + timedelta(days=number // cfg.per_day)
        row.version += 1
        row.updated_at = now
    if rows:
        audit.record(db, "review-requests.held.asked", actor=by, details={"count": len(rows)})
    return len(rows)


async def test(db: AsyncSession, to: str) -> None:
    """The email to the signed-in person's own address, marked [Test], also while
    it's off. Its Stop link names nobody, so pressing it stops nothing."""
    cfg = await service.current(db)
    if not email.sends():
        raise service.not_ready(["mail"])
    site = await server_copy.identity(db)
    mail = render.parts(
        cfg, site_name=site.name, name="Sam", about="Kitchen repaint", done_on=service.today()
    )
    link = f"{email.site_url()}{render.STOP_PAGE}"
    await email.queue_message(
        db,
        to,
        f"{render.TEST_MARK}{mail.subject}"[:255],
        render.text(mail, link),
        render.html(mail, link),
        kind=TEST,
    )
