"""Dashboard cards (hook 8, decision 0052):

- the setup step `backups.store`, "Copy the site somewhere safe", until the
  second store's variables are set and right;
- `backups.failing`, a danger, while no copy has worked for a day and a half or
  the last test failed;
- `backups.same_address`, a warning, while the copies sit in the same storage
  account as the site's files.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backups import service
from kernel import attention, setup


async def _set_up(db: AsyncSession) -> bool:
    return service.set_up() is not None


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


SETUP = (
    setup.Step(
        key="backups.store",
        title="Copy the site somewhere safe",
        why=(
            "Every night the database and the files are copied, encrypted, to a storage account "
            "with another company. Until that's set up, what the host loses is gone."
        ),
        link=service.PAGE,
        permission=service.MANAGE,
        done=_set_up,
    ),
)
ATTENTION = _attention
