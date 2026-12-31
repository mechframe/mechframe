"""Sends old addresses on, counts what's asked for and isn't here, and keeps the
list staff write (`dev plans/contracts/redirects.md`).

**A visit** (`find`) is the kernel's question once nothing on the site answers an
address: one read for the redirects that could take it, and one write, of a use
or of an address that leads nowhere, when a person or a search engine asked.

**A save** holds the list alone (`_alone`), walks it for circles and only then
writes, so two that finish at once can't make one between them.
"""

from __future__ import annotations

import csv
import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final, Literal

import sqlalchemy as sa
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, attention, audit, clock, server_copy
from redirects import addresses
from redirects.addresses import Book, Refused
from redirects.models import MAX_PATH, Missed, Redirect

MANAGE: Final = "redirects.redirect.manage"
PAGE: Final = "/admin/redirects"
PAGE_SIZE: Final = 50
MISSED_SHOWN: Final = 50

#: The most a site keeps, and the lines read from one pasted list.
MAX_REDIRECTS: Final = 10_000
MAX_LINES: Final = 1000

#: Addresses that lead nowhere: the most kept, and what a night's tidying leaves.
MAX_MISSED: Final = 2000
KEEP_MISSED: Final = 1000
FORGET_AFTER: Final = timedelta(days=90)
WEEK: Final = timedelta(days=7)
#: Asked for this often in a week, it's on the Dashboard.
OFTEN: Final = 5

#: pg_advisory_xact_lock's key: one save at a time.
_LOCK: Final = 7_305_804_385

Trouble = Literal["not_used", "nowhere"]


# --- a visit ----------------------------------------------------------------------------------


async def find(db: AsyncSession, path: str, by: server_copy.By | None) -> server_copy.Moved | None:
    """Where `path` went, or None, counted when it's a visit (`server_copy.Finder`)."""
    if "\x00" in path:  # no address has one, and Postgres takes none
        return None
    asked = addresses.key(path)
    some = await db.scalars(select(Redirect).where(Redirect.key.in_(addresses.takes(asked))))
    rule = addresses.best(asked, some)
    to = addresses.where(rule, path) if rule else None
    if rule is not None and to is not None:
        if by is not None:
            await db.execute(
                update(Redirect)
                .where(Redirect.id == rule.id)
                .values(used=Redirect.used + 1, used_at=clock.now())
                .execution_options(synchronize_session=False)
            )
        return server_copy.Moved(to, away=addresses.away(to))
    if by is not None and (missed := addresses.countable(path)) is not None:
        await _count(db, missed, by)
    return None


async def _count(db: AsyncSession, path: str, by: server_copy.By) -> None:
    now = clock.now()
    fresh = Missed.week_from <= now - WEEK
    counted = {
        "people": Missed.people + int(by == "person"),
        "searches": Missed.searches + int(by == "search"),
        "last_at": now,
        "week": sa.case((fresh, 1), else_=Missed.week + 1),
        "week_from": sa.case((fresh, now), else_=Missed.week_from),
    }
    known = await db.execute(
        update(Missed)
        .where(Missed.path == path)
        .values(counted)
        .returning(Missed.path)
        .execution_options(synchronize_session=False)
    )
    if known.first() is not None:
        return
    if (await db.scalar(select(func.count()).select_from(Missed)) or 0) >= MAX_MISSED:
        return  # the nightly job makes room, so nobody fills the disk with made-up ones
    await db.execute(
        insert(Missed)
        .values(
            path=path,
            people=int(by == "person"),
            searches=int(by == "search"),
            first_at=now,
            last_at=now,
            week_from=now,
        )
        .on_conflict_do_update(index_elements=[Missed.path], set_=counted)
    )


async def tidy(db: AsyncSession) -> None:
    """Lets go of what nobody asked for in 90 days, then of all but the most asked."""
    await db.execute(delete(Missed).where(Missed.last_at < clock.now() - FORGET_AFTER))
    asked = Missed.people + Missed.searches
    most = select(Missed.path).order_by(asked.desc(), Missed.path).limit(KEEP_MISSED)
    await db.execute(
        delete(Missed)
        .where(Missed.path.not_in(most.scalar_subquery()))
        .execution_options(synchronize_session=False)
    )


# --- the list ---------------------------------------------------------------------------------


@dataclass
class _Line:
    """A redirect being read, before it's a row."""

    old: str
    key: str
    to: str
    under: bool = False
    rest: bool = False


