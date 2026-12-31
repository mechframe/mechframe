"""What staff write (contract §2 and §3): one added, changed and taken away, a list
pasted, what's refused and why, and how each stands."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from redirects import addresses, service
from sqlalchemy import text

from kernel import Problem
from kernel.server_copy import Moved, Page

from .conftest import STAFF, Site

pytestmark = pytest.mark.db


async def _change(site: Site, ident: uuid.UUID, old: str, to: str, version: int = 1) -> None:
    async with site.database.sessions() as db:
        await service.change(
            db, ident, old=old, to=to, under=False, rest=False, version=version, by=STAFF
        )
        await db.commit()


async def _remove(site: Site, ident: uuid.UUID) -> None:
    async with site.database.sessions() as db:
        await service.remove(db, ident, by=STAFF)
        await db.commit()


async def test_one_is_kept_as_it_was_written_and_matched_as_it_s_asked(site: Site) -> None:
    await site.add("https://old.example/About%20Us/?x=1", f"{'https://studio.example'}/about")
    [one] = await site.list()
    assert (one["old"], one["to"], one["used"], one["used_at"]) == ("/About Us", "/about", 0, None)
    assert await site.visit("/about%20us") == "/about"
    # The switch that needs the other means nothing alone.
    await site.add("/journal", "/blog", rest=True)
    assert (await site.list())[0]["rest"] is False


async def test_what_can_t_be_used_says_why_by_its_field(site: Site) -> None:
    await site.add("/about-us", "/about")
    assert (await site.refused("about-us", "/about"))["old"]
    assert (await site.refused("/tickets", "http://tickets.example"))["to"]
    same = await site.refused("/ABOUT-us/", "/blog")
    assert same == {"old": ["That old address is on the list already."]}
    for itself in ({}, {"under": True, "rest": True}):
        assert "same address" in (await site.refused("/shop", "/Shop/", **itself))["to"][0]
    circle = await site.refused("/about", "https://www.old-studio.example/about-us")
    assert "circle" in circle["to"][0]
    assert len(await site.list()) == 1


async def test_a_full_list_takes_no_more(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "MAX_REDIRECTS", 1)
    await site.add("/one", "/about")
    assert await site.refused("/two", "/about") == {"old": ["The list is full, at 1."]}


async def test_one_changed_starts_its_count_again_only_when_it_s_another(site: Site) -> None:
    ident = await site.add("/about-us", "/about")
    await site.visit("/about-us")
    await _change(site, ident, "/About-us", "/about")
    [one] = await site.list()
    assert (one["old"], one["used"], one["version"]) == ("/About-us", 1, 2)
    with pytest.raises(Problem) as older:
        await _change(site, ident, "/about-us", "/blog")
    assert (older.value.status, older.value.code) == (409, "redirects.changed")
    await site.visit("/who-we-are")
    await _change(site, ident, "/who-we-are", "/about", version=2)
    [one] = await site.list()
    assert (one["old"], one["used"], one["used_at"]) == ("/who-we-are", 0, None)
    assert await site.missed() == {}
    with pytest.raises(Problem) as refused:
        await _change(site, ident, "/who-we-are", "blog", version=3)
    assert (refused.value.status, list(refused.value.errors or {})) == (422, ["to"])


async def test_one_taken_away_is_gone(site: Site) -> None:
    ident = await site.add("/about-us", "/about")
    await _remove(site, ident)
    assert await site.list() == []
    assert await site.visit("/about-us") is None
    for ask in (_remove(site, ident), _change(site, ident, "/a", "/about")):
        with pytest.raises(Problem) as gone:
            await ask
        assert (gone.value.status, gone.value.code) == (404, "redirects.redirect_not_found")


async def test_one_that_keeps_others_out_of_a_circle_stays(site: Site) -> None:
    await site.add("/a", "/b/c")
    keeps = await site.add("/b/c", "/about")
    await site.add("/b", "/a", under=True)
    with pytest.raises(Problem) as needed:
        await _remove(site, keeps)
    assert (needed.value.status, needed.value.code) == (409, "redirects.needed")
    with pytest.raises(Problem) as moved:
        await _change(site, keeps, "/elsewhere", "/about")
    assert moved.value.status == 422
    assert len(await site.list()) == 3


async def test_two_saves_at_once_can_t_make_a_circle(site: Site) -> None:
    made = await asyncio.gather(site.add("/a", "/b"), site.add("/b", "/a"), return_exceptions=True)
    assert sorted(type(each).__name__ for each in made) == ["Problem", "UUID"]


async def test_what_was_done_is_in_the_log_without_the_addresses(site: Site) -> None:
    ident = await site.add("/about-us", "/about")
    await _change(site, ident, "/about-us", "/blog")
    await _remove(site, ident)
    await site.paste("/one, /about", save=True)
    async with site.database.sessions() as db:
        rows = await db.execute(
            text(
                "SELECT action, details FROM kernel_audit_event WHERE actor_id = :who "
                "AND (target_id = :one OR action = 'redirects.list.added') "
                "ORDER BY at DESC, id DESC LIMIT 4"
            ),
            {"who": STAFF, "one": str(ident)},
        )
        found = {row.action: row.details for row in rows}
    assert set(found) == {
        "redirects.redirect.added",
        "redirects.redirect.changed",
        "redirects.redirect.removed",
        "redirects.list.added",
    }
    assert "about" not in str(found)


# --- a pasted list --------------------------------------------------------------------------------


async def test_a_list_is_read_first_and_saved_when_asked(site: Site) -> None:
    await site.add("/here", "/about")
    pasted = "\r\n".join(
        [
            "/about-us, /about",
            "",
            "https://old.example/news/\t/blog\t301",
            '"/Our Menu";"/shop"',
            "/tickets https://tickets.example/",
            "old,new",
            "/one /two /three",
            "/just-the-old",
            "/half,",
            "/about-us/ /blog",
            "/here /blog",
            "/loop-a /loop-b",
            "/loop-b /loop-a",
        ]
    )
    read = await site.paste(pasted)
    assert (read["good"], read["saved"]) == (5, 0)
    lines = {each["number"]: each for each in read["lines"]}
    good = [(each["old"], each["to"]) for each in read["lines"] if each["problem"] is None]
    assert good == [
        ("/about-us", "/about"),
        ("/news", "/blog"),
        ("/Our Menu", "/shop"),
        ("/tickets", "https://tickets.example/"),
        ("/loop-a", "/loop-b"),
    ]
    assert 2 not in lines  # an empty line is no line, and the rest keep their numbers
    for number, why in (
        (6, "Start it with /"),
        (7, "a comma"),
        (8, "a comma"),
        (9, "a comma"),
        (10, "already"),
        (11, "already"),
        (13, "circle"),
    ):
        assert why in lines[number]["problem"], number
    assert len(await site.list()) == 1

    saved = await site.paste(pasted, save=True)
    assert saved["saved"] == 5
    assert [each["old"] for each in await site.list()] == [
        "/about-us",
        "/news",
        "/Our Menu",
        "/tickets",
        "/loop-a",
        "/here",
    ]
    assert (await site.paste(pasted, save=True))["saved"] == 0


async def test_a_spreadsheet_s_quotes_keep_what_s_in_them(site: Site) -> None:
    lines = (
        '"/menu, old","/shop?tags=a,b"',
        '"/a;b"; "/about"',
        '"/a, ""b""";"/about"',
        '"/old";"/shop?tags=a,b"',
        "/older;/shop?tags=a,b",
        "/oldest,/shop?tags=a;b",
        '"/a,c"\t/shop?tags=a,b',
        "/plain,/about,a note",
    )
    read = await site.paste("\n".join(lines))
    assert [(each["old"], each["to"], each["problem"]) for each in read["lines"]] == [
        ("/menu, old", "/shop?tags=a,b", None),
        ("/a;b", "/about", None),
        ('/a, "b"', "/about", None),
        ("/old", "/shop?tags=a,b", None),
        ("/older", "/shop?tags=a,b", None),
        ("/oldest", "/shop?tags=a;b", None),
        ("/a,c", "/shop?tags=a,b", None),
        ("/plain", "/about", None),
    ]
    for line in ('"/open,/about', f"/{'a' * 200_000},/about"):
        [said] = (await site.paste(line))["lines"]
        assert "a comma" in said["problem"]


