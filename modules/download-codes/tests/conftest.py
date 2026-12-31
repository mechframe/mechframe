"""Fixtures for download-codes' tests: a session on the migrated test database (the root
conftest's `migrated_url`). Tests share it, so each makes files and codes of its own. The
backend's own fixtures are in `backend/conftest.py`; the contract suite reads only the
running app."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=4, max_overflow=4)
    yield db
    await db.dispose()