def _read(old: str, to: str, *, under: bool = False, rest: bool = False) -> _Line:
    """What was written, read, or `Refused`."""
    kept, goes = addresses.old(old), addresses.goes_to(to)
    line = _Line(kept, addresses.key(kept), goes, under, under and rest)
    itself = not addresses.away(goes) and addresses.key(addresses.path_of(goes)) == line.key
    if itself and (not under or line.rest):
        raise Refused("to", "That's the same address, so it leads nowhere new.")
    return line


async def _alone(db: AsyncSession) -> Book:
    """Every redirect there is, and nobody else changing them until the caller's
    transaction ends."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK})
    rows = await db.execute(select(Redirect.key, Redirect.under, Redirect.rest, Redirect.to))
    return Book(_Line("", row.key, row.to, row.under, row.rest) for row in rows)


def _put(book: Book, line: _Line) -> None:
    """Adds `line` to the book, or `Refused`, with the book as it was."""
    if line.key in book:
        raise Refused("old", "That old address is on the list already.")
    if len(book) >= MAX_REDIRECTS:
        raise Refused("old", f"The list is full, at {MAX_REDIRECTS:,}.")
    book.put(line)
    if book.goes_round(line) is not None:
        book.drop(line.key)
        raise Refused("to", "That goes round in a circle: in the end it leads back to itself.")


def _problem(refused: Refused) -> Problem:
    return Problem("redirects.not_usable", 422, refused.why, errors={refused.field: [refused.why]})


async def add(
    db: AsyncSession, *, old: str, to: str, under: bool, rest: bool, by: uuid.UUID
) -> Redirect:
    """One more, in the caller's transaction: 422 `redirects.not_usable`, which says
    of `old` or `to` why it can't be."""
    try:
        line = _read(old, to, under=under, rest=rest)
        _put(await _alone(db), line)
    except Refused as refused:
        raise _problem(refused) from None
    [made] = await _add(db, [line])
    audit.record(db, "redirects.redirect.added", actor=by, target=("redirects.redirect", made.id))
    return made


async def _add(db: AsyncSession, lines: Iterable[_Line]) -> list[Redirect]:
    now = clock.now()
    # A pasted list keeps its order, its first line at the top.
    made = [
        Redirect(
            id=uuid.uuid4(),
            old=line.old,
            key=line.key,
            to=line.to,
            under=line.under,
            rest=line.rest,
            made_at=now - timedelta(microseconds=place),
        )
        for place, line in enumerate(lines)
    ]
    db.add_all(made)
    await db.flush()
    await _answered(db, made)
    return made


async def _answered(db: AsyncSession, rules: Sequence[Redirect]) -> None:
    """Drops from what leads nowhere the addresses these redirects take. Where one
    for a whole section goes may be in that section, and that address it leaves be."""
    taken: list[sa.ColumnElement[bool]] = [
        Missed.path.in_([rule.key for rule in rules if not rule.under])
    ]
    for rule in rules:
        if rule.under:
            section = sa.or_(
                Missed.path == rule.key, Missed.path.startswith(f"{rule.key}/", autoescape=True)
            )
            there = None if addresses.away(rule.to) else addresses.key(addresses.path_of(rule.to))
            taken.append(section if there is None else sa.and_(section, Missed.path != there))
    await db.execute(
        delete(Missed).where(sa.or_(*taken)).execution_options(synchronize_session=False)
    )


async def _held(db: AsyncSession, ident: uuid.UUID) -> Redirect:
    row = await db.get(Redirect, ident, with_for_update=True, populate_existing=True)
    if row is None:
        raise Problem("redirects.redirect_not_found", 404, "It isn't on the list any more.")
    return row


async def change(
    db: AsyncSession,
    ident: uuid.UUID,
    *,
    old: str,
    to: str,
    under: bool,
    rest: bool,
    version: int,
    by: uuid.UUID,
) -> Redirect:
    """One changed, in the caller's transaction: 404 `redirects.redirect_not_found`,
    409 `redirects.changed` from an older `version`, 422 `redirects.not_usable`."""
    book, row = await _alone(db), await _held(db, ident)
    if row.version != version:
        raise Problem(
            "redirects.changed", 409, "Someone changed it since. Close it and open it again."
        )
    try:
        line = _read(old, to, under=under, rest=rest)
        book.drop(row.key)
        _put(book, line)
        _still_ends(book)
    except Refused as refused:
        raise _problem(refused) from None
    if (row.key, row.to) != (line.key, line.to):
        row.used, row.used_at = 0, None  # those were another one's
    row.old, row.key, row.to = line.old, line.key, line.to
    row.under, row.rest, row.version = line.under, line.rest, version + 1
    await db.flush()
    await _answered(db, [row])
    audit.record(db, "redirects.redirect.changed", actor=by, target=("redirects.redirect", row.id))
    return row


