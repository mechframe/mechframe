"""review-requests' work (`dev plans/contracts/review-requests.md` §3 and §5),
shared by its routes, its job, its hooks and `public.ask`.

**The switch** (`switch`) starts off, and nothing in `sending.py` moves while it
is. It can't be switched on until there's a place to write a review, a postal
address and mail that goes out (`missing`).

**A day that passed while nothing could go** makes a request `held`: only a
person sends it then, with Ask now or Ask them all. Switching on holds them,
the job holds what's more than `LATE` late, and a restore holds everyone.

**The don't-ask list** (`Stopped`) is read when someone is added and again as
their email is queued. It keeps an address and why, after the requests go.

**Once an address in `BETWEEN`:** someone asked is not added again before then,
whoever adds them, and an address has one request still to go at most (a
partial unique index, so two adding at once make one). `sending.py` looks again
as it sends, for one added at the very moment another was asked.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import sqlalchemy as sa
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, attention, audit, clock, email, server_copy
from kernel import settings as module_settings
from review_requests import render
from review_requests.models import ASKED, REMOVED, TO_ASK, ReviewRequest, Stopped
from review_requests.schemas import (
    Missing,
    NewReviewRequest,
    ReviewRequestChange,
    Settings,
    Tab,
    Why,
)

MODULE = "review-requests"
MANAGE = "review-requests.request.manage"
SWITCH = "review-requests.sending.switch"
TYPE = "review-requests.request"
PAGE = "/admin/review-requests"
SETTINGS_PAGE = "/admin/settings"
PER_PAGE = 50
STAFF = "staff"

#: Nobody is asked twice within this.
BETWEEN = timedelta(days=180)
#: A request this many days past its own isn't sent by itself any more.
LATE = 3
#: How long ago the work may have been.
OLDEST_WORK = timedelta(days=366)
#: How long a request is kept, once it's asked, or once its day has passed without.
KEEP = timedelta(days=730)

#: Why an email didn't arrive, in words: `kernel.email.REASONS`, and a bounce.
PROBLEMS = {
    "no_such_address": "That address doesn't exist.",
    "address_refused": "Their mail server refused the address.",
    "bad_address": "That isn't an address mail can go to.",
    "bounced": "It bounced back.",
}
PROBLEM = "It couldn't be sent."
#: The reasons that mean the address will never work.
DEAD = frozenset({"no_such_address", "bad_address"})


async def current(db: AsyncSession) -> Settings:
    return cast(Settings, await module_settings.for_module(db, MODULE))


def normal(address: str) -> str:
    return address.strip().lower()


def today() -> date:
    return clock.now().astimezone(UTC).date()


def _invalid(field: str, message: str) -> Problem:
    return Problem(
        "kernel.invalid_request",
        422,
        "Some of what was sent isn't valid.",
        errors={field: [message]},
    )


# --- the switch ------------------------------------------------------------------------------


def missing(cfg: Settings) -> list[Missing]:
    """What stands between this site and sending, whatever the switch says."""
    found: list[Missing] = []
    if not render.places(cfg):
        found.append("link")
    if not cfg.postal_address:
        found.append("postal_address")
    if not email.sends():
        found.append("mail")
    return found


_MISSING_WORDS: dict[Missing, str] = {
    "link": "a link to where a review is written",
    "postal_address": "a postal address",
    "mail": "mail that goes out",
}


def not_ready(needs: list[Missing]) -> Problem:
    words = [_MISSING_WORDS[each] for each in needs]
    said = words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"
    return Problem(
        "review-requests.not_ready",
        409,
        f"Review requests can't go out yet. They need {said}.",
        extra={"missing": needs},
    )


async def switch(db: AsyncSession, on: bool, *, by: uuid.UUID) -> None:
    """Sending, on or off. Switching on holds every request whose day has
    passed, so nobody hears from the site today about something months old."""
    form = await module_settings.form(db, MODULE)
    cfg = await current(db)
    if cfg.on == on:
        return
    if on:
        needs = missing(cfg)
        if needs:
            raise not_ready(needs)
        await hold(db, before=today())
    await module_settings.save(
        db, MODULE, {"on": on}, version=form["version"], by=by, via="switch", commit=False
    )
    audit.record(db, f"review-requests.sending.{'started' if on else 'stopped'}", actor=by)


async def hold(db: AsyncSession, *, before: date) -> int:
    """Holds the waiting requests due before `before`, and drops the reminders
    that were: how many requests were held."""
    now = clock.now()
    held = cast(
        CursorResult[Any],
        await db.execute(
            update(ReviewRequest)
            .where(ReviewRequest.state == "waiting", ReviewRequest.due_on < before)
            .values(state="held", version=ReviewRequest.version + 1, updated_at=now)
        ),
    )
    await db.execute(
        update(ReviewRequest)
        .where(ReviewRequest.remind_on < before, ReviewRequest.reminded_at.is_(None))
        .values(remind_on=None)
    )
    return int(held.rowcount or 0)


def never_went(row: ReviewRequest, *, reminder: bool) -> None:
    """The switch went off while an email waited in the mail queue, so it was never
    sent: its request is held, for a person to decide. A reminder is let go, as
    `hold` lets go of the ones whose day passed. One reminded meanwhile stays asked:
    they've heard from the site, so nobody asks them again within `BETWEEN`. The row
    is locked by the caller."""
    if reminder:
        row.reminded_at = None
    elif row.reminded_at is not None:
        return
    elif row.state == "asked":
        row.state, row.asked_at, row.remind_on, row.problem = "held", None, None, None
    row.version += 1
    row.updated_at = clock.now()


# --- who may be asked ------------------------------------------------------------------------


async def is_stopped(db: AsyncSession, address: str) -> bool:
    found = await db.scalar(select(Stopped.id).where(Stopped.email_normal == normal(address)))
    return found is not None


async def _refusal(
    db: AsyncSession, address: str, *, besides: uuid.UUID | None = None
) -> str | None:
    """Why this address can't be asked now, for staff to read, or None."""
    row = await db.scalar(select(Stopped).where(Stopped.email_normal == normal(address)))
    if row is not None:
        return {
            "asked": "They asked not to get these emails.",
            "complained": "They marked one of these emails as spam.",
            "bounced": "Mail to this address bounces.",
            "staff": "They're on the don't-ask list.",
        }[row.why]
    theirs = [ReviewRequest.email_normal == normal(address)]
    if besides is not None:
        theirs.append(ReviewRequest.id != besides)
    waiting = await db.scalar(
        select(ReviewRequest.name).where(*theirs, ReviewRequest.state.in_(TO_ASK))
    )
    if waiting is not None:
        return "They're already in the list to ask."
    return await asked_lately(db, address)


