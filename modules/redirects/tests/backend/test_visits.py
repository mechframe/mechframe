"""Old addresses asked for by a person, a search engine and a script (contract §3 and
§4): where each is sent, and what's written down of it."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from redirects import service
from redirects.jobs import tidy
from sqlalchemy import func, select, text

from kernel import clock, jobs, server_copy
from kernel.email import LogMailer
from kernel.server_copy import Moved, Page

from .conftest import Site

pytestmark = pytest.mark.db
DAY = 24 * 60 * 60.0


async def test_an_old_address_lands_and_a_page_always_wins(site: Site) -> None:
    await site.add("/about-us", "/about")
    await site.add("/journal", "/blog", under=True, rest=True)
    await site.add("/journal/first", "/about")
    await site.add("/blog/spring", "/about")
    assert await site.visit("/About-Us?from=mail") == "/about?from=mail"
    # The kernel takes a last slash off first, as it does for every address.
    assert await site.visit("/about-us/") == "/about-us"
    assert await site.visit("/journal/spring") == "/blog/spring"
    assert await site.visit("/journal/first") == "/about"
    assert await site.visit("/journal") == "/blog"
    assert await site.visit("/blog/spring") == "here"
    # A page a module draws, whose own thing is gone.
    assert await site.visit("/blog/autumn") is None
    await site.add("/blog/autumn", "/blog/spring")
    assert await site.visit("/blog/autumn") == "/blog/spring"


async def test_one_to_another_site_takes_no_query_along(site: Site) -> None:
    await site.add("/tickets", "https://tickets.example/us?ref=studio")
    assert await site.visit("/tickets?code=secret") == "https://tickets.example/us?ref=studio"


async def test_uses_are_counted_for_visits_alone(site: Site) -> None:
    await site.add("/about-us", "/about")
    for who in ("person", "person", "search", "script"):
        assert await site.visit("/about-us", who) == "/about"
    async with site.database.sessions() as db:
        read = await server_copy.read(db, "/about-us")
        await db.commit()
    assert (read.kind, read.to, read.found) == ("moved", "/about", True)
    [one] = await site.list()
    assert one["used"] == 3
    assert one["used_at"] is not None


async def test_what_isn_t_here_is_counted_by_address_alone(site: Site) -> None:
    for path, who in (
        ("/Old-Menu?table=4", "person"),
        ("/old-menu/", "person"),
        ("/old-menu", "search"),
        ("/old-menu", "person"),
        ("/old-menu", "script"),
        ("/.env", "person"),
        ("/team/sam@mail.example", "person"),
        ("/a%00b", "person"),
        ("/about", "person"),
    ):
        await site.visit(path, who)
    assert await site.counted() == {"/old-menu": (2, 1)}
    async with site.database.sessions() as db:
        found = await db.execute(text("SELECT * FROM redirects_missed"))
        assert set(found.keys()) == {
            "path",
            "people",
            "searches",
            "first_at",
            "last_at",
            "week",
            "week_from",
            "left",
        }


async def test_a_path_no_address_can_have_is_nowhere(site: Site) -> None:
    async with site.database.sessions() as db:
        assert await service.find(db, "/a\x00b", "person") is None
        await db.commit()
    assert await site.counted() == {}


async def test_only_so_many_are_kept_and_a_known_one_still_counts(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MAX_MISSED", 2)
    for path in ("/one", "/two", "/three", "/one"):
        await site.visit(path)
    assert await site.counted() == {"/one": (2, 0), "/two": (1, 0)}


async def test_the_list_is_what_still_leads_nowhere(site: Site) -> None:
    for path in ("/menu", "/menu", "/hours", "/news", "/news/1", "/news/2"):
        await site.visit(path)
    assert list(await site.missed()) == ["/menu", "/hours", "/news", "/news/1", "/news/2"]
    # A page made since, one sent on, and one left.
    site.held["/hours"] = Page("Hours", "When we're open.", [])
    await site.add("/news", "/blog", under=True)
    assert await site.visit("/hours") is None  # the site's routes don't have it
    async with site.database.sessions() as db:
        await service.leave(db, "/Menu/")
        await service.leave(db, "/never-asked\x00")
        await db.commit()
    assert await site.missed() == {"/hours": (2, 0)}
    await site.visit("/menu")
    assert (await site.counted())["/menu"] == (3, 0)
    assert await site.missed() == {"/hours": (2, 0)}


async def test_one_no_redirect_takes_keeps_its_count(site: Site) -> None:
    for path in ("/menu/all", "/menu/all", "/menu/today", "/menu"):
        await site.visit(path)
    # All of the menu goes to one page, which isn't there yet itself.
    await site.add("/menu", "/menu/all", under=True)
    assert await site.missed() == {"/menu/all": (2, 0)}


async def test_a_blog_post_written_at_a_missed_address_takes_it_off(site: Site) -> None:
    await site.visit("/blog/winter")
    assert await site.missed() == {"/blog/winter": (1, 0)}
    site.held["/blog/winter"] = Moved("/blog/spring")
    assert await site.missed() == {}


async def test_five_times_in_a_week_is_on_the_dashboard(site: Site) -> None:
    for _ in range(4):
        await site.visit("/menu")
    assert await site.says() == []
    await site.visit("/menu", "search")
    [(what, why)] = await site.says()
    assert what == "People keep asking for an address that isn't here"
    assert why == "/menu was asked for 5 times in a week, and there's no page."
    for _ in range(6):
        await site.visit("/hours")
    [(what, why)] = await site.says()
    assert what == "People keep asking for addresses that aren't here"
    assert why.startswith("/hours was asked for 6 times")
    await site.add("/hours", "/about")
    async with site.database.sessions() as db:
        await service.leave(db, "/menu")
        await db.commit()
    assert await site.says() == []


async def test_what_leads_somewhere_since_takes_nobody_s_place(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The most asked for have a page by now: what still leads nowhere is said all the same."""
    monkeypatch.setattr(service, "MISSED_SHOWN", 2)
    made = [f"/blog/new-{each}" for each in range(6)]
    for path in (*made * 7, *("/menu",) * 6, *("/hours",) * 5, "/news"):
        await site.visit(path)
    assert list(await site.missed()) == made[:2]
    for path in made:
        site.held[path] = Moved("/blog/spring")
    assert await site.missed() == {"/menu": (6, 0), "/hours": (5, 0)}
    [(what, why)] = await site.says()
    assert what == "People keep asking for addresses that aren't here"
    assert why.startswith("/menu was asked for 6 times")


