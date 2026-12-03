"""media's jobs (kernel.jobs, decision 0035).

`media.delete_files` deletes a replaced video's old file and first frame a
day after the replace's commit (`dev plans/contracts/video-replace.md`), so
a page already playing it plays to the end. It's queued in the replace's
transaction, so a replace that rolls back queues nothing; a file already
gone counts as done.
"""

from __future__ import annotations

from typing import Any

from kernel import jobs, storage
from media.videos import DELETE_FILES


@jobs.handler(DELETE_FILES, tries=5, timeout=300)
async def delete_files(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    for key in payload.get("keys") or []:
        await storage.delete(str(key), public=True)
