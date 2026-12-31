"""Looks at every page the site lists, says what's missing, and keeps the share
pictures (`dev plans/contracts/seo.md`).

**A look** (`look`) reads each page as a visitor is answered, in a session and a
transaction of its own, so one that fails is that page's row and nothing more.
Then `compare` finds the titles and descriptions two pages share. Whoever writes
what `compare` reads holds `seo_look`'s row first (`_alone`), so two that finish
at once wait for each other and never lock up.

**Pictures.** `make` draws one for one page, now; `draw` is the rule's, after a
look: the pages with none, and any whose title has changed since theirs. Each is
a new file. The one before it stays in the bucket `REPLACED_KEPT`, for the links
already shared, and `clear` lets it go then.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Any, Final, cast

import sqlalchemy as sa
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from kernel import Problem, attention, audit, clock, for_saving, jobs, server_copy, storage, svg
from kernel import settings as kernel_settings
from seo import faults, pictures
from seo.models import MAX_PATH, SeoLook, SeoPage, SeoPicture
from seo.schemas import Colours, Settings

log = logging.getLogger("seo")

MODULE: Final = "seo"
READ: Final = "seo.page.read"
WRITE: Final = "seo.picture.write"
PAGE: Final = "/admin/seo"
PAGE_SIZE: Final = 50

LOOK: Final = "seo.look"
DRAW: Final = "seo.draw"
#: The most pages a look takes, the sitemap's first.
MAX_PAGES: Final = 5000
#: How long a look or a drawing may run, and after that one that never said it ended is let go.
LOOK_TIMEOUT: Final = 1800.0
#: What goes live or comes down is looked at this much later, with whatever else did meanwhile.
SOON: Final = timedelta(minutes=1)
#: How long one job draws before it hands on to the next.
DRAWS_FOR: Final = 600.0
#: A file no page uses any more: replaced or taken off, and one whose page is gone.
REPLACED_KEPT: Final = timedelta(days=90)
GONE_KEPT: Final = timedelta(days=30)
#: The other pages with the same words that a page names.
ALIKE_SHOWN: Final = 3

#: A job's sessions (`jobs.Context.sessions`).
Sessions = Callable[[], AsyncSession]


async def settings(db: AsyncSession) -> Settings:
    return cast(Settings, await kernel_settings.for_module(db, MODULE))


def can_keep() -> bool:
    """Whether the site has a public bucket. Spelling an address asks nobody."""
    try:
        storage.public_url("seo/x.png")
    except storage.StorageNotConfigured:
        return False
    return True


async def _alone(db: AsyncSession) -> SeoLook:
    """`seo_look`'s row, held until the caller's transaction ends."""
    await for_saving(db, SeoLook)
    row = await db.scalar(
        select(SeoLook).with_for_update().execution_options(populate_existing=True)
    )
    if row is None:  # for_saving has just made or found it
        raise RuntimeError("seo_look has no row.")
    return row


# --- a look -----------------------------------------------------------------------------------


async def ask(db: AsyncSession, *, soon: bool = False) -> None:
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


def _running(row: SeoLook | None, now: datetime) -> bool:
    if row is None:
        return False
    newest = max((at for at in (row.asked_at, row.started_at) if at is not None), default=None)
    if newest is None or newest < now - timedelta(seconds=LOOK_TIMEOUT):
        return False
    return row.ended_at is None or row.ended_at < newest


async def look(sessions: Sessions) -> None:
    """Reads every page the site lists, lets go of the ones it no longer does, and
    asks for the pictures the rule owes."""
    async with sessions() as db:
        started = clock.now()
        (await _alone(db)).started_at = started
        await db.commit()
    try:
        async with sessions() as db:
            listed = await server_copy.listed(db)
        pages = [each for each in listed if len(each.path) <= MAX_PATH][:MAX_PAGES]
        for each in pages:
            async with sessions() as db:
                await _keep(db, each, await server_copy.read(db, each.path))
                await db.commit()
        async with sessions() as db:
            await _ended(db, started, [each.path for each in pages], len(listed) - len(pages))
            await db.commit()
    except Exception as error:
        served = not isinstance(error, server_copy.NotServed)
        async with sessions() as db:
            row = await _alone(db)
            row.ended_at, row.failed = clock.now(), "error" if served else "not_served"
            await db.commit()
        if served:
            raise
        log.warning("seo can't look at the site from this worker: %s", error)


async def _ended(db: AsyncSession, started: datetime, paths: list[str], left_out: int) -> None:
    row = await _alone(db)
    now = clock.now()
    await db.execute(delete(SeoPage).where(SeoPage.path.not_in(paths)))
    await db.execute(
        update(SeoPicture)
        .where(SeoPicture.path.in_(paths), SeoPicture.replaced_at.is_(None))
        .values(seen_at=now)
    )
    await _compare(db)
    row.ended_at = row.looked_at = now
    row.left_out, row.failed = left_out, None
    if row.asked_at is not None and row.asked_at > started:
        # Something changed while this one read. Its own job still holds the key it was asked by.
        await jobs.enqueue(db, LOOK, key=f"after {started.isoformat()}")
    if can_keep() and await _owed(db, await settings(db)):
        await jobs.enqueue(db, DRAW, key="draw")


async def _keep(db: AsyncSession, listed: server_copy.Listed, read: server_copy.Read) -> None:
    """Writes down what the site answered at a page. Its weight is its own faults'
    until `_compare` adds the ones it shares."""
    words = faults.words_of(read.words)
    wrong = faults.of(read, words)
    page = read.page
    site = server_copy.named()
    values: dict[str, Any] = {
        "owner": listed.owner,
        "owner_name": listed.owner_name[:200],
        "kind": read.kind,
        "status": read.status,
        "moved_to": read.to,
        "url": read.url or None,
        "title": (page.title.strip() or None) if page else None,
        "description": (page.description.strip() or None) if page else None,
        "image": read.image,
        "image_from": read.image_from,
        "words": words.count,
        "unsaid": words.unsaid,
        "says": pictures.says(page.title, site.name, site.url) if page else None,
        "faults": wrong,
        "weight": faults.weight(wrong),
        "looked_at": clock.now(),
    }
    await db.execute(
        insert(SeoPage)
        .values(path=listed.path, **values)
        .on_conflict_do_update(index_elements=[SeoPage.path], set_=values)
    )


async def _compare(db: AsyncSession) -> None:
    """Which pages share their title or their description, and so each one's weight."""

    def shared(words: sa.ColumnElement[Any]) -> sa.ColumnElement[bool]:
        return sa.and_(words.is_not(None), func.count().over(partition_by=words) > 1)

    alike = select(
        SeoPage.path,
        shared(_title(SeoPage)).label("title"),
        shared(_description(SeoPage)).label("description"),
    ).subquery()
    own = sum(
        (
            sa.case((SeoPage.faults.contains([fault]), weight), else_=0)
            for fault, weight in faults.FAULTS.items()
            if fault not in faults.SHARED
        ),
        sa.literal(0),
    )
    total = (
        own
        + sa.case((alike.c.title, faults.FAULTS["same_title"]), else_=0)
        + sa.case((alike.c.description, faults.FAULTS["same_description"]), else_=0)
    )
    await db.execute(
        update(SeoPage)
        .where(
            SeoPage.path == alike.c.path,
            sa.or_(
                SeoPage.same_title != alike.c.title,
                SeoPage.same_description != alike.c.description,
                SeoPage.weight != total,
            ),
        )
        .values(same_title=alike.c.title, same_description=alike.c.description, weight=total)
        .execution_options(synchronize_session=False)
    )