async def asked_lately(db: AsyncSession, address: str) -> str | None:
    """That this address was asked within `BETWEEN`, for staff to read, or None."""
    last = await db.scalar(
        select(func.max(ReviewRequest.asked_at)).where(
            ReviewRequest.email_normal == normal(address)
        )
    )
    if last is None or last <= clock.now() - BETWEEN:
        return None
    return (
        f"They were asked on {render.us_day(last.astimezone(UTC).date())}. "
        f"Nobody is asked twice within {BETWEEN.days} days."
    )


def _worked(day: date) -> date:
    # A day ahead of UTC's: it's tomorrow already somewhere the owner may be.
    if day > today() + timedelta(days=1):
        raise _invalid("done_on", "That day hasn't come yet.")
    if day < today() - OLDEST_WORK:
        raise _invalid("done_on", "That's more than a year ago. They may not remember it.")
    return day


def _due(cfg: Settings, done_on: date) -> date:
    """`wait_days` after the work, and never the day it's added, so a mistake
    in an address can be put right first."""
    return max(done_on + timedelta(days=cfg.wait_days), today() + timedelta(days=1))


async def _insert(db: AsyncSession, values: Mapping[str, Any]) -> uuid.UUID | None:
    """The new row's id, or None where one like it was added at the same moment."""
    now = clock.now()
    made: uuid.UUID | None = await db.scalar(
        insert(ReviewRequest)
        .values(id=uuid.uuid4(), state="waiting", created_at=now, updated_at=now, **values)
        .on_conflict_do_nothing()
        .returning(ReviewRequest.id)
    )
    return made


