"""dishes' migration on its own: taking dishes away takes what it left in the
kernel's tables and media's with it, and its grants, a site's own role's too,
while those tables and everyone else's rows stay (roster's)."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from harness import migrations
from kernel.db import async_database_url

pytestmark = pytest.mark.db

DISH = "00000000-0000-0000-0000-0000000000f1"
IMAGE = "00000000-0000-0000-0000-0000000000f2"


async def _run(url: str, *statements: str) -> list[object]:
    engine = create_async_engine(async_database_url(url))
    try:
        async with engine.begin() as connection:
            found = []
            for statement in statements:
                answer = await connection.execute(text(statement), {"dish": DISH, "image": IMAGE})
                found.append(answer.scalar() if statement.startswith("SELECT") else 0)
            return found
    finally:
        await engine.dispose()


async def test_nobody_but_an_owner_signs_off_until_an_owner_says_so(
    empty_database_url: str,
) -> None:
    await asyncio.to_thread(
        migrations.upgrade, empty_database_url, "heads", confirm_destructive=True
    )
    manages, signs = await _run(
        empty_database_url,
        "SELECT string_agg(role_id, ',' ORDER BY role_id) FROM auth_role_permission "
        "WHERE permission = 'dishes.dish.manage'",
        "SELECT count(*) FROM auth_role_permission WHERE permission = 'dishes.dish.sign_off'",
    )
    assert (manages, signs) == ("admin,editor", 0)


async def test_downgrading_dishes_removes_its_documents_uses_and_grants(
    empty_database_url: str,
) -> None:
    await asyncio.to_thread(
        migrations.upgrade, empty_database_url, "heads", confirm_destructive=True
    )
    await _run(
        empty_database_url,
        "INSERT INTO kernel_search_document (content_type, content_id, title, body, path, "
        "language, updated_at) VALUES "
        "('dishes.dish', CAST(:dish AS uuid), 'Tart', 'Tart', '/dishes/tart', 'english', now()), "
        "('probe.thing', CAST(:dish AS uuid), 'Thing', 'Thing', '/thing', 'english', now())",
        "INSERT INTO media_image (id, version, file_version, content_type, sha256, width, height, "
        "bytes, filename, created_at, updated_at) VALUES (CAST(:image AS uuid), 1, 1, 'image/png', "
        "repeat('f', 64), 640, 640, 1000, 'dish.png', now(), now())",
        "INSERT INTO media_use (id, image_id, owner, label, link, created_at) VALUES "
        "(gen_random_uuid(), CAST(:image AS uuid), 'dishes.dish:' || :dish, 'Tart', "
        "'/admin/dishes/x', now()), "
        "(gen_random_uuid(), CAST(:image AS uuid), 'blog.post:' || :dish, 'A post', "
        "'/admin/blog/x', now())",
        "INSERT INTO auth_role (id, name) VALUES ('cook', 'Cook')",
        "INSERT INTO auth_role_permission (role_id, permission) VALUES "
        "('cook', 'dishes.dish.sign_off'), ('cook', 'blog.post.write')",
    )

    await asyncio.to_thread(migrations.downgrade, empty_database_url, "dishes@base")

    left = await _run(
        empty_database_url,
        "SELECT count(*) FROM kernel_search_document WHERE content_type = 'dishes.dish'",
        "SELECT count(*) FROM kernel_search_document WHERE content_type = 'probe.thing'",
        "SELECT count(*) FROM media_use WHERE owner LIKE 'dishes.dish:%'",
        "SELECT count(*) FROM media_use WHERE owner LIKE 'blog.post:%'",
        "SELECT count(*) FROM auth_role_permission WHERE permission LIKE 'dishes.%'",
        "SELECT count(*) FROM auth_role_permission "
        "WHERE role_id = 'cook' AND permission = 'blog.post.write'",
        "SELECT count(*) FROM information_schema.tables WHERE table_name LIKE 'dishes_%'",
    )
    assert left == [0, 1, 0, 1, 0, 1, 0]
