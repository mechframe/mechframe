"""Keeps the sites that are watched, looks at each, and tells people what broke
(`dev plans/contracts/site-watch.md`).

**A look** (`look`) has three parts, so nothing is held while a site is asked: the site
claimed and what's due read (`_claim`), the site asked with no transaction open
(`_ask`), and what it found settled, kept and told in one (`_keep`). Two looks at a site
never overlap: `busy_at` is the claim, and one that never let go is let go of after
`STALE`.

**What a look does:** its home page always, and nothing else of it while that doesn't
open. Then its other pages. Their scripts and styles when those changed, each hour, and
while in trouble. Its forms, each hour and while in trouble. Its domain, each day.

**Telling** (`_tell`) goes by what hasn't been told yet, not by what just changed, so a
break past the day's `EMAILS` is told once there's room again, and so is its mending.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final, Literal, cast

import httpx
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, attention, audit, clock, email, jobs, notifications, setup
from site_watch import asking, registry, verdict, words
from site_watch.asking import Finding, Form, Opened, Visit
from site_watch.models import MAX_ADDRESS, MAX_LABEL, MAX_NAME, MAX_PATH, Check, Site, Trouble

log = logging.getLogger("site_watch")

MANAGE: Final = "site-watch.site.manage"
PAGE: Final = "/admin/watch"
BROKE: Final = "site-watch.broke"
MENDED: Final = "site-watch.mended"
LOOK: Final = "site-watch.look"
ROUND: Final = "site-watch.round"
SITE_TYPE: Final = "site-watch.site"

MAX_SITES: Final = 50
#: Pages beside the home page, and how many of them the first look picks.
MAX_PAGES: Final = 19
PICKED: Final = 5
#: Sites looked at once, and how long one may take before its look is given up on.
AT_ONCE: Final = 8
LONGEST: Final = 240.0
STALE: Final = timedelta(minutes=5)
#: Every site there can be, each taking the longest it may, and a while to keep the last.
ROUND_TIMEOUT: Final = -(-MAX_SITES // AT_ONCE) * LONGEST + 120
LOOK_TIMEOUT: Final = 330.0
#: A look asked for while another is going on waits this long for its turn.
WAITS: Final = 60

FILES_EVERY: Final = timedelta(hours=1)
FORMS_EVERY: Final = timedelta(hours=1)
DOMAIN_EVERY: Final = timedelta(days=1)
#: A registry that didn't answer is asked again then.
DOMAIN_AGAIN: Final = timedelta(hours=1)
#: Past this, a site that's on hasn't been looked at for too long: the jobs worker is down.
LATE: Final = timedelta(minutes=20)

KEPT: Final = timedelta(days=90)
UP_OVER: Final = timedelta(days=30)
#: The notices about one site in a day.
EMAILS: Final = 6
MAX_HEADLINE: Final = 200
LAST: Final = (
    "That's the last about this site until tomorrow. Its page here always says how it stands."
)
TROUBLES_SHOWN: Final = 50

Sessions = Callable[[], AsyncSession]
How = Literal["round", "again", "asked"]


# --- a site's address and pages ------------------------------------------------------------------


def _invalid(field_: str, message: str) -> Problem:
    return Problem("site-watch.invalid", 422, message, errors={f"body.{field_}": [message]})


def _plain_address(typed: str) -> tuple[str, str]:
    """A typed address as where the site is, and the page that was typed with it."""
    words_ = typed.strip()
    if "://" not in words_:
        words_ = f"https://{words_}"
    try:
        url = httpx.URL(words_)
        host = url.raw_host.decode("ascii").lower().rstrip(".")
    except (httpx.InvalidURL, UnicodeError, ValueError):
        raise _invalid("address", "That isn't a site's address. Try example.com.") from None
    try:
        ipaddress.ip_address(host.strip("[]"))
        named = False
    except ValueError:
        named = "." in host and " " not in host and "%" not in host
    if url.scheme not in ("http", "https") or not named or url.userinfo:
        raise _invalid("address", "That isn't a site's address. Try example.com.")
    if url.port is not None:  # httpx leaves out the scheme's own
        raise _invalid("address", "Only a site at the usual address can be watched, with no port.")
    origin = f"{url.scheme}://{host}"
    if len(origin) > MAX_ADDRESS:
        raise _invalid("address", "That address is too long.")
    return origin, url.raw_path.decode("ascii").partition("?")[0]


def _paths(site: str, typed: Iterable[str]) -> list[str]:
    """The pages typed, as paths of the site, each once and without the home page."""
    base, found = httpx.URL(site), dict[str, None]()
    for each in typed:
        line = each.strip()
        if not line:
            continue
        try:
            url = base.join(line if "://" in line else "/" + line.lstrip("/"))
        except (httpx.InvalidURL, UnicodeError, ValueError):
            raise _invalid("paths", f"“{asking.plain(line)}” isn't a page's address.") from None
        if not asking.same_site(base, url):
            raise _invalid("paths", f"“{asking.plain(line)}” is on another site.")
        path = url.raw_path.decode("ascii")
        if len(path) > MAX_PATH:
            raise _invalid("paths", "One of those addresses is too long.")
        if path != "/":
            found[path] = None
    if len(found) > MAX_PAGES:
        raise _invalid("paths", f"At most {MAX_PAGES} pages beside the home page.")
    return list(found)


def _pick(listed: Sequence[str]) -> list[str]:
    """The pages the first look chooses: the ones nearest the top of the site, in the
    site's own order. A file, a feed say, isn't a page."""
    paths = [
        each
        for each in dict.fromkeys(listed)
        if each != "/"
        and len(each) <= MAX_PATH
        and (
            "." not in (last := each.rpartition("/")[2]) or last.endswith((".html", ".htm", ".php"))
        )
    ]
    return sorted(paths, key=lambda each: each.strip("/").count("/"))[:PICKED]


def _own_address() -> str:
    return email.site_url()


def _is_own(address: str) -> bool:
    try:
        return asking.same_site(httpx.URL(address), httpx.URL(_own_address()))
    except (httpx.InvalidURL, UnicodeError):
        return False


# --- adding, changing and letting go -------------------------------------------------------------


async def _site(db: AsyncSession, site_id: uuid.UUID, *, lock: bool = False) -> Site:
    statement = select(Site).where(Site.id == site_id).execution_options(populate_existing=True)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise Problem("site-watch.site_not_found", 404, "That site isn't watched any more.")
    return found


async def add(db: AsyncSession, typed: str, *, by: uuid.UUID) -> uuid.UUID:
    """A site added, and its first look asked for."""
    address, path = _plain_address(typed)
    if (await db.scalar(select(func.count()).select_from(Site)) or 0) >= MAX_SITES:
        raise Problem("site-watch.full", 409, f"At most {MAX_SITES} sites can be watched.")
    host = asking.host_of(httpx.URL(address)).removeprefix("www.")
    site = Site(
        id=uuid.uuid4(),
        address=address,
        name=asking.plain(host, MAX_NAME),
        paths=_paths(address, [path]),
        on=True,
        version=1,
        created_at=clock.now(),
    )
    try:
        async with db.begin_nested():
            db.add(site)
    except IntegrityError:
        raise Problem("site-watch.already_watched", 409, "That site is watched already.") from None
    audit.record(db, "site-watch.site.added", actor=by, target=(SITE_TYPE, site.id))
    await ask(db, site)
    return site.id


async def change(
    db: AsyncSession,
    site_id: uuid.UUID,
    *,
    name: str,
    paths: Sequence[str],
    on: bool,
    version: int,
    by: uuid.UUID,
) -> None:
    site = await _site(db, site_id, lock=True)
    if site.version != version:
        raise Problem(
            "site-watch.changed",
            409,
            "Somebody changed this while you had it open. Look at it again first.",
        )
    wanted = _paths(site.address, paths)
    picked = site.picked_at is not None or wanted != site.paths
    if (site.name, site.paths, site.on) == (name, wanted, on):
        return
    site.name, site.paths, site.on = name, wanted, on
    site.version += 1
    if picked and site.picked_at is None:
        site.picked_at = clock.now()
    if not on:
        await _let_go(db, site)
    await _drop_pages(db, site)
    audit.record(db, "site-watch.site.changed", actor=by, target=(SITE_TYPE, site.id))
    if on:
        await ask(db, site)


async def remove(db: AsyncSession, site_id: uuid.UUID, *, by: uuid.UUID) -> None:
    site = await _site(db, site_id, lock=True)
    await db.delete(site)
    audit.record(db, "site-watch.site.removed", actor=by, target=(SITE_TYPE, site_id))


async def ask(db: AsyncSession, site: Site) -> None:
    """A look at everything, as soon as the jobs worker can, in the caller's transaction."""
    site.asked_at = clock.now()
    await jobs.enqueue(
        db,
        LOOK,
        {"site": str(site.id), "how": "asked"},
        # One that's running read the site before this change to it.
        key=f"asked:{site.id}:{site.version}",
    )


