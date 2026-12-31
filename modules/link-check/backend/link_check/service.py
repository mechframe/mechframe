"""Finds what the site's pages point at, keeps how each address stands, and says
which are broken (`dev plans/contracts/link-check.md`).

**A look** (`look`) reads each page the sitemap lists, writes down its links and
pictures, then reads each of this site's own addresses among them. Each page is
a transaction of its own. Whoever writes holds `link_check_look`'s row first
(`_alone`), so two that finish at once wait for each other.

**Asking** (`ask`) takes the other sites' addresses that are due, `BATCH` at a
time, and hands on to the next job while more are. Nothing is held while a site
is asked: a result is written when it's in.

**What's believed** (`settle`): a good answer at once. Trouble that a person's
browser might not have is `unsure` and never on the Dashboard. The rest has to
be found twice, a minute apart, and a site that doesn't connect three times, a
day apart. While nothing outside answers at all, the trouble may be this
host's own network, so no site is called down or gone for it.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final, Literal
from urllib.parse import unquote

import httpx
import sqlalchemy as sa
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, attention, audit, clock, for_saving, jobs, server_copy
from link_check import asking, reading
from link_check.asking import Finding
from link_check.models import MAX_PATH, Link, Look, Use

log = logging.getLogger("link_check")

READ: Final = "link-check.link.read"
WRITE: Final = "link-check.link.write"
PAGE: Final = "/admin/links"
PAGE_SIZE: Final = 50
#: The pages a link opened names, and the ones read again when it's checked again.
USES_SHOWN: Final = 50
USES_READ: Final = 20

LOOK: Final = "link-check.look"
ASK: Final = "link-check.ask"
#: The most pages a look reads, the sitemap's first, and other sites' addresses it keeps.
MAX_PAGES: Final = 5000
MAX_OUTSIDE: Final = 5000
#: How long a look may run, and after that one that never said it ended is let go.
LOOK_TIMEOUT: Final = 1800.0
#: What goes live or comes down is looked at this much later, with whatever else did meanwhile.
SOON: Final = timedelta(minutes=1)

#: One job's addresses, how long it starts new ones for, and the longest it may take.
BATCH: Final = 40
ASKS_FOR: Final = 300.0
ASK_TIMEOUT: Final = 900.0
#: The next ask: an hour short of the week or the day, so the look that calls for it finds it due.
GOOD_FOR: Final = timedelta(days=7, hours=-1)
TROUBLE_FOR: Final = timedelta(days=1, hours=-1)
AGAIN: Final = timedelta(minutes=1)
#: A site that doesn't connect is broken after this many asks, over this long.
DOWN_TIMES: Final = 3
DOWN_FOR: Final = timedelta(hours=44)
#: What nobody answered. It may be this host's own network: it's believed of a site only
#: when another one answered this lately, so a job asks one that was good before it.
NOBODY: Final = ("down", "no_site")
LATELY: Final = timedelta(seconds=ASK_TIMEOUT)
WITNESSES: Final = 3
#: The longest someone waits for one link checked again.
CHECK_SECONDS: Final = 25.0
#: "Check now" asks everything but what was asked this recently.
JUST_ASKED: Final = timedelta(hours=1)

#: A job's sessions (`jobs.Context.sessions`).
Sessions = Callable[[], AsyncSession]
Show = Literal["broken", "unsure", "fine"]


async def _alone(db: AsyncSession) -> Look:
    """`link_check_look`'s row, held until the caller's transaction ends."""
    await for_saving(db, Look)
    row = await db.scalar(select(Look).with_for_update().execution_options(populate_existing=True))
    if row is None:  # for_saving has just made or found it
        raise RuntimeError("link_check_look has no row.")
    return row


# --- a look -----------------------------------------------------------------------------------


async def call_for_look(db: AsyncSession, *, soon: bool = False) -> None:
    """Asks for a look, now or in a minute, in the caller's transaction. While one
    is already waiting it's that one; while one is going on, another follows it.
    One a minute off isn't said to be running: staff may still ask for theirs."""
    row, now = await _alone(db), clock.now()
    if not soon or _running(row, now):
        row.asked_at = now
    if soon:
        await jobs.enqueue(db, LOOK, key="soon", run_at=now + SOON)
    else:
        await jobs.enqueue(db, LOOK, key="asked")


