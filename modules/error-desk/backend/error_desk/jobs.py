"""error-desk's job (kernel.jobs, decision 0035), safe to run twice.

- `error-desk.tidy`, 03:45 UTC: deletes the ones not seen for 90 days.
"""

from __future__ import annotations

from error_desk import service
from kernel import jobs


@jobs.scheduled("45 3 * * *", "error-desk.tidy")
async def tidy(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        await service.tidy(db)
        await db.commit()
