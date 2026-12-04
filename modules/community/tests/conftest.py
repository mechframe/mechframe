"""Fixtures for community's tests: a session on the migrated test database (the
root conftest's `migrated_url`), people, roles and channels whose keys are
unique to each test, so tests sharing the database never meet (isolation by
unique keys). The backend's own fixtures are in `backend/conftest.py`; the
contract suite reads only the running app."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=4, max_overflow=4)
    yield db
    await db.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.sessions() as session:
        yield session


@dataclass(frozen=True)
class Who:
    """An account as the routes hand one to the service."""

    id: uuid.UUID
    email: str
    email_verified_at: datetime | None
    created_at: datetime


#: Long enough ago that no link of theirs is a new member's.
LONG_AGO = datetime(2026, 1, 1, tzinfo=UTC)


async def make_role(db: AsyncSession, *permissions: str, name: str | None = None) -> str:
    """A site's own role holding `permissions`, committed."""
    role = f"r-{uuid.uuid4().hex[:12]}"
    await db.execute(
        text("INSERT INTO auth_role (id, name) VALUES (:id, :name)"),
        {"id": role, "name": name or f"Role {role}"},
    )
    for key in permissions:
        await db.execute(
            text("INSERT INTO auth_role_permission (role_id, permission) VALUES (:id, :key)"),
            {"id": role, "key": key},
        )
    await db.commit()
    return role


async def make_person(
    db: AsyncSession,
    name: str | None = "A person",
    *,
    roles: Sequence[str] = (),
    verified: bool = True,
    joined: datetime = LONG_AGO,
) -> Who:
    """An account, committed, with a unique address, holding `roles`."""
    person = uuid.uuid4()
    email = f"community-{person.hex[:12]}@example.test"
    verified_at = LONG_AGO if verified else None
    await db.execute(
        text(
            "INSERT INTO auth_user (id, email, email_normal, display_name, email_verified_at,"
            " created_at) VALUES (:id, :email, :email, :name, :verified, :joined)"
        ),
        {"id": person, "email": email, "name": name, "verified": verified_at, "joined": joined},
    )
    for role in roles:
        await db.execute(
            text("INSERT INTO auth_user_role (user_id, role_id) VALUES (:id, :role)"),
            {"id": person, "role": role},
        )
    await db.commit()
    return Who(person, email, verified_at, joined)
