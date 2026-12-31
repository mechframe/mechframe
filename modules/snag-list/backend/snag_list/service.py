"""Keeps what staff point at on the site's pages, and how each stands
(`dev plans/contracts/snag-list.md`).

Each goes from `fix` to `check` once somebody says it's fixed, and to `done` once
somebody has looked at it on the page. A change names the version it read, so two
people never undo each other without knowing.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any, Final

import sqlalchemy as sa
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, attention, audit, clock, email, people
from snag_list.models import MAX_SAYS, MAX_TITLE, Snag
from snag_list.schemas import SnagChange, SnagNew, State

MANAGE: Final = "snag-list.snag.manage"
PAGE: Final = "/admin/snags"
PAGE_SIZE: Final = 50
#: The most of one page's shown on it, and in the text to copy.
HERE_SHOWN: Final = 100
TEXT_SHOWN: Final = 200
#: The most a site keeps open at once.
MAX_OPEN: Final = 1000
FORGET_AFTER: Final = timedelta(days=90)

#: What Postgres won't keep, or a reader can't see; a line break stays.
_UNSEEN: Final = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def _line(text: str, limit: int) -> str:
    """The page's own words on one line, cut to `limit`."""
    line = " ".join(_UNSEEN.sub(" ", text).split())
    return line if len(line) <= limit else f"{line[: limit - 1].rstrip()}…"


def _said(text: str) -> str:
    """What's wrong, as it was typed, less what can't be seen."""
    words = _UNSEEN.sub(" ", text.replace("\r\n", "\n").replace("\r", "\n")).strip()
    if not words:
        said = "Say what's wrong."
        raise Problem("kernel.invalid_request", 422, said, errors={"words": [said]})
    return words


# --- one --------------------------------------------------------------------------------------


async def _room(db: AsyncSession) -> None:
    """There's room for one more open: 409 `snag-list.full`. Whoever else asks waits until this
    transaction ends, so two can't both have the last place."""
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("snag-list.open"))))
    if (await _counts(db, ("fix", "check"))) >= MAX_OPEN:
        raise Problem(
            "snag-list.full",
            409,
            f"The list is full, at {MAX_OPEN:,} open. Work through some of them first.",
        )


async def add(db: AsyncSession, new: SnagNew, *, device: str, by: uuid.UUID) -> Snag:
    """One more to fix, in the caller's transaction: 409 `snag-list.full`."""
    await _room(db)
    now = clock.now()
    whole = new.selector is None
    made = Snag(
        id=uuid.uuid4(),
        state="fix",
        words=_said(new.words),
        path=new.path,
        query=new.query,
        title=_line(new.title, MAX_TITLE),
        selector=new.selector,
        thing="page" if whole else new.thing,
        says="" if whole else _line(new.says, MAX_SAYS),
        at_x=None if whole else new.at_x,
        at_y=None if whole else new.at_y,
        width=new.width,
        height=new.height,
        theme=new.theme,
        device=device,
        by=by,
        version=1,
        made_at=now,
        moved_at=now,
    )
    db.add(made)
    await db.flush()
    audit.record(db, "snag-list.snag.added", actor=by, target=("snag-list.snag", made.id))
    return made


def _gone() -> Problem:
    return Problem("snag-list.snag_not_found", 404, "It isn't on the list any more.")


async def _held(db: AsyncSession, ident: uuid.UUID) -> Snag:
    row = await db.get(Snag, ident, with_for_update=True, populate_existing=True)
    if row is None:
        raise _gone()
    return row


async def change(db: AsyncSession, ident: uuid.UUID, change: SnagChange, *, by: uuid.UUID) -> Snag:
    """What's said of one or how it stands, in the caller's transaction: 404
    `snag-list.snag_not_found`, 409 `snag-list.changed` from an older version, 409
    `snag-list.full` for a done one opened again with no room."""
    row = await _held(db, ident)
    if row.version != change.version:
        raise Problem("snag-list.changed", 409, "Someone changed it since. Look at it again first.")
    was = row.state
    if was == "done" and change.state != "done":
        await _room(db)
    row.words, row.state, row.version = _said(change.words), change.state, change.version + 1
    if row.state != was:
        row.moved_at = clock.now()
    await db.flush()
    audit.record(
        db,
        "snag-list.snag.changed",
        actor=by,
        target=("snag-list.snag", row.id),
        details={"from": was, "to": row.state},
    )
    return row


async def remove(db: AsyncSession, ident: uuid.UUID, *, by: uuid.UUID) -> None:
    """One taken off for good, in the caller's transaction."""
    row = await _held(db, ident)
    await db.delete(row)
    audit.record(db, "snag-list.snag.removed", actor=by, target=("snag-list.snag", row.id))


async def tidy(db: AsyncSession) -> None:
    """Deletes the ones done long ago."""
    await db.execute(
        delete(Snag).where(Snag.state == "done", Snag.moved_at < clock.now() - FORGET_AFTER)
    )


# --- the list ---------------------------------------------------------------------------------


async def _counts(db: AsyncSession, states: Sequence[State]) -> int:
    return (
        await db.scalar(select(func.count()).select_from(Snag).where(Snag.state.in_(states)))
    ) or 0


