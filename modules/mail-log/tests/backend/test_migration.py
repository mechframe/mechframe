"""mail-log's migration on its own: no role is given either permission, and taking
the module away takes its tables and any grant of them with it."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from harness import migrations
from kernel.db import async_database_url

pytestmark = pytest.mark.db


async def _run(url: str, *statements: str) -> list[int]:
    engine = create_async_engine(async_database_url(url))
    try:
        async with engine.begin() as connection:
            counts = []
            for statement in statements:
                found = await connection.execute(text(statement))
                counts.append(found.scalar_one() if statement.startswith("SELECT") else 0)
            return counts
    finally:
        await engine.dispose()


async def test_nobody_starts_with_it_and_downgrading_removes_everything(
    empty_database_url: str,
) -> None:
    await asyncio.to_thread(
        migrations.upgrade, empty_database_url, "heads", confirm_destructive=True
    )
    granted = "SELECT count(*) FROM auth_role_permission WHERE permission LIKE 'mail-log.%'"
    begun = await _run(
        empty_database_url,
        granted,
        "INSERT INTO auth_role (id, name) VALUES ('host', 'Host')",
        "INSERT INTO auth_role_permission (role_id, permission) VALUES "
        "('host', 'mail-log.mail.read'), ('host', 'blog.post.write')",
    )
    assert begun[0] == 0  # who was emailed what is the owner's to show

    await asyncio.to_thread(migrations.downgrade, empty_database_url, "mail-log@base")

    left = await _run(
        empty_database_url,
        granted,
        "SELECT count(*) FROM auth_role_permission WHERE role_id = 'host'",
        "SELECT count(*) FROM information_schema.tables WHERE table_name LIKE 'mail_log%'",
    )
    assert left == [0, 1, 0]
