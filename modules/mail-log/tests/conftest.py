"""Fixtures for mail-log's tests: a session on the migrated test database (the
root conftest's `migrated_url`) with an empty log. The backend's own fixtures
are in `backend/conftest.py`; the contract suite reads only the running app."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=2, max_overflow=2)
    async with db.sessions() as session:
        await session.execute(text("DELETE FROM mail_log_mail"))
        await session.execute(text("DELETE FROM mail_log_day"))
        # Mail that other tests queued and never sent would be this worker's too.
        await session.execute(text("DELETE FROM kernel_job WHERE name = 'kernel.send_mail'"))
        await session.commit()
    yield db
    await db.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.sessions() as session:
        yield session
