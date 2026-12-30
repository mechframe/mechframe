"""mail-log's jobs (kernel.jobs, decision 0035), each safe to run twice.

- `mail-log.prune`, 09:25 UTC: rows past `keep_days` go, each counted under its
  day first, and counts go after 13 months.
- `mail-log.settle`, every 5 minutes: an email still written down as waiting,
  whose worker died before it could say how it went, is asked about once more.
  So is a failed one, which System's Retry may have sent since.
- `mail-log.outcome`, when asked for: a provider's word on a message nobody here
  had seen, looked at a minute later, once its send has been written down.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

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


@jobs.handler(service.LOOK_AGAIN)
async def said_early(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    async with ctx.sessions() as db:
        await service.outcome(
            db,
            payload["message_id"],
            payload["state"],
            at=datetime.fromisoformat(payload["at"]),
        )
        await db.commit()