async def check_all(db: AsyncSession) -> None:
    """Staff's "Check now", in the caller's transaction: a look at every page, and
    every other site asked again, but for what was asked in the last hour."""
    await call_for_look(db)
    now = clock.now()
    await db.execute(
        update(Link)
        .where(Link.inside.is_(False), Link.asked_at < now - JUST_ASKED)
        .values(due_at=now)
        .execution_options(synchronize_session=False)
    )


def _running(row: Look | None, now: datetime) -> bool:
    if row is None:
        return False
    newest = max((at for at in (row.asked_at, row.started_at) if at is not None), default=None)
    if newest is None or newest < now - timedelta(seconds=LOOK_TIMEOUT):
        return False
    return row.ended_at is None or row.ended_at < newest


@dataclass
class _Room:
    """The other sites' addresses a look has kept, and the ones it had no room for."""

    kept: set[str] = field(default_factory=set)
    over: set[str] = field(default_factory=set)

    def takes(self, place: reading.Place) -> bool:
        if place.inside or place.address in self.kept:
            return True
        if len(self.kept) >= MAX_OUTSIDE:
            self.over.add(place.address)
            return False
        self.kept.add(place.address)
        return True


async def look(sessions: Sessions) -> None:
    """Reads every page the site lists, keeps what each points at, reads this site's
    own addresses among them, and calls for the others that are due."""
    async with sessions() as db:
        started = clock.now()
        (await _alone(db)).started_at = started
        await db.commit()
    try:
        async with sessions() as db:
            listed = await server_copy.listed(db)
        pages = [each for each in listed if len(each.path) <= MAX_PATH][:MAX_PAGES]
        room, answers = _Room(), _Answers()
        for each in pages:
            async with sessions() as db:
                read = await server_copy.read(db, each.path)
                answers.keep(each.path, read)
                await _alone(db)
                await _keep(db, each.path, each.owner_name, read, room)
                await db.commit()
        await _forget(sessions, [each.path for each in pages])
        await _look_inside(sessions, answers)
        async with sessions() as db:
            row = await _alone(db)
            row.ended_at = row.looked_at = clock.now()
            row.pages, row.failed = len(pages), None
            row.pages_over, row.links_over = len(listed) - len(pages), len(room.over)
            if row.asked_at is not None and row.asked_at > started:
                # Something changed while this one read. Its own job still holds its key.
                await jobs.enqueue(db, LOOK, key=f"after {started.isoformat()}")
            await _call_for_asks(db, key="ask")
            await db.commit()
    except Exception as error:
        served = not isinstance(error, server_copy.NotServed)
        async with sessions() as db:
            row = await _alone(db)
            row.ended_at, row.failed = clock.now(), "error" if served else "not_served"
            await db.commit()
        if served:
            raise
        log.warning("link-check can't look at the site from this worker: %s", error)


async def _keep(
    db: AsyncSession, path: str, owner_name: str, read: server_copy.Read, room: _Room | None
) -> None:
    """Writes down what the page at `path` points at now, in place of what it did. One
    that can't be made just now keeps what it had. The caller holds the row."""
    if read.kind == "failed":
        return
    found = [
        each
        for each in reading.read(read, site=server_copy.named().url)
        if room is None or room.takes(each.place)
    ]
    await db.execute(delete(Use).where(Use.path == path))
    if not found or read.page is None:
        return
    now = clock.now()
    inside = {each.place.address: each.place.inside for each in found}
    await db.execute(
        insert(Link)
        .values(
            [
                {
                    "id": uuid.uuid4(),
                    "address": address,
                    "inside": own,
                    "due_at": None if own else now,
                }
                for address, own in inside.items()
            ]
        )
        .on_conflict_do_nothing(index_elements=[Link.address])
    )
    rows = await db.execute(select(Link.address, Link.id).where(Link.address.in_(inside)))
    ids = {row.address: row.id for row in rows}
    title = _own_title(read.page.title) or path
    await db.execute(
        insert(Use).values(
            [
                {
                    "link_id": ids[each.place.address],
                    "path": path,
                    "kind": each.kind,
                    "says": each.says,
                    "page_title": title,
                    "owner_name": owner_name[:200],
                }
                for each in found
            ]
        )
    )