async def ask_for(db: AsyncSession, site_id: uuid.UUID) -> None:
    site = await _site(db, site_id, lock=True)
    if not site.on:
        raise Problem("site-watch.off", 409, "This site isn't being watched. Switch it on first.")
    await ask(db, site)


async def _let_go(db: AsyncSession, site: Site) -> None:
    """A site switched off: nothing of it is wrong any more, as far as anyone knows."""
    await _end(db, Trouble.site_id == site.id)
    await db.execute(
        update(Check)
        .where(Check.site_id == site.id)
        .values(state="new", why=None, doubts=0, doubt_from=None, status=None, detail=None)
    )


async def _drop_pages(db: AsyncSession, site: Site) -> None:
    """The pages taken off the list forgotten, and their trouble with them."""
    for model in (Check, Trouble):
        gone = (
            model.site_id == site.id,
            model.kind.in_(("page", "files")),
            model.key.not_in(["/", *site.paths]),
        )
        if model is Trouble:
            await _end(db, *gone)
        else:
            await db.execute(delete(Check).where(*gone))


async def _end(db: AsyncSession, *which: Any) -> None:
    """Troubles over with nobody told: what they were about isn't looked at any more.
    One that's over already, and waits for room to be told, isn't told either."""
    await db.execute(
        update(Trouble)
        .where(*which, Trouble.told_over.is_(False))
        .values(ended_at=func.coalesce(Trouble.ended_at, clock.now()), told_over=True)
    )


