"""redirects' job (kernel.jobs, decision 0035), safe to run twice.

- `redirects.tidy`, 03:25 UTC: lets go of the addresses nobody asked for in 90 days,
  and of all but the 1,000 most asked.
"""

from __future__ import annotations

from kernel import jobs
from redirects import service


@jobs.scheduled("25 3 * * *", "redirects.tidy")
async def tidy(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        await service.tidy(db)
        await db.commit()