def _own_title(title: str) -> str:
    """A page's title without the site's name after it, which every page's has: a list
    of them reads as the pages' names."""
    title, name = title.strip(), server_copy.named().name
    return title.removesuffix(f" · {name}").strip() if name else title


async def _forget(sessions: Sessions, paths: list[str]) -> None:
    """Lets go of the pages the site no longer lists, and of links on no page."""
    async with sessions() as db:
        await _alone(db)
        await db.execute(delete(Use).where(Use.path.not_in(paths)))
        await _drop_unused(db)
        await db.commit()


async def _drop_unused(db: AsyncSession) -> None:
    await db.execute(delete(Link).where(~_used()).execution_options(synchronize_session=False))


def _used(*kinds: str) -> sa.Exists:
    used = select(Use.link_id).where(Use.link_id == Link.id)
    return (used.where(Use.kind.in_(kinds)) if kinds else used).exists()


class _Answers:
    """What the site answered at its own addresses, so none is read twice in a look."""

    def __init__(self) -> None:
        self._known: dict[str, tuple[str, str | None]] = {}

    def keep(self, path: str, read: server_copy.Read) -> None:
        # One that moved to another site is no page here, and no broken link either.
        self._known[path] = ("away" if read.away else read.kind, read.to)

    async def at(self, db: AsyncSession, path: str) -> tuple[str, str | None]:
        if path not in self._known:
            read = await server_copy.read(db, path)
            if read.kind == "failed":  # a moment's trouble with the database, perhaps
                read = await server_copy.read(db, path)
            self.keep(path, read)
        return self._known[path]


async def _inside(db: AsyncSession, address: str, picture: bool, answers: _Answers) -> Finding:
    """How one of this site's own addresses stands, its moves followed."""
    path = address
    for _ in range(asking.MAX_MOVES + 1):
        kind, to = await answers.at(db, path)
        if kind == "moved" and to is not None:
            # A page's own move is spelled as a link's is. The one that takes the slash off
            # the end is of the path as it was given, decoded already.
            if path == "/" or not path.endswith("/"):
                to = unquote(to.partition("#")[0].partition("?")[0])
            path = to or "/"
        elif kind == "away":
            return Finding(None, 200)
        elif kind == "none":
            return Finding("no_page", 404)
        elif kind == "failed":
            return Finding("breaks", 500)
        else:
            return Finding("not_picture", 200) if picture and kind != "file" else Finding(None, 200)
    return Finding("loops")


async def _look_inside(sessions: Sessions, answers: _Answers) -> None:
    async with sessions() as db:
        own = (
            await db.execute(
                select(Link.id, Link.address, _used("picture", "share")).where(Link.inside)
            )
        ).all()
    for ident, address, picture in own:
        async with sessions() as db:
            found = await _inside(db, address, picture, answers)
            row = await db.get(Link, ident, with_for_update=True)
            if row is not None:
                settle(row, found, clock.now(), reached=False)
            await db.commit()


# --- what's believed --------------------------------------------------------------------------


def _reached(row: Look, now: datetime) -> bool:
    """Whether another site answered lately, so that one that doesn't is its own trouble."""
    return row.reached_at is not None and row.reached_at >= now - LATELY


def _believed(row: Link, found: Finding, now: datetime, reached: bool) -> str | None:
    """The state `found` puts the link in, or None to ask again before saying so."""
    if not found.sure:
        return "unsure"
    if row.inside or found.why == "private":
        return "broken"
    if found.why in NOBODY and not reached:  # it may be us
        if row.state == "broken" and row.why == found.why:
            return "broken"  # as it was, when others did answer
        return "unsure" if row.seen_times > 1 else None
    if found.why == "down":
        long = row.seen_times >= DOWN_TIMES and now - (row.seen_from or now) >= DOWN_FOR
        return "broken" if long else "unsure"
    return "broken" if row.seen_times > 1 else None


