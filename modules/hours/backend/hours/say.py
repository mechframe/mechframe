"""Hours in words. The page, the server's copy of it, the admin and the Dashboard all say
them from here, so no two of them differ."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from itertools import groupby

from hours.when import ALL_DAY, DAY, DAYS, Calendar, Hours, Now, Special

_TOMORROW = timedelta(days=1)


def time(at: int) -> str:
    """ "9 AM", "9:30 AM", and "noon" and "midnight", which 12 AM and 12 PM leave in doubt."""
    at %= DAY
    if at in (0, DAY // 2):
        return "midnight" if at == 0 else "noon"
    hour, minute = divmod(at, 60)
    return f"{hour % 12 or 12}{f':{minute:02}' if minute else ''} {'AM' if hour < 12 else 'PM'}"


def hours(day: Hours) -> str:
    if not day:
        return "Closed"
    if day == (ALL_DAY,):
        return "Open 24 hours"
    said = ", ".join(f"{time(each.opens)} to {time(each.closes)}" for each in day)
    return said[:1].upper() + said[1:]  # "Noon to 4 PM"


def _month_day(day: date) -> str:
    return f"{day:%B} {day.day}"


def day(on: date, today: date) -> str:
    """ "Thursday, November 26", with its year when that isn't this one."""
    said = f"{on:%A}, {_month_day(on)}"
    return said if on.year == today.year else f"{said}, {on.year}"


def dates(first: date, last: date, today: date) -> str:
    """A run of days: "December 24 to 26", "December 30 to January 2, 2027"."""
    if first == last:
        return day(first, today)
    until = str(last.day) if (first.year, first.month) == (last.year, last.month) else ""
    said = f"{_month_day(first)} to {until or _month_day(last)}"
    return said if last.year == today.year else f"{said}, {last.year}"


def week(days: Sequence[Hours]) -> str:
    """The whole week in a line: "Monday to Friday 9 AM to 5 PM; Saturday 10 AM to 2 PM;
    closed Sunday"."""
    parts = []
    for held, found in groupby(enumerate(days), key=lambda each: each[1]):
        run = [DAYS[number] for number, _ in found]
        named = run[0] if len(run) == 1 else f"{run[0]} to {run[-1]}"
        parts.append(f"{named} {_low(hours(held))}" if held else f"closed {named}")
    said = "; ".join(parts)
    return said[:1].upper() + said[1:]


def _low(said: str) -> str:
    return said[:1].lower() + said[1:]


def _on(there: date, today: date) -> str:
    """The day something changes, in a sentence: "tomorrow", "Monday", "Monday, January 4";
    blank for today."""
    if there == today:
        return ""
    if there == today + _TOMORROW:
        return "tomorrow"
    return f"{there:%A}" if there < today + timedelta(days=7) else day(there, today)


def _until(there: datetime, today: date) -> str:
    """ "5 PM", "2 AM", "midnight", "Friday at 5 PM"."""
    minutes = there.hour * 60 + there.minute
    # Midnight ends a day, and what's before noon is still that night's: "until 2 AM", as a
    # sign on the door has it.
    on = there.date() - (_TOMORROW if minutes == 0 else timedelta())
    if on == today or (on == today + _TOMORROW and minutes < DAY // 2):
        return time(minutes)
    return f"{_on(on, today)} at {time(minutes)}"


def _opens(there: datetime, today: date) -> str:
    """ "at 9 AM", "tomorrow at 9 AM", "Monday at 9 AM", "at midnight" tonight."""
    minutes, on = there.hour * 60 + there.minute, _on(there.date(), today)
    if minutes == 0:  # the start of that day, where "Monday at midnight" may be its end
        return "at midnight" if on in ("", "tomorrow") else f"{on}, from midnight"
    return f"{on} at {time(minutes)}".strip()


def now(calendar: Calendar, found: Now, today: date) -> str:
    """ "Open now, until 5 PM", "Closed now. Opens Monday at 9 AM", "Closed today
    (Thanksgiving). Opens tomorrow at 9 AM"."""
    changes = None if found.changes is None else found.changes.astimezone(calendar.zone)
    if found.open:
        return "Open 24 hours" if changes is None else f"Open now, until {_until(changes, today)}"
    special = calendar.special(today)
    if special is not None and special.kind == "closed":
        closed = f"Closed today ({special.name})" if special.name else "Closed today"
    else:
        closed = "Closed now"
    return closed if changes is None else f"{closed}. Opens {_opens(changes, today)}"


def special(each: Special) -> str:
    """How one of those days is: "Closed", "9 AM to noon", "Open as usual"."""
    return "Open as usual" if each.kind == "usual" else hours(each.hours)