async def _page(db: AsyncSession, path: str) -> SeoPage:
    found = await db.get(SeoPage, path, populate_existing=True)
    if found is None:
        raise Problem(
            "seo.page_not_found", 404, "That page isn't one the site lists. Look again at them all."
        )
    return found


async def _read(db: AsyncSession, path: str) -> server_copy.Read:
    try:
        return await server_copy.read(db, path)
    except server_copy.NotServed:  # an app's own process always has them
        raise Problem("seo.not_served", 503, "The site's pages can't be read here.") from None


async def look_at(db: AsyncSession, path: str) -> dict[str, Any]:
    """Reads one page again, in the caller's transaction. 404 `seo.page_not_found`
    for one the last look didn't find."""
    kept = await _page(db, path)
    listed = server_copy.Listed(path, kept.owner, kept.owner_name)
    read = await _read(db, path)
    await _alone(db)
    await _keep(db, listed, read)
    await _compare(db)
    return (await _views(db, [await _page(db, path)]))[0]


# --- the pages --------------------------------------------------------------------------------


def _has(show: str) -> sa.ColumnElement[bool]:
    if show == "ready":
        return SeoPage.weight == 0
    if show == "to_fix":
        return SeoPage.weight > 0
    if show in faults.SHARED:
        return cast(sa.ColumnElement[bool], getattr(SeoPage, show).is_(True))
    return SeoPage.faults.contains([show])