async def add(db: AsyncSession, body: NewReviewRequest, *, by: uuid.UUID) -> ReviewRequest:
    done_on = _worked(body.done_on)
    refusal = await _refusal(db, body.email)
    if refusal is not None:
        raise _invalid("email", refusal)
    made = await _insert(
        db,
        {
            "name": body.name,
            "email": body.email,
            "email_normal": normal(body.email),
            "about": body.about,
            "done_on": done_on,
            "due_on": _due(await current(db), done_on),
            "source": STAFF,
            "created_by": by,
        },
    )
    if made is None:
        raise _invalid("email", "They're already in the list to ask.")
    audit.record(db, "review-requests.request.added", actor=by, target=(TYPE, str(made)))
    return await get(db, made)


async def add_for(db: AsyncSession, *, source: str, key: str, body: NewReviewRequest) -> bool:
    """Another module's: False, and nothing changed, for someone who can't be
    asked or a `key` it gave before."""
    if (
        body.done_on > today() + timedelta(days=1)
        or body.done_on < today() - OLDEST_WORK
        or await _refusal(db, body.email) is not None
    ):
        return False
    made = await _insert(
        db,
        {
            "name": body.name,
            "email": body.email,
            "email_normal": normal(body.email),
            "about": body.about,
            "done_on": body.done_on,
            "due_on": _due(await current(db), body.done_on),
            "source": source,
            "key": key,
        },
    )
    return made is not None


# --- reading ---------------------------------------------------------------------------------


async def get(db: AsyncSession, request_id: uuid.UUID, *, lock: bool = False) -> ReviewRequest:
    query = select(ReviewRequest).where(
        ReviewRequest.id == request_id, ReviewRequest.state != REMOVED
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await db.scalar(query)
    if row is None:
        raise Problem("review-requests.not_found", 404, "That request isn't here any more.")
    return row


def _iso(at: datetime | None) -> str | None:
    return None if at is None else at.isoformat()


def item(row: ReviewRequest) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "version": row.version,
        "name": row.name,
        "email": row.email,
        "about": row.about,
        "done_on": row.done_on.isoformat(),
        "state": row.state,
        "due_on": row.due_on.isoformat(),
        "asked_at": _iso(row.asked_at),
        "remind_on": None if row.remind_on is None else row.remind_on.isoformat(),
        "reminded_at": _iso(row.reminded_at),
        "problem": None if row.problem is None else PROBLEMS.get(row.problem, PROBLEM),
        "from_module": None if row.source == STAFF else row.source,
    }


def _cursor(value: str, what: str) -> tuple[str, uuid.UUID]:
    first, dot, rest = value.rpartition(".")
    try:
        if not dot:
            raise ValueError
        return first, uuid.UUID(hex=rest)
    except ValueError:
        raise _invalid("cursor", f"Not a page of the {what}.") from None


def _moment(value: str, what: str) -> datetime:
    try:
        return datetime.fromtimestamp(int(value) / 1_000_000, UTC)
    except (ValueError, OverflowError, OSError):
        raise _invalid("cursor", f"Not a page of the {what}.") from None


def _micros(at: datetime) -> int:
    return (at - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)