def settle(row: Link, found: Finding, now: datetime, *, reached: bool) -> None:
    """Writes down what an ask found: how the link stands, and when it's asked next.
    The same trouble again within a minute of the first is still the first: somebody
    pressed "Check again", or two asks ran at once. Only what's sure is counted."""
    row.asked_at, row.status = now, found.status
    if found.why is None:
        row.state, row.why, row.since, row.fine_why = "good", None, None, None
        row.seen_why, row.seen_from, row.seen_times = None, None, 0
        row.due_at = None if row.inside else now + GOOD_FOR
        return
    if row.seen_why != found.why or row.seen_from is None:
        row.seen_why, row.seen_from, row.seen_times = found.why, now, int(found.sure)
    elif found.sure and row.seen_times == 0:
        row.seen_from, row.seen_times = now, 1
    elif found.sure and now >= row.seen_from + AGAIN:
        row.seen_times += 1
    state = _believed(row, found, now, reached)
    if state is None:
        row.due_at = row.seen_from + AGAIN
        return
    if row.why != found.why:
        row.since = row.seen_from
    if state == "broken" and row.fine_why != found.why:
        row.fine_why = None  # said to be fine about something else
    row.state, row.why = state, found.why
    row.due_at = None if row.inside else now + (GOOD_FOR if row.fine_why else TROUBLE_FOR)


# --- asking other sites -----------------------------------------------------------------------


async def _call_for_asks(db: AsyncSession, *, key: str) -> None:
    """Calls for the asks that are due, or soon will be: a link asked twice waits a
    minute. The rest wait for tomorrow's look."""
    now = clock.now()
    soonest = await db.scalar(select(func.min(Link.due_at)).where(Link.inside.is_(False)))
    if soonest is not None and soonest <= now + 2 * AGAIN:
        await jobs.enqueue(db, ASK, key=key, run_at=max(now, soonest))


async def ask(sessions: Sessions) -> None:
    """Asks the other sites' addresses that are due, `BATCH` of them, and hands on to
    another job while there are more. Only one of these runs at a time."""
    async with sessions() as db:
        row, now = await _alone(db), clock.now()
        if row.asking_at is not None and row.asking_at > now - timedelta(seconds=ASK_TIMEOUT):
            return
        row.asking_at = now
        due = (
            await db.execute(
                select(Link.id, Link.address, _used("picture", "share"), Link.seen_why)
                .where(Link.inside.is_(False), Link.due_at <= now)
                .order_by(Link.due_at, Link.address)
                .limit(BATCH)
            )
        ).all()
        await db.commit()
    try:
        if any(why in NOBODY for *_, why in due):
            await _ask_a_good_one(sessions)
        await _ask_these(sessions, [(ident, address, bool(pic)) for ident, address, pic, _ in due])
    finally:
        async with sessions() as db:
            (await _alone(db)).asking_at = None
            # This one still holds the key it was called by.
            await _call_for_asks(db, key=f"after {uuid.uuid4().hex}")
            await db.commit()


async def _ask_a_good_one(sessions: Sessions) -> None:
    """Asks a site that was good whether it still answers, unless one did lately, before
    others are said to be down: up to `WITNESSES` of them, each on its own host."""
    async with sessions() as db:
        if _reached(await _alone(db), clock.now()):
            return
        good = await db.scalars(
            select(Link.address)
            .where(Link.inside.is_(False), Link.state == "good")
            .order_by(Link.asked_at.desc(), Link.address)
            .limit(BATCH)
        )
        hosts: dict[str, str] = {}
        for address in good:
            hosts.setdefault(asking.host_of(address), address)
        await db.commit()
    turns = asking.Turns()
    async with asking.client() as http:
        for address in list(hosts.values())[:WITNESSES]:
            found = await asking.ask(http, turns, address, picture=False)
            if found.status is not None:
                async with sessions() as db:
                    (await _alone(db)).reached_at = clock.now()
                    await db.commit()
                return


async def _ask_these(sessions: Sessions, due: Iterable[tuple[uuid.UUID, str, bool]]) -> None:
    """Each host's addresses one after another, `AT_ONCE` hosts at a time, and one
    result written at a time, so this never holds more than one connection."""
    hosts: dict[str, list[tuple[uuid.UUID, str, bool]]] = {}
    for each in due:
        hosts.setdefault(asking.host_of(each[1]), []).append(each)
    turns, writing, began = asking.Turns(), asyncio.Lock(), time.monotonic()
    places = asyncio.Semaphore(asking.AT_ONCE)

    async def ask_host(
        http: httpx.AsyncClient, addresses: list[tuple[uuid.UUID, str, bool]]
    ) -> None:
        async with places:
            for ident, address, picture in addresses:
                if time.monotonic() - began > ASKS_FOR:
                    return  # still due: the next job's
                found = await asking.ask(http, turns, address, picture=picture)
                async with writing, sessions() as db:
                    await _write(db, ident, found)
                    await db.commit()

    async with asking.client() as http, asyncio.TaskGroup() as group:
        for addresses in hosts.values():
            group.create_task(ask_host(http, addresses))


