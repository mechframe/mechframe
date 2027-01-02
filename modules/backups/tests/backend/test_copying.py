"""One copy of the database (contract §7): what's in it is of one instant, it
goes back whole or not at all, and nothing private leaves by the side door."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from datetime import timedelta
from typing import Any

import pytest
from backups import copying, dump, manifest, seal, service, store, testing
from backups.models import Copy, Erased
from backups.schemas import Settings
from sqlalchemy import text

from kernel import Database, clock
from kernel.config import reset_config

from ..conftest import SECOND, VERSION, names

NAME = "20291229T081500000000Z-1a2b3c4d"


@pytest.fixture
def site(
    migrated_url: str, postgres_tools: None, monkeypatch: pytest.MonkeyPatch, buckets: Any
) -> str:
    """The site's own database is the tests'."""
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    reset_config()
    return migrated_url


async def _copied(database: Database, second: store.Store, name: str = NAME) -> manifest.Manifest:
    return await copying.make(database.sessions, second, name)


async def _load(second: store.Store, made: manifest.Manifest, url: str) -> None:
    async with aclosing(manifest.content(second, made)) as content:
        await dump.load(url, made.postgres, content)


async def test_a_copy_goes_back_into_an_empty_database_as_it_was(
    site: str, database: Database, second: store.Store, empty_database_url: str
) -> None:
    made = await _copied(database, second)
    assert made == await manifest.read(second, NAME)
    assert made.tables["public.auth_role"] > 0
    assert made.heads
    assert made.modules["backups"] == VERSION
    await _load(second, made, empty_database_url)
    async with testing.connected(empty_database_url) as there:
        assert await dump.counts(there) == made.tables
        assert await dump.heads(there) == made.heads


async def test_a_row_added_while_the_dump_runs_is_in_neither(
    site: str,
    database: Database,
    second: store.Store,
    empty_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = dump.dump
    added = f"during-{uuid.uuid4().hex[:8]}"

    async def later(url: str, found: dump.Facts) -> AsyncIterator[bytes]:
        async with database.sessions() as db:  # after the counts, before the dump
            await db.execute(
                text("INSERT INTO auth_role (id, name) VALUES (:id, :id)"), {"id": added}
            )
            await db.commit()
        async with aclosing(before(url, found)) as pieces:
            async for piece in pieces:
                yield piece

    monkeypatch.setattr(dump, "dump", later)
    made = await _copied(database, second)
    await _load(second, made, empty_database_url)
    async with testing.connected(empty_database_url) as there:
        assert await dump.counts(there) == made.tables
        assert not await there.scalar(
            text("SELECT count(*) FROM auth_role WHERE id = :id"), {"id": added}
        )
    async with testing.connected(site) as here:
        assert (await dump.counts(here))["public.auth_role"] == made.tables["public.auth_role"] + 1
        await here.execute(text("DELETE FROM auth_role WHERE id = :id"), {"id": added})


@pytest.mark.parametrize("harm", ["cut short", "changed", "another's"])
async def test_a_damaged_copy_leaves_the_database_empty(
    site: str,
    database: Database,
    second: store.Store,
    empty_database_url: str,
    buckets: Any,
    harm: str,
) -> None:
    made = await _copied(database, second)
    key = f"{seal.fingerprint(second.key)}/{manifest.database_name(NAME)}"
    whole = buckets.get_object(Bucket=SECOND, Key=key)["Body"].read()
    if harm == "cut short":
        body, words = whole[:-100], seal.CutShort.words
    elif harm == "changed":
        at = len(whole) - 100
        body, words = whole[:at] + bytes([whole[at] ^ 1]) + whole[at + 1 :], seal.Changed.words
    else:
        # A whole, genuine copy of the same name, but not the one the manifest is for.
        body = seal.seal_all(second.key, manifest.database_name(NAME), b"PGDMP and no more")
        words = "isn't the copy its manifest was written for"
    buckets.put_object(Bucket=SECOND, Key=key, Body=body)
    with pytest.raises((seal.SealError, manifest.ManifestRefused, dump.DumpFailed)) as refused:
        await _load(second, made, empty_database_url)
    if harm != "another's":  # Postgres may give up on that one before its end is reached
        assert words in str(refused.value)
    async with testing.connected(empty_database_url) as there:
        assert await dump.tables(there) == {}


async def test_a_manifest_changed_by_hand_is_refused(
    site: str, database: Database, second: store.Store, buckets: Any
) -> None:
    await _copied(database, second)
    key = f"{seal.fingerprint(second.key)}/{manifest.manifest_name(NAME)}"
    said = json.loads(buckets.get_object(Bucket=SECOND, Key=key)["Body"].read())
    for change in (
        {"tables": {**said["tables"], "public.auth_user": 12_345}},
        {"made_at": "2020-01-01T00:00:00+00:00"},
        {"signature": "0" * 64},
        {"signature": None},
    ):
        buckets.put_object(Bucket=SECOND, Key=key, Body=json.dumps({**said, **change}).encode())
        with pytest.raises(manifest.ManifestRefused, match="it was changed, or damaged"):
            await manifest.read(second, NAME)
    for body in (b"", b"[]", b"not json", b"{}"):
        buckets.put_object(Bucket=SECOND, Key=key, Body=body)
        with pytest.raises(manifest.ManifestRefused):
            await manifest.read(second, NAME)
    # A genuine manifest in another copy's folder isn't that copy's.
    other = f"{seal.fingerprint(second.key)}/{manifest.manifest_name('other')}"
    buckets.put_object(Bucket=SECOND, Key=other, Body=json.dumps(said).encode())
    with pytest.raises(manifest.ManifestRefused):
        await manifest.read(second, "other")
    assert await manifest.read(second, "no-such-copy") is None


async def test_what_leaves_the_site_is_sealed_and_the_manifest_names_nobody(
    site: str, database: Database, second: store.Store, buckets: Any
) -> None:
    async with database.sessions() as db:
        await db.execute(
            text(
                "INSERT INTO auth_user (id, email, email_normal) VALUES "
                "(gen_random_uuid(), 'Ana.Private@site.test', 'ana.private@site.test')"
            )
        )
        await db.commit()
    try:
        await _copied(database, second)
    finally:
        async with database.sessions() as db:
            await db.execute(
                text("DELETE FROM auth_user WHERE email_normal = 'ana.private@site.test'")
            )
            await db.commit()
    for key in names(buckets):
        held = buckets.get_object(Bucket=SECOND, Key=key)["Body"].read()
        assert b"private@site.test" not in held.lower()
        assert b"PGDMP" not in held  # how pg_dump's own format begins


async def test_the_tools_get_the_password_by_the_environment_and_nothing_of_the_site_s(
    site: str, database: Database, second: store.Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SECRET_KEY", "the-site-s-own-secret-key-0123456789")
    asked: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    real = asyncio.create_subprocess_exec

    async def watched(*args: Any, **kwargs: Any) -> Any:
        asked.append((args, kwargs))
        return await real(*args, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", watched)
    await _copied(database, second)
    args, kwargs = next(each for each in asked if "--format=custom" in each[0])
    assert kwargs["env"]["PGPASSWORD"]
    assert not any("PGPASSWORD" in str(arg) or "mechframe:" in str(arg) for arg in args)
    assert kwargs["stderr"] == asyncio.subprocess.DEVNULL
    held = " ".join(f"{name}={value}" for name, value in kwargs["env"].items())
    assert "the-site-s-own-secret-key" not in held
    assert not any(name.startswith(("BACKUPS_", "STORAGE_", "DATABASE")) for name in kwargs["env"])


def test_a_database_s_address_becomes_what_the_tools_read() -> None:
    env = dump._environment(
        "postgresql+asyncpg://ana:p%40ss@db.internal:6543/site?ssl=require&command_timeout=5"
    )
    assert (env["PGHOST"], env["PGPORT"], env["PGUSER"]) == ("db.internal", "6543", "ana")
    assert (env["PGPASSWORD"], env["PGSSLMODE"]) == ("p@ss", "require")
    socket = dump._environment("postgresql://ana@/site?host=/var/run/postgresql")
    assert socket["PGHOST"] == "/var/run/postgresql"
    assert "PGPASSWORD" not in socket
    assert dump._database("postgresql://x@y/it's") == "--dbname=dbname='it\\'s'"


async def test_no_tools_or_another_version_s_says_which_to_add(
    migrated_url: str, postgres_tools: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with testing.connected(migrated_url) as server:
        major = await dump.major_version(server)
    found = await dump.tool("pg_dump", major)
    monkeypatch.setattr(dump, "_own", lambda name, major: None)
    monkeypatch.setattr(dump.shutil, "which", lambda name: found)
    assert await dump.tool("pg_dump", major) == found
    words = (
        f"has Postgres {major}'s tools and the database is Postgres 99: add postgresql-client-99"
    )
    with pytest.raises(dump.WrongTools, match=words):
        await dump.tool("pg_dump", 99)
    monkeypatch.setattr(dump.shutil, "which", lambda name: None)
    with pytest.raises(dump.WrongTools, match="has no pg_dump: add postgresql-client-99 to its"):
        await dump.tool("pg_dump", 99)


async def test_a_dump_that_stops_leaves_no_copy(
    site: str, database: Database, second: store.Store, buckets: Any, monkeypatch: Any
) -> None:
    before = dump.facts

    async def gone(db: Any) -> dump.Facts:
        found = await before(db)
        return dump.Facts(**{**found.__dict__, "snapshot": "00000003-0000001B-1"})

    monkeypatch.setattr(dump, "facts", gone)
    with pytest.raises(dump.DumpFailed, match=r"pg_dump stopped before the end \(exit code 1\)"):
        await _copied(database, second)
    assert names(buckets) == []


# --- the list and the store in step -------------------------------------------------------------


async def test_the_list_learns_what_the_store_holds(
    site: str, database: Database, second: store.Store
) -> None:
    async with database.sessions() as db:
        row = await service.begin(db)
        assert row is not None
        await db.commit()
        # The worker died between the manifest and the row, and another copy
        # was made after the one this database was restored from.
        made = await _copied(database, second, row.name)
        later = f"{store.stamp(clock.now())}-feedbeef"
        await _copied(database, second, later)
        lost = Copy(name="20200101T000000000000Z-00000000", started_at=clock.now(), state="done")
        db.add(lost)
        await copying.match(db, second)
        await db.commit()
        await db.refresh(row)
        await db.refresh(lost)
        assert (row.state, row.bytes, row.finished_at) == ("done", made.bytes, made.made_at)
        assert (lost.state, lost.reason) == ("failed", copying.GONE_FROM_STORE)
        found = (await db.scalars(service.select(Copy).where(Copy.name == later))).one()
        assert found.state == "done"
        assert found.started_at == store.unstamp(later.partition("-")[0])


def _row(days_ago: float, **values: Any) -> Copy:
    at = clock.now().replace(hour=8) - timedelta(days=days_ago)
    ident = uuid.uuid4()
    made = {"id": ident, "name": f"{store.stamp(at)}-{ident.hex[:8]}", "started_at": at}
    return Copy(**{**made, "state": "done", **values})


async def test_what_s_past_its_keep_goes_and_what_the_store_locks_stays(
    database: Database, second: store.Store, buckets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = Settings(daily=2, weekly=0, monthly=0)
    rows = [_row(days) for days in (1, 2, 3, 4)]
    failed, forgotten = _row(5, state="failed"), _row(40, state="failed")
    names_of = [row.name for row in rows]
    async with database.sessions() as db:
        db.add_all([*rows, failed, forgotten])
        db.add_all(
            [
                Erased(user_id=uuid.uuid4(), erased_at=clock.now() - timedelta(days=days))
                for days in (0.5, 9)
            ]
        )
        await db.commit()
    for name in names_of:
        await second.put(manifest.database_name(name), b"x")
        await second.put(manifest.manifest_name(name), b"{}")
    await second.put(manifest.database_name(failed.name), b"x")  # a try that died, left over
    assert await copying.note_erased(database.sessions, second) == 2
    assert await copying.note_erased(database.sessions, second) == 0

    real = second.delete
    locked = manifest.manifest_name(names_of[2])

    async def delete(name: str) -> bool:
        return False if name == locked else await real(name)

    monkeypatch.setattr(second, "delete", delete)
    await copying.clear(database.sessions, second, cfg)
    async with database.sessions() as db:
        left = set(await db.scalars(service.select(Copy.name)))
        assert left == {*names_of[:3], failed.name}
        assert len(list(await db.scalars(service.select(Erased)))) == 1
    held = [name async for name, _ in manifest.folders(second)]
    assert held == sorted(names_of[:3])
    assert len([each async for each in second.names(copying.ERASED)]) == 1

    monkeypatch.setattr(second, "delete", real)  # the lock ran out
    await copying.clear(database.sessions, second, cfg)
    assert [name async for name, _ in manifest.folders(second)] == sorted(names_of[:2])


async def test_who_was_erased_since_a_copy_is_read_from_the_store(
    database: Database, second: store.Store
) -> None:
    before, after = uuid.uuid4(), uuid.uuid4()
    made_at = clock.now() - timedelta(days=3)
    async with database.sessions() as db:
        db.add(Erased(user_id=before, erased_at=made_at - timedelta(days=1)))
        db.add(Erased(user_id=after, erased_at=made_at + timedelta(days=1)))
        await db.commit()
    await copying.note_erased(database.sessions, second)
    assert await copying.erased_since(second, made_at) == {after}
    assert await copying.erased_since(second, made_at - timedelta(days=2)) == {before, after}


def test_a_copy_that_failed_its_test_holds_no_other_s_place() -> None:
    cfg = Settings(daily=1, weekly=0, monthly=0)
    bad, good, older = _row(11, test_state="failed"), _row(12, test_state="passed"), _row(13)
    staying = copying.stays([older, bad, good], cfg)
    assert staying == {good.id: ("daily",), bad.id: ()}  # kept while it's the newest there is
    bad.test_state, bad.test_reason = "running", "Too few rows came back."
    assert copying.stays([older, bad, good], cfg) == staying  # nor while it's tested again
    newest = _row(10)
    assert copying.stays([older, bad, good, newest], cfg) == {newest.id: ("daily",)}


async def test_a_dump_leaves_out_the_rows_it_s_told_to(
    empty_database_url: str, server_url: str, postgres_tools: None
) -> None:
    """For `test-copy` (decision 0168): the table comes, whatever it's called, and not a row."""
    odd = '"public"."an ""odd"" Name*"'
    async with testing.connected(empty_database_url) as db:
        for table in (odd, "public.plain"):
            await db.execute(text(f"CREATE TABLE {table} (id int)"))
            await db.execute(text(f"INSERT INTO {table} VALUES (1), (2)"))  # noqa: S608
    database = Database(empty_database_url, pool_size=1, max_overflow=0)
    try:
        async with database.sessions() as read, testing.scratch(empty_database_url) as (to, major):
            await dump.begin_reading(read)
            found = await dump.facts(read)
            left_out = [("public", 'an "odd" Name*')]
            async with aclosing(
                dump.dump(empty_database_url, found, leave_out=left_out)
            ) as content:
                await dump.load(to, major, content)
            async with testing.connected(to) as there:
                assert await dump.counts(there) == {'public.an "odd" Name*': 0, "public.plain": 2}
    finally:
        await database.dispose()
    async with testing.connected(server_url) as server:
        names = text("SELECT count(*) FROM pg_database WHERE datname LIKE 'mf\\_check\\_%'")
        assert await server.scalar(names) == 0, "the one in between is gone"
