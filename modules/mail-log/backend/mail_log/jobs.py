"""mail-log's jobs (kernel.jobs, decision 0035), both safe to run twice.

- `mail-log.prune`, 09:25 UTC: rows past `keep_days` go, each counted under its
  day first, and counts go after 13 months.
- `mail-log.settle`, every 5 minutes: an email still written down as waiting,
  whose worker died before it could say how it went, is asked about once more.
"""

from __future__ import annotations

from kernel import jobs
from mail_log import service


@jobs.scheduled("25 9 * * *", "mail-log.prune")
async def prune(ctx: jobs.Context) -> None:
    more = True
    while more:
        async with ctx.sessions() as db:
            more = await service.prune(db)
            await db.commit()


@jobs.scheduled("*/5 * * * *", "mail-log.settle")
async def settle(ctx: jobs.Context) -> None:
    after = None
    while True:
        async with ctx.sessions() as db:
            after = await service.settle(db, after=after)
            await db.commit()
        if after is None:
            return
