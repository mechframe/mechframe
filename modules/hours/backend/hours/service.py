"""What staff say of when the place is open, kept and read (`dev plans/contracts/hours.md`).

The week, the time zone and the place are settings, so two people who change different
parts of them at once both keep their change. The days that aren't like the week are
rows, each with a version of its own. `when` works out the rest.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any, Final, cast
from urllib.parse import quote

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hours import holidays, say, when
from hours.models import Day
from hours.schemas import DaySave, HoursSave, Place, Settings, hours_of, wrong_with, zone_of
from hours.when import DAYS, Calendar, Hours, Kind, Special
from kernel import Problem, attention, audit, clock, server_copy, setup
from kernel import settings as kernel_settings

MODULE: Final = "hours"
MANAGE: Final = "hours.hours.manage"
PATH: Final = "/hours"
PAGE: Final = "/admin/hours"

#: The most days kept, and how long one that's over is.
MAX_DAYS: Final = 200
KEPT: Final = timedelta(days=90)
#: How far ahead the page looks, and how many days it says.
COMING: Final = timedelta(days=365)
SHOWN: Final = 12
#: A description's most characters, as search results show them.
MAX_DESCRIPTION: Final = 160
#: How far ahead a holiday is asked about, on Hours and on the Dashboard.
ASKED: Final = timedelta(days=90)
SOON: Final = timedelta(days=14)


async def settings(db: AsyncSession) -> Settings:
    return cast(Settings, await kernel_settings.for_module(db, MODULE))


# --- what's kept, as a calendar -----------------------------------------------------------------


def _special(row: Day) -> Special:
    return Special(
        row.first_on,
        row.last_on,
        cast(Kind, row.kind),
        when.read([(opens, closes) for opens, closes in row.hours]),
        row.name,
        row.note,
        row.switch,
    )


async def _rows(db: AsyncSession, since: date) -> Sequence[Day]:
    found = await db.scalars(
        select(Day).where(Day.last_on >= since).order_by(Day.first_on, Day.last_on, Day.id)
    )
    return found.all()


def _calendar(kept: Settings, rows: Sequence[Day]) -> Calendar | None:
    zone = zone_of(kept.zone) if kept.zone else None
    if zone is None or not kept.week:
        return None
    return Calendar(
        zone, tuple(hours_of(day) for day in kept.week), tuple(_special(row) for row in rows)
    )


def _today(kept: Settings) -> date | None:
    zone = zone_of(kept.zone) if kept.zone else None
    return None if zone is None else clock.now().astimezone(zone).date()


async def calendar(db: AsyncSession) -> Calendar | None:
    """The place's week and days, or None until somebody has said."""
    kept = await settings(db)
    today = _today(kept)
    if today is None:
        return None
    # Yesterday's hours may still be going.
    return _calendar(kept, await _rows(db, today - timedelta(days=1)))


# --- the answers --------------------------------------------------------------------------------


def _times(day: Hours) -> list[dict[str, str]]:
    return [{"opens": when.clock(each.opens), "closes": when.clock(each.closes)} for each in day]


def _place(place: Place, site: str) -> dict[str, Any]:
    name = place.name or site
    town = " ".join(each for each in (place.region, place.postal_code) if each)
    lines = [each for each in (place.street, ", ".join(x for x in (place.city, town) if x)) if each]
    dialed = "".join(each for each in place.phone if each.isdigit() and each.isascii())
    plus = "+" if place.phone.startswith("+") else ""
    where = ", ".join([name, *lines]) if name else ", ".join(lines)
    return {
        "name": name,
        "lines": lines,
        "phone": place.phone,
        "phone_link": f"tel:{plus}{dialed}" if dialed else None,
        "directions": (
            f"https://www.google.com/maps/dir/?api=1&destination={quote(where, safe='')}"
            if place.street
            else None
        ),
    }


def _description(name: str, summary: str) -> str:
    said = f"When {name} is open" if name else "When we're open"
    whole = f"{said}: {summary}."
    return whole if len(whole) <= MAX_DESCRIPTION else f"{said}, and the days that are different."