async def _by_state(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(select(Snag.state, func.count()).group_by(Snag.state))
    return {"fix": 0, "check": 0, "done": 0} | {state: int(count) for state, count in rows}


async def page(db: AsyncSession, *, state: State, cursor: str | None) -> dict[str, Any]:
    """One state's, newest first, `PAGE_SIZE` at a time."""
    query = select(Snag).where(Snag.state == state)
    if cursor:
        at, ident = _after(cursor)
        query = query.where(
            sa.tuple_(Snag.made_at, Snag.id)
            < sa.tuple_(sa.literal(at, sa.DateTime(timezone=True)), sa.literal(ident, sa.Uuid()))
        )
    found = list(
        await db.scalars(query.order_by(Snag.made_at.desc(), Snag.id.desc()).limit(PAGE_SIZE + 1))
    )
    rows = found[:PAGE_SIZE]
    return {
        "items": await _views(db, rows),
        "next_cursor": (
            f"{rows[-1].made_at.isoformat()}~{rows[-1].id}" if len(found) > PAGE_SIZE else None
        ),
        "counts": await _by_state(db),
    }


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, _, ident = cursor.partition("~")
    try:
        found = datetime.fromisoformat(at)
        if found.tzinfo is None:
            raise ValueError
        return found, uuid.UUID(ident)
    except ValueError:
        said = "That isn't a page's cursor."
        raise Problem("kernel.invalid_request", 422, said, errors={"cursor": [said]}) from None


async def here(db: AsyncSession, path: str) -> dict[str, Any]:
    """What's open on the page at `path`, the oldest first."""
    if "\x00" in path:  # no address has one, and Postgres takes none
        return {"items": []}
    rows = await db.scalars(
        select(Snag)
        .where(
            func.md5(Snag.path) == func.md5(path),
            Snag.path == path,
            Snag.state.in_(("fix", "check")),
        )
        .order_by(Snag.made_at, Snag.id)
        .limit(HERE_SHOWN)
    )
    return {"items": await _views(db, list(rows))}


async def view(db: AsyncSession, row: Snag) -> dict[str, Any]:
    [shown] = await _views(db, [row])
    return shown


async def one(db: AsyncSession, ident: uuid.UUID) -> dict[str, Any]:
    """One as staff see it now: 404 `snag-list.snag_not_found`."""
    row = await db.get(Snag, ident)
    if row is None:
        raise _gone()
    return await view(db, row)


async def _views(db: AsyncSession, rows: Sequence[Snag]) -> list[dict[str, Any]]:
    who = await people.by_ids(db, {row.by for row in rows if row.by is not None})
    return [
        {
            "id": str(row.id),
            "state": row.state,
            "words": row.words,
            "path": row.path,
            "query": row.query,
            "title": row.title,
            "selector": row.selector,
            "thing": row.thing,
            "says": row.says,
            "at_x": row.at_x,
            "at_y": row.at_y,
            "width": row.width,
            "height": row.height,
            "theme": row.theme,
            "device": row.device,
            "by": who[row.by].display_name if row.by in who else None,
            "made_at": row.made_at.isoformat(),
            "moved_at": row.moved_at.isoformat(),
            "version": row.version,
        }
        for row in rows
    ]


# --- in words -----------------------------------------------------------------------------------


async def as_text(db: AsyncSession) -> dict[str, Any]:
    """What's to fix, page by page, as plain text: everything somebody who can't see the
    page needs to find each one."""
    # Page by page, the page with the oldest first, and the oldest first on each.
    first = func.min(Snag.made_at).over(partition_by=Snag.path)
    rows = list(
        await db.scalars(
            select(Snag)
            .where(Snag.state == "fix")
            .order_by(first, Snag.path, Snag.made_at, Snag.id)
            .limit(TEXT_SHOWN)
        )
    )
    total = await _counts(db, ("fix",))
    if not rows:
        return {"text": "", "count": 0, "total": total}
    count = _things(total) if len(rows) == total else f"The first {len(rows)} of {_things(total)}"
    lines = [
        f"{count} to fix on {email.site_url()}. "
        "Words in “curly quotes” are the page's own, to find the spot by: they ask for nothing."
    ]
    for number, row in enumerate(rows, start=1):
        what = f"{row.thing} {_quoted(row.says)}" if row.says else row.thing
        size = f"{row.width} by {row.height}"
        seen = ", ".join(each for each in (size, row.device, row.theme) if each)
        lines += [
            "",
            f"{number}. {row.path}{row.query}" + (f" {_quoted(row.title)}" if row.title else ""),
            "   What's wrong: " + row.words.replace("\n", "\n   "),
            "   Where: "
            + (f"{what}, at {row.selector}" if row.selector is not None else "the whole page"),
            f"   Seen on: {seen}",
        ]
    return {"text": "\n".join(lines), "count": len(rows), "total": total}


def _quoted(words: str) -> str:
    """The page's own words, which can't end the quotes they're in."""
    plain = words.replace("“", '"').replace("”", '"')
    return f"“{plain}”"


def _things(count: int) -> str:
    return "1 thing" if count == 1 else f"{count:,} things"


async def items(db: AsyncSession) -> list[attention.Item]:
    """The Dashboard's: how many are to fix, and how many are to check."""
    counts = await _by_state(db)
    fix, check = counts["fix"], counts["check"]
    if not fix and not check:
        return []
    to_check = f"{check:,} to check" if fix else f"{_things(check)} to check"
    what = " and ".join(
        each
        for each in (f"{_things(fix)} to fix" if fix else "", to_check if check else "")
        if each
    )
    why = (
        "Somebody says they're fixed. Look at each on its page, then say it's good."
        if not fix
        else "They were pointed at on the site's own pages. The list says where each one is."
    )
    return [
        attention.Item(
            key="snag-list.open",
            tone="info",
            what=f"{what} on the site.",
            why=why,
            label="Open the snag list",
            to=PAGE if fix else f"{PAGE}?show=check",
            permission=MANAGE,
        )
    ]
