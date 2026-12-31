"""What staff say and what everybody reads of it (`dev plans/contracts/hours.md` §2 to §4),
on a site with hours alone and a clock that stands still."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from hours import public, service
from hours.schemas import DaySave
from sqlalchemy import text

from kernel import Problem

from .conftest import URL, WEEK, ZONE, Site, day

pytestmark = pytest.mark.db


async def _open(site: Site, **more: Any) -> None:
    await site.save(zone=ZONE, week=WEEK, **more)


def _refused(error: pytest.ExceptionInfo[Problem]) -> tuple[str, dict[str, list[str]]]:
    return error.value.code, dict(error.value.errors or {})


def _data(page: str) -> dict[str, Any]:
    found = [
        json.loads(each)
        for each in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    ]
    [place] = [each for each in found if "openingHoursSpecification" in each]
    assert isinstance(place, dict)
    return place


async def test_until_anybody_says_there_is_no_page(site: Site) -> None:
    assert await site.shown() == {
        "set": False,
        "zone": "",
        "summary": "",
        "description": "",
        "now": None,
        "week": [],
        "days": [],
        "place": None,
    }
    assert (await site.http.get("/hours")).status_code == 404
    assert "/hours" not in (await site.http.get("/sitemap.xml")).text
    view = await site.view()
    assert (view["version"], view["today"], view["ask"]) == (0, None, [])
    # The place alone doesn't open it.
    await site.save(place={"street": "1 Main St"})
    assert (await site.shown())["set"] is False
    async with site.database.sessions() as db:
        assert await public.now(db) is None
        assert await public.zone(db) is None
        assert await public.openings(db, date(2030, 1, 7), date(2030, 1, 9)) == []
        assert await service.items(db) == []
        assert not await service.SAY_WHEN.done(db)
    with pytest.raises(Problem) as refused:
        await site.switch("2030-01-07")
    assert _refused(refused)[0] == "hours.not_set"
    with pytest.raises(Problem) as refused:
        await site.add("2030-01-08")
    assert _refused(refused)[0] == "hours.not_set"


async def test_what_everybody_reads(site: Site) -> None:
    await _open(
        site,
        place={
            "kind": "Restaurant",
            "street": "12 Main St",
            "city": "Portland",
            "region": "ME",
            "postal_code": "04101",
            "phone": "(207) 555-0123",
        },
    )
    await site.add("2030-01-21", name="Martin Luther King Jr. Day", note="Back on Tuesday.")
    shown = await site.shown()
    assert shown["summary"] == (
        "Monday to Friday 9 AM to 5 PM; Saturday 6 PM to 2 AM; closed Sunday"
    )
    assert shown["description"] == f"When Example Studio is open: {shown['summary']}."
    assert shown["now"] == {
        "open": True,
        "words": "Open now, until 5 PM",
        "note": "",
        "changes_at": "2030-01-07T22:00:00+00:00",
    }
    assert [(each["day"], each["words"], each["today"]) for each in shown["week"]][-3:] == [
        ("Friday", "9 AM to 5 PM", False),
        ("Saturday", "6 PM to 2 AM", False),
        ("Sunday", "Closed", False),
    ]
    assert [each["day"] for each in shown["week"] if each["today"]] == ["Monday"]
    assert shown["days"] == [
        {
            "first": "2030-01-21",
            "last": "2030-01-21",
            "when": "Monday, January 21",
            "name": "Martin Luther King Jr. Day",
            "words": "Closed",
            "note": "Back on Tuesday.",
        }
    ]
    assert shown["place"] == {
        "name": "Example Studio",
        "lines": ["12 Main St", "Portland, ME 04101"],
        "phone": "(207) 555-0123",
        "phone_link": "tel:2075550123",
        "directions": "https://www.google.com/maps/dir/?api=1&destination="
        "Example%20Studio%2C%2012%20Main%20St%2C%20Portland%2C%20ME%2004101",
    }
    async with site.database.sessions() as db:
        now = await public.now(db)
        assert now is not None
        assert (now.open, now.changes) == (True, datetime(2030, 1, 7, 22, 0, tzinfo=UTC))
        assert str(await public.zone(db)) == ZONE
        openings = await public.openings(db, date(2030, 1, 12), date(2030, 1, 14))
        assert [each.ends - each.starts for each in openings] == [
            timedelta(hours=8),
            timedelta(hours=8),
        ]
        assert await service.SAY_WHEN.done(db)


async def test_the_server_s_page_says_the_same_and_search_engines_get_it_their_way(
    site: Site,
) -> None:
    week = [day("09:00-12:00", "13:00-17:00"), *WEEK[1:4], day("00:00-00:00"), *WEEK[5:]]
    await site.save(
        zone=ZONE,
        week=week,
        place={
            "kind": "Bakery",
            "name": "The Bread & Butter Company",
            "street": "1 <Main>",
            "country": "US",
        },
    )
    await site.add("2030-02-01", "2030-02-10", name="Winter break")
    await site.add("2030-02-04", kind="hours", hours=day("22:00-03:00"), name="Late one")
    await site.add("2030-02-06", kind="usual", name="Open anyway")
    page = (await site.http.get("/hours")).text
    # A week too long for a search result isn't cut short in the middle of a day.
    assert (
        'content="When The Bread &amp; Butter Company is open, and the days that are different."'
        in page
    )
    assert "<title>Hours · Example Studio</title>" in page
    assert "Monday: 9 AM to noon, 1 PM to 5 PM" in page
    assert "Friday: Open 24 hours" in page
    assert "Winter break, February 1 to 10: Closed" in page
    assert "Open anyway, Wednesday, February 6: Open as usual" in page
    assert "<p>The Bread &amp; Butter Company</p>" in page
    assert "1 &lt;Main&gt;" in page
    assert "Open now" not in page  # it would be wrong by the time anyone reads it
    data = _data(page)
    assert {key: data[key] for key in ("@type", "name", "url", "address")} == {
        "@type": "Bakery",
        "name": "The Bread & Butter Company",
        "url": f"{URL}/",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "1 <Main>",
            "addressCountry": "US",
        },
    }
    assert "telephone" not in data

    def spec(opens: str, closes: str, *days: str, **dates: str) -> dict[str, Any]:
        named = {"dayOfWeek": list(days)} if days else dates
        return {"@type": "OpeningHoursSpecification", **named, "opens": opens, "closes": closes}

    assert data["openingHoursSpecification"] == [
        spec("09:00", "12:00", "Monday"),
        spec("13:00", "17:00", "Monday"),
        spec("09:00", "17:00", "Tuesday", "Wednesday", "Thursday"),
        spec("00:00", "23:59", "Friday"),
        spec("18:00", "02:00", "Saturday"),
        spec("00:00", "00:00", "Sunday"),
        spec("00:00", "00:00", validFrom="2030-02-01", validThrough="2030-02-03"),
        spec("22:00", "03:00", validFrom="2030-02-04", validThrough="2030-02-04"),
        spec("00:00", "00:00", validFrom="2030-02-05", validThrough="2030-02-05"),
        spec("00:00", "00:00", validFrom="2030-02-07", validThrough="2030-02-10"),
    ]
    assert f"<loc>{URL}/hours</loc>" in (await site.http.get("/sitemap.xml")).text


async def test_closed_today_until_midnight_there(site: Site) -> None:
    await _open(site)
    site.on(1, 12, 23)  # Saturday, open until 2 AM
    assert (await site.view())["today"] == {
        "on": "2030-01-12",
        "words": "Saturday, January 12",
        "closed": False,
        "note": "",
    }
    await site.switch("2030-01-12", note="The power's out.")
    await site.switch("2030-01-12", note="The power's still out.")  # pressed twice, one row
    shown = await site.shown()
    assert (shown["now"]["open"], shown["now"]["words"], shown["now"]["note"]) == (
        False,
        "Closed today. Opens Monday at 9 AM",
        "The power's still out.",
    )
    # It isn't a day on the list, for anyone.
    assert shown["days"] == [] == (await site.view())["days"]
    assert (await site.view())["today"]["closed"] is True

    site.on(1, 13, 0, 5)
    view = await site.view()
    assert (view["today"]["on"], view["today"]["closed"]) == ("2030-01-13", False)
    assert view["shown"]["now"]["words"] == "Closed now. Opens tomorrow at 9 AM"
    with pytest.raises(Problem) as refused:
        await site.switch("2030-01-12", closed=False)
    assert (refused.value.status, refused.value.code) == (409, "hours.another_day")
    # Turned off when it isn't on changes nothing.
    await site.switch("2030-01-13", closed=False)

    site.on(1, 14)
    await site.switch("2030-01-14")
    assert (await site.shown())["now"]["open"] is False
    await site.switch("2030-01-14", closed=False)
    assert (await site.shown())["now"]["open"] is True


async def test_two_who_save_different_parts_keep_both(site: Site) -> None:
    await _open(site)
    at = (await site.view())["version"]
    await site.save(at, place={"phone": "+44 20 7946 0000"})
    await site.save(at, week=[[]] * 7)
    view = await site.view()
    assert (view["place"]["phone"], view["week"]) == ("+44 20 7946 0000", [[]] * 7)
    assert view["shown"]["place"]["phone_link"] == "tel:+442079460000"
    with pytest.raises(Problem) as refused:
        await site.save(at, week=[day("10:00-16:00")] * 7)
    assert _refused(refused)[0] == "kernel.settings_conflict"


async def test_a_week_that_can_t_be_is_said_by_its_day(site: Site) -> None:
    with pytest.raises(Problem) as refused:
        await site.save(week=WEEK)
    assert _refused(refused) == (
        "hours.not_usable",
        {"zone": ["Say which time zone these are in."]},
    )
    with pytest.raises(Problem) as refused:
        await site.save(zone="Mars/Olympus", week=WEEK)
    assert _refused(refused) == ("hours.not_usable", {"zone": ["There's no such time zone."]})
    week = [
        day("09:00-09:00"),
        day("09:00-13:00", "12:00-17:00"),
        [],
        [],
        [],
        [],
        day("20:00-10:00"),
    ]
    with pytest.raises(Problem) as refused:
        await site.save(zone=ZONE, week=week)
    code, errors = _refused(refused)
    assert (code, errors) == (
        "hours.not_usable",
        {
            "week.0": ["These open and close at the same time."],
            "week.1": ["These hours overlap."],
        },
    )
    week[0] = day("09:00-17:00")
    week[1] = []
    with pytest.raises(Problem) as refused:
        await site.save(zone=ZONE, week=week)
    assert _refused(refused)[1] == {"week.6": ["These run on into Monday's hours."]}
    for zone in ("../../etc/passwd", "/etc/localtime", "America", "\x00"):
        with pytest.raises(Problem) as refused:
            await site.save(zone=zone)
        assert _refused(refused)[0] == "hours.not_usable", zone
    assert (await site.view())["version"] == 0


async def test_days_that_are_different(site: Site) -> None:
    await _open(site)
    await site.add(
        "2030-07-01", "2030-08-31", kind="hours", hours=day("13:00-15:00", "09:00-12:00")
    )
    await site.add("2030-01-07", kind="hours", hours=day("11:00-13:00"), name="Late start")
    assert (await site.shown())["now"]["words"] == "Closed now. Opens at 11 AM"
    [first, summer] = (await site.view())["days"]
    assert (first["name"], first["when"], first["words"]) == (
        "Late start",
        "Monday, January 7",
        "11 AM to 1 PM",
    )
    assert summer["hours"] == day("09:00-12:00", "13:00-15:00")  # in order, however they came
    assert summer["when"] == "July 1 to August 31"

    async with site.database.sessions() as db:
        change = DaySave.model_validate(
            {
                "first": "2030-01-07",
                "last": "2030-01-07",
                "kind": "closed",
                "hours": day("1:00-2:00"),
            }
            | {"hours": day("11:00-13:00")}
        )
        with pytest.raises(Problem) as refused:
            await service.change_day(db, uuid.UUID(first["id"]), change, version=9, by=None)
        assert refused.value.code == "hours.changed"
        await service.change_day(db, uuid.UUID(first["id"]), change, version=1, by=None)
        await db.commit()
    [changed, _] = (await site.view())["days"]
    # Closed has no hours, whatever came with it.
    assert (changed["version"], changed["hours"], changed["words"]) == (2, [], "Closed")
    async with site.database.sessions() as db:
        await service.remove_day(db, uuid.UUID(first["id"]), by=None)
        await db.commit()
        with pytest.raises(Problem) as refused:
            await service.remove_day(db, uuid.UUID(first["id"]), by=None)
        assert refused.value.status == 404
    assert (await site.shown())["now"]["open"] is True


@pytest.mark.parametrize(
    ("sent", "field"),
    [
        ({"first": "2030-01-09", "last": "2030-01-08"}, "last"),
        ({"first": "2030-01-01", "last": "2030-01-06"}, "last"),
        ({"first": "2030-01-09", "last": "2031-01-10"}, "last"),
        ({"first": "2030-01-09", "kind": "hours"}, "hours"),
        ({"first": "2030-01-09", "kind": "hours", "hours": day("09:00-09:00")}, "hours"),
    ],
)
async def test_a_day_that_can_t_be(site: Site, sent: dict[str, Any], field: str) -> None:
    await _open(site)
    with pytest.raises(Problem) as refused:
        await site.add(**sent)
    code, errors = _refused(refused)
    assert (code, list(errors)) == ("hours.not_usable", [field])


async def test_the_same_days_once_and_old_ones_let_go(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _open(site)
    await site.add("2030-01-07", name="Stocktake")
    with pytest.raises(Problem) as refused:
        await site.add("2030-01-07", kind="usual")
    assert (refused.value.status, refused.value.code) == (409, "hours.day_taken")
    # The switch is no such answer: the day keeps its own for when it's turned off.
    await site.switch("2030-01-07")
    monkeypatch.setattr(service, "MAX_DAYS", 2)
    with pytest.raises(Problem) as refused:
        await site.add("2030-01-08")
    assert _refused(refused)[0] == "hours.not_usable"
    site.on(4, 8)  # 91 days on, both are over long enough
    await site.add("2030-04-09")
    async with site.database.sessions() as db:
        assert (await db.scalar(text("SELECT count(*) FROM hours_day"))) == 1


async def test_a_holiday_is_asked_about_until_it_s_answered(site: Site) -> None:
    await _open(site)
    site.on(11, 1)
    ask = (await site.view())["ask"]
    assert [(each["name"], each["when"]) for each in ask] == [
        ("Veterans Day", "Monday, November 11"),
        ("Thanksgiving", "Thursday, November 28"),
        ("The day after Thanksgiving", "Friday, November 29"),
        ("Christmas Eve", "Tuesday, December 24"),
        ("Christmas Day", "Wednesday, December 25"),
        ("New Year's Eve", "Tuesday, December 31"),
        ("New Year's Day", "Wednesday, January 1, 2031"),
        ("Martin Luther King Jr. Day", "Monday, January 20, 2031"),
    ]
    async with site.database.sessions() as db:
        [item] = await service.items(db)
    assert (item.key, item.what) == ("hours.holiday", "Are you open on Monday, November 11?")
    await site.add("2030-11-11", kind="usual", name="Veterans Day")
    await site.add("2030-11-28", "2030-12-01", name="Thanksgiving")
    assert [each["name"] for each in (await site.view())["ask"]][:1] == ["Christmas Eve"]
    async with site.database.sessions() as db:
        assert await service.items(db) == []
    # Easter is a Sunday, when it's closed anyway.
    site.on(4, 10)
    assert "Easter Sunday" not in [each["name"] for each in (await site.view())["ask"]]
    site.on(12, 20)
    async with site.database.sessions() as db:
        [item] = await service.items(db)
    assert item.why == (
        "It's Christmas Eve. Until you say, the site gives your usual hours. 3 more after it."
    )
    await site.save(holidays=False)
    async with site.database.sessions() as db:
        assert await service.items(db) == []
    assert (await site.view())["ask"] == []
