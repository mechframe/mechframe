"""What a day's hours are, and whether the place is open at a moment
(`dev plans/contracts/hours.md` §3). No database, and no clock of its own.

A stretch is minutes after its own day's midnight, so one past midnight ends after
1,440 and still belongs to the day it starts on. Moments are worked out in the place's
time zone and compared in UTC, so the night an hour comes twice needs no rule. A time in
the hour the clocks skip is the moment they skip it.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from typing import Final, Literal
from zoneinfo import ZoneInfo

DAY: Final = 1440
_ONE: Final = timedelta(days=1)
#: How far ahead the next opening is looked for: past a season away.
AHEAD: Final = timedelta(days=400)
#: Open for longer than this at a stretch, it's open around the clock.
ALWAYS: Final = timedelta(days=7)

DAYS: Final = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

Kind = Literal["closed", "hours", "usual"]


@dataclass(frozen=True, order=True)
class Stretch:
    opens: int
    closes: int


Hours = tuple[Stretch, ...]

ALL_DAY: Final = Stretch(0, DAY)


@dataclass(frozen=True)
class Special:
    """A day, or a run of them, that isn't like the week."""

    first: date
    last: date
    kind: Kind
    hours: Hours = ()
    name: str = ""
    note: str = ""
    #: "Closed today", which comes before any other and cuts short what's open.
    switch: bool = False

    def has(self, day: date) -> bool:
        return self.first <= day <= self.last


@dataclass(frozen=True)
class Opening:
    """One stretch it's open, as two moments in UTC."""

    starts: datetime
    ends: datetime


@dataclass(frozen=True)
class Now:
    open: bool
    #: When that changes, or None: open around the clock, or closed with nothing ahead.
    changes: datetime | None


def minutes(clock: str) -> int:
    """ "09:30" as minutes after midnight."""
    hour, minute = clock.split(":")
    return int(hour) * 60 + int(minute)


def clock(at: int) -> str:
    """Minutes after midnight as "09:30", the next day's as that day's."""
    return f"{at % DAY // 60:02}:{at % 60:02}"


def stretch(opens: str, closes: str) -> Stretch:
    """From one time to the next, past midnight when it closes no later than it opens."""
    first, last = minutes(opens), minutes(closes)
    return Stretch(first, last if last > first else last + DAY)


def read(day: Sequence[tuple[str, str]]) -> Hours:
    """A day's hours in order, or ValueError, in words for whoever typed them."""
    for opens, closes in day:
        if opens == closes and opens != "00:00":
            raise ValueError("These open and close at the same time.")
    found = tuple(sorted(stretch(opens, closes) for opens, closes in day))
    if any(after.opens < before.closes for before, after in pairwise(found)):
        raise ValueError("These hours overlap.")
    return found


def meets_next(day: Hours, after: Hours) -> bool:
    """Whether a day's last hours run on into the hours of the day after."""
    return bool(day and after) and after[0].opens < day[-1].closes - DAY


@dataclass(frozen=True)
class Calendar:
    """A place's week, Monday first, and the days that aren't like it."""

    zone: ZoneInfo
    week: tuple[Hours, ...]
    specials: tuple[Special, ...] = field(default=())

    def today(self, at: datetime) -> date:
        return at.astimezone(self.zone).date()

    def special(self, day: date) -> Special | None:
        """What says how that day is: the switch, else the shortest run that has it."""
        found = [each for each in self.specials if each.has(day)]
        return min(found, key=lambda each: (not each.switch, each.last - each.first), default=None)

    def usual(self, day: date) -> Hours:
        return self.week[day.weekday()]

    def hours(self, day: date) -> Hours:
        special = self.special(day)
        if special is None or special.kind == "usual":
            return self.usual(day)
        return special.hours if special.kind == "hours" else ()

    def moment(self, day: date, at: int) -> datetime:
        """That many minutes into the day there, by the clock on the wall."""
        days, left = divmod(at, DAY)
        there = datetime.combine(
            day + timedelta(days=days), time(left // 60, left % 60), tzinfo=self.zone
        )
        # Before a clock change as Python reads it, and after: only a time the clocks skip
        # is earlier by the second.
        moment, other = there.astimezone(UTC), there.replace(fold=1).astimezone(UTC)
        if other >= moment:
            return moment

        def skipped(minutes: int) -> bool:
            since = (other + timedelta(minutes=minutes)).astimezone(self.zone)
            return since.utcoffset() != there.utcoffset()

        gap = range((moment - other) // timedelta(minutes=1))
        return other + timedelta(minutes=bisect_left(gap, True, key=skipped))

    def openings(self, first: date, last: date) -> Iterator[Opening]:
        """Each stretch it's open that starts from `first` to `last`, in order, two that
        meet made one."""
        held: Opening | None = None
        day = first
        while day <= last:
            special = self.special(day)
            if held is not None and special is not None and special.switch:
                held = replace(held, ends=min(held.ends, self.moment(day, 0)))
            for each in self.hours(day):
                starts, ends = self.moment(day, each.opens), self.moment(day, each.closes)
                if ends <= starts:  # all of it in the hour the clocks skip
                    continue
                if held is not None and starts <= held.ends:
                    held = replace(held, ends=max(held.ends, ends))
                    continue
                if held is not None:
                    yield held
                held = Opening(starts, ends)
            day += _ONE
        if held is not None:
            yield held

    def now(self, at: datetime) -> Now:
        """Whether it's open at that moment, and when that changes."""
        today = self.today(at)
        # Around the clock never ends, so what's looked at does: a week and a day on.
        soon = self.openings(today - _ONE, today + ALWAYS + _ONE)
        found = next((each for each in soon if each.ends > at), None)
        if found is not None and found.starts <= at:
            return Now(True, found.ends if found.ends - at < ALWAYS else None)
        if found is None:
            later = self.openings(today + ALWAYS, today + AHEAD)
            found = next((each for each in later if each.starts > at), None)
        return Now(False, found.starts if found else None)

    def runs(self, first: date, last: date) -> list[tuple[date, date, Special]]:
        """The days from `first` to `last` that aren't like the week, each run of them
        with the one that says so: where two overlap, only the one that counts."""
        found: list[tuple[date, date, Special]] = []
        day = first
        while day <= last:
            special = self.special(day)
            if special is not None:
                if found and found[-1][1] == day - _ONE and found[-1][2] is special:
                    found[-1] = (found[-1][0], day, special)
                else:
                    found.append((day, day, special))
            day += _ONE
        return found
