"""Fixtures for chargebacks' tests: a session on the migrated test database (the
root conftest's `migrated_url`). The contract suite reads only the running app
(`contract/conftest.py`), but for what goes when a person is erased."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=2, max_overflow=2)
    yield db
    await db.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    """Rolled back at the end: nothing a test here writes meets another's."""
    async with database.sessions() as session:
        yield session
        await session.rollback()
