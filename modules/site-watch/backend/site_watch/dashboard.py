"""Dashboard cards (hook 8, decision 0052):

- `site-watch.broken`, a danger, while something on a watched site doesn't work;
- `site-watch.soon`, a warning, while a certificate or a domain runs out soon;
- the setup step `site-watch.site`, done once a site is watched.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from site_watch import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP = (service.WATCH_ONE,)
