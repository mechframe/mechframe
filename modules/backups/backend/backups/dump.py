"""The database, out and in (`dev plans/contracts/backups.md` §2, steps 1 and
2; decision 0127), with Postgres's own tools.

**The counts and the dump are of one instant.** `facts` is asked inside a
transaction of its own that reads and never writes (`begin_reading`): it
exports the transaction's snapshot, counts each table's rows and reads the
migration heads, and `dump` hands that snapshot to `pg_dump` while the
transaction stays open. A row written meanwhile is in neither.

**`load` is all or nothing:** `pg_restore` puts everything back in one
transaction, so a copy that turns out to be cut short or changed halfway
leaves the database as it was. It's fed only what `seal.Opener` has passed.

**The tools must be the database's own version.** `pg_dump` refuses a newer
server, and what it makes isn't sure to load into an older one, so `tool`
takes only the same major version, and says which package is missing.

**Nothing they say is kept.** Postgres's messages can hold a row's content and
the server's address, so their error output goes nowhere: there's the exit
code, and our words for it. The password goes by the environment, which only
the site's own user can read, never on the command line, which everyone can.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shutil
from collections.abc import AsyncGenerator, AsyncIterator, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from kernel import clock

#: How much of the tool's output is taken at a time.
READ = 1024 * 1024
#: How long `pg_dump` waits for a table someone else holds, such as a migration.
LOCK_WAIT = "60s"
_VERSION = re.compile(r"\b(\d+)(?:\.\d+)?")
_SSL = {"true": "require", "false": "disable"}


class DumpFailed(Exception):
    """The database couldn't be read or put back. Its text is for a person."""


class WrongTools(DumpFailed):
    """The site's server has no Postgres tools, or another version's."""


@dataclass(frozen=True)
class Facts:
    """The database at one instant, as the copy's manifest says it."""

    #: The transaction's snapshot, which lasts as long as the transaction.
    snapshot: str
    made_at: datetime
    #: Postgres's major version.
    postgres: int
    #: Alembic's heads, in order.
    heads: tuple[str, ...]
    #: Rows by table, `schema.table`.
    tables: Mapping[str, int]
    #: How much disk the database takes.
    bytes: int


async def begin_reading(db: AsyncSession) -> None:
    """Makes the session's new transaction one that sees a single instant and
    can't write. Nothing may have been asked of it yet."""
    await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    # A big table takes longer to count, and the dump longer to run, than a
    # site may allow a page's query.
    await db.execute(text("SET LOCAL statement_timeout = 0"))
    await db.execute(text("SET LOCAL idle_in_transaction_session_timeout = 0"))


async def major_version(db: AsyncSession | AsyncConnection) -> int:
    found = await db.scalar(text("SELECT current_setting('server_version_num')::int"))
    return int(found or 0) // 10_000


#: The site's own tables: not Postgres's, nor an extension's, which come with it.
_TABLES = """
SELECT n.nspname || '.' || c.relname, format('%I.%I', n.nspname, c.relname)
  FROM pg_catalog.pg_class c
  JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
 WHERE c.relkind = 'r'
   AND c.relpersistence <> 't'
   AND n.nspname <> 'information_schema'
   AND n.nspname !~ '^pg_'
   AND NOT EXISTS (
       SELECT 1 FROM pg_catalog.pg_depend d
        WHERE d.classid = 'pg_catalog.pg_class'::regclass
          AND d.objid = c.oid AND d.deptype = 'e')
 ORDER BY 1
"""


async def tables(db: AsyncSession | AsyncConnection) -> dict[str, str]:
    """Each table's name, and the name as SQL takes it."""
    return {str(name): str(quoted) for name, quoted in (await db.execute(text(_TABLES))).all()}


async def counts(db: AsyncSession | AsyncConnection) -> dict[str, int]:
    """How many rows each table has."""
    found = {}
    for name, quoted in (await tables(db)).items():
        # The name is the catalog's own, quoted by Postgres.
        rows = await db.scalar(text(f"SELECT count(*) FROM {quoted}"))  # noqa: S608
        found[name] = int(rows or 0)
    return found


async def heads(db: AsyncSession | AsyncConnection) -> tuple[str, ...]:
    """The database's migration heads; none in one no migration has run on."""
    if await db.scalar(text("SELECT to_regclass('alembic_version')")) is None:
        return ()
    rows = await db.scalars(text("SELECT version_num FROM alembic_version"))
    return tuple(sorted(str(row) for row in rows))


async def facts(db: AsyncSession) -> Facts:
    """The database as this transaction sees it: `begin_reading` first."""
    snapshot = str(await db.scalar(text("SELECT pg_export_snapshot()")))
    made_at = clock.now()
    size = await db.scalar(text("SELECT pg_database_size(current_database())"))
    return Facts(
        snapshot=snapshot,
        made_at=made_at,
        postgres=await major_version(db),
        heads=await heads(db),
        tables=await counts(db),
        bytes=int(size or 0),
    )


