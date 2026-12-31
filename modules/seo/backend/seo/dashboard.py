"""Dashboard cards (hook 8, decision 0052), from the last look:

- `seo.closed`, a danger, while a page the sitemap lists doesn't open;
- `seo.bare`, a warning, while one has no title or no description.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from seo import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
