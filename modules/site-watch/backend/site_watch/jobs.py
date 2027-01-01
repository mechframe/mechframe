"""site-watch's jobs (kernel.jobs, decision 0035), each safe to run twice: a site that's
being looked at isn't looked at by another (`service.look`).

- `site-watch.round`, every five minutes: each site that's on.
- `site-watch.look`: one site, when somebody asks for it, and a minute after a look that
  found something other than before.
"""

from __future__ import annotations

import uuid
from typing import Any

from kernel import jobs
from site_watch import service


@jobs.scheduled("*/5 * * * *", service.ROUND, timeout=service.ROUND_TIMEOUT)
async def watch(ctx: jobs.Context) -> None:
    await service.round_(ctx.sessions)


@jobs.handler(service.LOOK, tries=1, timeout=service.LOOK_TIMEOUT)
async def look(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    how: service.How = "asked" if payload["how"] == "asked" else "again"
    await service.look_when_free(ctx.sessions, uuid.UUID(payload["site"]), how)
