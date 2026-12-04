"""Dashboard cards (hook 8, decision 0052), for those who hold `payments.settings.manage`:

- `payments.notices`, while a checkout is open an hour past its end: Stripe
  sends a notice when one lapses, so none means its notices may be failing;
- the setup step `payments.connect`, "Connect Stripe", done once a key and a
  signing secret are kept and can be read.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from payments import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    item = await service.lapsed_item(db)
    return [] if item is None else [item]


ATTENTION = _attention
SETUP = (service.CONNECT,)