async def listed(
    db: AsyncSession, tab: Tab, *, cursor: str | None, limit: int = PER_PAGE
) -> dict[str, Any]:
    """To ask, the next to go first, or Asked, the newest first."""
    what = "requests"
    if tab == "to-ask":
        query = select(ReviewRequest).where(ReviewRequest.state.in_(TO_ASK))
        order = (ReviewRequest.due_on, ReviewRequest.id)
        if cursor is not None:
            first, row_id = _cursor(cursor, what)
            try:
                due = date.fromisoformat(first)
            except ValueError:
                raise _invalid("cursor", f"Not a page of the {what}.") from None
            query = query.where(sa.tuple_(*order) > (due, row_id))
        query = query.order_by(*order)
    else:
        query = select(ReviewRequest).where(ReviewRequest.state.in_(ASKED))
        newest = (ReviewRequest.asked_at, ReviewRequest.id)
        if cursor is not None:
            first, row_id = _cursor(cursor, what)
            query = query.where(sa.tuple_(*newest) < (_moment(first, what), row_id))
        query = query.order_by(*(each.desc() for each in newest))
    rows = list(await db.scalars(query.limit(limit + 1)))
    after = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        at = last.due_on.isoformat() if last.asked_at is None else str(_micros(last.asked_at))
        after = f"{at}.{last.id.hex}"
    return {"items": [item(row) for row in rows], "next_cursor": after}


async def counts(db: AsyncSession) -> dict[str, int]:
    row = (
        await db.execute(
            select(
                *(
                    func.count().filter(ReviewRequest.state == state).label(state)
                    for state in ("waiting", "held", "asked", "reviewed")
                ),
                func.count()
                .filter(ReviewRequest.state == "waiting", ReviewRequest.due_on < today())
                .label("passed"),
            )
        )
    ).one()
    stopped = await db.scalar(select(func.count()).select_from(Stopped))
    return {
        **{key: int(value) for key, value in row._mapping.items()},
        "stopped": int(stopped or 0),
    }


async def overview(db: AsyncSession) -> dict[str, Any]:
    cfg = await current(db)
    site = await server_copy.identity(db)
    mail = render.parts(
        cfg, site_name=site.name, name="Sam", about="Kitchen repaint", done_on=today()
    )
    return {
        "on": cfg.on,
        "missing": missing(cfg),
        "counts": await counts(db),
        "wait_days": cfg.wait_days,
        "remind": cfg.remind,
        "remind_days": cfg.remind_days,
        "email": {
            "subject": mail.subject,
            "paragraphs": list(mail.paragraphs),
            "about": mail.about,
            "places": [{"name": each.name, "url": each.url} for each in mail.places],
            "footer": [each for each in mail.footer if each],
        },
    }


# --- changing --------------------------------------------------------------------------------


def _still_to_ask(row: ReviewRequest) -> None:
    if row.state not in TO_ASK:
        raise Problem(
            "review-requests.already_asked", 409, "They've been asked already. Reload the page."
        )


async def change(
    db: AsyncSession, request_id: uuid.UUID, body: ReviewRequestChange, *, by: uuid.UUID
) -> ReviewRequest:
    row = await get(db, request_id, lock=True)
    _still_to_ask(row)
    if body.version != row.version:
        raise Problem(
            "review-requests.changed",
            409,
            "Someone else changed this since you opened it. Reload the page to see it as it is.",
        )
    sent = body.model_dump(exclude_unset=True, exclude={"version"})
    values = {key: value for key, value in sent.items() if value is not None}
    if "email" in values:
        refusal = await _refusal(db, values["email"], besides=row.id)
        if refusal is not None:
            raise _invalid("email", refusal)
        values["email_normal"] = normal(values["email"])
    if "done_on" in values and values["done_on"] != row.done_on:
        _worked(values["done_on"])
        values["due_on"] = _due(await current(db), values["done_on"])
        # Another day is another chance to go by itself.
        values["state"] = "waiting"
    changed = sorted(key for key, value in values.items() if getattr(row, key) != value)
    if not changed:
        return row
    for key in changed:
        setattr(row, key, values[key])
    row.version += 1
    row.updated_at = clock.now()
    try:
        await db.flush()
    except sa.exc.IntegrityError:
        raise _invalid("email", "They're already in the list to ask.") from None
    audit.record(
        db,
        "review-requests.request.changed",
        actor=by,
        target=(TYPE, str(row.id)),
        details={"changed": changed},
    )
    return row