async def pages(
    db: AsyncSession, *, show: str | None, q: str | None, cursor: str | None
) -> dict[str, Any]:
    """The pages, the ones that need a look most first, `PAGE_SIZE` at a time."""
    query = select(SeoPage)
    if show:
        query = query.where(_has(show))
    if sought := " ".join((q or "").split()):
        query = query.where(
            sa.or_(
                SeoPage.title.icontains(sought, autoescape=True),
                SeoPage.path.icontains(sought, autoescape=True),
            )
        )
    if cursor:
        weight, path = _after(cursor)
        query = query.where(
            sa.or_(SeoPage.weight < weight, sa.and_(SeoPage.weight == weight, SeoPage.path > path))
        )
    found = (
        await db.scalars(query.order_by(SeoPage.weight.desc(), SeoPage.path).limit(PAGE_SIZE + 1))
    ).all()
    rows = found[:PAGE_SIZE]
    return {
        "items": await _views(db, rows),
        "next_cursor": f"{rows[-1].weight}~{rows[-1].path}" if len(found) > PAGE_SIZE else None,
    }


def _after(cursor: str) -> tuple[int, str]:
    weight, _, path = cursor.partition("~")
    if not (weight.isascii() and weight.isdigit() and len(weight) < 6 and path.startswith("/")):
        said = "That isn't a page's cursor."
        raise Problem("kernel.invalid_request", 422, said, errors={"cursor": [said]})
    return int(weight), path


def _title(page: Any) -> sa.ColumnElement[Any]:
    return func.lower(page.title)


def _description(page: Any) -> sa.ColumnElement[Any]:
    # By its digest: what's indexed, and never too long to be.
    return func.md5(func.lower(page.description))


async def _alike(
    db: AsyncSession, words: Callable[[Any], sa.ColumnElement[Any]], paths: list[str]
) -> dict[str, list[str]]:
    """The first few other pages with the same words as each of `paths`."""
    if not paths:
        return {}
    other = aliased(SeoPage)
    place = func.row_number().over(partition_by=SeoPage.path, order_by=other.path).label("place")
    pairs = (
        select(SeoPage.path.label("path"), other.path.label("other"), place)
        .join(other, sa.and_(words(SeoPage) == words(other), SeoPage.path != other.path))
        .where(SeoPage.path.in_(paths))
        .subquery()
    )
    found: dict[str, list[str]] = {}
    for path, alike in await db.execute(
        select(pairs.c.path, pairs.c.other)
        .where(pairs.c.place <= ALIKE_SHOWN)
        .order_by(pairs.c.path, pairs.c.place)
    ):
        found.setdefault(path, []).append(alike)
    return found


def _faults(row: SeoPage) -> list[str]:
    """All that's wrong with it, the worst first."""
    has = {*row.faults, *(fault for fault in faults.SHARED if getattr(row, fault))}
    return [fault for fault in faults.FAULTS if fault in has]


