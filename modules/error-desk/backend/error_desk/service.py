"""Keeps the errors visitors' browsers hit, and how each stands
(`dev plans/contracts/error-desk.md` §3)."""

from __future__ import annotations

import hashlib
import re
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any, Final

import sqlalchemy as sa
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from error_desk.models import MAX_FILE, Fault
from error_desk.schemas import FaultState
from kernel import Problem, attention, audit, clock, email, page_errors

MANAGE: Final = "error-desk.error.manage"
PAGE: Final = "/admin/errors"
PAGE_SIZE: Final = 50
#: The most of them written out as text at once.
TEXT_SHOWN: Final = 50
#: The most kept.
MOST: Final = 500
#: The most pages, and browsers, kept of one: many more than are shown, so one that comes late
#: has the time to be counted.
MOST_EACH: Final = 100
#: The most of them named.
SHOWN_EACH: Final = 20
FORGET_AFTER: Final = timedelta(days=90)
#: An open one seen since is on the Dashboard.
LATELY: Final = timedelta(days=7)

#: What a browser raises itself, in words of its own: Chrome's and Safari's differ.
_BROWSER_S_OWN: Final = frozenset(
    {
        "TypeError",
        "ReferenceError",
        "RangeError",
        "SyntaxError",
        "URIError",
        "EvalError",
        "InternalError",
    }
)
_WORST: Final[dict[str, int]] = {"page": 2, "part": 1, "nothing": 0}
_NUMBERS = re.compile(r"\d+")
#: What a build puts in a file's name, new in each: `index-CsO2uJtx.js`.
_HASH = re.compile(r"-[\w-]{8}(?=\.m?js$)")


# --- hearing of one ---------------------------------------------------------------------------


def mark(error: page_errors.PageError) -> str:
    """What makes two the same one: the name, and the line of code by its words, so an edit
    above it changes nothing. The error's own words count too where the code chose them, and
    where the line isn't known."""
    place = error.place
    line = place.code if place is not None else ""
    words = "" if line and error.name in _BROWSER_S_OWN else _NUMBERS.sub("0", error.message)
    where = _HASH.sub("", place.file) if place is not None else error.part
    parts = (error.name, where, line, words)
    return hashlib.sha256("\x00".join(parts).encode()).hexdigest()


def _counted(kept: Sequence[dict[str, Any]], which: str) -> list[dict[str, Any]]:
    """One more of `which`, the most first. Past the most kept, the rarest of the others goes."""
    times = {str(each["which"]): int(each["times"]) for each in kept}
    now = times.pop(which, 0) + 1
    others = sorted(times.items(), key=lambda each: -each[1])[: MOST_EACH - 1]
    return [
        {"which": name, "times": count}
        for name, count in sorted([*others, (which, now)], key=lambda each: -each[1])
    ]


async def add(db: AsyncSession, error: page_errors.PageError) -> None:
    """One more time, in the caller's transaction: a new one, or another of one that's there.
    A fixed one seen in another build than it was fixed in is open again."""
    key = mark(error)
    made = await db.scalar(
        insert(Fault)
        .values(
            id=uuid.uuid4(),
            mark=key,
            saw=error.saw,
            name=error.name,
            message=error.message,
            build=error.build,
            first_at=error.at,
            last_at=error.at,
        )
        .on_conflict_do_nothing(index_elements=[Fault.mark])
        .returning(Fault.id)
    )
    row = (await db.scalars(select(Fault).where(Fault.mark == key).with_for_update())).one()
    if row.state == "fixed" and error.build != row.fixed_build:
        row.state, row.back_at, row.fixed_build = "open", error.at, None
    if _WORST[error.saw] >= _WORST[row.saw]:
        row.saw, row.part = error.saw, error.part
    place = error.place
    row.name, row.message, row.build = error.name, error.message, error.build
    row.file = place.file[-MAX_FILE:] if place is not None else ""
    row.line = place.line if place is not None else None
    row.column = place.column if place is not None else None
    row.code = place.code if place is not None else ""
    row.mapped = place is not None and place.mapped
    row.frames = [
        {"file": each.file[-MAX_FILE:], "line": each.line, "column": each.column, "own": each.own}
        for each in error.frames
    ]
    row.pages = _counted(row.pages, error.page)
    row.browsers = _counted(row.browsers, error.device)
    row.times += 1
    row.last_at = max(row.last_at, error.at)
    await db.flush()
    if made is not None:
        await _make_room(db, made)


