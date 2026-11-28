"""comments' scheduled job (kernel.jobs, decision 0035).

`comments.prune` runs daily at 04:20 UTC: comments staff didn't publish, and
spam, go 30 days after they were decided or held, and a guest's address goes
once no comment of theirs is left (`dev plans/contracts/comments.md` §2).
Run twice, it deletes nothing more.
"""

from __future__ import annotations

import logging

from comments import service
from kernel import jobs

log = logging.getLogger(__name__)


@jobs.scheduled("20 4 * * *", "comments.prune")
async def prune(ctx: jobs.Context) -> None:
    async with ctx.sessions() as db:
        gone = await service.prune(db)
        await db.commit()
    if gone:
        log.info("Old rejected and spam comments deleted.", extra={"count": gone})
