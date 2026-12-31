"""review-requests' jobs (kernel.jobs, decision 0035), each safe to run twice.

- `review-requests.send`, every 15 minutes: `sending.run`, which does nothing
  until the owner has switched sending on.
- `review-requests.prune`, daily at 04:20 UTC: requests asked more than 24
  months ago. The don't-ask list stays.
"""

from __future__ import annotations

import logging

from kernel import jobs
from review_requests import sending, service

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
