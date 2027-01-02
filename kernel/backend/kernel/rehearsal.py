"""Rehearsals: what a visitor does on the site, tried for real with nothing kept
(hook 18, decision 0165; contract `dev plans/contracts/site-watch.md` §3;
SPEC.md sections 6 and 7).

A form can stop working while its page still opens: a setting nobody fits any
more, a key somebody took back, a change that broke a save. Only using it says
so. So a module gives what its visitors do in its `rehearsals.py`:

    async def _message(db: AsyncSession, request: Request) -> None:
        await service.receive(db, request, A_MESSAGE, user_id=None)

    REHEARSALS = (rehearsal.Rehearsal("contact.message", "The contact form", _message),)

and whoever watches the site, `site-watch` on another one, asks the site's
`GET /api/kernel/rehearsals` what there is and `POST .../{key}` to try one.

- **Nothing is kept.** `run` is given a session inside a transaction the kernel
  always rolls back, whatever the code does in it: a commit is a savepoint's. An
  queued email, a job, an event, a notice and an audit entry are all rows here, so
  none of them ever was.
- **What a rollback doesn't undo is the module's to avoid:** an email sent at once
  (`email.send`, where `email.queue` is a row), a file stored, a thing made at
  another company (shop ends the checkout it starts at Stripe before it
  returns), a sequence's next number (shop names its order's number).
- **It calls the service the route calls,** never a copy of it, or it proves nothing.
- **`NotNow`** says there's nothing to try: the shop is closed, nothing is in
  stock. That's no fault. Anything else it raises is one, a `Problem` too.
- **Anyone may ask.** A rehearsal does less than the form it tries, which anyone
  may send for real, and the answer is only whether it worked. Why not is in the
  site's log. One runs at a time, `LONGEST` at most, and whoever waits `WAITS` for
  its turn is told to ask again. What worked twice running stands for `WORKED_FOR`, so
  asking often costs nothing. What didn't stands for `FAILED_FOR`, and so does the first
  that works, after that or since the site started: whoever makes sure that it's mended
  has it tried a second time.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Final

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock
from kernel.db import Database

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: Seconds one may take, its calls to another company's included.
LONGEST: Final = 20.0
#: Seconds to wait for the one that's being tried: with its own time, less than whoever
#: watches waits for an answer.
WAITS: Final = 8.0
#: How long an answer stands for whoever asks next.
WORKED_FOR: Final = timedelta(minutes=30)
FAILED_FOR: Final = timedelta(seconds=30)
MAX_KEY: Final = 80
MAX_LABEL: Final = 60

_KEY = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*\.[a-z][a-z0-9_]*")

Run = Callable[[AsyncSession, Request], Awaitable[None]]


class Busy(Exception):
    """Another is being tried, and has been for too long to wait for."""


class NotNow(Exception):
    """There's nothing to try just now, and nothing wrong: the shop is closed."""


@dataclass(frozen=True)
class Rehearsal:
    """One thing a visitor does here."""

    #: `<module id>.<name>`: "contact.message".
    key: str
    #: What a person calls it: "The contact form".
    label: str
    #: Does it, in the session it's given, and raises when it can't be done.
    run: Run


@dataclass(frozen=True)
class Outcome:
    """How it went. `worked` is None when there was nothing to try."""

    worked: bool | None
    at: datetime
    #: It worked the time before too, since the site started.
    twice: bool = False

    def stands(self, now: datetime) -> bool:
        sure = self.worked is None or (self.worked and self.twice)
        return now - self.at < (WORKED_FOR if sure else FAILED_FOR)


def build(installed: Iterable[InstalledModule]) -> dict[str, tuple[str, Rehearsal]]:
    """Every module's `REHEARSALS` by key, each with its module's id. ValueError,
    naming the module, for what isn't one, a key that isn't the module's own or
    is given twice, no label, or a `run` that isn't `async def`."""
    found: dict[str, tuple[str, Rehearsal]] = {}
    for module in sorted(installed, key=lambda each: each.id):
        for each in module.rehearsals:
            where = f"{module.id}'s rehearsals.py"
            if not isinstance(each, Rehearsal):
                raise ValueError(f"{where} must give REHEARSALS, a tuple of rehearsal.Rehearsal.")
            if not (_KEY.fullmatch(each.key) and len(each.key) <= MAX_KEY):
                raise ValueError(f"{where}: {each.key!r} isn't a key, {module.id}.<name>.")
            if each.key.partition(".")[0] != module.id:
                raise ValueError(f"{where} may only give {module.id}.* keys, not {each.key}.")
            if each.key in found:
                raise ValueError(f"{where} gives {each.key} twice.")
            if not 1 <= len(each.label.strip()) <= MAX_LABEL:
                raise ValueError(f"{where}: {each.key} needs a label of {MAX_LABEL} at most.")
            if not inspect.iscoroutinefunction(each.run):
                raise ValueError(f"{where}: {each.key}'s run must be async def (db, request).")
            found[each.key] = (module.id, each)
    return found


@dataclass
class Stage:
    """The app's rehearsals, and how each went last (`app.state.rehearsals`)."""

    declared: dict[str, tuple[str, Rehearsal]]
    _last: dict[str, Outcome] = field(default_factory=dict)
    _one: asyncio.Lock = field(default_factory=asyncio.Lock)

    def listed(self, on: frozenset[str]) -> list[Rehearsal]:
        """Those of the modules that are on, by key."""
        return [each for _, (module, each) in sorted(self.declared.items()) if module in on]

    def one(self, key: str, on: frozenset[str]) -> Rehearsal | None:
        found = self.declared.get(key)
        return found[1] if found is not None and found[0] in on else None

    def forget(self) -> None:
        """What's remembered forgotten, so the next to ask has each tried again: the tests'."""
        self._last.clear()

    async def outcome(self, database: Database, each: Rehearsal, request: Request) -> Outcome:
        """How it went, tried now unless the last answer still stands. `Busy` when
        another's been tried for `WAITS`."""
        known = self._stands(each.key)
        if known is not None:
            return known
        try:
            async with asyncio.timeout(WAITS):
                await self._one.acquire()
        except TimeoutError:
            raise Busy from None
        try:
            known = self._stands(each.key)  # whoever it waited for may have tried it
            if known is None:
                last = self._last.get(each.key)
                worked = await _tried(database, each, request)
                known = Outcome(worked, clock.now(), last is not None and last.worked is True)
                self._last[each.key] = known
            return known
        finally:
            self._one.release()

    def _stands(self, key: str) -> Outcome | None:
        last = self._last.get(key)
        return last if last is not None and last.stands(clock.now()) else None


async def _tried(database: Database, each: Rehearsal, request: Request) -> bool | None:
    try:
        async with asyncio.timeout(LONGEST), database.engine.connect() as connection:
            whole = await connection.begin()
            try:
                async with AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    # A commit in there releases a savepoint, and no more.
                    join_transaction_mode="create_savepoint",
                ) as db:
                    await each.run(db, request)
                    # What a visitor's own save would be refused for, its last writes too.
                    await db.flush()
            finally:
                await whole.rollback()
    except NotNow:
        return None
    except Exception:
        log.exception("The rehearsal of %s didn't work: a visitor's own may not.", each.key)
        return False
    return True


__all__ = ["NotNow", "Rehearsal"]
