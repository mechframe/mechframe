"""After a restore (hook 13, decision 0126; contract `dev plans/contracts/backups.md`;
SPEC.md 6 and 7).

A database put back from a copy believes it's still the day of the copy. Left
alone it would sign in sessions that ended since, take links already used,
send mail and newsletters a second time, and hold again the data of people who
asked to be forgotten. So whatever restores one calls `settle` once, before
the site starts on it:

    settled = await recovery.settle(db, copied_at, erased=ids)
    await db.commit()

**The kernel's part**, in this order:

1. Every job still to run is held: failed as `HeldByRestore` with its payload
   kept, so staff look at each on the System page and press Retry or Discard.
2. Every session ends, and every one-time link and code the site sent is used
   up: sign-in codes, reset links, email changes and their undos, invites. A
   second factor comes back as it was, its recovery codes with it: voiding them
   would lock out whoever lost their phone.
3. Each account in `erased`, the ones whose deletion the restored database
   has forgotten, is erased again as `kernel.delete_accounts` does it, with no
   second mail. Its `auth.user.deleted` is emitted after the jobs were held,
   so the modules that listen do hear it.
4. An account that was on its way out at the copy gets its 14 days again, and
   a mail saying so: its person may have signed in since to keep it, which the
   copy can't know. An account whose address wasn't confirmed at the copy gets
   its 7 days again, for the same reason.
5. Everything in the trash gets its 30 days again: the copy may be older than
   they are, and the first night would let go of all of it.

**A module's part** is its `recovery.py`:

    async def settle(db: AsyncSession, copied_at: datetime) -> Sequence[str] | None: ...

It makes safe what the module would do twice or wrongly on old data, in the
caller's transaction, and never commits; a module with nothing of the sort has
none. It runs for every installed module that gives one, on or off, in id
order, after the kernel's. It may answer sentences: what's left for a person
to do or to know, in plain words, with no address or name in them.

All of it is the caller's one transaction. `SettleFailed` names the module
whose part raised; the caller rolls back, and the site must not start on that
database.
"""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, clock, jobs, revisions
from kernel.auth import deletion, mails
from kernel.auth.models import Session, Token, User

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

Settle = Callable[[AsyncSession, datetime], Awaitable[Sequence[str] | None]]

ACTION = "kernel.recovery.settled"


class SettleFailed(Exception):
    """A module's `settle` raised: `module` names it. The cause is chained,
    and never logged, since it may hold what the module read."""

    def __init__(self, module: str) -> None:
        super().__init__(f"{module}'s settle raised")
        self.module = module


@dataclass(frozen=True)
class Settled:
    """What `settle` did, in counts, and what's `left` for a person, each a
    plain sentence."""

    copied_at: datetime
    jobs_held: int
    sessions_ended: int
    links_ended: int
    accounts_erased: int
    deletions_restarted: int
    modules: tuple[str, ...]
    left: tuple[str, ...]


_parts: dict[str, Settle] = {}


def build(installed: Iterable[InstalledModule]) -> dict[str, Settle]:
    """Each module's `settle`, by id, for the modules that give one.
    ValueError, naming the module, for one that isn't `async def`."""
    found: dict[str, Settle] = {}
    for module in installed:
        if module.settle is None:
            continue
        if not inspect.iscoroutinefunction(module.settle):
            raise ValueError(f"{module.id}'s settle is `async def settle(db, copied_at)`.")
        found[module.id] = module.settle
    return found


def install(parts: Mapping[str, Settle]) -> None:
    """Called by `kernel.app.assemble` with `build`'s answer."""
    global _parts
    _parts = dict(parts)


def _sentences(module: str, answer: object) -> tuple[str, ...]:
    if answer is None:
        return ()
    if (
        isinstance(answer, str)
        or not isinstance(answer, Sequence)
        or not all(isinstance(line, str) and line.strip() for line in answer)
    ):
        raise ValueError(f"{module}'s settle answers a list of sentences, or None.")
    return tuple(answer)


