"""Fixtures for seo's tests: a session on the migrated test database (the root
conftest's `migrated_url`) with nothing looked at yet. The backend's own fixtures
are in `backend/conftest.py`; the contract suite reads only the running app."""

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
            "DELETE FROM seo_page",
            "DELETE FROM seo_picture",
            "DELETE FROM seo_look",
            "DELETE FROM kernel_setting WHERE module_id = 'seo'",
            "DELETE FROM kernel_setting_version WHERE module_id = 'seo'",
            "DELETE FROM kernel_job WHERE name LIKE 'seo.%'",
        ):
            await session.execute(text(statement))
        await session.commit()
    yield db
    await db.dispose()
