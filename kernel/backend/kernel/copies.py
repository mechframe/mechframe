"""Whether this is a test copy of a live site (decision 0168; contract
`dev plans/contracts/test-copy.md` §2; SPEC.md section 6).

The `test-copy` module makes one: the live site's database with its people made up
(`kernel.made_up`), on a service of its own, to try an update on. What makes it a copy is
a row in its database (`kernel_copy_mark`), not a variable: it came with the data, so a
copy started with every one of the live site's variables still knows what it is.

**On a copy, nothing leaves the site:**

- mail is dropped, whatever mailer is set (`kernel.email`);
- the live site's buckets are read and never written (`kernel.storage`): a copy with
  buckets of its own writes to those;
- no page is indexed, whatever `ROBOTS_NOINDEX` says;
- a strip on every page says what it is (`GET /api/kernel/site`'s `test_copy`).

A module that changes anything outside the site's own database and buckets, such as a
charge, a post or a mailbox it empties, asks first and doesn't:

    if copies.quiet():
        return

`quiet` is also true while nobody could say yet, since the database hasn't answered
once: a job or a request that finds it out waits for the next.

The kernel reads the mark before each request and each job (`refresh`), so `known` and
`quiet` answer without waiting. A copy is a copy until its process ends; a site that isn't
one is asked about again each minute.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractAsyncContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.config import KernelConfig
from kernel.models import CopyMark

log = logging.getLogger(__name__)

Sessions = Callable[[], AbstractAsyncContextManager[AsyncSession]]

#: How long "this is no copy" stands before it's asked again, in seconds.
AGAIN: Final = 60.0
#: And how long a database that didn't answer is left alone.
AFTER_A_MISS: Final = 1.0
#: Postgres's word for a table that isn't there: a site from before this, never a copy.
_NO_TABLE: Final = "42P01"


@dataclass(frozen=True)
class Mark:
    """What this site is a test copy of."""

    #: The live site's own host.
    of: str
    made_at: datetime
    #: The live site's buckets, each as `bucket` makes it.
    buckets: frozenset[str] = frozenset()


@dataclass
class _State:
    sessions: Sessions | None = None
    mark: Mark | None = None
    #: Whether the database has said once, either way.
    asked: bool = False
    #: Whether it was asked and didn't answer, and never has.
    unsure: bool = False
    #: `time.monotonic` of when to ask again.
    due: float = 0.0
    #: Held while the first answer is on its way: nobody goes on without it.
    first: asyncio.Lock = field(default_factory=asyncio.Lock)


_state = _State()


def use_sessions(sessions: Sessions | None) -> None:
    """The database to ask, for `create_app` and `create_worker`. What was known of
    another is forgotten."""
    global _state
    _state = _State(sessions)


async def _read(sessions: Sessions) -> Mark | None:
    async with sessions() as db:
        try:
            row = await db.scalar(select(CopyMark).limit(1))
        except DBAPIError as error:
            if getattr(error.orig, "sqlstate", None) == _NO_TABLE:
                return None
            raise
        return None if row is None else Mark(row.of, row.made_at, frozenset(row.buckets))


async def _ask(state: _State, sessions: Sessions) -> None:
    # One asks, and the others keep what's known.
    state.due = time.monotonic() + (AGAIN if state.asked else AFTER_A_MISS)
    try:
        mark = await _read(sessions)
    except (SQLAlchemyError, OSError) as error:
        state.due = time.monotonic() + AFTER_A_MISS
        state.unsure = not state.asked
        log.warning("Couldn't read whether this is a test copy (%s).", type(error).__name__)
        return
    state.mark, state.asked, state.unsure = mark, True, False
    state.due = time.monotonic() + AGAIN


async def refresh(sessions: Sessions) -> None:
    """Brings `known` and `quiet` up to date from the caller's own database: another one
    than before starts afresh, so a worker never asks an app's that has closed. Everybody
    who comes before the first answer waits for it, as a worker's first jobs do: they
    start at once. Never raises: a database that doesn't answer leaves them as they were,
    and `quiet` while it never has."""
    if _state.mark is not None:
        return
    if _state.sessions is not sessions:
        use_sessions(sessions)
    state = _state
    if not (state.asked or state.unsure):
        async with state.first:
            if not (state.asked or state.unsure):
                await _ask(state, sessions)
    elif time.monotonic() >= state.due:
        await _ask(state, sessions)


def known() -> Mark | None:
    """What this site is a copy of, as last read; None for a live site."""
    return _state.mark


def quiet() -> bool:
    """Whether nothing may leave this site: on a test copy, and while nobody could say."""
    return _state.mark is not None or _state.unsure


@contextmanager
def pretend(of: str, made_at: datetime, *, buckets: frozenset[str] = frozenset()) -> Iterator[None]:
    """This process as a test copy's while the block runs, whatever its database says: for
    a module's own tests, which ask that nothing leaves it."""
    global _state
    before, _state = _state, _State(mark=Mark(of, made_at, buckets), asked=True)
    try:
        yield
    finally:
        _state = before


# --- the live site's buckets -----------------------------------------------------------------


def bucket(endpoint: str, name: str) -> str:
    """A bucket, as a mark keeps it: one way, so a copy can tell it's the same and never
    what it's called."""
    host = (urlsplit(endpoint.strip()).netloc or endpoint.strip()).lower()
    return hashlib.sha256(f"{host}/{name.strip()}".encode()).hexdigest()


def buckets(config: KernelConfig) -> frozenset[str]:
    """The site's own two, for the mark of a copy made of it; fewer where fewer are set."""
    if not config.storage_endpoint_url.strip():
        return frozenset()
    return frozenset(
        bucket(config.storage_endpoint_url, name)
        for name in (config.storage_bucket, config.storage_public_bucket)
        if name.strip()
    )


def holds(endpoint: str, name: str) -> bool:
    """Whether this is a test copy and that bucket is the live site's: read, never written."""
    return _state.mark is not None and bucket(endpoint, name) in _state.mark.buckets