async def _end_ways_in(db: AsyncSession) -> tuple[int, int]:
    """Every session and every live link or code, gone: how many of each."""
    sessions = await db.scalar(select(func.count()).select_from(Session)) or 0
    # The epoch too, as `sessions.end_all` raises it for one account.
    await db.execute(
        update(User)
        .values(session_epoch=User.session_epoch + 1)
        .execution_options(synchronize_session=False)
    )
    await db.execute(delete(Session).execution_options(synchronize_session=False))
    now = clock.now()
    live = (Token.used_at.is_(None), Token.expires_at > now)
    links = await db.scalar(select(func.count()).select_from(Token).where(*live)) or 0
    await db.execute(
        update(Token)
        .where(Token.used_at.is_(None))
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    return sessions, links


async def _erase_again(db: AsyncSession, erased: Iterable[uuid.UUID]) -> int:
    """The accounts among `erased` the restored database still holds, erased."""
    done = 0
    for user_id in sorted(set(erased)):
        user = await db.scalar(select(User).where(User.id == user_id).with_for_update())
        if user is not None:
            # Its export files go by the hourly prune: the rows stay for it.
            await deletion.erase_account(db, user, again=True)
            done += 1
    return done


async def _restart_waits(db: AsyncSession) -> int:
    """Each wait an account was in at the copy starts over; how many were
    waiting to be deleted."""
    now = clock.now()
    due = now + deletion.GRACE
    leaving = list(await db.scalars(select(User).where(User.status == "deleting")))
    for user in leaving:
        user.deletion_due_at = due
        if user.email_verified_at is not None:
            await mails.queue(db, user.email, deletion.scheduled_mail(due))
    await db.flush()
    await db.execute(
        update(User)
        .where(User.email_verified_at.is_(None), User.status == "active")
        .values(email_set_at=now)
        .execution_options(synchronize_session=False)
    )
    return len(leaving)


def _left(held: int, restarted: int) -> list[str]:
    left = [
        "Passwords, roles, second factors and settings are as they were when the copy was "
        "made: on the People page, take back any role that was taken away since, and suspend "
        "again anyone suspended since. A recovery code used since the copy works once more, "
        "with the password: ask staff who used one to make new ones.",
        "Everyone has to sign in again. Anyone who signed up since the copy, or asked for their "
        "account to be deleted, has to do that again too.",
    ]
    if held:
        what = "1 job was" if held == 1 else f"{held} jobs were"
        left.append(
            f"{what} waiting when the copy was made, and wait on the System page as failed "
            "(HeldByRestore): most have run since, so press Retry only on what still has to "
            "happen, and Discard on the rest."
        )
    if restarted:
        who = "1 account was" if restarted == 1 else f"{restarted} accounts were"
        left.append(
            f"{who} waiting to be deleted when the copy was made: the 14 days start again, and "
            "signing in keeps the account, as before."
        )
    return left


async def settle(
    db: AsyncSession, copied_at: datetime, *, erased: Iterable[uuid.UUID] = ()
) -> Settled:
    """Makes a database restored from a copy made at `copied_at` safe to start
    the site on: the kernel's part, then each installed module's, in the
    caller's transaction. `erased` is the accounts deleted since the copy.
    ValueError for a `copied_at` with no zone or one that hasn't come yet;
    `SettleFailed` when a module's part raises. For whatever restores a
    database, before anything else runs on it: never on a live site's own."""
    if copied_at.tzinfo is None:
        raise ValueError("A copy's time must say its zone: give a UTC datetime.")
    if copied_at > clock.now():
        raise ValueError("A copy was made in the past.")
    held = await jobs.hold(db)
    sessions, links = await _end_ways_in(db)
    again = await _erase_again(db, erased)
    restarted = await _restart_waits(db)
    await revisions.hold_again(db)
    left = _left(held, restarted)
    for module in sorted(_parts):
        try:
            left += _sentences(module, await _parts[module](db, copied_at))
        except Exception as error:
            raise SettleFailed(module) from error
    settled = Settled(
        copied_at=copied_at,
        jobs_held=held,
        sessions_ended=sessions,
        links_ended=links,
        accounts_erased=again,
        deletions_restarted=restarted,
        modules=tuple(sorted(_parts)),
        left=tuple(left),
    )
    audit.record(
        db,
        ACTION,
        actor=None,
        details={
            "copied_at": copied_at,
            "jobs_held": held,
            "sessions_ended": sessions,
            "links_ended": links,
            "accounts_erased": again,
            "deletions_restarted": restarted,
        },
    )
    return settled
