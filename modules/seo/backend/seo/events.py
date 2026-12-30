"""What seo hears (kernel.events, decision 0036): something going live or coming
down anywhere on the site, looked at a minute later with whatever else did.
"""

from __future__ import annotations

from kernel import events, jobs
from seo import service


async def _changed(ctx: jobs.Context, event: events.Event) -> None:
    async with ctx.sessions() as db:
        await service.ask(db, soon=True)
        await db.commit()


PUBLISHED = events.on("kernel.content.published", "seo.look_at_published")(_changed)
UNPUBLISHED = events.on("kernel.content.unpublished", "seo.look_at_unpublished")(_changed)
