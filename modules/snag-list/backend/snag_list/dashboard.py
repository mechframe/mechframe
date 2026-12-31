"""Dashboard card (hook 8, decision 0052): `snag-list.open`, while anything is to fix
or to check."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from snag_list import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