# --- a look --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Known:
    """What was known of one thing when the look began."""

    troubled: bool
    checked_at: datetime | None
    mark: str | None


@dataclass
class _Plan:
    """What a look is of, read before anything is asked."""

    address: str
    paths: list[str]
    how: How
    now: datetime
    pick: bool
    forms: bool
    domain: bool
    home_broken: bool
    known: dict[tuple[str, str], _Known]

    def troubled(self, kind: str, key: str = "") -> bool:
        found = self.known.get((kind, key))
        return found is not None and found.troubled


@dataclass
class _Found:
    """What a look found, before any of it is believed."""

    #: (kind, key, label or None to keep the one there is, finding, mark)
    things: list[tuple[str, str, str | None, Finding, str | None]] = field(default_factory=list)
    #: Nothing at all answered from here.
    unreached: bool = False
    picked: list[str] | None = None
    #: Whether the site has forms to try, None when it wasn't asked; the forms it listed.
    has_forms: bool | None = None
    forms: set[str] = field(default_factory=set)
    #: The registry answered, or didn't.
    domain: bool | None = None

    def add(
        self, kind: str, key: str, label: str | None, found: Finding, mark: str | None = None
    ) -> None:
        self.things.append((kind, key, label, found, mark))


async def look(sessions: Sessions, site_id: uuid.UUID, how: How = "round") -> None:
    """One look at a site. Does nothing for one that's gone, off or being looked at.

    One that takes too long ends there and keeps what it had found: a site whose files
    hang would else have each look at it given up on, and nobody told."""
    plan = await _claim(sessions, site_id, how)
    if plan is None:
        return
    found, done = _Found(), False
    try:
        async with asyncio.timeout(LONGEST), asking.visit() as visit:
            await _ask(visit, plan, found)
        done = True
    except TimeoutError:
        log.warning("A look at a site took too long, and was ended where it was.")
        done = bool(found.things)
    finally:
        if not done:
            async with sessions() as db:
                await db.execute(
                    update(Site)
                    .where(Site.id == site_id, Site.busy_at == plan.now)
                    .values(busy_at=None)
                )
                await db.commit()
    if done:
        await _keep(sessions, site_id, plan, found)