def _still_ends(book: Book) -> None:
    """`Refused` when taking one off its old address let another go round in circles."""
    if (round_ := book.goes_round()) is not None:
        raise Refused(
            "old", f"Without this one, {round_} would go round in a circle. Change that one first."
        )


async def remove(db: AsyncSession, ident: uuid.UUID, *, by: uuid.UUID) -> None:
    """One taken away, in the caller's transaction: 404 `redirects.redirect_not_found`,
    409 `redirects.needed` when another would go round in a circle without it."""
    book, row = await _alone(db), await _held(db, ident)
    book.drop(row.key)
    try:
        _still_ends(book)
    except Refused as refused:
        raise Problem("redirects.needed", 409, refused.why) from None
    await db.delete(row)
    audit.record(db, "redirects.redirect.removed", actor=by, target=("redirects.redirect", row.id))


# --- a pasted list ----------------------------------------------------------------------------


#: What a spreadsheet puts in quotes, whose marks part nothing.
_QUOTED: Final = re.compile(r'"[^"]*"')


def _halves(line: str) -> tuple[str, str] | None:
    """The old and the new of a line: the first two of what tabs part, or else commas or
    semicolons, whichever comes first, each as a spreadsheet writes it (one in quotes
    keeps what's in it). With none of those, the two that spaces part."""
    bare = _QUOTED.sub("", line)
    mark = "\t" if "\t" in bare else next((each for each in bare if each in ",;"), None)
    if mark is None:
        some = line.split()
        return (some[0], some[1]) if len(some) == 2 else None
    try:
        [some] = csv.reader([line], delimiter=mark, skipinitialspace=True)
    except csv.Error:  # a cell longer than any address
        return None
    some = [each.strip().strip("'").strip() for each in some[:2]]
    return (some[0], some[1]) if len(some) == 2 and all(some) else None


async def many(db: AsyncSession, given: str, *, save: bool, by: uuid.UUID) -> dict[str, Any]:
    """A pasted list read line by line, and its good ones added when `save`, in the
    caller's transaction. 422 `redirects.list_too_long` past `MAX_LINES`."""
    written = [
        (number, line.strip())
        for number, line in enumerate(re.split(r"\r\n|\r|\n", given), start=1)
        if line.strip()
    ]
    if len(written) > MAX_LINES:
        raise Problem(
            "redirects.list_too_long",
            422,
            f"That's {len(written):,} lines. Paste {MAX_LINES:,} at a time.",
        )
    book = await _alone(db)
    good: list[_Line] = []
    lines: list[dict[str, Any]] = []
    for number, line in written:
        halves = _halves(line)
        old, to = halves or (line[:MAX_PATH], "")
        problem = None
        try:
            if halves is None:
                raise Refused("old", "Write the old address, a comma, then where it goes.")
            read = _read(old, to)
            _put(book, read)
            old, to = read.old, read.to
            good.append(read)
        except Refused as refused:
            problem = refused.why
        lines.append({"number": number, "old": old, "to": to, "problem": problem})
    if save and good:
        await _add(db, good)
        audit.record(db, "redirects.list.added", actor=by, details={"count": len(good)})
    return {"lines": lines, "good": len(good), "saved": len(good) if save else 0}


# --- what staff see ---------------------------------------------------------------------------