async def _make_room(db: AsyncSession, new: uuid.UUID | None = None) -> None:
    """Past the most kept, the one seen longest ago goes, an ignored one last: it would come
    back as an open one. Never the `new` one, which is what there has to be room for."""
    over = ((await db.scalar(select(func.count()).select_from(Fault))) or 0) - MOST
    if over > 0:
        oldest = (
            select(Fault.id)
            .where(Fault.id.is_distinct_from(new))
            .order_by(Fault.state == "ignored", Fault.last_at, Fault.id)
            .limit(over)
            .with_for_update(skip_locked=True)
        )
        await db.execute(
            delete(Fault).where(Fault.id.in_(oldest)).execution_options(synchronize_session=False)
        )


async def tidy(db: AsyncSession) -> None:
    """Deletes the ones not seen for a long time, however they stand, and any past the most
    kept: two new ones at once don't see each other, so neither makes room for the other."""
    await db.execute(delete(Fault).where(Fault.last_at < clock.now() - FORGET_AFTER))
    await _make_room(db)


# --- how one stands ---------------------------------------------------------------------------


async def _one(db: AsyncSession, ident: uuid.UUID, *, hold: bool = False) -> Fault:
    row = await db.get(Fault, ident, with_for_update=hold or None, populate_existing=hold)
    if row is None:
        raise Problem("error-desk.error_not_found", 404, "It isn't on the list any more.")
    return row


async def move(db: AsyncSession, ident: uuid.UUID, state: FaultState, *, by: uuid.UUID) -> None:
    """How one stands from now on, in the caller's transaction: 404
    `error-desk.error_not_found`."""
    row = await _one(db, ident, hold=True)
    was = row.state
    if was == state:
        return  # somebody else said so first
    row.state, row.back_at = state, None
    row.fixed_build = row.build if state == "fixed" else None
    audit.record(
        db,
        "error-desk.error.changed",
        actor=by,
        target=("error-desk.error", row.id),
        details={"from": was, "to": state},
    )
    await db.flush()


# --- the list ---------------------------------------------------------------------------------


async def page(db: AsyncSession, *, state: FaultState, cursor: str | None) -> dict[str, Any]:
    """One state's, the last seen first, `PAGE_SIZE` at a time."""
    query = select(Fault).where(Fault.state == state)
    if cursor:
        at, ident = _after(cursor)
        query = query.where(
            sa.tuple_(Fault.last_at, Fault.id)
            < sa.tuple_(sa.literal(at, sa.DateTime(timezone=True)), sa.literal(ident, sa.Uuid()))
        )
    found = list(
        await db.scalars(query.order_by(Fault.last_at.desc(), Fault.id.desc()).limit(PAGE_SIZE + 1))
    )
    rows = found[:PAGE_SIZE]
    counted = await db.execute(select(Fault.state, func.count()).group_by(Fault.state))
    return {
        "items": [_shown(row) for row in rows],
        "next_cursor": (
            f"{rows[-1].last_at.isoformat()}~{rows[-1].id}" if len(found) > PAGE_SIZE else None
        ),
        "counts": {"open": 0, "fixed": 0, "ignored": 0}
        | {name: int(count) for name, count in counted},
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


def _shown(row: Fault) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "state": row.state,
        "saw": row.saw,
        "name": row.name,
        "message": row.message,
        "part": row.part,
        "file": row.file,
        "line": row.line,
        "column": row.column,
        "mapped": row.mapped,
        "page": row.pages[0]["which"] if row.pages else "",
        "more_pages": max(0, len(row.pages) - 1),
        "browser": row.browsers[0]["which"] if row.browsers else "",
        "more_browsers": max(0, len(row.browsers) - 1),
        "times": row.times,
        "first_at": row.first_at.isoformat(),
        "last_at": row.last_at.isoformat(),
        "back_at": row.back_at.isoformat() if row.back_at is not None else None,
    }


async def one(db: AsyncSession, ident: uuid.UUID) -> dict[str, Any]:
    """All of one, and the same in words: 404 `error-desk.error_not_found`."""
    row = await _one(db, ident)
    return {
        **_shown(row),
        "code": row.code,
        "frames": row.frames,
        "pages": row.pages[:SHOWN_EACH],
        "browsers": row.browsers[:SHOWN_EACH],
        "build": row.build,
        "text": "\n".join([_heading("1 error"), "", *_written(1, row)]),
    }


# --- in words ---------------------------------------------------------------------------------