async def _views(db: AsyncSession, rows: Sequence[SeoPage]) -> list[dict[str, Any]]:
    editors = await server_copy.editors(db, [row.path for row in rows if row.kind == "page"])
    titles = await _alike(db, _title, [row.path for row in rows if row.same_title])
    described = await _alike(db, _description, [row.path for row in rows if row.same_description])
    return [
        {
            "path": row.path,
            "url": row.url,
            "owner": row.owner,
            "owner_name": row.owner_name,
            "kind": row.kind,
            "status": row.status,
            "moved_to": row.moved_to,
            "title": row.title,
            "description": row.description,
            "image": row.image,
            "image_from": row.image_from,
            "words": row.words,
            "unsaid": row.unsaid,
            "faults": _faults(row),
            "same_title_as": titles.get(row.path, []),
            "same_description_as": described.get(row.path, []),
            "editor": editors.get(row.path),
            "drawable": row.says is not None,
            "looked_at": row.looked_at.isoformat(),
        }
        for row in rows
    ]


# --- the pictures -----------------------------------------------------------------------------


def _in_use(path: str | sa.SQLColumnExpression[str]) -> sa.ColumnElement[bool]:
    return sa.and_(SeoPicture.path == path, SeoPicture.replaced_at.is_(None))


async def picture_of(db: AsyncSession, path: str) -> str | None:
    """The address of the picture in use for `path`, or None."""
    key = await db.scalar(select(SeoPicture.storage_key).where(_in_use(path)))
    return storage.public_url(key) if key is not None and can_keep() else None


def _wants(rule: Settings) -> sa.Select[tuple[str, str, uuid.UUID | None, dict[str, Any], bool]]:
    """The pages owed a picture: ones with none, while the rule is on, and ones whose
    own no longer says what they do or, when the rule made it, isn't in its colours."""
    colours = rule.colours.model_dump()
    return (
        select(SeoPage.path, SeoPage.says, SeoPicture.id, SeoPicture.colours, SeoPicture.by_rule)
        .outerjoin(SeoPicture, _in_use(SeoPage.path))
        .where(
            SeoPage.kind == "page",
            SeoPage.says.is_not(None),
            SeoPage.image_from.is_distinct_from("page"),
            sa.or_(
                sa.and_(
                    SeoPicture.id.is_(None),
                    sa.true() if rule.make_pictures else sa.false(),
                    SeoPage.no_picture.is_(False),
                ),
                SeoPicture.says != SeoPage.says,
                sa.and_(SeoPicture.by_rule, SeoPicture.colours != sa.cast(colours, JSONB)),
            ),
        )
        .order_by(SeoPage.path)
    )


async def _owed(db: AsyncSession, rule: Settings) -> bool:
    return (await db.execute(_wants(rule).limit(1))).first() is not None


async def _put(
    db: AsyncSession, path: str, said: str, colours: Colours, *, by_rule: bool
) -> SeoPicture:
    """Draws a picture, stores it and puts it in use, in the caller's transaction. Its
    file is taken away again when that fails; the one before it is let go by `clear`."""
    drawn = await pictures.png(said, colours)
    made = SeoPicture(
        id=(ident := uuid.uuid4()),
        path=path,
        storage_key=f"seo/{ident.hex}.png",
        says=said,
        colours=colours.model_dump(),
        by_rule=by_rule,
        made_at=(now := clock.now()),
        seen_at=now,
    )
    await storage.put(made.storage_key, drawn, content_type="image/png", public=True)
    try:
        await _alone(db)
        await db.execute(update(SeoPicture).where(_in_use(path)).values(replaced_at=now))
        db.add(made)
        await db.execute(update(SeoPage).where(SeoPage.path == path).values(no_picture=False))
        await db.flush()
    except Exception:
        await _drop(made.storage_key)
        raise
    return made


async def _drop(key: str) -> bool:
    try:
        await storage.delete(key, public=True)
    except (storage.StorageError, storage.StorageNotConfigured) as error:
        log.warning("seo couldn't delete a picture's file: %s", error)
        return False
    return True


