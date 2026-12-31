"""review-requests' migration on its own: taking the module away takes its
tables and its grants, and leaves everyone else's."""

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


async def test_it_grants_the_page_and_not_the_switch_and_takes_both_away(
    empty_database_url: str,
) -> None:
    await asyncio.to_thread(
        migrations.upgrade, empty_database_url, "heads", confirm_destructive=True
    )
    granted = "SELECT count(*) FROM auth_role_permission WHERE permission = 'review-requests.{}'"
    assert await _run(
        empty_database_url,
        granted.format("request.manage"),
        granted.format("sending.switch"),
        "INSERT INTO auth_role (id, name) VALUES ('host', 'Host')",
        "INSERT INTO auth_role_permission (role_id, permission) VALUES "
        "('host', 'review-requests.sending.switch'), ('host', 'blog.post.write')",
    ) == [1, 0, 0, 0]

    await asyncio.to_thread(migrations.downgrade, empty_database_url, "review-requests@base")

    assert await _run(
        empty_database_url,
        "SELECT count(*) FROM auth_role_permission WHERE permission LIKE 'review-requests.%'",
        "SELECT count(*) FROM auth_role_permission "
        "WHERE role_id = 'host' AND permission = 'blog.post.write'",
        "SELECT count(*) FROM information_schema.tables WHERE table_name LIKE 'review_requests%'",
    ) == [0, 1, 0]