async def test_a_list_too_long_is_refused_whole(site: Site) -> None:
    with pytest.raises(Problem) as long:
        await site.paste("\n".join(f"/old-{n} /about" for n in range(1001)), save=True)
    assert (long.value.status, long.value.code) == (422, "redirects.list_too_long")
    assert "1,001 lines" in long.value.detail
    whole = await site.paste("\n".join(f"/old-{n} /about" for n in range(1000)), save=True)
    assert whole["saved"] == 1000


# --- the list ------------------------------------------------------------------------------------


async def test_a_long_way_that_ends_at_a_page_goes_somewhere(site: Site) -> None:
    last = addresses.MOST_MOVES - 2
    await site.add(f"/step-{last}", "/about")
    for step in reversed(range(last)):
        await site.add(f"/step-{step}", f"/step-{step + 1}")
    # A last slash is taken off by a move of the site's own, of a path decoded already.
    site.held["/blog/100%41"] = Page("All of it", "Every bit.", [])
    await site.add("/all", "/blog/100%2541/")
    assert {each["trouble"] for each in await site.list()} == {None}


async def test_the_list_says_what_isn_t_used_and_what_goes_nowhere(site: Site) -> None:
    site.held["/blog/old-name"] = Moved("/blog/spring")
    site.held["/blog/round"] = Moved("/blog/round")
    for old, to in (
        ("/fine", "/about"),
        ("/through-another", "/fine"),
        ("/through-a-post", "/blog/old-name?x=1#top"),
        ("/away", "https://other.example/"),
        ("/away-again", "/away"),
        ("/shop", "/about"),
        ("/lost", "/nothing"),
        ("/lost-again", "/lost"),
        ("/round", "/blog/round"),
    ):
        await site.add(old, to)
    await site.add("/blog", "/nothing-either", under=True)
    await site.add("/journal", "/products", under=True, rest=True)
    stands = {each["old"]: each["trouble"] for each in await site.list()}
    assert stands == {
        "/fine": None,
        "/through-another": None,
        "/through-a-post": None,
        "/away": None,
        "/away-again": None,
        "/shop": "not_used",
        "/lost": "nowhere",
        "/lost-again": "nowhere",
        "/round": "nowhere",
        "/blog": "nowhere",
        "/journal": None,
    }


async def test_the_list_by_the_page_and_searched(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "PAGE_SIZE", 2)
    await site.paste("\n".join(f"/old-{n} /about" for n in range(5)), save=True)
    seen: list[str] = []
    cursor = None
    async with site.database.sessions() as db:
        while True:
            found = await service.page(db, q=None, cursor=cursor)
            seen += [each["old"] for each in found["items"]]
            cursor = found["next_cursor"]
            if cursor is None:
                break
    assert seen == [f"/old-{n}" for n in range(5)]
    await site.add("/100%_real", "/blog")
    assert [each["old"] for each in await site.list(q="%_")] == ["/100%_real"]
    assert [each["old"] for each in await site.list(q=" BLOG ")] == ["/100%_real"]
    assert len(await site.list(q="\x00")) == 2
    for wrong in ("x", "~", f"2026-12-31T00:00:00~{uuid.uuid4()}", "2026-12-31T00:00:00+00:00~x"):
        with pytest.raises(Problem) as refused:
            await site.list(cursor=wrong)
        assert refused.value.status == 422
