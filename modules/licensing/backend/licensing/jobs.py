"""licensing's jobs (kernel.jobs, decision 0035), each queued in the
transaction it belongs to.

- `licensing.agreement` makes a sold license's PDF and keeps it, once.
- `licensing.refund` asks again for the refund of an exclusive someone else had
  first, until it's back.
- `licensing.delete_files` deletes what nothing names any more: a file
  replaced, a beat deleted, an erased buyer's agreement.
"""

from __future__ import annotations

import uuid
from typing import Any

from kernel import jobs, storage
from licensing.service import AGREEMENT_JOB, DELETE_FILES, REFUND_JOB


@jobs.handler(AGREEMENT_JOB, tries=5, timeout=120)
async def make_agreement(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    from licensing import sales

    async with ctx.sessions() as db:
        await sales.agreement_key(db, uuid.UUID(str(payload["license_id"])))
        await db.commit()


@jobs.handler(REFUND_JOB, tries=5, timeout=120)
async def give_back(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    from licensing import sales

    async with ctx.sessions() as db:
        await sales.give_back_again(db, uuid.UUID(str(payload["sale_id"])), int(payload["tried"]))
        await db.commit()


@jobs.handler(DELETE_FILES, tries=5, timeout=300)
async def delete_files(ctx: jobs.Context, payload: dict[str, Any]) -> None:
    for public, keys in ((False, payload.get("private")), (True, payload.get("public"))):
        for key in keys or []:
            await storage.delete(str(key), public=public)
