"""The feeds themselves (hook 19, decision 0161): `/feed`, everything new, and
`/feed/<module>`, one module's."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from feeds import service
from kernel import server_copy


class _Feeds(server_copy.Files):
    async def file(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.File | None:
        return await service.feed(db, params.get("module"))

    async def alternates(self, db: AsyncSession) -> Sequence[server_copy.Alternate]:
        return await service.alternates(db)


MADE_FILES = _Feeds()
