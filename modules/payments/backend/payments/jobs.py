"""payments' scheduled job (kernel.jobs, decision 0035).

`payments.prune_events` runs daily at 03:40 UTC. It forgets the ids of Stripe's
notices older than 30 days, keeping the newest of each mode (the page's last
verified notice): Stripe stops sending one again after three days, so an id
that old can't come back. Run twice, it deletes nothing more.
"""

from __future__ import annotations

import logging

from kernel import jobs
from payments import service

log = logging.getLogger(__name__)


@jobs.scheduled("40 3 * * *", "payments.prune_events")
async def prune_events(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        gone = await service.prune_events(db)
        await db.commit()
    if gone:
        log.info("Old notices' ids pruned.", extra={"count": gone})
