"""Dashboard cards (hook 8, decision 0052):

- `hours.holiday`, a warning, while a US holiday in the next two weeks has no answer;
- the setup step `hours.week`, done once somebody has said when the place is open.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from hours import service
from kernel import attention


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP = (service.SAY_WHEN,)
