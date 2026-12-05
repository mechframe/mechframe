"""Dashboard cards (hook 8, decision 0052): `downloads.used_up`, for those who
hold `downloads.access.manage`, while someone has used all their downloads of
a file in the last two weeks: "Someone used all their downloads", with
"Allow more" on Downloads."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from downloads import service
from kernel import attention


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    found = await service.used_up_item(db)
    return [found] if found is not None else []


ATTENTION = _attention