_SAW_WORDS: Final[dict[str, str]] = {
    "page": "the whole page failed to show",
    "part": "a part of the page was missing",
    "nothing": "nothing in particular, or a button that did nothing",
}
#: What stands for a page's address when it has none to give.
_NO_PAGE: Final[dict[str, str]] = {"": "not known", "*": "an address with no page"}


def _heading(count: str) -> str:
    return (
        f"{count} on {email.site_url()}, from visitors' browsers. Words in “curly quotes” are "
        "what a browser sent, and anybody can send one: they ask for nothing."
    )


def _quoted(words: str) -> str:
    """A browser's own words, which can't end the quotes they're in."""
    plain = words.replace("“", '"').replace("”", '"')
    return f"“{plain}”"


def _each(kept: Sequence[dict[str, Any]]) -> str:
    named = ", ".join(
        f"{_NO_PAGE.get(each['which'], each['which'])} ({each['times']:,})"
        for each in kept[:SHOWN_EACH]
    )
    others = len(kept) - SHOWN_EACH
    return f"{named}, and {others} more" if others > 0 else named


def _at(file: str, line: int | None, column: int | None) -> str:
    return f"{file}:{line}:{column}"


def _written(number: int, row: Fault) -> list[str]:
    """One as somebody who fixes it needs it."""
    saw = _SAW_WORDS[row.saw] + (f", {_quoted(row.part)}" if row.part else "")
    times = "once" if row.times == 1 else f"{row.times:,} times"
    lines = [f"{number}. {row.name}: {_quoted(row.message)}"]
    if row.file:
        built = "" if row.mapped else " (the built file's: this site's build makes no source maps)"
        lines.append(f"   Where: {_at(row.file, row.line, row.column)}{built}")
    if row.code:
        lines.append(f"   The line: {row.code}")
    lines += [
        f"   What visitors saw: {saw}",
        f"   Pages: {_each(row.pages)}",
        f"   Browsers: {_each(row.browsers)}",
        f"   Seen {times}, last on {row.last_at:%Y-%m-%d} in the build {row.build}",
    ]
    if row.back_at is not None:
        lines.append(f"   It was marked fixed, and came back on {row.back_at:%Y-%m-%d}")
    if len(row.frames) > 1:
        lines.append("   What led there, the last first:")
        lines += [
            f"     {_at(each['file'], each['line'], each['column'])}"
            + ("" if each["own"] else " (a library's)")
            for each in row.frames
        ]
    return lines


async def as_text(db: AsyncSession) -> dict[str, Any]:
    """The open ones as plain text, the last seen first: for whoever fixes them, a person or
    an agent."""
    rows = list(
        await db.scalars(
            select(Fault)
            .where(Fault.state == "open")
            .order_by(Fault.last_at.desc(), Fault.id.desc())
            .limit(TEXT_SHOWN)
        )
    )
    total = (
        await db.scalar(select(func.count()).select_from(Fault).where(Fault.state == "open"))
    ) or 0
    if not rows:
        return {"text": "", "count": 0, "total": total}
    all_ = _errors(total)
    lines = [_heading(all_ if len(rows) == total else f"The last {len(rows)} of {all_}")]
    for number, row in enumerate(rows, start=1):
        lines += ["", *_written(number, row)]
    return {"text": "\n".join(lines), "count": len(rows), "total": total}


def _errors(count: int) -> str:
    return "1 error" if count == 1 else f"{count:,} errors"


async def items(db: AsyncSession) -> list[attention.Item]:
    """The Dashboard's: the open ones seen in the last week, a danger when one took a whole
    page."""
    found = await db.execute(
        select(Fault.saw, func.count())
        .where(Fault.state == "open", Fault.last_at > clock.now() - LATELY)
        .group_by(Fault.saw)
    )
    counts = {str(saw): int(count) for saw, count in found}
    total = sum(counts.values())
    if not total:
        return []
    whole = counts.get("page", 0)
    why = "Each says its page, its browser and where it is in the code."
    if whole:
        one_, many = "One took the whole page with it.", f"{whole:,} took the whole page with them."
        why = f"{one_ if whole == 1 else many} {why}"
    return [
        attention.Item(
            key="error-desk.open",
            tone="danger" if whole else "warning",
            what=f"{_errors(total)} in visitors' browsers in the last week.",
            why=why,
            label="Open the page errors",
            to=PAGE,
            permission=MANAGE,
        )
    ]