def _shown(kept: Settings, found: Calendar | None, site: str) -> dict[str, Any]:
    if found is None:
        return {
            "set": False,
            "zone": "",
            "summary": "",
            "description": "",
            "now": None,
            "week": [],
            "days": [],
            "place": None,
        }
    at = clock.now()
    today = found.today(at)
    now, special = found.now(at), found.special(today)
    coming = [
        each
        for each in found.specials
        if not each.switch and each.last >= today and each.first <= today + COMING
    ]
    summary = say.week(found.week)
    return {
        "set": True,
        "zone": kept.zone,
        "summary": summary,
        "description": _description(kept.place.name or site, summary),
        "now": {
            "open": now.open,
            "words": say.now(found, now, today),
            "note": special.note if special else "",
            "changes_at": now.changes.isoformat() if now.changes else None,
        },
        "week": [
            {
                "day": name,
                "words": say.hours(found.week[number]),
                "hours": _times(found.week[number]),
                "today": number == today.weekday(),
            }
            for number, name in enumerate(DAYS)
        ],
        "days": [
            {
                "first": each.first.isoformat(),
                "last": each.last.isoformat(),
                "when": say.dates(each.first, each.last, today),
                "name": each.name,
                "words": say.special(each),
                "note": each.note,
            }
            for each in coming[:SHOWN]
        ],
        "place": _place(kept.place, site),
    }


async def shown(db: AsyncSession) -> dict[str, Any]:
    """What everybody sees."""
    site = await server_copy.identity(db)
    return _shown(await settings(db), await calendar(db), site.name)


def _asked(found: Calendar, today: date, ahead: timedelta) -> list[tuple[date, str]]:
    """The US holidays from today that nobody has answered, on days it would be open."""
    return [
        (on, name)
        for on, name in holidays.between(today, today + ahead)
        if found.usual(on) and all(each.switch or not each.has(on) for each in found.specials)
    ]


async def view(db: AsyncSession) -> dict[str, Any]:
    """The admin page's."""
    form = await kernel_settings.form(db, MODULE)
    kept = await settings(db)
    today = _today(kept)
    rows = await _rows(db, today - timedelta(days=1)) if today else []
    found = _calendar(kept, rows)
    site = await server_copy.identity(db)
    switch = next((row for row in rows if row.switch and row.first_on == today), None)
    return {
        "version": form["version"],
        "zone": kept.zone,
        "week": [[each.model_dump() for each in day] for day in kept.week],
        "place": kept.place.model_dump(),
        "holidays": kept.holidays,
        "shown": _shown(kept, found, site.name),
        "today": (
            {
                "on": today.isoformat(),
                "words": say.day(today, today),
                "closed": switch is not None,
                "note": switch.note if switch else "",
            }
            if today and found
            else None
        ),
        "days": [
            {
                "id": str(row.id),
                "first": row.first_on.isoformat(),
                "last": row.last_on.isoformat(),
                "kind": row.kind,
                "hours": [{"opens": opens, "closes": closes} for opens, closes in row.hours],
                "name": row.name,
                "note": row.note,
                "when": say.dates(row.first_on, row.last_on, today),
                "words": say.special(_special(row)),
                "version": row.version,
            }
            for row in rows
            if today and not row.switch and row.last_on >= today
        ],
        "ask": (
            [
                {"name": name, "on": on.isoformat(), "when": say.day(on, today)}
                for on, name in _asked(found, today, ASKED)
            ]
            if kept.holidays and found and today
            else []
        ),
    }


# --- the changes --------------------------------------------------------------------------------


async def save(db: AsyncSession, body: HoursSave, *, by: uuid.UUID | None) -> None:
    """Saves the parts that were sent, in the caller's transaction: 422
    `hours.not_usable`, by the day it's about, and 409 `kernel.settings_conflict`."""
    if body.zone is not None and zone_of(body.zone) is None:
        raise _not_usable("zone", "There's no such time zone.")
    if body.week is not None:
        wrong = wrong_with(body.week)
        if wrong:
            raise Problem(
                "hours.not_usable",
                422,
                " ".join(f"{DAYS[number]}: {words}" for number, words in wrong.items()),
                errors={f"week.{number}": [words] for number, words in wrong.items()},
            )
        if body.zone is None and not (await settings(db)).zone:
            raise _not_usable("zone", "Say which time zone these are in.")
    sent = body.model_dump(exclude={"version"}, exclude_none=True)
    await kernel_settings.save(
        db, MODULE, sent, version=body.version, by=by, via="hours", commit=False
    )


def _not_usable(field: str, words: str) -> Problem:
    return Problem("hours.not_usable", 422, words, errors={field: [words]})


async def _set(db: AsyncSession) -> date:
    """The place's today, or 409 `hours.not_set` until somebody has said when it's open."""
    found = await calendar(db)
    if found is None:
        raise Problem("hours.not_set", 409, "Say when you're open first.")
    return found.today(clock.now())


