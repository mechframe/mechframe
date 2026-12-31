"""Dashboard card (hook 8, decision 0052): `redirects.asked_for`, a warning, while an
address that leads nowhere is asked for five times or more in a week."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from redirects import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
