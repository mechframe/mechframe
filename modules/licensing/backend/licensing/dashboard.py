"""Dashboard cards (hook 8, decision 0052):

- `licensing.requests`, for those who hold `licensing.request.manage`, while a
  request for a license waits for an answer;
- the setup steps `licensing.agreements` ("Put your license agreements in
  use"), for those who hold `licensing.tier.manage`, and `licensing.beat`
  ("Put a beat on sale"), for those who hold `licensing.work.manage`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from licensing import sales, service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    found = await sales.requests_item(db)
    return [found] if found is not None else []


ATTENTION = _attention
SETUP = (service.USE_AGREEMENTS, service.SELL_BEAT)