async def remove(db: AsyncSession, request_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """One still to go is dropped. One asked has the person's name and the work
    forgotten and their address put on the don't-ask list. Its row stays, bare,
    for the Stop link in the email they have, and so that taking the address off
    the list again doesn't have them asked twice within `BETWEEN`."""
    row = await get(db, request_id, lock=True)
    if row.asked_at is None:
        await db.delete(row)
    else:
        await stop(db, row.email_normal, "staff")
        row.state = REMOVED
        row.name = row.about = ""
        row.done_on = row.asked_at.astimezone(UTC).date()
        row.remind_on = None
        row.updated_at = clock.now()
    audit.record(db, "review-requests.request.removed", actor=by, target=(TYPE, str(row.id)))


async def reviewed(
    db: AsyncSession, request_id: uuid.UUID, seen: bool, *, by: uuid.UUID
) -> ReviewRequest:
    """Staff saw their review, or marked it by mistake. A reviewed one gets no reminder."""
    row = await get(db, request_id, lock=True)
    if row.state not in ("asked", "reviewed"):
        raise Problem("review-requests.not_asked", 409, "Only someone who was asked can be marked.")
    wanted = "reviewed" if seen else "asked"
    if row.state != wanted:
        row.state = wanted
        row.remind_on = None
        row.version += 1
        row.updated_at = clock.now()
        audit.record(
            db,
            "review-requests.request.marked",
            actor=by,
            target=(TYPE, str(row.id)),
            details={"reviewed": seen},
        )
    return row


# --- the don't-ask list ----------------------------------------------------------------------


async def stop(db: AsyncSession, address: str, why: Why) -> None:
    """Puts the address on the list for good and ends every request of theirs.
    What a person did themselves replaces what staff wrote."""
    now = clock.now()
    statement = insert(Stopped).values(
        id=uuid.uuid4(), email_normal=normal(address), why=why, since=now
    )
    if why == "staff":
        statement = statement.on_conflict_do_nothing(index_elements=[Stopped.email_normal])
    else:
        statement = statement.on_conflict_do_update(
            index_elements=[Stopped.email_normal],
            set_={"why": why},
            where=Stopped.why == "staff",
        )
    await db.execute(statement)
    theirs = ReviewRequest.email_normal == normal(address)
    # One never asked has nothing to remember, and its address is on the list now.
    await db.execute(delete(ReviewRequest).where(theirs, ReviewRequest.state.in_(TO_ASK)))
    await db.execute(
        update(ReviewRequest)
        .where(theirs, ReviewRequest.state == "asked")
        .values(state="stopped", remind_on=None, version=ReviewRequest.version + 1, updated_at=now)
    )


async def by_token(db: AsyncSession, token: str) -> ReviewRequest:
    request_id = render.read_token(token)
    row = None if request_id is None else await db.get(ReviewRequest, request_id)
    if row is None:
        raise Problem(
            "review-requests.unknown_link", 404, "This link isn't one the site knows any more."
        )
    return row


def _hint(address: str) -> str:
    """r…@example.com: whoever holds the link can read this."""
    local, _, domain = address.partition("@")
    return f"{local[:1]}…@{domain}"


async def looked_up(db: AsyncSession, token: str) -> dict[str, Any]:
    """What a Stop link would stop, changing nothing: mail scanners open links."""
    row = await by_token(db, token)
    # Staff's own entry isn't the person's word yet: staff can take it off again.
    theirs = await db.scalar(
        select(Stopped.id).where(Stopped.email_normal == row.email_normal, Stopped.why != "staff")
    )
    return {"email_hint": _hint(row.email), "stopped": theirs is not None}


async def stopped_by_link(db: AsyncSession, token: str) -> dict[str, Any]:
    row = await by_token(db, token)
    hint = _hint(row.email)
    await stop(db, row.email_normal, "asked")
    return {"email_hint": hint, "stopped": True}


async def stopped_page(
    db: AsyncSession, *, cursor: str | None, limit: int = PER_PAGE
) -> dict[str, Any]:
    order = (Stopped.since, Stopped.id)
    query = select(Stopped)
    if cursor is not None:
        first, row_id = _cursor(cursor, "list")
        query = query.where(sa.tuple_(*order) < (_moment(first, "list"), row_id))
    query = query.order_by(*(each.desc() for each in order)).limit(limit + 1)
    rows = list(await db.scalars(query))
    after = None
    if len(rows) > limit:
        rows = rows[:limit]
        after = f"{_micros(rows[-1].since)}.{rows[-1].id.hex}"
    return {"items": [stopped_item(row) for row in rows], "next_cursor": after}


def stopped_item(row: Stopped) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "email": row.email_normal,
        "why": row.why,
        "since": row.since.isoformat(),
    }


