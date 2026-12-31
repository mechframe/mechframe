"""snag-list's job (kernel.jobs, decision 0035), safe to run twice.

- `snag-list.tidy`, 03:35 UTC: deletes the ones done over 90 days ago.
"""

from __future__ import annotations

from kernel import jobs
from snag_list import service


@jobs.scheduled("35 3 * * *", "snag-list.tidy")
async def tidy(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        await service.tidy(db)
        await db.commit()
