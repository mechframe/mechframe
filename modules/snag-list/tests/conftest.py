"""Fixtures for snag-list's tests: a session on the migrated test database (the root
conftest's `migrated_url`) with nothing on the list yet. The contract suite reads only
the running app."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import text

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=2, max_overflow=2)
    async with db.sessions() as session:
        await session.execute(text("DELETE FROM snag_list_snag"))
        await session.commit()
    yield db
    await db.dispose()
