"""Dashboard card (hook 8, decision 0052): `error-desk.open`, while an open error was seen
in the last seven days: a danger when a whole page failed, a warning otherwise."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from error_desk import service
from kernel import attention


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
