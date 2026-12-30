"""Which copies stay (contract §2): 7 daily, 4 weekly and 3 monthly."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from backups.keep import kept

NOW = datetime(2029, 12, 29, 8, 15, tzinfo=UTC)  # a Saturday


def _nights(count: int) -> list[tuple[uuid.UUID, datetime]]:
    return [(uuid.uuid4(), NOW - timedelta(days=ago)) for ago in range(count)]


def _dates(copies: list[tuple[uuid.UUID, datetime]], found: object, why: str) -> list[str]:
    assert isinstance(found, dict)
    return [at.strftime("%m-%d") for ident, at in copies if why in found.get(ident, ())]


def test_a_year_of_nights_keeps_seven_days_four_weeks_and_three_months() -> None:
    copies = _nights(365)
    found = kept(copies, now=NOW, daily=7, weekly=4, monthly=3)
    assert _dates(copies, found, "daily") == [
        "12-29",
        "12-28",
        "12-27",
        "12-26",
        "12-25",
        "12-24",
        "12-23",
    ]
    assert _dates(copies, found, "weekly") == ["12-29", "12-23", "12-16", "12-09"]
    assert _dates(copies, found, "monthly") == ["12-29", "11-30", "10-31"]
    assert len(found) == 11
    # Nothing already dropped would have been wanted: clearing nightly keeps the same.
    left = [each for each in copies if each[0] in found]
    assert kept(left, now=NOW, daily=7, weekly=4, monthly=3) == found


def test_clearing_every_night_ends_up_with_the_same_ones() -> None:
    held: list[tuple[uuid.UUID, datetime]] = []
    every = _nights(200)[::-1]
    for copy in every:
        held.append(copy)
        found = kept(held, now=copy[1], daily=7, weekly=4, monthly=3)
        held = [each for each in held if each[0] in found]
    assert {each[0] for each in held} == set(kept(every, now=NOW, daily=7, weekly=4, monthly=3))


def test_a_site_whose_copying_stopped_keeps_what_it_has() -> None:
    copies = [(ident, at - timedelta(days=400)) for ident, at in _nights(7)]
    assert set(kept(copies, now=NOW, daily=7, weekly=4, monthly=3)) == {
        ident for ident, _ in copies
    }


def test_only_the_newest_of_a_day_stays() -> None:
    first, second = (uuid.uuid4(), NOW), (uuid.uuid4(), NOW + timedelta(hours=3))
    later = NOW + timedelta(days=2, hours=1)
    assert kept([first, second], now=later, daily=7, weekly=4, monthly=3) == {
        second[0]: ("daily", "weekly", "monthly")
    }
    assert kept([first], now=later, daily=1, weekly=0, monthly=0) == {first[0]: ("daily",)}


def test_back_up_now_never_costs_the_mornings_copy() -> None:
    """Someone empties a page at three and presses Back up now at four. That
    copy has the damage in it; the night's, from the same day, hasn't."""
    night, pressed = (uuid.uuid4(), NOW), (uuid.uuid4(), NOW + timedelta(hours=8))
    at_once = pressed[1] + timedelta(minutes=1)
    assert kept([night, pressed], now=at_once, daily=7, weekly=4, monthly=3) == {
        pressed[0]: ("daily", "weekly", "monthly"),
        night[0]: ("recent",),
    }
