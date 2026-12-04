"""Dashboard cards (hook 8, decision 0052), for those who hold `payments.settings.manage`:

- `payments.notices`, while a checkout is open an hour past its end: Stripe
  sends a notice when one lapses, so none means its notices may be failing;
- `payments.refund_failed`, while a refund that failed at Stripe in the last
  30 days has had none succeed after it: the buyer hasn't had their money back;
- the setup step `payments.connect`, "Connect Stripe", done once a key and a
  signing secret are kept and can be read.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from payments import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    found = (await service.lapsed_item(db), await service.refund_failed_item(db))
    return [item for item in found if item is not None]


ATTENTION = _attention
SETUP = (service.CONNECT,)
