"""The US holidays a place is asked about: the ones that change when shops, studios and
kitchens open. Worked out for any year, so there's no list to keep."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta


def _nth(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def easter(year: int) -> date:
    """Easter Sunday in the Gregorian calendar (the Meeus, Jones and Butcher rule)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def of(year: int) -> list[tuple[date, str]]:
    """That year's, in order."""
    thanksgiving = _nth(year, 11, 3, 4)
    memorial = date(year, 5, 31)
    return sorted(
        [
            (date(year, 1, 1), "New Year's Day"),
            (_nth(year, 1, 0, 3), "Martin Luther King Jr. Day"),
            (_nth(year, 2, 0, 3), "Presidents' Day"),
            (easter(year), "Easter Sunday"),
            (memorial - timedelta(days=memorial.weekday()), "Memorial Day"),
            (date(year, 6, 19), "Juneteenth"),
            (date(year, 7, 4), "Independence Day"),
            (_nth(year, 9, 0, 1), "Labor Day"),
            (_nth(year, 10, 0, 2), "Columbus Day"),
            (date(year, 11, 11), "Veterans Day"),
            (thanksgiving, "Thanksgiving"),
            (thanksgiving + timedelta(days=1), "The day after Thanksgiving"),
            (date(year, 12, 24), "Christmas Eve"),
            (date(year, 12, 25), "Christmas Day"),
            (date(year, 12, 31), "New Year's Eve"),
        ]
    )


def between(first: date, last: date) -> Iterator[tuple[date, str]]:
    """Those from `first` to `last`, in order."""
    for year in range(first.year, last.year + 1):
        yield from (each for each in of(year) if first <= each[0] <= last)