async def make(db: AsyncSession, path: str, colours: Colours, *, by: uuid.UUID) -> dict[str, Any]:
    """Draws the page a picture and puts it in use, in the caller's transaction: 409
    `seo.has_picture` while it has its own, 422 `seo.cannot_draw` when the typeface
    hasn't its title's letters, 503 `seo.storage_off` with no public bucket."""
    if not can_keep():
        raise Problem(
            "seo.storage_off",
            503,
            "This site has no public bucket to keep a picture in. Set its storage variables first.",
        )
    await _page(db, path)
    read = await _read(db, path)
    if read.page is not None and read.page.image:
        raise Problem("seo.has_picture", 409, "This page has a picture of its own.")
    who = server_copy.named()
    said = pictures.says(read.page.title, who.name, who.url) if read.page else None
    if said is None:
        raise Problem(
            "seo.cannot_draw",
            422,
            "There's no picture to draw: the page doesn't open, or its title has letters the "
            "picture's typeface doesn't.",
        )
    try:
        made = await _put(db, path, said, colours, by_rule=False)
    except (storage.StorageError, svg.Refused):
        raise Problem(
            "seo.picture_failed", 502, "The picture couldn't be made. Try again in a minute."
        ) from None
    audit.record(
        db, "seo.picture.made", actor=by, target=("seo.picture", made.id), details={"path": path}
    )
    return await look_at(db, path)


async def take_off(db: AsyncSession, path: str, *, by: uuid.UUID) -> dict[str, Any]:
    """Takes a made picture off its page, which the rule then leaves alone. Its file
    stays a while, for the links already shared."""
    await _alone(db)
    gone = await db.scalar(
        update(SeoPicture)
        .where(_in_use(path))
        .values(replaced_at=clock.now())
        .returning(SeoPicture.id)
    )
    if gone is None:
        raise Problem("seo.no_picture", 404, "That page has no picture made here.")
    await db.execute(update(SeoPage).where(SeoPage.path == path).values(no_picture=True))
    audit.record(
        db, "seo.picture.removed", actor=by, target=("seo.picture", gone), details={"path": path}
    )
    return await look_at(db, path)


async def rule(db: AsyncSession, on: bool, colours: Colours, *, by: uuid.UUID) -> None:
    """Turns "make one for every page that has none" on or off, in the caller's
    transaction. On, its pictures are drawn in a job; off, the ones it made come off,
    and one that somebody made for a page stays."""
    if on and not can_keep():
        raise Problem(
            "seo.storage_off",
            503,
            "This site has no public bucket to keep pictures in. Set its storage variables first.",
        )
    await _alone(db)
    form = await kernel_settings.form(db, MODULE)
    changes: dict[str, Any] = {"make_pictures": on}
    if on:
        changes["colours"] = colours.model_dump()
    await kernel_settings.save(
        db, MODULE, changes, version=form["version"], by=by, via="seo.rule", commit=False
    )
    audit.record(db, "seo.picture.rule", actor=by, details={"on": on})
    if on:
        await db.flush()
        await jobs.enqueue(db, DRAW, key="draw")
        return
    off = list(
        await db.scalars(
            update(SeoPicture)
            .where(SeoPicture.by_rule, SeoPicture.replaced_at.is_(None))
            .values(replaced_at=clock.now())
            .returning(SeoPicture.path)
        )
    )
    if off:
        await ask(db)


async def draw(sessions: Sessions) -> None:
    """Draws what `_wants` names, one page at a time, and hands on to another job when
    there's more than one has time for. A page it can't draw for is left for the next look."""
    async with sessions() as db:
        chosen = await settings(db)
        owed = (await db.execute(_wants(chosen))).all() if can_keep() else []
    began, failed = time.monotonic(), 0
    for path, said, before, colours, by_rule in owed:
        if time.monotonic() - began > DRAWS_FOR:
            async with sessions() as db:
                # This one still holds `draw`'s key.
                await jobs.enqueue(db, DRAW, key=f"draw after {uuid.uuid4().hex}")
                await db.commit()
            break
        own = before is not None and not by_rule
        use = Colours.model_validate(colours) if own else chosen.colours
        if not own:
            async with sessions() as db:
                if not (await settings(db)).make_pictures:
                    continue  # turned off since
        made: SeoPicture | None = None
        async with sessions() as db:
            try:
                made = await _put(db, path, said, use, by_rule=not own)
                key = made.storage_key
                # `_put` holds the row `rule` waits for: nobody turns it off from here on.
                if not own and not (await settings(db)).make_pictures:
                    await db.rollback()
                    await _drop(key)
                    continue
                await look_at(db, path)
                await db.commit()
            except (storage.StorageError, svg.Refused, Problem) as error:
                await db.rollback()
                if made is not None:  # its page went meanwhile
                    await _drop(key)
                failed += 1
                log.warning("seo couldn't make a page's picture (%s).", type(error).__name__)
    if failed:
        log.warning("seo couldn't make %d of %d pictures.", failed, len(owed))


