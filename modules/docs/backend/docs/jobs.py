"""docs' job (kernel.jobs, decision 0035), safe to run twice: `docs.sync`, every
five minutes, so site search and the sitemap are at most that far behind the
guides a deploy brings. A site gives its worker the same options as its web app.

A worker's first run indexes every guide, changed or not: a site that took docs
off and put it back has its table as it was, and may have dropped its guides from
search meanwhile (`kernel.search_reindex`)."""

from __future__ import annotations

from docs import service
from kernel import jobs

#: Whether this worker has had its first run.
_started = False


@jobs.scheduled("*/5 * * * *", "docs.sync")
async def sync(ctx: jobs.Context) -> None:
    global _started
    async with ctx.sessions() as db:
        await service.sync(db, every=not _started)
        await db.commit()
    _started = True