def _due(at: datetime | None, every: timedelta, now: datetime) -> bool:
    return at is None or now - at >= every


async def _claim(sessions: Sessions, site_id: uuid.UUID, how: How) -> _Plan | None:
    now = clock.now()
    async with sessions() as db:
        site = await db.scalar(
            update(Site)
            .where(
                Site.id == site_id,
                Site.on.is_(True),
                or_(Site.busy_at.is_(None), Site.busy_at < now - STALE),
            )
            .values(busy_at=now)
            .returning(Site)
        )
        if site is None:
            return None
        known = {
            (each.kind, each.key): _Known(
                each.state == "broken" or verdict.in_doubt(each), each.checked_at, each.mark
            )
            for each in await db.scalars(select(Check).where(Check.site_id == site_id))
        }
        home = await db.scalar(
            select(Check.state).where(
                Check.site_id == site_id, Check.kind == "page", Check.key == "/"
            )
        )
        form_trouble = any(each.troubled for (kind, _), each in known.items() if kind == "form")
        plan = _Plan(
            address=site.address,
            paths=list(site.paths),
            how=how,
            now=now,
            pick=site.picked_at is None,
            forms=how == "asked" or form_trouble or _due(site.forms_at, FORMS_EVERY, now),
            domain=how == "asked" or _due(site.domain_at, DOMAIN_EVERY, now),
            home_broken=home == "broken",
            known=known,
        )
        await db.commit()
    return plan


async def _ask(visit: Visit, plan: _Plan, found: _Found) -> None:
    """Everything that's due, asked, each answer put in `found` as it comes: it may be
    ended at any moment. No transaction is open."""
    home = await asking.page(visit, f"{plan.address}/")
    why = home.finding.why
    # Already believed to be broken, it needs nobody's word for it.
    if why in asking.NOBODY and not plan.home_broken and not await asking.anyone(visit):
        found.unreached = True
        return
    found.add("page", "/", home.title or None, home.finding)
    if home.certificate is not None:
        since, until = home.certificate.since, home.certificate.until
        found.add("certificate", "", "", verdict.certificate(since, until, plan.now))
    if plan.domain:
        await _ask_domain(visit, plan, found)
    if why is not None or home.url is None:
        return
    if plan.pick:
        found.picked = [*plan.paths] or _pick(
            await asking.listed(visit, home.url) or asking.links(home)
        )
    await _ask_files(visit, plan, found, "/", home)

    async def one(path: str) -> None:
        opened = await asking.page(visit, f"{plan.address}{path}")
        found.add("page", path, opened.title or None, opened.finding)
        if opened.finding.why is None:
            await _ask_files(visit, plan, found, path, opened)

    paths = found.picked if found.picked is not None else plan.paths
    if plan.how == "again":
        paths = [
            each for each in paths if plan.troubled("page", each) or plan.troubled("files", each)
        ]
    await asyncio.gather(*(one(each) for each in paths))
    if plan.forms:
        await _ask_forms(visit, plan, found, home.url)


async def _ask_files(visit: Visit, plan: _Plan, found: _Found, path: str, opened: Opened) -> None:
    files = asking.files(opened)
    mark = asking.mark(files)
    known = plan.known.get(("files", path))
    due = (
        known is None
        or known.troubled
        or known.mark != mark
        or plan.how == "asked"
        or _due(known.checked_at, FILES_EVERY, plan.now)
    )
    if due and (files or known is not None):
        found.add("files", path, None, await asking.loads(visit, files), mark)


