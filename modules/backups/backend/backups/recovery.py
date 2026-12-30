"""What backups makes safe after a restore (hook 13, decision 0126). The
restored database still says the copy it came from is being made, since that's
when it was read, and thinks it knows which files are in the store:

- a copy or a test it calls running isn't. The restore's own `copying.match`
  then says of each copy what the store does;
- what it knew of each file's copy is forgotten, since the store has moved on
  since: a file deleted after the copy and put back would be taken for one
  that's still copied. The next night copies every file again.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backups.models import CopiedFile, Copy, Health
from kernel import clock

RESTORED = "The site was put back from a copy, and this one wasn't finished then."


async def settle(db: AsyncSession, copied_at: datetime) -> list[str] | None:
    await db.execute(
        update(Copy)
        .where(Copy.state == "running")
        .values(state="failed", finished_at=clock.now(), reason=RESTORED)
    )
    await db.execute(
        update(Copy)
        .where(Copy.test_state == "running")
        .values(
            test_state=case((Copy.test_reason.is_(None), None), else_="failed"),
            tested_at=case((Copy.test_reason.is_(None), None), else_=Copy.tested_at),
        )
    )
    await db.execute(delete(Health))
    known = await db.scalar(select(func.count()).select_from(CopiedFile))
    await db.execute(delete(CopiedFile))
    if not known:
        return None
    return [
        "The next backup copies every file again, so it takes longer than usual; the copies of "
        "them already in the second store stay as they are."
    ]
