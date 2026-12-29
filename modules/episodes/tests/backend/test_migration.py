"""episodes' migration on its own: taking episodes away takes what it left in
the kernel's table and media's with it, and its grants (portfolio's)."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from harness import migrations
from kernel.db import async_database_url

pytestmark = pytest.mark.db

EPISODE = "00000000-0000-0000-0000-0000000000e1"
IMAGE = "00000000-0000-0000-0000-0000000000e2"


async def _run(url: str, *statements: str) -> list[int]:
    engine = create_async_engine(async_database_url(url))
    try:
        async with engine.begin() as connection:
            counts = []
            for statement in statements:
                found = await connection.execute(
                    text(statement), {"episode": EPISODE, "image": IMAGE}
                )
                counts.append(found.scalar_one() if statement.startswith("SELECT") else 0)
            return counts
    finally:
        await engine.dispose()


async def test_downgrading_episodes_removes_its_documents_uses_and_grants(
    empty_database_url: str,
) -> None:
    await asyncio.to_thread(
        migrations.upgrade, empty_database_url, "heads", confirm_destructive=True
    )
    await _run(
        empty_database_url,
        "INSERT INTO kernel_search_document (content_type, content_id, title, body, path, "
        "language, updated_at) VALUES ('episodes.episode', CAST(:episode AS uuid), 'Pie', '', "
        "'/episodes/pie', 'english', now()), ('blog.post', CAST(:episode AS uuid), 'A post', "
        "'', '/blog/x', 'english', now())",
        "INSERT INTO media_image (id, version, file_version, content_type, sha256, width, height, "
        "bytes, filename, created_at, updated_at) VALUES (CAST(:image AS uuid), 1, 1, 'image/png', "
        "repeat('c', 64), 640, 480, 1000, 'pie.png', now(), now())",
        "INSERT INTO media_use (id, image_id, owner, label, link, created_at) VALUES "
        "(gen_random_uuid(), CAST(:image AS uuid), 'episodes.episode:' || :episode, 'Pie', "
        "'/admin/episodes', now()), "
        "(gen_random_uuid(), CAST(:image AS uuid), 'blog.post:' || :episode, 'A post', "
        "'/admin/blog/x', now())",
        "INSERT INTO auth_role (id, name) VALUES ('host', 'Host')",
        "INSERT INTO auth_role_permission (role_id, permission) VALUES "
        "('host', 'episodes.episode.manage'), ('host', 'blog.post.write')",
    )

    await asyncio.to_thread(migrations.downgrade, empty_database_url, "episodes@base")

    left = await _run(
        empty_database_url,
        "SELECT count(*) FROM kernel_search_document WHERE content_type = 'episodes.episode'",
        "SELECT count(*) FROM kernel_search_document WHERE content_type = 'blog.post'",
        "SELECT count(*) FROM media_use WHERE owner LIKE 'episodes.episode:%'",
        "SELECT count(*) FROM media_use WHERE owner LIKE 'blog.post:%'",
        "SELECT count(*) FROM auth_role_permission WHERE permission LIKE 'episodes.%'",
        "SELECT count(*) FROM auth_role_permission "
        "WHERE role_id = 'host' AND permission = 'blog.post.write'",
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'episodes_episode'",
    )
    assert left == [0, 1, 0, 1, 0, 1, 0]
