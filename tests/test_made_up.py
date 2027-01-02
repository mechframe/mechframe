"""What becomes of each table in a test copy (hook 21, decision 0168): every module's
say, on a database with all of them, before a real site's copy finds it missing.

A column added later and not named in its module's `MADE_UP` fails here."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import text

from harness.options import OPTIONS
from harness.registry import discover
from kernel import Database, made_up
from kernel.app import assemble
from tests.test_migrations import USER, _seed, _sync, upgrade

pytestmark = [pytest.mark.db, pytest.mark.asyncio(loop_scope="session")]

#: Every column of every table that could hold an address.
_ALL_TEXT = """
SELECT c.relname, a.attname
  FROM pg_catalog.pg_class c
  JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
  JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
  JOIN pg_catalog.pg_type t ON t.oid = a.atttypid
 WHERE c.relkind = 'r' AND t.typname IN ('text', 'varchar', 'bpchar', '_text', '_varchar', 'jsonb')
 ORDER BY 1, 2
"""


@pytest_asyncio.fixture(loop_scope="session")
async def database(empty_database_url: str) -> AsyncIterator[Database]:
    await asyncio.to_thread(upgrade, empty_database_url)
    assemble(modules=discover(), role="worker", options=OPTIONS)
    held = Database(empty_database_url, pool_size=2, max_overflow=0)
    yield held
    await held.dispose()


async def _settled(database: Database) -> tuple[made_up.Plan | None, list[str]]:
    """The plan, or everything in its way at once: one at a time is a slow way to learn."""
    async with database.sessions() as db:
        try:
            return await made_up.plan(db), []
        except made_up.Unsure as first:
            return None, [str(first)]


async def test_every_table_of_every_module_is_settled(database: Database) -> None:
    plan, wrong = await _settled(database)
    assert plan is not None, wrong
    assert plan.unsaid == (), "these come along empty, and nobody says so"


async def _addresses(db: Any) -> dict[str, set[str]]:
    """Where a real person's address stands, by column."""
    found: dict[str, set[str]] = {}
    for table, column in (await db.execute(text(_ALL_TEXT))).all():
        rows = await db.scalars(
            text(
                f'SELECT CAST("{column}" AS text) FROM "{table}" '  # noqa: S608
                f"WHERE CAST(\"{column}\" AS text) ~* '@(site|example)\\.(test|com)'"
            )
        )
        if held := {str(row) for row in rows}:
            found[f"{table}.{column}"] = held
    return found


async def test_nobody_s_address_is_left_in_a_copy_of_a_full_site(
    database: Database, empty_database_url: str
) -> None:
    await _sync(empty_database_url, _seed)
    async with database.sessions() as db:
        await db.execute(text("DELETE FROM kernel_copy_mark"))
        await db.execute(
            text("INSERT INTO auth_user_role (user_id, role_id) VALUES (:user, 'owner')"),
            {"user": USER},
        )
        before = await _addresses(db)
        assert len(before) > 10, "the seed's people have addresses"
        plan = await made_up.plan(db)
        # The audit log refuses a TRUNCATE; the real copy's rows never come along at all.
        await db.execute(text("ALTER TABLE kernel_audit_event DISABLE TRIGGER USER"))
        empty = ", ".join(f'"{table}"' for _, table in plan.emptied)
        await db.execute(text(f"TRUNCATE {empty}"))
        done = await made_up.make(db, plan, owner="owner@copy.invalid", of="site.test")
        await db.flush()
        after = await _addresses(db)
    assert set(after) <= set(done.left), json.dumps(
        {name: sorted(held) for name, held in after.items()}, indent=1
    )