async def stop_by_hand(db: AsyncSession, address: str, *, by: uuid.UUID) -> Stopped:
    await stop(db, address, "staff")
    row = (
        await db.execute(select(Stopped).where(Stopped.email_normal == normal(address)))
    ).scalar_one()
    audit.record(db, "review-requests.address.stopped", actor=by)
    return row


async def let_back(db: AsyncSession, stopped_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """Takes off the list one that staff put there. A person's own word stays."""
    row = await db.get(Stopped, stopped_id, with_for_update=True)
    if row is None:
        raise Problem("review-requests.not_found", 404, "That address isn't on the list any more.")
    if row.why != "staff":
        raise Problem(
            "review-requests.not_yours",
            409,
            "Staff didn't put this address here, so staff can't take it off.",
        )
    await db.delete(row)
    audit.record(db, "review-requests.address.allowed", actor=by)


# --- the dashboard ---------------------------------------------------------------------------


async def items(db: AsyncSession) -> list[attention.Item]:
    """While it's on: customers held for staff, and what stops it from sending."""
    cfg = await current(db)
    if not cfg.on:
        return []
    found = []
    needs = missing(cfg)
    if needs:
        found.append(
            attention.Item(
                key="review-requests.stuck",
                tone="warning",
                what="Review requests can't go out",
                why=f"They're switched on, and they need {_MISSING_WORDS[needs[0]]}.",
                label="Look at it",
                to=PAGE,
                permission=MANAGE,
            )
        )
    held = await db.scalar(
        select(func.count()).select_from(ReviewRequest).where(ReviewRequest.state == "held")
    )
    if held:
        found.append(held_words(int(held)))
    return found


def held_words(count: int) -> attention.Item:
    one = count == 1
    return attention.Item(
        key="review-requests.held",
        tone="info",
        what=f"{'1 customer is' if one else f'{count} customers are'} waiting for you to ask",
        why=(
            "Their day passed while review requests couldn't go out, so nothing was sent by itself."
        ),
        label="See who",
        to=PAGE,
        permission=MANAGE,
    )


# --- the nightly prune -----------------------------------------------------------------------


async def prune(db: AsyncSession) -> int:
    """Lets go of the requests asked, or due and never asked, longer ago than `KEEP`."""
    before = clock.now() - KEEP
    old = or_(
        ReviewRequest.asked_at < before,
        and_(ReviewRequest.asked_at.is_(None), ReviewRequest.due_on < before.date()),
    )
    gone = cast(CursorResult[Any], await db.execute(delete(ReviewRequest).where(old)))
    return int(gone.rowcount or 0)


async def forget(db: AsyncSession, address: str) -> None:
    """Every request of theirs, gone; their address stays on the don't-ask list."""
    await stop(db, address, "asked")
    await db.execute(delete(ReviewRequest).where(ReviewRequest.email_normal == normal(address)))


async def theirs(db: AsyncSession, address: str) -> list[ReviewRequest]:
    return list(
        await db.scalars(
            select(ReviewRequest)
            .where(ReviewRequest.email_normal == normal(address))
            .order_by(ReviewRequest.created_at)
        )
    )