async def page(db: AsyncSession, *, q: str | None, cursor: str | None) -> dict[str, Any]:
    """The redirects, newest first, `PAGE_SIZE` at a time, each with what's wrong."""
    query = select(Redirect)
    if sought := (q or "").replace("\x00", "").strip():
        query = query.where(
            sa.or_(
                Redirect.old.icontains(sought, autoescape=True),
                Redirect.to.icontains(sought, autoescape=True),
            )
        )
    if cursor:
        at, ident = _after(cursor)
        query = query.where(
            sa.tuple_(Redirect.made_at, Redirect.id)
            < sa.tuple_(sa.literal(at, sa.DateTime(timezone=True)), sa.literal(ident, sa.Uuid()))
        )
    found = list(
        await db.scalars(
            query.order_by(Redirect.made_at.desc(), Redirect.id.desc()).limit(PAGE_SIZE + 1)
        )
    )
    rows = found[:PAGE_SIZE]
    return {
        "items": [await view(db, row) for row in rows],
        "next_cursor": (
            f"{rows[-1].made_at.isoformat()}~{rows[-1].id}" if len(found) > PAGE_SIZE else None
        ),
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


async def view(db: AsyncSession, row: Redirect) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "old": row.old,
        "to": row.to,
        "under": row.under,
        "rest": row.rest,
        "used": row.used,
        "used_at": row.used_at.isoformat() if row.used_at else None,
        "version": row.version,
        "trouble": await _trouble(db, row),
    }


async def _trouble(db: AsyncSession, row: Redirect) -> Trouble | None:
    """What's wrong with a redirect as the site stands now. One that takes a whole
    folder may be used where its own address isn't, and one that keeps the rest may
    lead somewhere though its own end doesn't: neither is said of those."""
    if not row.under and not await _nothing_at(db, row.old):
        return "not_used"
    if addresses.away(row.to) or (row.under and row.rest):
        return None
    to = row.to
    for _ in range(addresses.MOST_MOVES):
        # Without a last slash, which is taken off by a move that isn't spelled as a page's is.
        path = addresses.path_of(to).rstrip("/") or "/"
        read = await server_copy.read(db, path, whole=False)
        if read.kind != "moved" or read.to is None or read.away:
            return "nowhere" if read.kind == "none" else None
        to = read.to
    return "nowhere"


async def _nothing_at(db: AsyncSession, path: str) -> bool:
    """Whether the site has nothing of its own at `path`: a page it can't read just
    now is one."""
    read = await server_copy.read(db, path, whole=False)
    return read.kind == "none" or read.found


# --- asked for, and not here --------------------------------------------------------------------


async def missed(db: AsyncSession) -> dict[str, Any]:
    """The addresses asked for that lead nowhere, the most asked first. One that
    leads somewhere since then isn't among them."""
    asked = Missed.people + Missed.searches
    rows = await db.scalars(
        select(Missed).where(Missed.left.is_(False)).order_by(asked.desc(), Missed.path)
    )
    return {
        "items": [
            {
                "path": row.path,
                "people": row.people,
                "searches": row.searches,
                "first_at": row.first_at.isoformat(),
                "last_at": row.last_at.isoformat(),
            }
            for row in await _still_missing(db, rows, MISSED_SHOWN)
        ]
    }


async def _still_missing(db: AsyncSession, rows: Iterable[Missed], most: int) -> list[Missed]:
    """The first `most` of `rows` that lead nowhere yet: one with a page by now
    takes nobody's place."""
    found: list[Missed] = []
    for row in rows:
        if (await server_copy.read(db, row.path, whole=False)).kind == "none":
            found.append(row)
            if len(found) == most:
                break
    return found


async def leave(db: AsyncSession, path: str) -> None:
    """Leaves an address off the list from now on, in the caller's transaction. One
    that isn't there any more is left already."""
    await db.execute(
        update(Missed)
        .where(Missed.path == addresses.key(path.replace("\x00", "")))
        .values(left=True)
        .execution_options(synchronize_session=False)
    )


async def items(db: AsyncSession) -> list[attention.Item]:
    rows = await db.scalars(
        select(Missed)
        .where(
            Missed.left.is_(False),
            Missed.week >= OFTEN,
            Missed.week_from > clock.now() - WEEK,
        )
        .order_by(Missed.week.desc(), Missed.path)
    )
    often = await _still_missing(db, rows, 2)  # one, or more than one, is all it says
    if not often:
        return []
    first = often[0]
    return [
        attention.Item(
            key="redirects.asked_for",
            tone="warning",
            what=(
                "People keep asking for an address that isn't here"
                if len(often) == 1
                else "People keep asking for addresses that aren't here"
            ),
            why=f"{first.path} was asked for {first.week:,} times in a week, and there's no page.",
            label="Send it on" if len(often) == 1 else "Send them on",
            to=f"{PAGE}#missed",
            permission=MANAGE,
        )
    ]
