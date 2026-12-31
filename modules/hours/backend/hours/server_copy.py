"""hours: its page, readable by crawlers that run no JavaScript (kernel.server_copy, SPEC.md
section 9, decision 0041), from the words the API gives.

Whether it's open this minute isn't in it: a search engine keeps what it read for days.
Its JSON-LD is the place, a `LocalBusiness` or the kind it is, with the week, and each day
that isn't like it by its dates, as Google's page on local businesses has them
(developers.google.com/search/docs/appearance/structured-data/local-business, read
2026-12-31): a closed day opens and closes at 00:00, a whole day closes at 23:59, and
hours past midnight are one stretch.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from hours import service
from hours import when as clockwork
from hours.schemas import Place
from hours.when import ALL_DAY, DAYS, Calendar, Hours, Stretch
from kernel import clock, server_copy

HEADING = "Hours"


def _coming(each: Mapping[str, Any]) -> str:
    named = f"{each['name']}, {each['when']}" if each["name"] else str(each["when"])
    return f"{named}: {each['words']}" + (f". {each['note']}" if each["note"] else "")


class HoursPage(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        found = await service.calendar(db)
        if found is None:
            return None
        site = await server_copy.identity(db)
        shown = await service.shown(db)
        place = shown["place"]
        where = [server_copy.p(line) for line in place["lines"]]
        if place["phone"]:
            where.append(server_copy.p(place["phone"]))
        if where and place["name"]:
            where.insert(0, server_copy.p(place["name"]))
        if place["directions"]:
            where.append(server_copy.p(server_copy.link("Directions", place["directions"])))
        coming = [_coming(each) for each in shown["days"]]
        kept = await service.settings(db)
        return server_copy.Page(
            f"{HEADING} · {site.name}" if site.name else HEADING,
            shown["description"],
            [
                server_copy.h1(HEADING),
                (
                    server_copy.section(server_copy.h2("Coming up"), server_copy.ul(*coming))
                    if coming
                    else None
                ),
                server_copy.section(
                    server_copy.h2("The week"),
                    server_copy.ul(*(f"{each['day']}: {each['words']}" for each in shown["week"])),
                ),
                server_copy.section(server_copy.h2("Find us"), *where) if where else None,
            ],
            data=(place_data(found, kept.place, site, found.today(clock.now())),),
        )

    async def sitemap(self, db: AsyncSession) -> Sequence[server_copy.Entry]:
        shown = await service.shown(db)
        if not shown["set"]:
            return []
        return [server_copy.Entry(service.PATH, title=HEADING, description=shown["description"])]


def _times(each: Stretch | None) -> dict[str, str]:
    if each is None:
        return {"opens": "00:00", "closes": "00:00"}
    closes = "23:59" if each == ALL_DAY else clockwork.clock(each.closes)
    return {"opens": clockwork.clock(each.opens), "closes": closes}


def _spec(each: Stretch | None, **more: Any) -> dict[str, Any]:
    return {"@type": "OpeningHoursSpecification", **more, **_times(each)}


def _stretches(day: Hours) -> tuple[Stretch | None, ...]:
    return day or (None,)


def opening_hours(found: Calendar, today: date) -> list[dict[str, Any]]:
    """The week, the days with the same hours together, then each run of days ahead that
    isn't like it."""
    alike: dict[Stretch | None, list[str]] = {}
    for name, day in zip(DAYS, found.week, strict=True):
        for each in _stretches(day):
            alike.setdefault(each, []).append(name)
    week = [_spec(each, dayOfWeek=names) for each, names in alike.items()]
    runs = [
        _spec(each, validFrom=first.isoformat(), validThrough=last.isoformat())
        for first, last, special in found.runs(today, today + timedelta(days=365))
        if special.kind != "usual"
        for each in _stretches(special.hours)
    ]
    return week + runs


def place_data(
    found: Calendar, place: Place, site: server_copy.Identity, today: date
) -> dict[str, Any]:
    """The place as schema.org has it, with only what staff filled in."""
    data: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": place.kind,
        "name": place.name or site.name,
        "url": f"{site.url}/",
    }
    if site.logo:
        data["image"] = server_copy.absolute(site.logo, site.url)
    if place.street or place.city:
        address = {
            "streetAddress": place.street,
            "addressLocality": place.city,
            "addressRegion": place.region,
            "postalCode": place.postal_code,
            "addressCountry": place.country,
        }
        data["address"] = {
            "@type": "PostalAddress",
            **{key: value for key, value in address.items() if value},
        }
    if place.phone:
        data["telephone"] = place.phone
    data["openingHoursSpecification"] = opening_hours(found, today)
    return data


PAGES: server_copy.Pages | None = HoursPage()
