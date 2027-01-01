"""Fixtures for site-watch's tests: a session on the migrated test database (the root
conftest's `migrated_url`) with no site watched yet. The backend's own fixtures are in
`backend/conftest.py`; the contract suite reads only the running app."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import text

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=4, max_overflow=4)
    async with db.sessions() as session:
        for statement in (
            "DELETE FROM site_watch_site",
            "DELETE FROM kernel_job WHERE name LIKE 'site-watch.%'",
        ):
            await session.execute(text(statement))
        await session.commit()
    yield db
    await db.dispose()
