"""docs' job (kernel.jobs, decision 0035), safe to run twice: `docs.sync`, every
five minutes, so site search and the sitemap are at most that far behind the
guides a deploy brings. A site gives its worker the same options as its web app."""

from __future__ import annotations

from docs import service
from kernel import jobs


@jobs.scheduled("*/5 * * * *", "docs.sync")
async def sync(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        await service.sync(db)
        await db.commit()
