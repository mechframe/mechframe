"""Bringing a site back (`dev plans/contracts/backups.md` §2): the command's
work, run where the site's code and variables are, with the second store and
`BACKUPS_KEY` and no need of the database that was lost.

`into` puts a copy in an empty database and makes it safe to start the site
on, in this order, and leaves the database empty again if any of it fails:

1. **Nothing is overwritten.** A database with anything of anyone's in it is
   refused before a byte is written, and no option says otherwise.
2. The copy goes in, whole or not at all.
3. The migrations this site's code has and the copy hadn't are run. A copy
   from newer code than the site's is refused before it goes in.
4. It's settled (`kernel.recovery`, decision 0126): sessions and links ended,
   queued jobs and newsletters held, and every account erased since the copy
   erased again. What's left for a person is printed.

Files go back by `files.put_back`, before the site starts, so that what's
erased again takes its files with it.
"""

from __future__ import annotations

import asyncio
import importlib
from collections.abc import Callable, Iterable
from contextlib import aclosing
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection

from backups import copying, dump, manifest, seal
from backups.store import Store, StoreFailed
from backups.testing import connected
from kernel import Database, audit, recovery


class Refused(Exception):
    """The restore stopped, and the database is as it was, or empty. Its text
    is for the person at the keyboard."""


@dataclass(frozen=True)
class Site:
    """What the command needs of the site it runs in."""

    #: Builds the app's parts, so each module's own `settle` is known.
    assemble: Callable[[], Any]
    #: Runs every migration the code has on the database at a URL.
    upgrade: Callable[[str], None]
    #: Every migration the code knows.
    revisions: Callable[[], Iterable[str]]


def this_site() -> Site:
    """The site this runs in, by its template's own names (`app/`)."""
    app = importlib.import_module("app")
    module_ids = importlib.import_module("app.modules").MODULE_IDS
    options = importlib.import_module("app.site.options").OPTIONS
    pages = importlib.import_module("app.site.pages").SITE_PAGES
    migrations = importlib.import_module("app.migrations")
    from alembic.script import ScriptDirectory

    from kernel.app import assemble

    return Site(
        assemble=lambda: assemble(
            modules=app.installed(module_ids), role="worker", site=pages, options=options
        ),
        # The site ran them all before, the destructive ones confirmed at the time.
        upgrade=lambda url: migrations.upgrade(url, confirm_destructive=True),
        revisions=lambda: {
            script.revision
            for script in ScriptDirectory.from_config(migrations.config()).walk_revisions()
        },
    )


#: Anything of a person's or a program's in a database: tables, views, sequences,
#: but for what an extension brought.
_ANYTHING = """
SELECT count(*)
  FROM pg_catalog.pg_class c
  JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
 WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
   AND n.nspname <> 'information_schema'
   AND n.nspname !~ '^pg_'
   AND NOT EXISTS (
       SELECT 1 FROM pg_catalog.pg_depend d
        WHERE d.classid = 'pg_catalog.pg_class'::regclass
          AND d.objid = c.oid AND d.deptype = 'e')
"""
_SCHEMAS = """
SELECT format('%I', nspname), nspname = 'public' FROM pg_catalog.pg_namespace
 WHERE nspname <> 'information_schema' AND nspname !~ '^pg_'
"""


async def ready(db: AsyncConnection, postgres: int) -> int:
    """The server's major version, once the database is one a copy made by Postgres
    `postgres` can go into: empty, and no older. `Refused` if it isn't."""
    if await db.scalar(text(_ANYTHING)):
        raise Refused(
            "That database already has something in it. A copy only goes into an empty one: "
            "make a new database and give its address."
        )
    major = await dump.major_version(db)
    if major < postgres:
        raise Refused(
            f"The copy was made by Postgres {postgres} and that database is Postgres "
            f"{major}: use one of version {postgres} or later."
        )
    return major


async def empty(url: str) -> None:
    """The database as it was: with nothing in it."""
    async with connected(url) as db:
        for name, public in (await db.execute(text(_SCHEMAS))).all():
            # The name is the catalog's own, quoted by Postgres.
            await db.execute(text(f"DROP SCHEMA {name} CASCADE"))
            if public:
                await db.execute(text("CREATE SCHEMA public"))


async def into(site: Site, store: Store, name: str, url: str) -> list[str]:
    """Restores the copy called `name` into the empty database at `url`: what's
    left for a person to do, each a sentence. `Refused` if it can't."""
    try:
        made = await manifest.read(store, name)
        if made is None:
            raise Refused(f"There's no copy called {name}: `python -m backups list` names them.")
        site.assemble()
        if unknown := sorted(set(made.heads) - set(site.revisions())):
            raise Refused(
                "The copy was made by newer code than this site's: it has the migration "
                f"{', '.join(unknown)}, which isn't here. Deploy that code first."
            )
        async with connected(url) as db:
            major = await ready(db, made.postgres)
        async with aclosing(manifest.content(store, made)) as content:
            await dump.load(url, major, content)
    except (seal.SealError, manifest.ManifestRefused, StoreFailed, dump.DumpFailed) as error:
        raise Refused(f"{error} Nothing was put in the database.") from None
    except (DBAPIError, OSError) as error:
        raise Refused(
            f"That database couldn't be reached ({type(error).__name__}). Nothing was put in it."
        ) from None
    try:
        await asyncio.to_thread(site.upgrade, url)
        return await _settle(store, made, url)
    except BaseException as error:
        await asyncio.shield(empty(url))
        if isinstance(error, StoreFailed | seal.SealError):
            why = str(error)
        elif isinstance(error, recovery.SettleFailed):
            why = f"The module {error.module} couldn't be made safe."
        elif isinstance(error, SQLAlchemyError | RuntimeError | ValueError):
            why = f"It couldn't be made safe to start on ({type(error).__name__})."
        else:
            raise
        raise Refused(f"{why} The database was emptied again: nothing is half restored.") from None


async def _settle(store: Store, made: manifest.Manifest, url: str) -> list[str]:
    erased = await copying.erased_since(store, made.made_at)
    database = Database(url, pool_size=1, max_overflow=0)
    try:
        async with database.sessions() as db:
            settled = await recovery.settle(db, made.made_at, erased=erased)
            await copying.match(db, store)
            audit.record(
                db,
                "backups.site.restored",
                actor=None,
                details={"copy": made.name, "accounts_erased": settled.accounts_erased},
            )
            await db.commit()
    finally:
        await database.dispose()
    return [
        "Give the site the same ENCRYPTION_KEYS it had: without them, what it sealed, such as "
        "saved API keys, can't be read.",
        "Put its files back before it starts, if they're gone too: "
        f"python -m backups files --to-storage --copy {made.name}",
        "Orders paid since the copy are in Stripe and not here: compare the two, and send what "
        "was paid for.",
        *settled.left,
    ]