async def close_today(
    db: AsyncSession, on: date, *, closed: bool, note: str, by: uuid.UUID | None
) -> None:
    """The switch, for the day it is there: 409 `hours.another_day` once `on` is over."""
    if on != await _set(db):
        raise Problem(
            "hours.another_day", 409, "It's another day now. Look at the page again first."
        )
    pressed = (
        await db.scalars(select(Day).where(Day.switch, Day.first_on == on).with_for_update())
    ).first()
    if closed and pressed is not None:
        pressed.note = note
    elif closed:
        await _add(db, Day(first_on=on, last_on=on, kind="closed", note=note, switch=True))
        audit.record(db, "hours.today.closed", actor=by, target=("hours.day", on.isoformat()))
    elif pressed is not None:
        await db.delete(pressed)
        audit.record(db, "hours.today.opened", actor=by, target=("hours.day", on.isoformat()))
    await db.flush()


def _fill(row: Day, body: DaySave, today: date) -> None:
    """Writes what was sent into `row`, or 422 `hours.not_usable`, by its field."""
    if body.last < body.first:
        raise _not_usable("last", "That's before the first day.")
    if body.last < today:
        raise _not_usable("last", "That's gone by.")
    if body.last - body.first > COMING:
        raise _not_usable("last", "That's more than a year. Change the week instead.")
    row.first_on, row.last_on, row.kind = body.first, body.last, body.kind
    row.name, row.note, row.hours = body.name, body.note, []
    if body.kind == "hours":
        if not body.hours:
            raise _not_usable("hours", "Say from when to when.")
        try:
            found = hours_of(body.hours)
        except ValueError as error:
            raise _not_usable("hours", str(error)) from None
        row.hours = [[each["opens"], each["closes"]] for each in _times(found)]


async def _add(db: AsyncSession, row: Day) -> Day:
    today = row.first_on if row.switch else await _set(db)
    await db.execute(delete(Day).where(Day.last_on < today - KEPT))
    if (await db.scalar(select(func.count()).select_from(Day)) or 0) >= MAX_DAYS:
        raise _not_usable("first", f"That's {MAX_DAYS} days already. Take one away first.")
    db.add(row)
    await _written(db)
    return row


async def _written(db: AsyncSession) -> None:
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError:
        raise Problem(
            "hours.day_taken",
            409,
            "Those days are on the list already. Change that one instead.",
            errors={"first": ["These days are on the list already."]},
        ) from None


async def add_day(db: AsyncSession, body: DaySave, *, by: uuid.UUID | None) -> None:
    """One more day, or run of them: 422 `hours.not_usable`, 409 `hours.day_taken`."""
    row = Day(id=uuid.uuid4())
    _fill(row, body, await _set(db))
    await _add(db, row)
    audit.record(db, "hours.day.added", actor=by, target=("hours.day", row.id))


async def _day(db: AsyncSession, day_id: uuid.UUID) -> Day:
    row = await db.get(Day, day_id, with_for_update=True)
    if row is None or row.switch:
        raise Problem("hours.day_not_found", 404, "It isn't on the list any more.")
    return row


async def change_day(
    db: AsyncSession, day_id: uuid.UUID, body: DaySave, *, version: int, by: uuid.UUID | None
) -> None:
    """Changes one, read at `version`: 404 `hours.day_not_found`, 409 `hours.changed`."""
    row = await _day(db, day_id)
    if row.version != version:
        raise Problem(
            "hours.changed", 409, "Someone else changed it just now. Look at theirs first."
        )
    _fill(row, body, await _set(db))
    row.version += 1
    await _written(db)
    audit.record(db, "hours.day.changed", actor=by, target=("hours.day", row.id))


async def remove_day(db: AsyncSession, day_id: uuid.UUID, *, by: uuid.UUID | None) -> None:
    """Takes one away, so its days are like the week again."""
    row = await _day(db, day_id)
    await db.delete(row)
    audit.record(db, "hours.day.removed", actor=by, target=("hours.day", row.id))


# --- the Dashboard ------------------------------------------------------------------------------


async def items(db: AsyncSession) -> list[attention.Item]:
    """The next holiday nobody has answered, two weeks ahead."""
    found = await calendar(db)
    if found is None or not (await settings(db)).holidays:
        return []
    today = found.today(clock.now())
    ask = _asked(found, today, SOON)
    if not ask:
        return []
    on, name = ask[0]
    more = f" {len(ask) - 1} more after it." if len(ask) > 1 else ""
    return [
        attention.Item(
            key="hours.holiday",
            tone="warning",
            what=f"Are you open on {say.day(on, today)}?",
            why=f"It's {name}. Until you say, the site gives your usual hours.{more}",
            label="Say so",
            to=PAGE,
            permission=MANAGE,
        )
    ]


async def _is_set(db: AsyncSession) -> bool:
    return bool((await settings(db)).week)


SAY_WHEN = setup.Step(
    key="hours.week",
    title="Say when you're open",
    why="People look for it before they come, and search engines show it.",
    link=PAGE,
    permission=MANAGE,
    done=_is_set,
)
