"""seo's jobs (kernel.jobs, decision 0035), each safe to run twice.

- `seo.look`, 07:40 UTC, when staff ask, and a minute after something goes live
  or comes down: reads every page the site lists.
- `seo.draw`, after a look: the share pictures the rule owes, and any whose
  page's title has changed since.
- `seo.clear`, 08:10 UTC: the files no page has used for a while.
"""

from __future__ import annotations

from typing import Any

from kernel import jobs
from seo import service


@jobs.scheduled("40 7 * * *", service.LOOK, timeout=service.LOOK_TIMEOUT)
async def look(ctx: jobs.Context) -> None:
    await service.look(ctx.sessions)


@jobs.handler(service.DRAW, tries=1, timeout=service.LOOK_TIMEOUT)
async def draw(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    await service.draw(ctx.sessions)


@jobs.scheduled("10 8 * * *", "seo.clear")
async def clear(ctx: jobs.Context) -> None:
    await service.clear(ctx.sessions)