async def _write(db: AsyncSession, ident: uuid.UUID, found: Finding) -> None:
    look_row, now = await _alone(db), clock.now()
    if found.status is not None:
        look_row.reached_at = now
    row = await db.get(Link, ident, with_for_update=True, populate_existing=True)
    if row is not None:  # its last page may have gone meanwhile
        settle(row, found, now, reached=_reached(look_row, now))


# --- one link ---------------------------------------------------------------------------------


async def _link(db: AsyncSession, ident: uuid.UUID) -> Link:
    row = await db.get(Link, ident, with_for_update=True, populate_existing=True)
    if row is None:
        raise Problem("link-check.link_not_found", 404, "That link isn't on any page any more.")
    return row


async def check(db: AsyncSession, ident: uuid.UUID) -> dict[str, Any] | None:
    """Reads the pages a link is on again, then asks the link itself. None when it's on
    no page any more, which is how most are fixed. It commits: nothing is held while
    another site is asked."""
    await _alone(db)
    row = await _link(db, ident)
    uses = (
        await db.execute(
            select(Use.path, func.max(Use.owner_name))
            .where(Use.link_id == ident)
            .group_by(Use.path)
            .order_by(Use.path)
            .limit(USES_READ)
        )
    ).all()
    answers = _Answers()
    for path, owner_name in uses:
        read = await server_copy.read(db, path)
        answers.keep(path, read)
        await _keep(db, path, owner_name, read, None)
    used, picture = (
        await db.execute(select(_used(), _used("picture", "share")).where(Link.id == ident))
    ).one()
    if used and row.inside:
        settle(row, await _inside(db, row.address, picture, answers), clock.now(), reached=False)
    address, inside = row.address, row.inside
    await _drop_unused(db)
    await db.commit()
    if used and not inside:
        async with asking.client() as http:
            found = await asking.ask(
                http, asking.Turns(), address, picture=picture, longest=CHECK_SECONDS
            )
        await _write(db, ident, found)
        await db.commit()
    await _call_for_asks(db, key="ask")
    await db.commit()
    return await one(db, ident) if used else None


async def say_fine(db: AsyncSession, ident: uuid.UUID, fine: bool, *, by: uuid.UUID) -> None:
    """Says a link is fine as it is, or takes that back, in the caller's transaction."""
    row = await _link(db, ident)
    if fine and row.why is None:
        raise Problem("link-check.nothing_wrong", 409, "There's nothing wrong with that link now.")
    row.fine_why = row.why if fine else None
    audit.record(
        db,
        "link-check.link.fine",
        actor=by,
        target=("link-check.link", ident),
        details={"fine": fine},
    )


# --- the page ---------------------------------------------------------------------------------


def _is(show: Show) -> sa.ColumnElement[bool]:
    if show == "fine":
        return Link.fine_why.is_not(None)
    return sa.and_(Link.state == show, Link.fine_why.is_(None))


#: What needs a look first.
_RANK: Final[sa.Case[int]] = sa.case(
    (_is("broken"), 0),
    (_is("unsure"), 1),
    (_is("fine"), 2),
    (Link.state == "new", 3),
    else_=4,
)


async def links(
    db: AsyncSession, *, show: Show | None, q: str | None, cursor: str | None
) -> dict[str, Any]:
    """The links, the broken ones first, `PAGE_SIZE` at a time."""
    query = select(Link, _RANK)
    if show:
        query = query.where(_is(show))
    if sought := (q or "").strip():
        query = query.where(Link.address.icontains(sought, autoescape=True))
    if cursor:
        rank, address = _after(cursor)
        query = query.where(
            sa.tuple_(_RANK, Link.address) > sa.tuple_(sa.literal(rank), sa.literal(address))
        )
    found = (await db.execute(query.order_by(_RANK, Link.address).limit(PAGE_SIZE + 1))).all()
    rows = found[:PAGE_SIZE]
    more = f"{rows[-1][1]}~{rows[-1][0].address}" if len(found) > PAGE_SIZE else None
    return {"items": await _views(db, [row for row, _ in rows]), "next_cursor": more}


