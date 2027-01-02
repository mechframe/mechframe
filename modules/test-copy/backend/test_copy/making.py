"""Making the copy (`dev plans/contracts/test-copy.md` §3), in this order:

1. **Everything that could stop it is asked first:** that this is no copy itself, that the
   database it goes in is empty and no older, that the live one isn't too big, and what
   becomes of each table (`made_up.plan`).
2. The live database is dumped as it is at one instant, into a database of its own on the
   live site's server. The tables that come along empty aren't read at all.
3. Everyone in it is made up there, in one transaction. Nobody's name has left the server.
4. That one is dumped into the database the copy is for, whole or not at all, and each
   table's rows are counted again.
5. The one in between is dropped, whatever happened.

Nothing is written to the live site's database but a line in its audit log. Nothing is
written to a disk: each dump goes straight into the next database.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import aclosing
from dataclasses import dataclass
from urllib.parse import urlsplit

from backups import public as backups
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, audit, copies, made_up
from kernel.config import KernelConfig, get_config
from kernel.email import is_address

#: The largest live database taken on without being told to, in MB: the copy needs that
#: much room again on the live site's server while it's made.
MAX_MB = 2048


class Refused(Exception):
    """No copy was made, and nothing was left in either database. Its text is for the
    person at the keyboard."""


@dataclass(frozen=True)
class Made:
    """The copy, for the words the command ends with."""

    #: The live site's host.
    of: str
    people: made_up.Done
    #: How many rows the copy has.
    rows: int
    #: The tables that came along empty because nobody says what's in them.
    unsaid: tuple[str, ...]


def host(config: KernelConfig) -> str:
    """The live site's own host, which the copy says on every page."""
    found = urlsplit(config.site_url.strip()).netloc
    if not found:
        raise Refused("Set SITE_URL: the copy says on every page which site it's of.")
    return found


async def _is_live(database: Database) -> None:
    copies.use_sessions(database.sessions)
    await copies.refresh(database.sessions)
    if (mark := copies.known()) is not None:
        raise Refused(
            f"This is a test copy itself, of {mark.of}. Run this where the live site runs."
        )
    if copies.quiet():
        raise Refused("The site's database didn't answer, so nothing was copied.")


async def _whole(db: AsyncSession, plan: made_up.Plan, found: backups.Facts, to: str) -> None:
    """The live database as `found` saw it, in the one on its own server."""
    url = get_config().database_url
    async with aclosing(backups.dump(url, found, leave_out=plan.emptied)) as content:
        await backups.load(to, found.postgres, content)
    await db.rollback()  # the live site's old rows needn't be kept for this any longer


async def _people(
    beside: str, plan: made_up.Plan, found: backups.Facts, *, owner: str, of: str
) -> made_up.Done:
    database = Database(beside, pool_size=1, max_overflow=0)
    try:
        async with database.sessions() as db:
            done = await made_up.make(
                db,
                plan,
                owner=owner,
                of=of,
                buckets=copies.buckets(get_config()),
                made_at=found.made_at,
            )
            await db.commit()
            return done
    finally:
        await database.dispose()


async def _across(beside: str, into: str, version: int) -> int:
    """The made-up database into the copy's own: how many rows it has."""
    database = Database(beside, pool_size=1, max_overflow=0)
    try:
        async with database.sessions() as db:
            await backups.begin_reading(db)
            found = await backups.facts(db)
            async with aclosing(backups.dump(beside, found)) as content:
                await backups.load(into, version, content)
    finally:
        await database.dispose()
    try:
        async with backups.connected(into) as there:
            arrived = await backups.counts(there)
        if arrived != found.tables:
            raise Refused("The rows that arrived aren't as many as were sent.")
    except BaseException:
        await backups.empty(into)
        raise
    return sum(arrived.values())


async def make(
    site: backups.Site,
    database: Database,
    *,
    into: str,
    owner: str,
    max_mb: int = MAX_MB,
    say: Callable[[str], None] = lambda words: None,
) -> Made:
    """A test copy of the site this runs in, in the empty database at `into`, whose owner
    signs in as `owner`. `Refused`, with nothing left in either database, if it can't be."""
    config = get_config()
    of = host(config)
    if not is_address(owner.strip()):
        raise Refused("Give --owner an email address: yours, to sign in to the copy with.")
    site.assemble()
    await _is_live(database)
    try:
        async with database.sessions() as db:
            await backups.begin_reading(db)
            found = await backups.facts(db)
            if found.bytes > max_mb * 1024 * 1024:
                raise Refused(
                    f"The site's database is over {max_mb:,} MB, and its server needs that much "
                    "room again while the copy is made. If it has it, give a higher --max-mb."
                )
            plan = await made_up.plan(db)
            async with backups.connected(into) as there:
                version = await backups.ready(there, found.postgres)
            async with backups.scratch(config.database_url) as (beside, _):
                say("Copying the site's database, on its own server.")
                await _whole(db, plan, found, beside)
                say("Making everyone in it up.")
                people = await _people(beside, plan, found, owner=owner, of=of)
                say("Moving it to the copy's own database.")
                rows = await _across(beside, into, version)
    except made_up.Unsure as error:
        raise Refused(f"{error} Nothing was copied.") from None
    except (backups.Refused, backups.Unable, backups.DumpFailed) as error:
        raise Refused(f"{error} Nothing was put in the copy's database.") from None
    except (DBAPIError, OSError) as error:
        raise Refused(
            f"A database didn't answer, or refused ({type(error).__name__}). Nothing was put in "
            "the copy's."
        ) from None
    async with database.sessions() as db:
        audit.record(
            db,
            "test-copy.copy.made",
            actor=None,
            details={"people": people.accounts, "rows": rows},
        )
        await db.commit()
    return Made(of, people, rows, plan.unsaid)
