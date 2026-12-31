"""Dashboard card (hook 8, decision 0052): `link-check.broken`, a warning, while a
link, a picture or a player on the site goes nowhere and nobody said it's fine."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from link_check import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
