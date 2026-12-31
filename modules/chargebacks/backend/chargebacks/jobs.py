"""chargebacks' job (kernel.jobs, decision 0035), safe to run twice.

- `chargebacks.watch`, 15:10 UTC: asks Stripe whether it still tells this site
  about chargebacks, and reminds the owner of each the bank stops waiting for
  within three days.
"""

from __future__ import annotations

from chargebacks import service
from kernel import jobs


@jobs.scheduled("10 15 * * *", "chargebacks.watch")
async def watch(ctx: jobs.Context) -> None:
    await service.remind(ctx.sessions)
    async with ctx.sessions() as db:
        await service.check(db)
        await db.commit()
