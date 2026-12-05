"""downloads' jobs (kernel.jobs, decision 0035).

`downloads.delete_files` deletes a deleted file from the private bucket. It's
queued in the delete's transaction, so a delete that rolls back queues
nothing; a file already gone counts as done.
"""

from __future__ import annotations

from typing import Any

from downloads.service import DELETE_FILES
from kernel import jobs, storage


@jobs.handler(DELETE_FILES, tries=5, timeout=300)
async def delete_files(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    for key in payload.get("keys") or []:
        await storage.delete(str(key), public=False)
