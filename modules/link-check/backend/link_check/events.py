"""What link-check hears (kernel.events, decision 0036): something going live or
coming down anywhere on the site, looked at a minute later with whatever else did.
"""

from __future__ import annotations

from kernel import events, jobs
from link_check import service


async def _changed(ctx: jobs.Context, event: events.Event) -> None:
    async with ctx.sessions() as db:
        await service.call_for_look(db, soon=True)
        await db.commit()


PUBLISHED = events.on("kernel.content.published", "link-check.look_at_published")(_changed)
UNPUBLISHED = events.on("kernel.content.unpublished", "link-check.look_at_unpublished")(_changed)