async def _version_of(path: str) -> int:
    process = await asyncio.create_subprocess_exec(
        path,
        "--version",
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    said, _ = await process.communicate()
    # "pg_dump (PostgreSQL) 16.10 (Debian 16.10-1.pgdg12+1)"
    found = _VERSION.search(said.decode("utf-8", "replace").partition("(PostgreSQL)")[2])
    return int(found[1]) if found else 0


def _own(name: str, major: int) -> str | None:
    """`name` where Debian keeps each version's, if this one's is in."""
    path = Path(f"/usr/lib/postgresql/{major}/bin/{name}")
    return str(path) if path.is_file() else None


async def tool(name: str, major: int) -> str:
    """Where Postgres `major`'s `name` is, or `WrongTools`."""
    if (own := _own(name, major)) is not None:
        return own
    found = shutil.which(name)
    if found is None:
        raise WrongTools(
            f"The site's server has no {name}: add postgresql-client-{major} to its Dockerfile, "
            "as backups' MODULE.md shows."
        )
    version = await _version_of(found)
    if version != major:
        raise WrongTools(
            f"The site's server has Postgres {version}'s tools and the database is Postgres "
            f"{major}: add postgresql-client-{major} to its Dockerfile."
        )
    return found


def _environment(url: str) -> dict[str, str]:
    """What the tools need to reach the database at `url`, as they read it,
    and nothing else of the site's environment: its secrets aren't theirs."""
    at = make_url(url)
    query = {name: value for name, value in at.query.items() if isinstance(value, str)}
    ssl = query.get("sslmode") or query.get("ssl") or ""
    given = {
        "PGHOST": at.host or query.get("host", ""),
        "PGPORT": str(at.port or query.get("port", "")),
        "PGUSER": at.username or query.get("user", ""),
        "PGPASSWORD": str(at.password or query.get("password", "")),
        "PGSSLMODE": _SSL.get(ssl.lower(), ssl),
        "PGSSLROOTCERT": query.get("sslrootcert", ""),
        "PGAPPNAME": "mechframe-backups",
        "PGCONNECT_TIMEOUT": "20",
        "LC_ALL": "C",
    }
    for name in ("PATH", "HOME", "SYSTEMROOT"):
        given[name] = os.environ.get(name, "")
    return {name: value for name, value in given.items() if value}


def _database(url: str) -> str:
    """`url`'s database as an argument: its name, and nothing else of it."""
    name = (make_url(url).database or "").replace("\\", "\\\\").replace("'", "\\'")
    return f"--dbname=dbname='{name}'"


def _named(name: str) -> str:
    """A name as the tools' patterns take it to the letter."""
    return '"' + name.replace('"', '""') + '"'


async def _end(process: asyncio.subprocess.Process) -> None:
    """The tool gone, whatever it was doing."""
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await asyncio.shield(process.wait())


async def dump(
    url: str, found: Facts, *, leave_out: Iterable[tuple[str, str]] = ()
) -> AsyncGenerator[bytes]:
    """The database at `url` as `found` saw it, in `pg_dump`'s own format, a
    piece at a time. Take it inside `contextlib.aclosing`, so the tool ends
    when the taking does. `DumpFailed` if it stops before the end. The tables
    in `leave_out`, each `(schema, table)`, come with no rows."""
    path = await tool("pg_dump", found.postgres)
    process = await asyncio.create_subprocess_exec(
        path,
        "--format=custom",
        f"--snapshot={found.snapshot}",
        f"--lock-wait-timeout={LOCK_WAIT}",
        "--no-password",
        *(f"--exclude-table-data={_named(schema)}.{_named(table)}" for schema, table in leave_out),
        _database(url),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=_environment(url),
        limit=READ,
    )
    assert process.stdout is not None  # noqa: S101 (asked for above)
    try:
        held = bytearray()
        while data := await process.stdout.read(READ):
            held += data
            if len(held) >= READ:
                yield bytes(held)
                held.clear()
        if held:
            yield bytes(held)
        code = await process.wait()
        if code:
            raise DumpFailed(f"Postgres's pg_dump stopped before the end (exit code {code}).")
    finally:
        await _end(process)


async def load(url: str, major: int, content: AsyncIterator[bytes]) -> None:
    """`dump`'s output put into the empty database at `url`, whole or not at
    all. Whatever `content` raises ends it with nothing kept."""
    path = await tool("pg_restore", major)
    process = await asyncio.create_subprocess_exec(
        path,
        "--single-transaction",
        "--no-owner",
        "--no-privileges",
        "--no-password",
        _database(url),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        env=_environment(url),
    )
    into = process.stdin
    assert into is not None  # noqa: S101 (asked for above)
    try:
        # It ends early on a statement Postgres refuses; its exit code says so.
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            async for data in content:
                into.write(data)
                await into.drain()
            into.close()
            await into.wait_closed()
        code = await process.wait()
        if code:
            raise DumpFailed(f"Postgres's pg_restore stopped before the end (exit code {code}).")
    finally:
        # Gone before its input closes, so it never takes the end of what came
        # for the end of the copy.
        await _end(process)
        into.close()
