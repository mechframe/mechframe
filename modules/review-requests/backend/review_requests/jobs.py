"""review-requests' jobs (kernel.jobs, decision 0035), each safe to run twice.

- `review-requests.send`, every 15 minutes: `sending.run`, which does nothing
  until the owner has switched sending on.
- `review-requests.prune`, daily at 04:20 UTC: requests asked more than 24
  months ago. The don't-ask list stays.
- `review-requests.outcome`, when asked for: what a provider said of an email
  nobody here knew yet, a minute later (`mail.py`).
"""

from __future__ import annotations

import logging
from typing import Any

from kernel import jobs
from review_requests import mail, sending, service

log = logging.getLogger(__name__)


@jobs.scheduled("*/15 * * * *", "review-requests.send")
async def send(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        sent = await sending.run(db)
        await db.commit()
    if sent:
        log.info("Review requests queued.", extra={"count": sent})


@jobs.scheduled("20 4 * * *", "review-requests.prune")
async def prune(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        await service.prune(db)
        await db.commit()


@jobs.handler(mail.LOOK_AGAIN)
async def said_early(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    async with ctx.sessions() as db:
        await mail.said(db, payload["message_id"], payload["state"])
        await db.commit()
