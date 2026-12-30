"""Fixtures for dishes' tests: a session on the migrated test database (the
root conftest's `migrated_url`), accounts that edit and sign off, images in
the media library, and slugs unique to each test, so tests sharing the
database never meet (roster's). The backend's own fixtures are in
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


def slug() -> str:
    """A slug no other test uses."""
    return f"d-{uuid.uuid4().hex[:12]}"


async def make_role(db: AsyncSession, *permissions: str) -> str:
    """A site's own role holding `permissions`, committed: a chef's, say."""
    role = f"r-{uuid.uuid4().hex[:12]}"
    await db.execute(
        text("INSERT INTO auth_role (id, name) VALUES (:id, :name)"),
        {"id": role, "name": f"Role {role}"},
    )
    for key in permissions:
        await db.execute(
            text("INSERT INTO auth_role_permission (role_id, permission) VALUES (:id, :key)"),
            {"id": role, "key": key},
        )
    await db.commit()
    return role


async def make_person(
    db: AsyncSession, name: str | None = None, *, role: str | None = None
) -> uuid.UUID:
    """An active account, committed, with a unique address, holding `role` when one is given."""
    person = uuid.uuid4()
    await db.execute(
        text(
            "INSERT INTO auth_user (id, email, email_normal, display_name, status) "
            "VALUES (:id, :email, :email, :name, 'active')"
        ),
        {"id": person, "email": f"dishes-{person.hex[:12]}@example.test", "name": name},
    )
    if role is not None:
        await db.execute(
            text("INSERT INTO auth_user_role (user_id, role_id) VALUES (:id, :role)"),
            {"id": person, "role": role},
        )
    await db.commit()
    return person


async def make_image(
    db: AsyncSession, alt: str = "A dish", *, width: int = 1200, height: int = 900
) -> uuid.UUID:
    """An image in the media library, committed: a row as an upload leaves one."""
    image = uuid.uuid4()
    await db.execute(
        text(
            "INSERT INTO media_image (id, version, file_version, content_type, sha256, width, "
            "height, bytes, filename, alt, created_at, updated_at) VALUES (:id, 1, 1, "
            "'image/png', :sha, :width, :height, 1000, 'dish.png', :alt, now(), now())"
        ),
        {"id": image, "sha": image.hex * 2, "width": width, "height": height, "alt": alt},
    )
    await db.commit()
    return image