async def test_a_week_starts_again(site: Site) -> None:
    for _ in range(5):
        await site.visit("/menu")
    clock.advance(8 * DAY)
    assert await site.says() == []
    await site.visit("/menu")
    assert await site.says() == []
    for _ in range(4):
        await site.visit("/menu")
    assert len(await site.says()) == 1
    assert await site.counted() == {"/menu": (10, 0)}


async def test_the_night_lets_go_of_the_old_and_the_least_asked(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "KEEP_MISSED", 2)
    for _ in range(9):
        await site.visit("/long-ago")
    clock.advance(91 * DAY)
    for path in ("/once", "/twice", "/twice", "/thrice", "/thrice", "/thrice"):
        await site.visit(path)
    night = jobs.Context(uuid.uuid4(), "redirects.tidy", 1, site.database, LogMailer())
    for _ in range(2):
        await tidy.run(night, {})
    assert set(await site.counted()) == {"/twice", "/thrice"}


#: How many of this database's sessions wait for another's lock.
WAITS = (
    "SELECT count(*) FROM pg_stat_activity"
    " WHERE wait_event_type = 'Lock' AND datname = current_database()"
)


async def test_two_who_ask_at_once_are_both_counted(site: Site) -> None:
    async with site.database.sessions() as one, site.database.sessions() as other:
        await service.find(one, "/menu", "person")
        late = asyncio.create_task(service.find(other, "/menu", "search"))
        # The other's insert is held up by the first's before that one's let go.
        async with site.database.sessions() as db:
            for _ in range(500):
                if await db.scalar(text(WAITS)):
                    break
                await db.rollback()  # it's read afresh in a new transaction alone
                await asyncio.sleep(0.02)
            else:
                pytest.fail("the second never waited for the first")
        await one.commit()
        await late
        await other.commit()
    async with site.database.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(service.Missed)) == 1
    assert await site.counted() == {"/menu": (1, 1)}
