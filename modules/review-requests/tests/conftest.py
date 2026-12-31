"""Fixtures for the review-requests module's tests: a session on the migrated
test database (the root conftest's `migrated_url`), an owner of the site, and
addresses unique to each test. The backend's own fixtures are in
`backend/conftest.py`; the contract suite reads only the running app."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=3, max_overflow=2)
    yield db
    await db.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.sessions() as session:
        yield session


@pytest_asyncio.fixture(loop_scope="session")
async def staff(db: AsyncSession) -> uuid.UUID:
    """An account, committed: whoever does things in a test."""
    person = uuid.uuid4()
    await db.execute(
        text("INSERT INTO auth_user (id, email, email_normal) VALUES (:id, :email, :email)"),
        {"id": person, "email": f"staff-{person.hex[:12]}@example.test"},
    )
    await db.commit()
    return person


def address(name: str = "customer") -> str:
    """An address no other test uses."""
    return f"{name}-{uuid.uuid4().hex[:10]}@example.org"
