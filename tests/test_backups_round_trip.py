"""A whole site copied and brought back (contract `dev plans/contracts/backups.md`
§7): every module's tables, each with a row in it (`tests/test_migrations.py`'s),
dumped, sealed, stored, and restored into an empty database, where the catalog
and every row are what they were. Then the same by the command's own way, which
makes it safe to start on: a module added later is in this test by itself."""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import aclosing
from typing import Any

import pytest
import pytest_asyncio
from backups import copying, dump, manifest, restore, seal, store, testing
from sqlalchemy import text

from harness.options import OPTIONS
from harness.registry import discover
from kernel import Database, storage
from kernel.app import assemble
from kernel.config import reset_config
from tests.test_migrations import USER, _catalog, _revisions, _seed, _sync, upgrade

NAME = "20291229T081500000000Z-1a2b3c4d"
#: What the restore itself changes, by the kernel's part and the modules' own
#: (`recovery.py`), and what comes with doing it. Every other table is as it was.
SETTLED = {
    "auth_session",
    "auth_token",
    "auth_user",
    "backups_copy",
    "backups_file",
    "backups_health",
    "campaigns_campaign",
    "campaigns_send",
    "kernel_audit_event",
    "kernel_job",
    "kernel_trash",
}


#: Postgres writes `x IN ('a', 'b')` out with its casts in another place once it has
#: read its own writing of it: the same check, so they're compared without them.
_CASTS = re.compile(r"::character varying|::text(\[\])?|[()]")


async def _held(url: str) -> dict[str, Any]:
    """The database's catalog and every row in it."""
    found: dict[str, Any] = await _sync(url, _catalog)
    for what in ("constraints", "indexes"):
        found[what] = sorted(
            [tuple(_CASTS.sub("", str(each)) for each in row) for row in found[what]]
        )
    return found


@pytest.fixture
def second(monkeypatch: pytest.MonkeyPatch) -> Iterator[store.Store]:
    from moto import mock_aws

    for name, value in {
        store.ENDPOINT: "https://second.mechframe.test",
        store.BUCKET: "round-trip",
        store.KEY_ID: "second-key-id-AKIA1111",
        store.SECRET: "second-secret-do-not-print",
        store.SEAL_KEY: seal.new_key(),
        "STORAGE_BUCKET": "",
    }.items():
        monkeypatch.setenv(name, value)
    reset_config()
    with mock_aws():
        held = store.Store(store.place())
        held._client.create_bucket(
            Bucket="round-trip", CreateBucketConfiguration={"LocationConstraint": "auto"}
        )
        yield held
    monkeypatch.undo()
    reset_config()
    store._client.cache_clear()
    storage._client.cache_clear()


@pytest_asyncio.fixture(loop_scope="session")
async def another_url(server_url: str) -> AsyncIterator[str]:
    """A second empty database."""
    name = f"mechframe_empty_{uuid.uuid4().hex[:12]}"
    async with testing.connected(server_url) as server:
        await server.execute(text(f"CREATE DATABASE {name}"))
        yield testing.with_database(server_url, name)
        await server.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))


@pytest_asyncio.fixture(loop_scope="session")
async def copied(
    second: store.Store,
    empty_database_url: str,
    postgres_tools: None,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[manifest.Manifest, dict[str, Any]]:
    """A site with a row in every table, copied; and what it held."""
    await asyncio.to_thread(upgrade, empty_database_url)
    await _sync(empty_database_url, _seed)
    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    reset_config()
    database = Database(empty_database_url, pool_size=2, max_overflow=0)
    try:
        made = await copying.make(database.sessions, second, NAME)
    finally:
        await database.dispose()
    return made, await _held(empty_database_url)


async def test_every_table_s_rows_come_back_as_they_were(
    copied: tuple[manifest.Manifest, dict[str, Any]], second: store.Store, another_url: str
) -> None:
    made, before = copied
    assert {name.partition(".")[2] for name, rows in made.tables.items() if rows} == {
        *before["rows"],
        "alembic_version",
    }
    async with aclosing(manifest.content(second, made)) as content:
        await dump.load(another_url, made.postgres, content)
    assert await _held(another_url) == before


async def test_the_command_s_restore_changes_only_what_it_must(
    copied: tuple[manifest.Manifest, dict[str, Any]], second: store.Store, another_url: str
) -> None:
    _, before = copied
    site = restore.Site(
        assemble=lambda: assemble(modules=discover(), role="worker", options=OPTIONS),
        upgrade=upgrade,
        revisions=lambda: {each.revision for each in _revisions()},
    )
    left = await restore.into(site, second, NAME, another_url)
    assert len(left) >= 3
    after = await _held(another_url)
    assert {what: after[what] for what in after if what != "rows"} == {
        what: before[what] for what in before if what != "rows"
    }
    changed = {name for name, rows in before["rows"].items() if after["rows"][name] != rows}
    assert changed <= SETTLED, f"The restore changed more than it says: {changed - SETTLED}"
    async with testing.connected(another_url) as db:
        assert await db.scalar(text("SELECT count(*) FROM auth_session")) == 0
        assert (
            await db.scalar(text("SELECT count(*) FROM kernel_job WHERE state = 'queued'")) == 0
        ), "every job that was waiting is held"
        assert await db.scalar(text("SELECT id FROM auth_user WHERE id = :id"), {"id": USER})