async def _ask_forms(visit: Visit, plan: _Plan, found: _Found, base: httpx.URL) -> None:
    """The site's forms tried, one after another as the site would anyway. One it had
    and doesn't list now is asked about too, since a list can fail as well."""
    listed = await asking.forms(visit, base)
    had = [key for kind, key in plan.known if kind == "form"]
    wanted = listed if listed is not None else [Form(key, "") for key in had]
    if plan.how == "again":
        wanted = [each for each in wanted if plan.troubled("form", each.key)]
    for each in wanted:
        went = await asking.rehearse(visit, base, each.key)
        found.forms.add(each.key)
        if went is not None:
            found.add("form", each.key, each.label or None, went)
    if plan.how != "again":  # said last: every one of them has been tried
        found.has_forms = bool(listed) or (listed is None and bool(had))


async def _ask_domain(visit: Visit, plan: _Plan, found: _Found) -> None:
    host = httpx.URL(plan.address).raw_host.decode("ascii")
    answered = await registry.domain(visit, host)
    found.domain = answered is not None
    if answered is not None:
        name, finding = answered
        if finding.until is not None:
            finding = verdict.domain(finding.until, plan.now)
        found.add("domain", "", asking.plain(name, MAX_LABEL), finding)


async def _keep(sessions: Sessions, site_id: uuid.UUID, plan: _Plan, found: _Found) -> None:
    """What a look found, settled and kept, and people told, in one transaction."""
    now = clock.now()
    async with sessions() as db:
        site = await db.scalar(
            select(Site)
            .where(Site.id == site_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if site is None or site.busy_at != plan.now:
            return  # it took so long that another look has begun: what it found is old
        site.busy_at = None
        if not site.on:  # switched off meanwhile
            await db.commit()
            return
        if found.unreached:
            site.unreached_at = now
            await db.commit()
            return
        site.looked_at, site.unreached_at = now, None
        if site.picked_at is None and found.picked is not None:
            if found.picked != site.paths:
                site.version += 1  # somebody may have its pages open, still none of them
            site.paths, site.picked_at = found.picked, now
        if found.domain is not None:
            site.domain_at = now if found.domain else now - DOMAIN_EVERY + DOMAIN_AGAIN
        if found.has_forms is not None:
            site.forms_at, site.has_forms = now, found.has_forms
        checks = {
            (each.kind, each.key): each
            for each in await db.scalars(
                select(Check)
                .where(Check.site_id == site_id)
                .execution_options(populate_existing=True)
            )
        }
        for kind, key, label, finding, mark in found.things:
            if kind in ("page", "files") and key != "/" and key not in site.paths:
                continue  # taken off the list meanwhile
            check = checks.get((kind, key))
            if check is None:
                check = Check(
                    id=uuid.uuid4(),
                    site_id=site_id,
                    kind=kind,
                    key=key,
                    label="",
                    state="new",
                    worked=False,
                    doubts=0,
                )
                db.add(check)
                checks[kind, key] = check
            if label is not None:
                check.label = label
            if mark is not None:
                check.mark = mark
            await _settled(db, site, check, finding, plan.now, now)
        if found.has_forms is not None:
            await _forget_forms(db, site, checks, found.forms)
        await db.flush()
        # Of what was looked at now: while the home page doesn't open, the rest waits.
        if any(
            (kind, key) in checks and verdict.in_doubt(checks[kind, key])
            for kind, key, *_ in found.things
        ):
            await jobs.enqueue(
                db,
                LOOK,
                {"site": str(site_id), "how": "again"},
                # The one that's running may be another of these.
                key=f"again:{site_id}:{now:%H%M}",
                run_at=now + verdict.AGAIN,
            )
        await _tell(db, site, now)
        await db.commit()


async def _settled(
    db: AsyncSession,
    site: Site,
    check: Check,
    finding: Finding,
    began: datetime,
    now: datetime,
) -> None:
    """One finding believed or not, and the trouble it opens, changes or ends."""
    went = verdict.settle(check, finding, began, now)
    open_ = await db.scalar(
        select(Trouble).where(
            Trouble.site_id == site.id,
            Trouble.kind == check.kind,
            Trouble.key == check.key,
            Trouble.ended_at.is_(None),
        )
    )
    if went == "broke" and open_ is None:
        db.add(
            Trouble(
                id=uuid.uuid4(),
                site_id=site.id,
                kind=check.kind,
                key=check.key,
                says=words.says(check, None) or "",
                why=check.why or "",
                began_at=check.since or now,
                told_over=False,
            )
        )
    elif open_ is not None and went in ("mended", "gone"):
        open_.ended_at = now
        open_.told_over = went == "gone"
    elif open_ is not None and check.why is not None and check.why != open_.why:
        open_.why, open_.says = check.why, words.says(check, None) or open_.says


async def _forget_forms(
    db: AsyncSession, site: Site, checks: dict[tuple[str, str], Check], there: set[str]
) -> None:
    """The forms the site doesn't have any more: its module was switched off."""
    for (kind, key), check in list(checks.items()):
        if kind == "form" and key not in there:
            await _end(db, Trouble.site_id == site.id, Trouble.kind == "form", Trouble.key == key)
            await db.delete(check)
            del checks[kind, key]


# --- telling people ------------------------------------------------------------------------------


def _room(site: Site, now: datetime) -> bool:
    """Whether one more notice about the site may go today, and it counted."""
    if site.told_from is None or now - site.told_from >= timedelta(days=1):
        site.told_from, site.told_times = now, 0
    if site.told_times >= EMAILS:
        return False
    site.told_times += 1
    return True


def _last(site: Site) -> str:
    return "You'll hear when it works again." if site.told_times < EMAILS else LAST


def _joined(each: Iterable[str], most: int = 8) -> str:
    said = list(each)
    more = len(said) - most
    return " ".join(said[:most]) + (f" And {more} more." if more > 0 else "")


async def _tell(db: AsyncSession, site: Site, now: datetime) -> None:
    """One notice of what broke that nobody was told of, and one of what works again.

    What runs out is told twice: when it's near, and when it's very near."""
    troubles = list(
        await db.scalars(
            select(Trouble)
            .where(
                Trouble.site_id == site.id,
                or_(Trouble.ended_at.is_(None), Trouble.told_over.is_(False)),
            )
            .order_by(Trouble.began_at, Trouble.id)
        )
    )
    new = [
        each
        for each in troubles
        if each.ended_at is None
        and (
            each.told_why is None
            or (each.why == "runs_out_soon" and each.told_why != "runs_out_soon")
        )
    ]
    wrong = {(each.kind, each.key) for each in troubles if each.ended_at is None}
    ended = [each for each in troubles if each.ended_at is not None]
    for each in ended:
        each.told_over = each.told_why is None  # nobody heard that it broke
    # One that broke again while this waited for room works again once that's over too.
    over = [each for each in ended if not each.told_over and (each.kind, each.key) not in wrong]
    link = f"{PAGE}/{site.id}"
    if new and _room(site, now):
        for each in new:
            each.told_why = each.why
        heard = {(each.kind, each.key) for each in new}
        for each in ended:
            each.told_over = each.told_over or (each.kind, each.key) in heard
        said = new[0].says.rstrip(".") if len(new) == 1 else f"{len(new)} things are wrong"
        first = new[0]
        await notifications.notify_holders(
            db,
            MANAGE,
            BROKE,
            {
                "headline": asking.plain(f"{site.name}: {said}", MAX_HEADLINE),
                "address": site.address,
                "what": _joined(each.says for each in new),
                "fix": words.fix(first.kind, first.why) or "",
                "last": _last(site),
            },
            link=link,
        )
    if over and _room(site, now):
        for each in over:
            each.told_over = True
        still = bool(wrong)
        one = len(over) == 1
        what = (
            f"It said: {over[0].says} It lasted "
            f"{words.lasted(over[0].began_at, over[0].ended_at or now)}."
            if one
            else "It said: " + _joined(each.says for each in over)
        )
        await notifications.notify_holders(
            db,
            MANAGE,
            MENDED,
            {
                "headline": f"{site.name}: "
                + ("it works again" if one else f"{len(over)} things work again"),
                "address": site.address,
                "what": what,
                "rest": (
                    "Something else on it is still wrong."
                    if still
                    else (
                        "Nothing else is wrong."
                        if site.told_times < EMAILS
                        else f"Nothing else is wrong. {LAST}"
                    )
                ),
            },
            link=link,
        )


# --- the round -----------------------------------------------------------------------------------


async def round_(sessions: Sessions) -> None:
    """Every site that's on looked at, `AT_ONCE` at a time. One that breaks the look
    itself doesn't stop the others."""
    async with sessions() as db:
        await db.execute(delete(Trouble).where(Trouble.ended_at < clock.now() - KEPT))
        sites = list(await db.scalars(select(Site.id).where(Site.on.is_(True)).order_by(Site.id)))
        await db.commit()
    slots = asyncio.Semaphore(AT_ONCE)

    async def one(site_id: uuid.UUID) -> None:
        async with slots:
            try:
                await look(sessions, site_id)
            except Exception:
                log.exception("A look at a site failed here, not on the site.")

    await asyncio.gather(*(one(each) for each in sites))


async def look_when_free(sessions: Sessions, site_id: uuid.UUID, how: How) -> None:
    """A look asked for, once the one going on has ended. One that takes longer than
    this waits has the look asked for again, a minute later."""
    for _ in range(WAITS):
        async with sessions() as db:
            busy = await db.scalar(
                select(Site.id).where(
                    Site.id == site_id, Site.busy_at > clock.now() - STALE, Site.on.is_(True)
                )
            )
        if busy is None:
            await look(sessions, site_id, how)
            return
        await asyncio.sleep(1)
    at = clock.now() + timedelta(minutes=1)
    async with sessions() as db:
        await jobs.enqueue(
            db,
            LOOK,
            {"site": str(site_id), "how": how},
            key=f"{how}:{site_id}:{at:%H%M}",  # this one is still running
            run_at=at,
        )
        await db.commit()


# --- what the page reads -------------------------------------------------------------------------

_RANK: Final = {"broken": 0, "soon": 1, "unsure": 2, "new": 3, "good": 4, "nothing": 5}
_KINDS: Final = {"page": 0, "files": 1, "form": 2, "certificate": 3, "domain": 4}


def _order(check: Check) -> tuple[int, int, str]:
    """Home page first, then each page with its files, the forms, the certificate, the domain."""
    place = 0 if check.kind in ("page", "files") else _KINDS[check.kind]
    return place, 0 if check.key in ("/", "") else 1, f"{check.key}\0{_KINDS[check.kind]}"


def _iso(at: datetime | None) -> str | None:
    return None if at is None else at.isoformat()


def _looking(site: Site, now: datetime) -> bool:
    if site.busy_at is not None and site.busy_at > now - STALE:
        return True
    asked = site.asked_at
    ended = max((at for at in (site.looked_at, site.unreached_at) if at is not None), default=None)
    return asked is not None and asked > now - STALE and (ended is None or ended < asked)


def _rank(check: Check) -> int:
    """A page nobody can tell about isn't the site's trouble. Its home page is."""
    if check.state == "unsure" and (check.kind, check.key) != ("page", "/"):
        return _RANK["good"]
    return _RANK[check.state]


def _view(site: Site, checks: Sequence[Check], now: datetime) -> dict[str, Any]:
    worst = min(checks, key=lambda each: (_rank(each), *_order(each)), default=None)
    wrong = [each for each in checks if each.state in ("broken", "soon")]
    state = "off" if not site.on else worst.state if worst else "new"
    if state == "nothing" or (worst is not None and _rank(worst) == _RANK["good"] and site.on):
        state = "good"
    since = site.looked_at or site.created_at
    return {
        "id": str(site.id),
        "name": site.name,
        "address": site.address,
        "on": site.on,
        "state": state,
        "says": (
            words.says(worst, now)
            if site.on and worst is not None and state in ("broken", "soon", "unsure")
            else None
        ),
        "wrong": len(wrong) if site.on else 0,
        "things": len(checks),
        "looked_at": _iso(site.looked_at),
        "looking": site.on and _looking(site, now),
        "late": site.on and since < now - LATE and site.unreached_at is None,
        "unreached": site.on and site.unreached_at is not None,
        "own": _is_own(site.address),
    }


async def sites(db: AsyncSession) -> dict[str, Any]:
    """Every site, the ones in trouble first."""
    now = clock.now()
    rows = list(await db.scalars(select(Site)))
    checks: dict[uuid.UUID, list[Check]] = {each.id: [] for each in rows}
    for check in await db.scalars(select(Check)):
        if check.site_id in checks:
            checks[check.site_id].append(check)
    found = [_view(each, checks[each.id], now) for each in rows]
    rank = {**_RANK, "off": 6}
    found.sort(key=lambda each: (rank[each["state"]], each["name"].lower(), each["id"]))
    return {"items": found, "most": MAX_SITES}


def _thing(check: Check, now: datetime) -> dict[str, Any]:
    return {
        "id": str(check.id),
        "kind": check.kind,
        "key": check.key,
        "name": words.name(check),
        "title": check.label if check.kind == "page" else "",
        "state": check.state,
        "says": words.says(check, now),
        "fix": words.fix(check.kind, check.why),
        "since": _iso(check.since),
        "checked_at": _iso(check.checked_at),
        "took_ms": check.took_ms if check.state == "good" else None,
        "until": _iso(check.until),
        "again": verdict.in_doubt(check),
    }


async def _up(db: AsyncSession, site: Site, now: datetime) -> float | None:
    """How much of the last 30 days, or since it's been watched, its home page opened."""
    first = await db.scalar(
        select(Check.id).where(Check.site_id == site.id, Check.kind == "page", Check.key == "/")
    )
    start = max(site.created_at, now - UP_OVER)
    whole = (now - start).total_seconds()
    if first is None or whole < 3600:
        return None
    down = 0.0
    for began, ended in await db.execute(
        select(Trouble.began_at, Trouble.ended_at).where(
            Trouble.site_id == site.id,
            Trouble.kind == "page",
            Trouble.key == "/",
            or_(Trouble.ended_at.is_(None), Trouble.ended_at > start),
        )
    ):
        down += ((ended or now) - max(began, start)).total_seconds()
    return round(max(0.0, 100.0 * (1 - down / whole)), 2)


async def one(db: AsyncSession, site_id: uuid.UUID) -> dict[str, Any]:
    now = clock.now()
    site = await _site(db, site_id)
    checks = sorted(await db.scalars(select(Check).where(Check.site_id == site_id)), key=_order)
    troubles = await db.scalars(
        select(Trouble)
        .where(Trouble.site_id == site_id)
        .order_by(Trouble.ended_at.is_not(None), Trouble.began_at.desc(), Trouble.id)
        .limit(TROUBLES_SHOWN)
    )
    return {
        **_view(site, checks, now),
        "version": site.version,
        "paths": site.paths,
        "most_paths": MAX_PAGES,
        "checks": [_thing(each, now) for each in checks],
        "troubles": [
            {
                "id": str(each.id),
                "says": each.says,
                "began_at": each.began_at.isoformat(),
                "ended_at": _iso(each.ended_at),
                "lasted": words.lasted(each.began_at, each.ended_at or now),
            }
            for each in troubles
        ],
        "up": await _up(db, site, now),
        "up_since": max(site.created_at, now - UP_OVER).isoformat(),
        "has_forms": site.has_forms,
    }


# --- the Dashboard -------------------------------------------------------------------------------


async def items(db: AsyncSession) -> list[attention.Item]:
    found = (await sites(db))["items"]
    shown = []
    for state, tone in (("broken", "danger"), ("soon", "warning")):
        those = [each for each in found if each["state"] == state]
        if not those:
            continue
        first, one_ = those[0], len(those) == 1
        shown.append(
            attention.Item(
                key=f"site-watch.{state}",
                tone=cast(Any, tone),
                what=(
                    f"{first['name']}: {first['says']}"
                    if one_
                    else f"{len(those)} sites need looking at"
                ),
                why=(
                    "Visitors run into it."
                    if state == "broken"
                    else "It works until then, and not after."
                ),
                label="Look at it" if one_ else "Look at them",
                to=f"{PAGE}/{first['id']}" if one_ else PAGE,
                permission=MANAGE,
            )
        )
    return shown


async def _watches(db: AsyncSession) -> bool:
    return await db.scalar(select(Site.id).limit(1)) is not None


WATCH_ONE: Final = setup.Step(
    key="site-watch.site",
    title="Watch a site",
    why="You hear that it broke before a customer tells you.",
    link=PAGE,
    permission=MANAGE,
    done=_watches,
)
