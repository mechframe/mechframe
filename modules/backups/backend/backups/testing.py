"""The weekly test (`dev plans/contracts/backups.md` §2): the only proof that a
copy works is that it was put back.

The newest copy is fetched, opened and restored into a new database on the
site's own server, `mf_check_` and a random name. Every table's rows and the
migration heads are compared with the manifest, 20 files are read back from
the store and their hashes compared, and the database is dropped. Nothing
reads what's in it, and nothing connects to it but the test.

A test that can't be run says so (`Unable`), and is never taken for one that
passed: the database's user may not make a database, the copy is over
`test_max_mb`, the tools aren't there, or the store doesn't answer.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from datetime import UTC, datetime, timedelta

from sqlalchemy import NullPool, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from backups import dump, files, manifest, seal
from backups.files import Sessions
from backups.store import Store, StoreFailed, short
from kernel import clock
from kernel.db import async_database_url

#: How many files are read back.
FILES = 20
#: How long the reading may take.
FILES_SECONDS = 30 * 60.0
#: A check's database left behind by a worker that died is dropped after this.
LEFT_BEHIND = timedelta(hours=7)
_WHEN = "%Y%m%d%H%M"
_NAME = re.compile(r"mf_check_(\d{12})_[0-9a-f]{8}")


class Unable(Exception):
    """The copy couldn't be tested. Its text is for a person."""


def with_database(url: str, name: str) -> str:
    """`url` with another database's name, its password kept."""
    return make_url(url).set(database=name).render_as_string(hide_password=False)


@asynccontextmanager
async def connected(url: str) -> AsyncIterator[AsyncConnection]:
    """A connection of its own to the database at `url`, each statement its
    own transaction, closed with the block."""
    engine = create_async_engine(
        async_database_url(url),
        poolclass=NullPool,
        isolation_level="AUTOCOMMIT",
        hide_parameters=True,
    )
    try:
        async with engine.connect() as db:
            yield db
    finally:
        await engine.dispose()


def _code(error: DBAPIError) -> str:
    """Postgres's five-character code for it, and nothing it said."""
    return str(getattr(error.orig, "sqlstate", None) or "unknown")


async def _drop(server: AsyncConnection, name: str) -> None:
    """The check's database gone, whoever is still in it. Without superuser,
    FORCE is refused while Postgres's own vacuum is in there, which a plain
    DROP stops by itself."""
    # The name is this module's own: `_NAME` is letters, digits and `_`.
    try:
        await server.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
    except DBAPIError as error:
        if _code(error) != "42501":
            raise
        await server.execute(text(f"DROP DATABASE IF EXISTS {name}"))


async def _drop_left_behind(server: AsyncConnection) -> None:
    for name in await server.scalars(
        text("SELECT datname FROM pg_database WHERE datname LIKE 'mf\\_check\\_%'")
    ):
        found = _NAME.fullmatch(str(name))
        if found is None:
            continue
        made = datetime.strptime(found[1], _WHEN).replace(tzinfo=UTC)
        if made < clock.now() - LEFT_BEHIND:
            await _drop(server, found[0])


async def _compare(url: str, made: manifest.Manifest) -> str | None:
    """What the restored database lacks, or None if it's what was copied."""
    async with connected(url) as db:
        heads, tables = await dump.heads(db), await dump.counts(db)
    if heads != made.heads:
        return "The database that came back is at another migration than the one that was copied."
    wrong = sorted(
        name for name in {*tables, *made.tables} if tables.get(name) != made.tables.get(name)
    )
    if not wrong:
        return None
    named = ", ".join(wrong[:3]) + (" and more" if len(wrong) > 3 else "")
    return f"The rows that came back aren't as many as were copied: {named}."


@asynccontextmanager
async def scratch(url: str) -> AsyncIterator[tuple[str, int]]:
    """An empty database of its own on the server `url` is on, and that server's version,
    dropped with the block whatever happens in it: its address, for `dump.load` to fill.
    `Unable` when one can't be made."""
    async with connected(url) as server:
        may = await server.scalar(
            text("SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user")
        )
        if not may:
            raise Unable(
                "The site's database user isn't allowed to make a database, which this needs."
            )
        major = await dump.major_version(server)
        await dump.tool("pg_restore", major)
        await _drop_left_behind(server)
        name = f"mf_check_{clock.now().strftime(_WHEN)}_{short()}"
        try:
            # template0: what a site added to its server's template1 isn't in the copy twice.
            await server.execute(text(f"CREATE DATABASE {name} TEMPLATE template0"))
        except DBAPIError as error:
            raise Unable(f"Postgres wouldn't make a database for it ({_code(error)}).") from None
        try:
            yield with_database(url, name), major
        finally:
            await asyncio.shield(_drop(server, name))


async def _restored(url: str, store: Store, made: manifest.Manifest, *, max_mb: int) -> str | None:
    """The copy put back in a database of its own and compared."""
    if made.database_bytes > max_mb * 1024 * 1024:
        raise Unable(
            f"The database is over {max_mb:,} MB, the most a test takes on (Settings), since a "
            "test needs that much room again."
        )
    async with scratch(url) as (into, major):
        async with aclosing(manifest.content(store, made)) as content:
            await dump.load(into, major, content)
        return await _compare(into, made)


async def test(sessions: Sessions, store: Store, url: str, name: str, *, max_mb: int) -> str | None:
    """Tests the copy called `name`: None if it works, else why it doesn't.
    `Unable` when nobody can say."""
    try:
        made = await manifest.read(store, name)
        if made is None:
            return "This copy isn't in the second store any more."
        wrong = await _restored(url, store, made, max_mb=max_mb)
        if wrong is not None:
            return wrong
        looked = await files.check(
            sessions, store, most=FILES, until=time.monotonic() + FILES_SECONDS
        )
        return looked.wrong
    except (seal.SealError, manifest.ManifestRefused) as error:
        return str(error)
    except (dump.WrongTools, StoreFailed) as error:
        raise Unable(str(error)) from None
    except dump.DumpFailed as error:
        return f"The copy didn't restore. {error}"
