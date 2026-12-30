"""docs' migration on its own: taking the module away takes its table and what
site search held of it, and nothing of another module's."""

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


async def test_downgrading_removes_everything(empty_database_url: str) -> None:
    await asyncio.to_thread(
        migrations.upgrade, empty_database_url, "heads", confirm_destructive=True
    )
    await _run(
        empty_database_url,
        "INSERT INTO docs_page (id, address, digest, changed_at) "
        "VALUES (gen_random_uuid(), '/docs/one', 'x', now())",
        "INSERT INTO kernel_search_document "
        "(content_type, content_id, title, path, language, updated_at) VALUES "
        "('docs.page', gen_random_uuid(), 'One', '/docs/one', 'english', now()), "
        "('blog.post', gen_random_uuid(), 'Two', '/blog/two', 'english', now())",
    )

    await asyncio.to_thread(migrations.downgrade, empty_database_url, "docs@base")

    left = await _run(
        empty_database_url,
        "SELECT count(*) FROM kernel_search_document WHERE content_type = 'docs.page'",
        "SELECT count(*) FROM kernel_search_document WHERE content_type = 'blog.post'",
        "SELECT count(*) FROM information_schema.tables WHERE table_name LIKE 'docs%'",
    )
    assert left == [0, 1, 0]
