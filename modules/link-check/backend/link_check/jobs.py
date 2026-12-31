"""link-check's jobs (kernel.jobs, decision 0035), each safe to run twice.

- `link-check.look`, 08:40 UTC, when staff ask, and a minute after something goes
  live or comes down: reads every page the site lists and what each points at.
- `link-check.ask`, after a look: asks other sites whether their addresses are
  still good, 40 at a time, and goes again while any are due.
"""

from __future__ import annotations

from typing import Any

from kernel import jobs
from link_check import service


@jobs.scheduled("40 8 * * *", service.LOOK, timeout=service.LOOK_TIMEOUT)
async def look(ctx: jobs.Context) -> None:
    await service.look(ctx.sessions)


@jobs.handler(service.ASK, tries=1, timeout=service.ASK_TIMEOUT)
async def ask(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    await service.ask(ctx.sessions)
