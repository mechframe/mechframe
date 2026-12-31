"""Where an address the site doesn't have went (hook 17, decision 0154). redirects
has no public page: the kernel asks this once nothing else answers."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy
from redirects import service


class _Moved(server_copy.Finder):
    async def find(
        self, db: AsyncSession, path: str, by: server_copy.By | None
    ) -> server_copy.Moved | None:
        return await service.find(db, path, by)


MOVED = _Moved()
