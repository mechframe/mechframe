"""Fixtures for nutrition-facts' tests: a session on the migrated test database
(the root conftest's `migrated_url`) and an account to act as. The backend's
own fixtures are in `backend/conftest.py`; the contract suite reads only the
running app."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=2, max_overflow=2)
    yield db
    await db.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.sessions() as session:
        yield session


async def make_person(db: AsyncSession) -> uuid.UUID:
    """An account, committed, with a unique address."""
    person = uuid.uuid4()
    await db.execute(
        text(
            "INSERT INTO auth_user (id, email, email_normal, display_name) "
            "VALUES (:id, :email, :email, 'Ed')"
        ),
        {"id": person, "email": f"nutrition-{person.hex[:12]}@example.test"},
    )
    await db.commit()
    return person
