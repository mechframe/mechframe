"""my-module: what it makes safe after a restore (kernel.recovery, hook 13, decision 0126).

A database put back from a copy believes it's still the day of the copy. The
kernel has already held every queued job, ended every session and link, and
erased again the accounts deleted since. Give a `settle` when the module
would still do something twice, or wrongly, on old data: send what's
scheduled, charge, post, or start a clock that ran out long ago. For example:

    async def settle(db: AsyncSession, copied_at: datetime) -> list[str] | None:
        held = await db.scalars(
            update(Campaign).where(Campaign.status == "scheduled").values(status="draft")
            .returning(Campaign.id)
        )
        return ["Scheduled campaigns are drafts again: send them again."] if held.all() else None

It runs once, on or off, in the restore's transaction, and never commits. It
answers what's left for a person, in plain sentences with no address or name
in them, or None. A module that does nothing on its own deletes this file.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any


async def settle(db: Any, copied_at: datetime) -> list[str] | None:
    return None
