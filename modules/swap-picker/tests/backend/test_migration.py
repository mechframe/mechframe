"""swap-picker's migration on its own: taking the module away takes its
tables and its grants with it, and no other module's (portfolio's)."""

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


async def test_downgrading_removes_its_tables_and_grants(empty_database_url: str) -> None:
    await asyncio.to_thread(
        migrations.upgrade, empty_database_url, "heads", confirm_destructive=True
    )
    granted = await _run(
        empty_database_url,
        "SELECT count(*) FROM auth_role_permission "
        "WHERE permission = 'swap-picker.picker.manage' AND role_id IN ('admin', 'editor')",
        "SELECT count(*) FROM auth_role_permission "
        "WHERE permission = 'swap-picker.picker.publish'",
        "INSERT INTO auth_role (id, name) VALUES ('host', 'Host')",
        "INSERT INTO auth_role_permission (role_id, permission) VALUES "
        "('host', 'swap-picker.picker.publish'), ('host', 'blog.post.write')",
    )
    assert granted[:2] == [2, 0]  # putting one live is the owner's to give

    await asyncio.to_thread(migrations.downgrade, empty_database_url, "swap-picker@base")

    left = await _run(
        empty_database_url,
        "SELECT count(*) FROM auth_role_permission WHERE permission LIKE 'swap-picker.%'",
        "SELECT count(*) FROM auth_role_permission "
        "WHERE role_id = 'host' AND permission = 'blog.post.write'",
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_name IN ('swap_picker_picker', 'swap_picker_choice')",
    )
    assert left == [0, 1, 0]
