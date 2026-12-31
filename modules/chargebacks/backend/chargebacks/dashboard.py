"""Dashboard cards (hook 8, decision 0052), for those who hold `chargebacks.dispute.manage`:

- `chargebacks.waiting`, a danger while a buyer's bank waits for an answer;
- the setup step `chargebacks.heard`, "Let Stripe tell this site about
  chargebacks", done once Stripe was seen to send the three notices.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from chargebacks import service
from kernel import attention


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP = (service.HEARD,)