async def clear(sessions: Sessions) -> None:
    """Deletes the files no page has used for a while. A row whose file the store
    wouldn't delete is tried again the next day."""
    now = clock.now()
    async with sessions() as db:
        old = list(
            await db.scalars(
                select(SeoPicture).where(
                    sa.or_(
                        SeoPicture.replaced_at < now - REPLACED_KEPT,
                        sa.and_(
                            SeoPicture.replaced_at.is_(None), SeoPicture.seen_at < now - GONE_KEPT
                        ),
                    )
                )
            )
        )
        for picture in old:
            if await _drop(picture.storage_key):
                await db.delete(picture)
        await db.commit()


# --- the whole site ---------------------------------------------------------------------------


async def site(db: AsyncSession) -> dict[str, Any]:
    who = await server_copy.identity(db)
    row = await db.scalar(select(SeoLook))
    chosen = await settings(db)
    counts = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(SeoPage.weight == 0),
                *(func.count().filter(_has(fault)) for fault in faults.FAULTS),
            )
        )
    ).one()
    made = await db.scalar(
        select(func.count()).select_from(SeoPicture).where(SeoPicture.replaced_at.is_(None))
    )
    can = can_keep()
    waiting = 0
    if can and chosen.make_pictures:
        waiting = await db.scalar(select(func.count()).select_from(_wants(chosen).subquery())) or 0
    return {
        "name": who.name,
        "url": who.url,
        "looked": {
            "at": row.looked_at.isoformat() if row and row.looked_at else None,
            "running": _running(row, clock.now()),
            "failed": row.failed if row else None,
            "left_out": row.left_out if row else 0,
        },
        "pages": counts[0],
        "ready": counts[1],
        "faults": {
            fault: count for fault, count in zip(faults.FAULTS, counts[2:], strict=True) if count
        },
        "hidden": server_copy.hidden(),
        "description": who.description or None,
        "card_image": server_copy.absolute(who.card_image, who.url) if who.card_image else None,
        "logo": server_copy.absolute(who.logo, who.url) if who.logo else None,
        "crawlers": who.ai_crawlers == "allow",
        "pictures": {
            "on": chosen.make_pictures,
            "colours": chosen.colours.model_dump(),
            "made": made or 0,
            "waiting": waiting,
            "can": can,
        },
    }


# --- the Dashboard ----------------------------------------------------------------------------


async def items(db: AsyncSession) -> list[attention.Item]:
    closed, bare = (
        await db.execute(
            select(
                func.count().filter(_has("closed")),
                func.count().filter(sa.or_(_has("title"), _has("description"))),
            )
        )
    ).one()
    found = []
    if closed:
        found.append(
            attention.Item(
                key="seo.closed",
                tone="danger",
                what=(
                    "A page Google is told about doesn't open"
                    if closed == 1
                    else f"{closed:,} pages Google is told about don't open"
                ),
                why="They're in the sitemap, and answer with an error or another address.",
                label="See which",
                to=f"{PAGE}?show=closed",
                permission=READ,
            )
        )
    if bare:
        found.append(
            attention.Item(
                key="seo.bare",
                tone="warning",
                what=(
                    "A page has no title or description for Google"
                    if bare == 1
                    else f"{bare:,} pages have no title or description for Google"
                ),
                why="Google writes its own line for a page that has none, from whatever it finds there.",
                label="See which",
                to=f"{PAGE}?show=to_fix",
                permission=READ,
            )
        )
    return found
