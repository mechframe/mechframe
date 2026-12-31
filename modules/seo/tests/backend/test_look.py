"""The look (contract §2 and §6): each fault on a page that has it and not on one
that hasn't, what two pages share, a page that breaks or goes, and the look that
follows a change."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from seo import faults, service
from seo.models import SeoLook
from seo.schemas import Fault
from sqlalchemy import select, text

from kernel import Problem, clock, events, server_copy
from kernel import settings as kernel_settings
from kernel.server_copy import Moved, cleaned, h1, h2, p

from .conftest import Site, page

pytestmark = pytest.mark.db


async def _jobs(site: Site) -> list[str]:
    async with site.database.sessions() as db:
        rows = await db.execute(
            text("SELECT name FROM kernel_job WHERE name LIKE 'seo.%' AND state = 'queued'")
        )
        return sorted(row.name for row in rows)


async def _card(site: Site, address: str) -> None:
    async with site.database.sessions() as db:
        form = await kernel_settings.form(db, "kernel.site")
        await kernel_settings.save(
            db, "kernel.site", {"card_image": address}, version=form["version"]
        )


def test_the_answers_name_every_fault_there_is() -> None:
    assert set(Fault.__args__) == set(faults.FAULTS)
    assert faults.FAULTS["closed"] > sum(faults.FAULTS.values()) - faults.FAULTS["closed"]


# --- what a page lacks -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "wrong"),
    [
        ({}, []),
        ({"title": " ", "words": [h1("About"), p("Words.")]}, ["title"]),
        ({"description": ""}, ["description"]),
        ({"words": [p("Words with nothing over them.")]}, ["heading"]),
        ({"words": [h1("Over nothing"), h2("At all")]}, ["words"]),
        ({"image": None}, ["picture"]),
        ({"noindex": True}, ["hidden"]),
        ({"title": "a" * 71}, ["long_title"]),
        ({"title": "a" * 70}, []),
        ({"description": "a" * 161}, ["long_description"]),
        ({"description": "a" * 160}, []),
    ],
    ids=lambda given: str(given)[:40],
)
async def test_each_fault_is_seen_and_no_other(
    site: Site, given: dict[str, Any], wrong: list[str]
) -> None:
    site.held["/about"] = page(**given)
    await site.look()
    assert await site.faults("/about") == wrong
    assert await site.faults("/") == []


async def test_a_picture_in_the_words_that_says_nothing_is_counted(site: Site) -> None:
    said = (
        '<p>Look: <img src="/a.png" alt="A cat"> <img src="/b.png"> <img src="/c.png" alt=" "></p>'
    )
    site.held["/about"] = page(words=[h1("About"), cleaned(said)])
    await site.look()
    row = await site.row("/about")
    assert (row["faults"], row["unsaid"], row["words"]) == (["alt"], 2, 1)


async def test_the_sites_card_is_not_a_fault(site: Site) -> None:
    site.held["/about"] = page(image=None)
    await _card(site, "/card.png")
    try:
        await site.look()
        row = await site.row("/about")
        assert (row["faults"], row["image_from"]) == ([], "site")
        assert row["image"].endswith("/card.png")
    finally:
        await _card(site, "")


async def test_the_same_title_is_told_of_both_pages_until_one_changes(site: Site) -> None:
    site.held["/about"] = page("home", description="Another one.")
    await site.look()
    row = await site.row("/about")
    assert (row["faults"], row["same_title_as"]) == (["same_title"], ["/"])
    assert (await site.row("/"))["same_title_as"] == ["/about"]

    site.held["/about"] = page()
    async with site.database.sessions() as db:
        changed = await service.look_at(db, "/about")
        await db.commit()
    assert changed["faults"] == []
    assert await site.faults("/") == []  # the other page's too, though nobody looked at it


async def test_the_same_description_names_three_others_at_most(site: Site) -> None:
    for n in range(5):
        site.held[f"/more/{n}"] = page(f"Page {n}", description="All the same.")
    await site.look()
    row = await site.row("/more/2")
    assert row["faults"] == ["same_description"]
    assert row["same_description_as"] == ["/more/0", "/more/1", "/more/3"]


# --- pages that don't open -----------------------------------------------------------------------


async def test_a_page_that_doesnt_open_is_told_first_and_stops_nothing(site: Site) -> None:
    site.held |= {
        "/more/gone": None,
        "/more/moved": Moved("/about"),
        "/more/broken": KeyError("in its code"),
        "/more/bare": page("Bare", description="", image=None),
    }
    await site.look()
    pages = await site.pages()
    told = {each["path"]: (each["kind"], each["status"]) for each in pages[:3]}
    assert told == {
        "/more/gone": ("none", 404),
        "/more/moved": ("moved", 301),
        "/more/broken": ("failed", 500),
    }
    assert [each["path"] for each in pages[3:]] == ["/more/bare", "/", "/about"]
    assert next(each for each in pages if each["kind"] == "moved")["moved_to"] == "/about"
    assert [each["path"] for each in await site.pages(show="closed")] == [
        "/more/broken",
        "/more/gone",
        "/more/moved",
    ]
    found = await site.site()
    assert (found["pages"], found["ready"]) == (6, 2)
    assert found["faults"] == {"closed": 3, "description": 1, "picture": 1}


async def test_a_page_no_longer_listed_leaves_with_the_next_look(site: Site) -> None:
    await site.look()
    del site.held["/about"]
    await site.look()
    assert [each["path"] for each in await site.pages()] == ["/"]
    async with site.database.sessions() as db:
        with pytest.raises(Problem, match="isn't one the site lists"):
            await service.look_at(db, "/about")


async def test_a_look_takes_so_many_pages_and_says_how_many_it_left(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MAX_PAGES", 1)
    site.held["/more/" + "a" * 500] = page("Too long an address")
    await site.look()
    assert [each["path"] for each in await site.pages()] == ["/"]
    assert (await site.site())["looked"]["left_out"] == 2


# --- the list --------------------------------------------------------------------------------------


async def test_the_list_is_filtered_searched_and_paged(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.held |= {f"/more/{n}": page(f"Song {n}", image=None) for n in range(3)}
    await site.look()

    async def paths(**asked: Any) -> list[str]:
        return [each["path"] for each in await site.pages(**asked)]

    assert await paths(show="to_fix") == ["/more/0", "/more/1", "/more/2"]
    assert await paths(show="ready") == ["/", "/about"]
    assert await paths(show="picture", q="song 1") == ["/more/1"]
    assert await paths(q="ABOUT") == ["/about"]
    assert await paths(q="100%") == []

    monkeypatch.setattr(service, "PAGE_SIZE", 2)
    seen: list[str] = []
    cursor = None
    async with site.database.sessions() as db:
        for _ in range(3):
            found = await service.pages(db, show=None, q=None, cursor=cursor)
            seen += [each["path"] for each in found["items"]]
            cursor = found["next_cursor"]
    assert seen == ["/more/0", "/more/1", "/more/2", "/", "/about"]
    assert cursor is None


@pytest.mark.parametrize("cursor", ["", "x", "5", "5~about", "-1~/a", "1234567~/a", "²~/a"])
async def test_a_cursor_that_isnt_one_is_refused(site: Site, cursor: str) -> None:
    async with site.database.sessions() as db:
        if not cursor:
            assert (await service.pages(db, show=None, q=None, cursor=cursor))["items"] == []
            return
        with pytest.raises(Problem) as refused:
            await service.pages(db, show=None, q=None, cursor=cursor)
    assert refused.value.status == 422


# --- when it looks -----------------------------------------------------------------------------------


async def test_a_look_asked_for_is_running_until_its_done(site: Site) -> None:
    before = (await site.site())["looked"]
    assert (before["at"], before["running"]) == (None, False)
    async with site.database.sessions() as db:
        await service.ask(db)
        await service.ask(db)
        await db.commit()
    assert (await site.site())["looked"]["running"]
    assert await _jobs(site) == ["seo.look"]
    await site.work()
    after = (await site.site())["looked"]
    assert after["at"] is not None
    assert not after["running"]
    assert await _jobs(site) == []


async def test_something_gone_live_is_looked_at_a_minute_later(site: Site) -> None:
    async with site.database.sessions() as db:
        gone_live = events.ContentPublished(type="blog.post", id=uuid.uuid4())
        await events.emit(db, "kernel.content.published", gone_live)
        await db.commit()
    await site.work()
    assert await site.pages() == []
    # Nobody waits on it meanwhile: staff may still ask for one now.
    assert not (await site.site())["looked"]["running"]
    clock.advance(61)
    try:
        await site.work()
    finally:
        clock.reset()
    assert len(await site.pages()) == 2


async def test_a_change_while_it_reads_is_looked_at_after(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = server_copy.read

    async def changed_meanwhile(db: Any, path: str) -> server_copy.Read:
        found = await real(db, path)
        if path == "/":
            async with site.database.sessions() as other:
                await service.ask(other, soon=True)
                await other.commit()
        return found

    monkeypatch.setattr(server_copy, "read", changed_meanwhile)
    await service.look(site.database.sessions)
    assert await _jobs(site) == ["seo.look", "seo.look"]  # the one asked for, and the one after


async def test_a_look_that_never_said_it_ended_is_let_go(site: Site) -> None:
    async with site.database.sessions() as db:
        await service.ask(db)
        await db.commit()
    clock.advance(service.LOOK_TIMEOUT + 1)
    try:
        assert not (await site.site())["looked"]["running"]
    finally:
        clock.reset()


async def test_a_worker_not_told_the_pages_says_so(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server_copy, "_served", server_copy._Served())
    await service.look(site.database.sessions)
    looked = (await site.site())["looked"]
    assert (looked["failed"], looked["running"]) == ("not_served", False)


async def test_a_look_that_breaks_says_so_and_the_next_puts_it_right(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(db: object) -> list[server_copy.Listed]:
        raise RuntimeError("the sitemap's own fault")

    with monkeypatch.context() as patched:
        patched.setattr(server_copy, "listed", broken)
        with pytest.raises(RuntimeError):
            await service.look(site.database.sessions)
    assert (await site.site())["looked"]["failed"] == "error"
    await site.look()
    assert (await site.site())["looked"]["failed"] is None


async def test_one_row_says_how_the_look_went(site: Site) -> None:
    await site.look()
    await site.look()
    async with site.database.sessions() as db:
        assert len(list(await db.scalars(select(SeoLook)))) == 1


# --- the Dashboard ----------------------------------------------------------------------------------


async def test_the_dashboard_hears_of_pages_that_dont_open_or_say_nothing(site: Site) -> None:
    async def cards() -> list[tuple[str, str]]:
        async with site.database.sessions() as db:
            return [(item.key, item.what) for item in await service.items(db)]

    await site.look()
    assert await cards() == []
    site.held |= {"/more/gone": None, "/more/bare": page("Bare", description="")}
    await site.look()
    assert await cards() == [
        ("seo.closed", "A page Google is told about doesn't open"),
        ("seo.bare", "A page has no title or description for Google"),
    ]
    site.held |= {"/more/gone2": None, "/more/bare2": page("Bare 2", description="", image=None)}
    await site.look()
    assert [what for _, what in await cards()] == [
        "2 pages Google is told about don't open",
        "2 pages have no title or description for Google",
    ]
