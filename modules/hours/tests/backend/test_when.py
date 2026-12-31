"""When the place is open, and what's said of it (`dev plans/contracts/hours.md` §3 and §6),
with no database: the clock at every awkward moment, and the holidays against a calendar."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from hours import holidays, say
from hours.when import ALL_DAY, Calendar, Hours, Special, meets_next, read

NY = ZoneInfo("America/New_York")
NINE = read([("09:00", "17:00")])
LUNCH = read([("09:00", "12:00"), ("13:00", "17:30")])
LATE = read([("18:00", "02:00")])
SHOP = (NINE, LUNCH, NINE, NINE, LATE, LATE, ())
#: A Monday.
MONDAY = date(2030, 1, 7)


def calendar(week: tuple[Hours, ...] = SHOP, *specials: Special) -> Calendar:
    return Calendar(NY, week, specials)


def at(day: date, clock: str) -> datetime:
    hour, minute = clock.split(":")
    return datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=NY).astimezone(UTC)


def on(days: int) -> date:
    return MONDAY + timedelta(days=days)


def said(place: Calendar, moment: datetime) -> str:
    return say.now(place, place.now(moment), place.today(moment))


@pytest.mark.parametrize(
    ("days", "clock", "words"),
    [
        (0, "08:59", "Closed now. Opens at 9 AM"),
        (0, "09:00", "Open now, until 5 PM"),
        (0, "16:59", "Open now, until 5 PM"),
        (0, "17:00", "Closed now. Opens tomorrow at 9 AM"),
        (1, "11:59", "Open now, until noon"),
        (1, "12:00", "Closed now. Opens at 1 PM"),
        (1, "17:29", "Open now, until 5:30 PM"),
        (4, "17:00", "Closed now. Opens at 6 PM"),
        (4, "23:00", "Open now, until 2 AM"),
        # Friday's own, after midnight.
        (5, "01:59", "Open now, until 2 AM"),
        (5, "02:00", "Closed now. Opens at 6 PM"),
        # Saturday's, into a day that's closed.
        (6, "00:30", "Open now, until 2 AM"),
        (6, "12:00", "Closed now. Opens tomorrow at 9 AM"),
    ],
)
def test_the_week_minute_by_minute(days: int, clock: str, words: str) -> None:
    assert said(calendar(), at(on(days), clock)) == words


def test_a_day_that_opens_later_in_the_week_and_past_it() -> None:
    only_friday: tuple[Hours, ...] = ((), (), (), (), NINE, (), ())
    assert said(calendar(only_friday), at(MONDAY, "10:00")) == "Closed now. Opens Friday at 9 AM"
    # A week on is the same weekday, so its date is said.
    after = said(calendar(only_friday), at(on(4), "17:00"))
    assert after == "Closed now. Opens Friday, January 18 at 9 AM"
    shut = Special(MONDAY, date(2030, 6, 2), "closed", name="Renovation")
    assert (
        said(calendar(SHOP, shut), at(MONDAY, "10:00"))
        == "Closed today (Renovation). Opens Monday, June 3 at 9 AM"
    )
    assert said(calendar(((),) * 7), at(MONDAY, "10:00")) == "Closed now"


def test_open_around_the_clock_and_for_a_whole_day() -> None:
    always = calendar(((ALL_DAY,),) * 7)
    assert said(always, at(MONDAY, "00:00")) == "Open 24 hours"
    assert always.now(at(on(3), "12:00")).changes is None
    # A closed day ahead ends it, days from now.
    closed = calendar(((ALL_DAY,),) * 7, Special(on(3), on(3), "closed"))
    assert said(closed, at(MONDAY, "12:00")) == "Open now, until Wednesday at midnight"
    one = calendar(((ALL_DAY,), (), (), (), (), (), ()))
    assert said(one, at(MONDAY, "12:00")) == "Open now, until midnight"
    assert said(one, at(on(6), "12:00")) == "Closed now. Opens at midnight"
    assert said(one, at(on(5), "12:00")) == "Closed now. Opens Monday, from midnight"


def test_hours_that_meet_at_midnight_are_one() -> None:
    place = calendar((read([("20:00", "00:00")]), read([("00:00", "03:00")]), (), (), (), (), ()))
    assert [(each.starts, each.ends) for each in place.openings(MONDAY, on(1))] == [
        (at(MONDAY, "20:00"), at(on(1), "03:00"))
    ]


def test_the_shortest_run_of_days_counts() -> None:
    summer = Special(on(0), on(20), "hours", read([("10:00", "14:00")]), name="Summer hours")
    fourth = Special(on(2), on(3), "closed", name="Long weekend")
    usual = Special(on(3), on(3), "usual", name="Open after all")
    place = calendar(SHOP, summer, fourth, usual)
    assert [say.hours(place.hours(on(day))) for day in range(5)] == [
        "10 AM to 2 PM",
        "10 AM to 2 PM",
        "Closed",
        "9 AM to 5 PM",
        "10 AM to 2 PM",
    ]
    assert [(first, last, each.name) for first, last, each in place.runs(on(-3), on(30))] == [
        (on(0), on(1), "Summer hours"),
        (on(2), on(2), "Long weekend"),
        (on(3), on(3), "Open after all"),
        (on(4), on(20), "Summer hours"),
    ]


def test_a_closed_day_leaves_the_night_before_alone_and_the_switch_does_not() -> None:
    saturday = on(5)
    half_past = at(saturday, "00:30")
    closed = calendar(SHOP, Special(saturday, saturday, "closed", name="Wedding"))
    assert said(closed, half_past) == "Open now, until 2 AM"
    switched = calendar(SHOP, Special(saturday, saturday, "closed", switch=True))
    assert said(switched, half_past) == "Closed today. Opens Monday at 9 AM"
    # And it's over with its day: Friday's switch closes Friday's late hours, all of them.
    friday = calendar(SHOP, Special(on(4), on(4), "closed", switch=True))
    assert said(friday, half_past) == "Closed now. Opens at 6 PM"
    # It comes before a shorter answer, which is as short.
    both = calendar(
        SHOP,
        Special(MONDAY, MONDAY, "hours", NINE, name="Fair"),
        Special(MONDAY, MONDAY, "closed", switch=True),
    )
    assert said(both, at(MONDAY, "10:00")) == "Closed today. Opens tomorrow at 9 AM"


def test_the_nights_the_clocks_change() -> None:
    late = calendar((LATE,) * 7)
    # March 10, 2030: 2 AM becomes 3 AM. Closing at 2 is then.
    spring = late.now(at(date(2030, 3, 9), "23:00"))
    assert spring.changes == datetime(2030, 3, 10, 7, 0, tzinfo=UTC)
    # November 3, 2030: 1 to 2 AM comes twice, and it's open for both.
    [autumn] = late.openings(date(2030, 11, 2), date(2030, 11, 2))
    assert autumn.ends - autumn.starts == timedelta(hours=9)
    assert say.now(late, late.now(at(date(2030, 11, 2), "23:00")), date(2030, 11, 2)) == (
        "Open now, until 2 AM"
    )
    # Hours that are only in the hour that isn't there are no hours at all.
    gone = calendar((read([("02:15", "02:45")]),) * 7)
    assert [
        gone.today(each.starts).day for each in gone.openings(date(2030, 3, 9), date(2030, 3, 11))
    ] == [
        9,
        11,
    ]
    assert not gone.now(datetime(2030, 3, 10, 7, 30, tzinfo=UTC)).open
    # Hours that start or end in it start or end as the clocks skip it.
    early, small = (
        calendar((read([hours]),) * 7) for hours in (("02:30", "05:00"), ("00:30", "02:30"))
    )
    skipped = datetime(2030, 3, 10, 7, 0, tzinfo=UTC)
    [morning] = early.openings(date(2030, 3, 10), date(2030, 3, 10))
    [night] = small.openings(date(2030, 3, 10), date(2030, 3, 10))
    assert (morning.starts, night.ends) == (skipped, skipped)


def test_a_place_whose_clocks_skip_midnight() -> None:
    # Havana, March 10, 2030: midnight becomes 1 AM.
    havana = Calendar(ZoneInfo("America/Havana"), (read([("00:30", "09:00")]),) * 7)
    [first] = havana.openings(date(2030, 3, 10), date(2030, 3, 10))
    assert first.starts == datetime(2030, 3, 10, 5, 0, tzinfo=UTC)


def test_another_place_is_open_by_its_own_clock() -> None:
    tokyo = Calendar(ZoneInfo("Asia/Tokyo"), (NINE,) * 7)
    assert tokyo.now(datetime(2030, 1, 7, 0, 0, tzinfo=UTC)).open
    assert not tokyo.now(datetime(2030, 1, 7, 8, 0, tzinfo=UTC)).open


def test_what_a_day_can_t_be() -> None:
    assert read([("13:00", "17:00"), ("09:00", "12:00")]) == read(
        [("09:00", "12:00"), ("13:00", "17:00")]
    )
    assert read([("00:00", "00:00")]) == (ALL_DAY,)
    wrong: list[Any] = [
        ([("09:00", "09:00")], "same time"),
        ([("09:00", "13:00"), ("12:59", "17:00")], "overlap"),
        ([("00:00", "00:00"), ("09:00", "17:00")], "overlap"),
    ]
    for day, words in wrong:
        with pytest.raises(ValueError, match=words):
            read(day)
    assert meets_next(LATE, read([("01:00", "05:00")]))
    assert not meets_next(LATE, read([("02:00", "05:00")]))
    assert not meets_next(LATE, ())


def test_the_words() -> None:
    assert [say.time(each) for each in (0, 5, 540, 570, 720, 725, 1439, 1440, 1560)] == [
        "midnight",
        "12:05 AM",
        "9 AM",
        "9:30 AM",
        "noon",
        "12:05 PM",
        "11:59 PM",
        "midnight",
        "2 AM",
    ]
    assert say.hours(LUNCH) == "9 AM to noon, 1 PM to 5:30 PM"
    noon = read([("12:00", "16:00")])
    assert say.hours(noon) == "Noon to 4 PM"
    assert say.week((noon,) * 7) == "Monday to Sunday noon to 4 PM"
    assert say.week(SHOP) == (
        "Monday 9 AM to 5 PM; Tuesday 9 AM to noon, 1 PM to 5:30 PM; Wednesday to Thursday "
        "9 AM to 5 PM; Friday to Saturday 6 PM to 2 AM; closed Sunday"
    )
    assert say.week(((ALL_DAY,),) * 7) == "Monday to Sunday open 24 hours"
    today = date(2030, 12, 20)
    assert say.dates(date(2030, 12, 25), date(2030, 12, 25), today) == "Wednesday, December 25"
    assert say.dates(date(2030, 12, 24), date(2030, 12, 26), today) == "December 24 to 26"
    assert say.dates(date(2030, 11, 30), date(2030, 12, 2), today) == "November 30 to December 2"
    assert (
        say.dates(date(2030, 12, 30), date(2031, 1, 2), today) == "December 30 to January 2, 2031"
    )
    assert say.dates(date(2031, 1, 1), date(2031, 1, 1), today) == "Wednesday, January 1, 2031"


def test_the_holidays_are_the_calendar_s() -> None:
    # Each as published: Easter by the US Naval Observatory, the rest by the federal
    # government's list of its own holidays.
    assert [holidays.easter(year) for year in (2024, 2025, 2026, 2027, 2038)] == [
        date(2024, 3, 31),
        date(2025, 4, 5) + timedelta(days=15),
        date(2026, 4, 5),
        date(2027, 3, 28),
        date(2038, 4, 25),
    ]
    named = {name: on for on, name in holidays.of(2027)}
    assert named == {
        "New Year's Day": date(2027, 1, 1),
        "Martin Luther King Jr. Day": date(2027, 1, 18),
        "Presidents' Day": date(2027, 2, 15),
        "Easter Sunday": date(2027, 3, 28),
        "Memorial Day": date(2027, 5, 31),
        "Juneteenth": date(2027, 6, 19),
        "Independence Day": date(2027, 7, 4),
        "Labor Day": date(2027, 9, 6),
        "Columbus Day": date(2027, 10, 11),
        "Veterans Day": date(2027, 11, 11),
        "Thanksgiving": date(2027, 11, 25),
        "The day after Thanksgiving": date(2027, 11, 26),
        "Christmas Eve": date(2027, 12, 24),
        "Christmas Day": date(2027, 12, 25),
        "New Year's Eve": date(2027, 12, 31),
    }
    assert [name for _, name in holidays.between(date(2026, 12, 25), date(2027, 1, 1))] == [
        "Christmas Day",
        "New Year's Eve",
        "New Year's Day",
    ]
