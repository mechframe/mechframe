"""Fixtures for hours' tests: a session on the migrated test database (the root
conftest's `migrated_url`) where nobody has said yet when the place is open. The
backend's own fixtures are in `backend/conftest.py`; the contract suite reads only the
running app."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import text

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=2, max_overflow=2)
    async with db.sessions() as session:
        for statement in (
            "DELETE FROM hours_day",
            "DELETE FROM kernel_setting WHERE module_id = 'hours'",
            "DELETE FROM kernel_setting_version WHERE module_id = 'hours'",
        ):
            await session.execute(text(statement))
        await session.commit()
    yield db
    await db.dispose()
