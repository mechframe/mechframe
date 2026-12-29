"""Fixtures for swap-picker's tests: a session on the migrated test database
(the root conftest's `migrated_url`), accounts that edit and approve, and
images in the media library (dishes'). The backend's own fixtures are in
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
    db = Database(migrated_url, pool_size=2, max_overflow=2)
    yield db
    await db.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.sessions() as session:
        yield session


async def make_person(db: AsyncSession, name: str | None = None) -> uuid.UUID:
    """An active account, committed, with a unique address."""
    person = uuid.uuid4()
    await db.execute(
        text(
            "INSERT INTO auth_user (id, email, email_normal, display_name, status) "
            "VALUES (:id, :email, :email, :name, 'active')"
        ),
        {"id": person, "email": f"swap-{person.hex[:12]}@example.test", "name": name},
    )
    await db.commit()
    return person


async def make_image(db: AsyncSession, *, width: int = 1200, height: int = 900) -> uuid.UUID:
    """An image in the media library, committed: a row as an upload leaves one."""
    image = uuid.uuid4()
    await db.execute(
        text(
            "INSERT INTO media_image (id, version, file_version, content_type, sha256, width, "
            "height, bytes, filename, alt, created_at, updated_at) VALUES (:id, 1, 1, "
            "'image/png', :sha, :width, :height, 1000, 'loaf.png', 'A loaf', now(), now())"
        ),
        {"id": image, "sha": image.hex * 2, "width": width, "height": height},
    )
    await db.commit()
    return image
