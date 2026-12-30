"""The weekly test (contract §7): it passes on a good copy, fails on a damaged
one, says "not tested" where it can't be run, and always tidies up."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from backups import copying, dump, files, manifest, seal, testing
from backups.store import Store, StoreFailed
from sqlalchemy import text

from kernel import Database, clock, storage
from kernel.config import reset_config

from ..conftest import SECOND, unique

NAME = "20291229T081500000000Z-1a2b3c4d"


@pytest_asyncio.fixture(loop_scope="session")
async def copied(
    migrated_url: str,
    postgres_tools: None,
    database: Database,
    second: Store,
    monkeypatch: pytest.MonkeyPatch,
) -> manifest.Manifest:
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    reset_config()
    await storage.put("media/one", b"words", content_type="text/plain")
    made = await copying.make(database.sessions, second, NAME)
    await files.copy_new(database.sessions, second, until=float("inf"))
    return made


async def _test(database: Database, second: Store, url: str, max_mb: int = 2048) -> str | None:
    return await testing.test(database.sessions, second, url, NAME, max_mb=max_mb)


async def _checks(url: str) -> list[str]:
    async with testing.connected(url) as server:
        return sorted(
            await server.scalars(
                text("SELECT datname FROM pg_database WHERE datname LIKE 'mf\\_check\\_%'")
            )
        )


async def test_a_good_copy_passes_and_nothing_s_left_behind(
    copied: manifest.Manifest, migrated_url: str, database: Database, second: Store
) -> None:
    assert await _test(database, second, migrated_url) is None
    assert await _checks(migrated_url) == []


async def test_a_damaged_copy_fails(
    copied: manifest.Manifest, migrated_url: str, database: Database, second: Store, buckets: Any
) -> None:
    key = f"{seal.fingerprint(second.key)}/{manifest.database_name(NAME)}"
    whole = buckets.get_object(Bucket=SECOND, Key=key)["Body"].read()
    buckets.put_object(Bucket=SECOND, Key=key, Body=whole[:2000] + b"!" + whole[2001:])
    assert await _test(database, second, migrated_url) == seal.Changed.words
    buckets.put_object(Bucket=SECOND, Key=key, Body=whole[: len(whole) // 2])
    assert await _test(database, second, migrated_url) in (
        seal.CutShort.words,
        seal.Changed.words,
    )
    buckets.delete_object(Bucket=SECOND, Key=key)
    assert await _test(database, second, migrated_url) is not None
    assert await _checks(migrated_url) == []


@pytest.mark.parametrize("lost", ["rows", "table", "heads"])
async def test_a_copy_that_comes_back_with_less_fails(
    copied: manifest.Manifest,
    migrated_url: str,
    database: Database,
    second: Store,
    monkeypatch: pytest.MonkeyPatch,
    lost: str,
) -> None:
    before = dump.load

    async def load(url: str, major: int, content: AsyncIterator[bytes]) -> None:
        await before(url, major, content)
        async with testing.connected(url) as db:
            if lost == "rows":
                await db.execute(text("DELETE FROM kernel_setting"))
                await db.execute(text("INSERT INTO auth_role (id, name) VALUES ('new', 'New')"))
            elif lost == "table":
                await db.execute(text("DROP TABLE backups_file"))
            else:
                await db.execute(text("DELETE FROM alembic_version WHERE version_num ~ 'backups'"))

    monkeypatch.setattr(dump, "load", load)
    said = await _test(database, second, migrated_url)
    assert said is not None
    if lost == "heads":
        assert "at another migration" in said
    else:
        assert "The rows that came back aren't as many as were copied: public." in said
        assert ("public.auth_role" in said) is (lost == "rows")
        assert ("public.backups_file" in said) is (lost == "table")
    assert await _checks(migrated_url) == []


async def test_a_file_that_s_wrong_fails_the_test(
    copied: manifest.Manifest, migrated_url: str, database: Database, second: Store
) -> None:
    async with database.sessions() as db:
        await db.execute(text("UPDATE backups_file SET sha256 = repeat('0', 64)"))
        await db.commit()
    said = await _test(database, second, migrated_url)
    assert said is not None
    assert "A file read back from the store" in said


async def test_a_copy_too_big_to_test_says_so(
    copied: manifest.Manifest, migrated_url: str, database: Database, second: Store
) -> None:
    with pytest.raises(testing.Unable, match="over 1 MB, the most a test takes on"):
        await _test(database, second, migrated_url, max_mb=1)


async def test_a_user_who_may_not_make_a_database_can_t_test(
    copied: manifest.Manifest, migrated_url: str, database: Database, second: Store
) -> None:
    role = unique("weak").replace("-", "_")
    async with testing.connected(migrated_url) as server:
        if not await server.scalar(
            text("SELECT rolsuper OR rolcreaterole FROM pg_roles WHERE rolname = current_user")
        ):
            pytest.skip("the tests' own user may not make another")
        await server.execute(text(f"CREATE ROLE {role} LOGIN PASSWORD 'weak-pass'"))
        try:
            url = re.sub(r"//[^@]+@", f"//{role}:weak-pass@", migrated_url)
            with pytest.raises(testing.Unable, match="isn't allowed to make a database"):
                await _test(database, second, url)
        finally:
            await server.execute(text(f"DROP ROLE {role}"))


async def test_no_tools_and_no_store_are_no_failure_of_the_copy(
    copied: manifest.Manifest,
    migrated_url: str,
    database: Database,
    second: Store,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def none(name: str, major: int) -> str:
        raise dump.WrongTools("The site doesn't have pg_restore.")

    with monkeypatch.context() as patched:
        patched.setattr(dump, "tool", none)
        with pytest.raises(testing.Unable, match="doesn't have pg_restore"):
            await _test(database, second, migrated_url)

    async def down(*args: Any, **kwargs: Any) -> None:
        raise StoreFailed("The second store couldn't be reached to read a copy.")

    monkeypatch.setattr(second, "_call", down)
    with pytest.raises(testing.Unable, match="couldn't be reached"):
        await _test(database, second, migrated_url)
    assert await _checks(migrated_url) == []


async def test_what_a_dead_worker_left_is_dropped_and_nothing_else(
    copied: manifest.Manifest, migrated_url: str, database: Database, second: Store
) -> None:
    now = clock.now().strftime("%Y%m%d%H%M")
    old, young, other = "mf_check_202001010000_0a1b2c3d", f"mf_check_{now}_0a1b2c3d", "mf_check_me"
    async with testing.connected(migrated_url) as server:
        for name in (old, young, other):
            await server.execute(text(f"CREATE DATABASE {name} TEMPLATE template0"))
        try:
            assert await _test(database, second, migrated_url) is None
            assert await _checks(migrated_url) == [young, other]
        finally:
            for name in (old, young, other):
                await server.execute(text(f"DROP DATABASE IF EXISTS {name}"))