def _after(cursor: str) -> tuple[int, str]:
    rank, _, address = cursor.partition("~")
    if rank not in {"0", "1", "2", "3", "4"} or not address or "\x00" in address:
        said = "That isn't a page's cursor."
        raise Problem("kernel.invalid_request", 422, said, errors={"cursor": [said]})
    return int(rank), address


async def _views(db: AsyncSession, rows: Sequence[Link]) -> list[dict[str, Any]]:
    """Each link with how many pages it's on, and the first of them by name."""
    place = func.row_number().over(partition_by=Use.link_id, order_by=(Use.path, Use.kind))
    uses = (
        select(
            Use.link_id,
            Use.page_title,
            Use.kind,
            Use.says,
            place.label("place"),
            func.count().over(partition_by=Use.link_id).label("uses"),
        )
        .where(Use.link_id.in_([row.id for row in rows]))
        .subquery()
    )
    first = {each.link_id: each for each in await db.execute(select(uses).where(uses.c.place == 1))}
    counted = await db.execute(
        select(Use.link_id, func.count(sa.distinct(Use.path)).label("pages"))
        .where(Use.link_id.in_([row.id for row in rows]))
        .group_by(Use.link_id)
    )
    pages = {row.link_id: row.pages for row in counted}
    return [
        {
            "id": str(row.id),
            "address": row.address,
            "inside": row.inside,
            "state": row.state,
            "why": row.why,
            "status": row.status,
            "since": row.since.isoformat() if row.since else None,
            "asked_at": row.asked_at.isoformat() if row.asked_at else None,
            "fine": row.fine_why is not None,
            "pages": pages.get(row.id, 0),
            "on": first[row.id].page_title if row.id in first else "",
            "kind": first[row.id].kind if row.id in first else "link",
            "says": first[row.id].says if row.id in first else "",
        }
        for row in rows
    ]


async def one(db: AsyncSession, ident: uuid.UUID) -> dict[str, Any]:
    """A link and the pages it's on: 404 `link-check.link_not_found`."""
    row = await _link(db, ident)
    [view] = await _views(db, [row])
    uses = (
        await db.scalars(
            select(Use).where(Use.link_id == ident).order_by(Use.path, Use.kind).limit(USES_SHOWN)
        )
    ).all()
    editors = await server_copy.editors(db, {use.path for use in uses})
    return view | {
        "uses": [
            {
                "path": use.path,
                "title": use.page_title,
                "owner_name": use.owner_name,
                "kind": use.kind,
                "says": use.says,
                "editor": editors.get(use.path),
            }
            for use in uses
        ]
    }


async def summary(db: AsyncSession) -> dict[str, Any]:
    now = clock.now()
    row = await db.scalar(select(Look))
    due = sa.and_(Link.inside.is_(False), Link.due_at <= now + 2 * AGAIN)
    counts = (
        await db.execute(
            select(
                func.count(),
                *(func.count().filter(_is(show)) for show in ("broken", "unsure", "fine")),
                func.count().filter(due),
            )
        )
    ).one()
    asked = await jobs.oldest(db, ASK) if counts[4] else None
    asking_now = asked is not None and asked > now - timedelta(seconds=LOOK_TIMEOUT)
    return {
        "pages": row.pages if row else 0,
        "links": counts[0],
        "broken": counts[1],
        "unsure": counts[2],
        "fine": counts[3],
        "looked": {
            "at": row.looked_at.isoformat() if row and row.looked_at else None,
            "running": _running(row, now),
            "failed": row.failed if row else None,
            "pages_over": row.pages_over if row else 0,
            "links_over": row.links_over if row else 0,
        },
        #: Other sites still to be asked by the job that's at it now.
        "waiting": counts[4] if asking_now else 0,
    }


# --- the Dashboard ----------------------------------------------------------------------------


async def items(db: AsyncSession) -> list[attention.Item]:
    broken = await db.scalar(select(func.count()).select_from(Link).where(_is("broken"))) or 0
    if not broken:
        return []
    return [
        attention.Item(
            key="link-check.broken",
            tone="warning",
            what="A link goes nowhere" if broken == 1 else f"{broken:,} links go nowhere",
            why="Someone who clicks finds nothing there, or a picture or a player that stays empty.",
            label="See which",
            to=f"{PAGE}?show=broken",
            permission=READ,
        )
    ]
