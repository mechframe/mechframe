"""A site looked at: what's believed broken, when, and who hears of it (contract §2)."""

from __future__ import annotations

import asyncio
import json
import math
import time
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from site_watch import asking, service, verdict, words

from harness.fake_outside import Says
from kernel import clock, rehearsal

from .conftest import IANA, REGISTRY, SHOP, Watch, html, runs_out

pytestmark = pytest.mark.db

REHEARSALS = "/api/kernel/rehearsals"
CONTACT = {"key": "contact.message", "label": "The contact form"}
CHECKOUT = {"key": "shop.checkout", "label": "The checkout"}


def _forms(watch: Watch, *forms: dict[str, str]) -> None:
    watch.says(REHEARSALS, Says(kind="application/json", body=json.dumps({"items": forms})))


def _tried(watch: Watch, key: str, worked: bool | None) -> None:
    said = {True: "true", False: "false", None: "null"}[worked]
    watch.says(f"{REHEARSALS}/{key}", Says(kind="application/json", body=f'{{"worked": {said}}}'))


# --- a site that's fine ---------------------------------------------------------------------


async def test_the_first_look_picks_the_pages_nearest_the_top(watch: Watch) -> None:
    listed = [
        "/",
        "/blog/one",
        "/feed.xml",
        "/music",
        "/blog",
        "/shop",
        "/about",
        "/art",
        "/blog/two",
    ]
    watch.says(
        "/sitemap.xml",
        Says(body="".join(f"<url><loc>{SHOP}{each}</loc></url>" for each in listed)),
    )
    await watch.add()
    await watch.look()
    found = await watch.opened()
    assert found["paths"] == ["/music", "/blog", "/shop", "/about", "/art"]
    assert found["version"] == 2  # its name saved from a page read before this keeps them
    assert found["state"] == "good"
    assert not watch.told
    # The home page first, then the rest, the certificate and the domain.
    kinds = [(each["kind"], each["key"]) for each in found["checks"]]
    assert kinds[0] == ("page", "/")
    assert kinds[-2:] == [("certificate", ""), ("domain", "")]
    assert {each["state"] for each in found["checks"]} == {"good"}


async def test_a_sitemap_of_sitemaps_and_then_none_at_all(watch: Watch) -> None:
    inner = Says(body=f"<urlset><loc>{SHOP}/one</loc><loc>https://other.example/x</loc></urlset>")
    watch.says("/sitemap.xml", f"<sitemapindex><loc>{SHOP}/pages.xml</loc></sitemapindex>")
    watch.says("/pages.xml", inner)
    await watch.add()
    await watch.look()
    assert (await watch.opened())["paths"] == ["/one"]

    watch.says("", html(), at="https://www.links.example/")
    links = '<a href="/a/deep/one">x</a><a href="/top">x</a><a href="https://y.example/">x</a>'
    watch.says("/", html(body=links), at="https://links.example")
    watch.says("/sitemap.xml", 404, at="https://links.example")
    await watch.add("links.example")
    await watch.look()
    assert (await watch.opened())["paths"] == ["/top", "/a/deep/one"]


async def test_a_page_typed_with_the_address_is_the_one_that_s_watched(watch: Watch) -> None:
    await watch.add("https://shop.example/tickets")
    await watch.look()
    assert (await watch.opened())["paths"] == ["/tickets"]


async def test_a_page_s_address_is_kept_just_as_it_was_typed(watch: Watch) -> None:
    """Made plain, one that holds a `/` or a `?` of its own would be another page."""
    await watch.add("https://shop.example/a%2Fb%3Fc?from=mail")
    assert (await watch.opened())["paths"] == ["/a%2Fb%3Fc"]


# --- once isn't broken ------------------------------------------------------------------------


async def test_it_s_broken_once_it_s_found_twice_and_mended_the_same_way(watch: Watch) -> None:
    await watch.add()
    await watch.look()
    watch.says("/", 503)

    await watch.look(after=300)
    assert (await watch.opened())["state"] == "good"
    assert (await watch.opened())["checks"][0]["again"] is True
    assert not watch.told
    assert await watch.waiting("again")

    await watch.look("again", after=61)
    found = await watch.opened()
    assert (found["state"], found["says"]) == (
        "broken",
        "The home page doesn't open: the site answers with an error (error 503).",
    )
    assert watch.heard() == [
        "shop.example: The home page doesn't open: the site answers with an error (error 503)"
    ]
    # Still broken: nobody is told again.
    await watch.look(after=300)
    assert not await watch.waiting("again")
    assert not watch.told

    watch.fine("/")
    await watch.look(after=300)
    assert (await watch.opened())["state"] == "broken"
    assert await watch.waiting("again")
    await watch.look("again", after=61)
    found = await watch.opened()
    assert found["state"] == "good"
    [(key, said)] = watch.told
    assert key == "site-watch.mended"
    assert said["headline"] == "shop.example: it works again"
    # From the first look that found it, to the last that found it well.
    assert "It lasted 12 minutes." in str(said["what"])
    assert said["rest"] == "Nothing else is wrong."
    assert await watch.troubles() == [
        ("The home page doesn't open: the site answers with an error (error 503).", False)
    ]


async def test_one_that_comes_back_within_the_minute_was_never_broken(watch: Watch) -> None:
    await watch.add()
    await watch.look()
    watch.says("/", Says(error="refused"))
    await watch.look(after=300)
    watch.fine("/")
    await watch.look("again", after=61)
    await watch.look(after=300)
    assert (await watch.opened())["state"] == "good"
    assert (await watch.opened())["checks"][0]["again"] is False
    assert not watch.told
    assert await watch.troubles() == []


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (Says(error="refused"), "The page /a doesn't answer."),
        (Says(error="certificate"), "The page /a can't be opened: browsers stop at its"),
        (Says(error="slow"), "The page /a takes longer than 20 seconds."),
        (Says(status=500), "The page /a doesn't open: the site answers with an error"),
        (Says(status=404), "The page /a isn't there any more (error 404)."),
        (Says(status=410), "The page /a isn't there any more (error 410)."),
        (Says(to=f"{SHOP}/a"), "The page /a goes round in circles"),
        (Says(body="<!doctype html><title>Shop</title><body> </body>"), "The page /a comes up bl"),
        (Says(body=""), "The page /a comes up blank."),
        (Says(kind="text/plain", body=""), "The page /a comes up blank."),
    ],
)
async def test_what_can_be_wrong_with_a_page(watch: Watch, answer: Says, says: str) -> None:
    await watch.add("shop.example/a")
    await watch.look()
    watch.says("/a", answer)
    await watch.twice(after=300)
    [state, said] = (await watch.stands())["page /a"]
    assert state == "broken"
    assert said is not None
    assert said.startswith(says)
    [headline] = watch.heard()
    assert headline.startswith("shop.example: The page /a")
    # The home page is fine, so the site has been up all along.
    assert (await watch.stands())["page /"] == ("good", None)


@pytest.mark.parametrize(
    "answer",
    [
        Says(body="<title>App</title><div id=root></div><script type=module src=/app.js></script>"),
        Says(body="<body><img src=/a.png></body>"),
        Says(kind="application/pdf", body="%PDF"),
        Says(to=f"{SHOP}/b"),
        Says(to="https://www.shop.example/a"),
    ],
)
async def test_what_isn_t_wrong_with_a_page(watch: Watch, answer: Says) -> None:
    await watch.add("shop.example/a")
    watch.says("/a", answer)
    await watch.look()
    assert (await watch.stands())["page /a"] == ("good", None)


async def test_what_can_t_be_told_is_a_break_only_on_something_that_worked(watch: Watch) -> None:
    """A page behind a sign-in from the start isn't news. One that had been open is."""
    watch.says("/a", 403)
    await watch.add("shop.example/a")
    await watch.twice()
    state, said = (await watch.stands())["page /a"]
    assert (state, said) == ("unsure", "The page /a turned the check away (error 403).")
    assert (await watch.opened())["state"] == "good"
    assert not watch.told

    watch.fine("/a")
    await watch.look(after=300)
    watch.says("/a", Says(to="https://parked.example/"))
    await watch.twice(after=300)
    state, said = (await watch.stands())["page /a"]
    assert (state, said) == ("broken", "The page /a goes to another site, parked.example.")
    assert len(watch.heard()) == 1


async def test_while_the_home_page_doesn_t_open_nothing_else_is_looked_at(watch: Watch) -> None:
    await watch.add("shop.example/a")
    await watch.look()
    for path in ("/", "/a"):
        watch.says(path, 500)
    await watch.twice(after=300)
    assert [each[1] for each in await watch.troubles()] == [True]
    assert (await watch.stands())["page /a"][0] == "good"
    watch.web.asked.clear()
    await watch.look(after=300)
    assert watch.web.asked == [f"GET {SHOP}/"]
    assert watch.heard() == [
        "shop.example: The home page doesn't open: the site answers with an error (error 500)"
    ]


# --- whose fault it is ------------------------------------------------------------------------


async def test_when_nothing_answers_it_s_this_host_s_own_network(watch: Watch) -> None:
    await watch.add()
    await watch.look()
    watch.says("/", Says(error="refused"))
    for address in asking.WITNESSES:
        watch.web.answers[address] = Says(error="refused")
    await watch.look(after=300)
    await watch.look(after=300)
    found = await watch.opened()
    assert (found["state"], found["unreached"]) == ("good", True)
    assert not watch.told
    # One of the two answers: then it's the site.
    watch.web.answers[asking.WITNESSES[0]] = Says(status=500)
    await watch.twice(after=300)
    found = await watch.opened()
    assert (found["state"], found["unreached"]) == ("broken", False)


# --- a page's scripts and styles ----------------------------------------------------------------

WITH_FILES = html(
    head='<link rel="stylesheet" href="/look.css"><script src="/app-1.js"></script>'
    '<script src="https://cdn.example/x.js"></script>'
)


async def test_a_page_whose_script_is_gone_opens_and_doesn_t_work(watch: Watch) -> None:
    """An update half put up: the page names a file that isn't there, and a site that
    answers everything with its home page says so with words where a script should be."""
    watch.says("/", WITH_FILES)
    await watch.add()
    await watch.look()
    assert (await watch.stands())["files /"] == ("good", None)
    assert f"GET {SHOP}/app-1.js" in watch.web.asked
    assert not any("cdn.example" in each for each in watch.web.asked)
    # The same files aren't asked for again within the hour.
    watch.web.asked.clear()
    await watch.look(after=300)
    assert not any("app-1.js" in each for each in watch.web.asked)

    watch.says("/", WITH_FILES.replace("app-1", "app-2"))
    watch.says("/app-2.js", Says(kind="text/html"))
    await watch.twice(after=300)
    assert (await watch.stands())["files /"] == (
        "broken",
        "The home page opens, but a part of it doesn't load: /app-2.js.",
    )
    assert (await watch.stands())["page /"] == ("good", None)
    assert len(watch.heard()) == 1


async def test_the_same_files_are_looked_at_each_hour(watch: Watch) -> None:
    watch.says("/", WITH_FILES)
    await watch.add()
    await watch.look()
    watch.says("/look.css", 404)
    await watch.look(after=300)
    assert (await watch.opened())["checks"][1]["again"] is False
    await watch.twice(after=3600)
    assert (await watch.stands())["files /"][0] == "broken"


@pytest.mark.parametrize(
    ("moved", "fine"),
    [
        ({"/app-1.js": Says(to="/app-9.js")}, True),
        ({"/app-1.js": Says(to="https://cdn.example/app-9.js")}, True),
        ({"/app-1.js": Says(to=f"{SHOP}:8443/app-9.js")}, True),
        ({"/app-1.js": Says(to="/")}, False),
        ({"/app-1.js": Says(to="/gone.js"), "/gone.js": Says(status=404)}, False),
        ({"/app-1.js": Says(to="/app-1.js")}, False),
        ({"/app-1.js": Says(to="/slow.js"), "/slow.js": Says(error="slow")}, False),
    ],
)
async def test_a_script_that_moves_is_judged_where_it_ends_up(
    watch: Watch, moved: dict[str, Says], fine: bool
) -> None:
    """A site that sends what's gone to its home page sends its old scripts there too."""
    watch.says("/", WITH_FILES)
    for path, says in moved.items():
        watch.says(path, says)
    await watch.add()
    await watch.twice()
    assert (await watch.stands())["files /"][0] == ("good" if fine else "broken")
    # Where another site keeps it isn't this one's to answer for.
    assert not any("cdn.example" in each for each in watch.web.asked)


async def test_a_script_that_turns_the_look_away_isn_t_one_that_loads_again(watch: Watch) -> None:
    """Nobody is told that it works until it's seen to."""
    watch.says("/", WITH_FILES)
    watch.says("/app-1.js", 404)
    await watch.add()
    await watch.twice()
    assert (await watch.stands())["files /"][0] == "broken"
    watch.told.clear()

    watch.says("/app-1.js", 403)
    await watch.twice(after=3600)
    assert (await watch.stands())["files /"] == (
        "broken",
        "The home page opens, but a part of it doesn't load: /app-1.js.",
    )
    assert not watch.told
    assert not await watch.waiting("again")

    # Another file that can't be told of is no reason to keep it broken.
    watch.says("/app-1.js", Says(kind="text/javascript"))
    watch.says("/look.css", 403)
    await watch.twice(after=3600)
    assert (await watch.stands())["files /"] == ("good", None)
    assert watch.heard() == ["shop.example: it works again"]


async def test_a_script_that_loads_once_and_then_turns_the_look_away_isn_t_mended(
    watch: Watch,
) -> None:
    watch.says("/", WITH_FILES)
    watch.says("/app-1.js", 404)
    await watch.add()
    await watch.twice()
    broken = (await watch.stands())["files /"]
    watch.told.clear()
    watch.says("/app-1.js", Says(kind="text/javascript"))
    await watch.look(after=3600)
    assert (await watch.stands())["files /"] == broken  # its words name the file all along
    watch.says("/app-1.js", 403)
    await watch.look("again", after=61)
    assert (await watch.stands())["files /"] == broken
    assert not watch.told


async def test_two_scripts_of_one_name_don_t_stand_in_for_each_other(watch: Watch) -> None:
    """The one that broke the page mends it, whatever the other does."""
    scripts = '<script src="/app.js?v=1"></script><script src="/app.js?v=2"></script>'
    loads = Says(kind="text/javascript")
    watch.says("/", html(head=scripts, body="<p>Hi</p>"))
    watch.says("/app.js?v=1", 404)
    watch.says("/app.js?v=2", loads)
    await watch.add()
    await watch.twice()
    broken = (await watch.stands())["files /"]
    assert broken == (
        "broken",
        "The home page opens, but a part of it doesn't load: /app.js.",
    )
    watch.says("/app.js?v=1", 403)
    await watch.twice(after=3600)
    assert (await watch.stands())["files /"] == broken  # the other one loads, this can't be told
    watch.says("/app.js?v=1", loads)
    watch.says("/app.js?v=2", 403)
    await watch.twice(after=3600)
    assert (await watch.stands())["files /"] == ("good", None)


async def test_a_file_with_a_long_address_is_told_from_one_that_begins_the_same(
    watch: Watch,
) -> None:
    long = f"/{'a' * 220}"
    watch.says(
        "/", html(head=f'<script src="{long}1.js"></script><script src="{long}2.js"></script>')
    )
    watch.says(f"{long}1.js", 404)
    watch.says(f"{long}2.js", 403)
    await watch.add()
    await watch.twice()
    state, said = (await watch.stands())["files /"]
    assert state == "broken"
    assert said is not None
    assert said.endswith("aaa….")
    watch.says(f"{long}1.js", Says(kind="text/javascript"))
    await watch.twice(after=3600)
    assert (await watch.stands())["files /"] == ("good", None)


async def test_a_page_at_an_odd_port_isn_t_called_private(watch: Watch) -> None:
    watch.says("/a", Says(to=f"{SHOP}:8443/a"))
    await watch.add("shop.example/a")
    await watch.look()
    assert (await watch.stands())["page /a"] == (
        "unsure",
        "The page /a couldn't be opened from here. A browser might.",
    )


async def test_a_file_on_every_page_is_asked_for_once(watch: Watch) -> None:
    for path in ("/", "/a", "/b"):
        watch.says(path, WITH_FILES)
    watch.says("/look.css", 404)
    await watch.add()
    await watch.change(paths=["/a", "/b"])
    await watch.look()
    assert watch.web.asked.count(f"GET {SHOP}/look.css") == 1
    await watch.look("again", after=61)
    found = await watch.stands()
    assert [found[f"files {path}"][0] for path in ("/", "/a", "/b")] == ["broken"] * 3


async def test_files_are_asked_for_from_where_the_page_says(watch: Watch) -> None:
    """Its `<base>`: an app's page names its files from the top, whatever its own address."""
    page = html(head='<base href="/app/"><script src="main.js"></script>', body="<p>Hi</p>")
    watch.says("/tickets/one", page + '<base href="/late/"><a href="next">x</a>')
    await watch.add("shop.example/tickets/one")
    await watch.look()
    assert f"GET {SHOP}/app/main.js" in watch.web.asked
    # The first that's given counts, even one that says nothing: from the page itself.
    watch.says(
        "/tickets/one", '<base target="_top">' + page.replace("/app/", "") + '<base href="/late/">'
    )
    await watch.look("asked", after=300)
    assert f"GET {SHOP}/tickets/main.js" in watch.web.asked
    # From another site, its files are that one's to answer for.
    watch.web.asked.clear()
    watch.says("/tickets/one", page.replace("/app/", "https://cdn.example/"))
    await watch.look("asked", after=300)
    assert not any("main.js" in each for each in watch.web.asked)


async def test_what_a_browser_never_draws_is_neither_seen_nor_asked_for(watch: Watch) -> None:
    hidden = '<noscript><img src="https://count.example/1.gif"><link rel="stylesheet" href="/no.css"></noscript>'
    hidden += '<template><svg></svg><script src="/not-yet.js"></script><p>Words</p></template>'
    watch.says("/", html(body=hidden))
    await watch.add()
    await watch.twice()
    assert (await watch.stands())["page /"] == ("broken", "The home page comes up blank.")
    watch.says("/", html(body=hidden + "<p>Words</p>"))
    await watch.twice(after=300)
    assert (await watch.stands())["page /"] == ("good", None)
    assert not any(each.endswith((".css", ".js")) for each in watch.web.asked)


def test_a_page_made_to_be_slow_to_read_isn_t() -> None:
    """Thousands of things opened and never closed, then as many closed that never opened.
    Looked for one in the other, two megabytes of it took this minutes."""
    began = time.monotonic()
    shown = asking._Page.of("<template>" * 60_000 + "</title>" * 60_000)
    assert not shown.shows
    assert time.monotonic() - began < 5


# --- a look that takes too long ---------------------------------------------------------------------


async def test_a_look_that_takes_too_long_keeps_what_it_found(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A site whose files hang would have every look at it given up on, and nobody told."""
    _forms(watch, CONTACT)
    _tried(watch, "contact.message", True)
    await watch.add()
    await watch.change(paths=["/a", "/b"])
    await watch.look()
    watch.says("/a", 404)
    watch.says("/b", WITH_FILES)

    async def hangs(*_: Any) -> None:
        await asyncio.sleep(60)

    with monkeypatch.context() as patched:
        patched.setattr(service, "LONGEST", 0.5)
        patched.setattr(asking, "loads", hangs)
        await watch.twice(after=3600)
        assert watch.heard() == ["shop.example: The page /a isn't there any more (error 404)"]
        # The forms' turn never came: they stand as they did, and are due at the next look.
        assert (await watch.stands())["form contact.message"] == ("good", None)
    watch.web.asked.clear()
    await watch.look(after=300)
    assert f"POST {SHOP}{REHEARSALS}/contact.message" in watch.web.asked


async def test_a_look_that_ends_among_the_forms_forgets_none(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    _forms(watch, CONTACT, CHECKOUT)
    _tried(watch, "contact.message", True)
    _tried(watch, "shop.checkout", True)
    await watch.add()
    await watch.look()

    async def hangs(*_: Any) -> None:
        await asyncio.sleep(60)

    with monkeypatch.context() as patched:
        patched.setattr(service, "LONGEST", 0.5)
        patched.setattr(asking, "rehearse", hangs)
        await watch.look(after=3600)
    found = await watch.stands()
    assert found["form contact.message"] == found["form shop.checkout"] == ("good", None)


async def test_a_look_that_never_got_to_the_home_page_says_nothing(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    await watch.add()
    await watch.look()
    before = (await watch.opened())["looked_at"]

    async def hangs(*_: Any) -> None:
        await asyncio.sleep(60)

    with monkeypatch.context() as patched:
        patched.setattr(service, "LONGEST", 0.1)
        patched.setattr(asking, "page", hangs)
        await watch.look(after=300)
    assert (await watch.opened())["looked_at"] == before
    # And it's let go of, for the next one.
    await watch.look(after=300)
    assert (await watch.opened())["looked_at"] > before


# --- forms and the checkout ------------------------------------------------------------------------


async def test_the_forms_are_tried_each_hour_and_said_when_they_break(watch: Watch) -> None:
    _forms(watch, CONTACT, CHECKOUT)
    _tried(watch, "contact.message", True)
    _tried(watch, "shop.checkout", None)
    await watch.add()
    await watch.look()
    found = await watch.stands()
    assert found["form contact.message"] == ("good", None)
    assert found["form shop.checkout"] == ("nothing", None)
    assert (await watch.opened())["has_forms"] is True

    _tried(watch, "contact.message", False)
    watch.web.asked.clear()
    await watch.look(after=300)
    assert not any("rehearsals" in each for each in watch.web.asked)
    await watch.twice(after=3600)
    assert watch.heard() == ["shop.example: The contact form doesn't work"]
    # In trouble, it's tried at each look, so it's known to work soon after it does.
    _tried(watch, "contact.message", True)
    await watch.twice(after=300)
    assert watch.heard() == ["shop.example: it works again"]


async def test_one_answer_of_a_form_s_never_counts_as_two(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A site says the same answer over again for a while. So a look only counts as the
    second when it began after that, however long it then took."""
    assert rehearsal.FAILED_FOR < verdict.APART
    _forms(watch, CONTACT)
    _tried(watch, "contact.message", True)
    await watch.add()
    await watch.look()

    async def slow(*given: Any) -> Any:
        clock.advance(40)
        return await quick(*given)

    quick = asking.rehearse
    monkeypatch.setattr(asking, "rehearse", slow)
    _tried(watch, "contact.message", False)
    await watch.look(after=3600)
    await watch.look("asked", after=10)
    assert not watch.told
    assert (await watch.stands())["form contact.message"][0] == "good"
    await watch.look("again", after=61)
    assert watch.heard() == ["shop.example: The contact form doesn't work"]

    _tried(watch, "contact.message", True)
    await watch.look(after=300)
    await watch.look("asked", after=10)
    assert not watch.told
    await watch.look("again", after=61)
    assert watch.heard() == ["shop.example: it works again"]


async def test_a_form_that_s_gone_or_closed_isn_t_broken_any_more(watch: Watch) -> None:
    _forms(watch, CONTACT, CHECKOUT)
    for each in (CONTACT, CHECKOUT):
        _tried(watch, each["key"], False)
    await watch.add()
    await watch.twice()
    assert watch.heard() == ["shop.example: 2 things are wrong"]
    # The shop closed, and the contact module switched off.
    _tried(watch, "shop.checkout", None)
    _forms(watch, CHECKOUT)
    await watch.look(after=300)
    found = await watch.stands()
    assert found["form shop.checkout"] == ("nothing", None)
    assert "form contact.message" not in found
    assert [still for _, still in await watch.troubles()] == [False, False]
    assert not watch.told


async def test_a_list_of_forms_that_fails_has_the_known_ones_tried(watch: Watch) -> None:
    _forms(watch, CONTACT)
    _tried(watch, "contact.message", True)
    await watch.add()
    await watch.look()
    watch.says(REHEARSALS, 500)
    watch.says(f"{REHEARSALS}/contact.message", 500)
    await watch.twice(after=3600)
    assert (await watch.stands())["form contact.message"][0] == "broken"


async def test_a_site_that_isn_t_mechframe_s_has_its_pages_looked_at(watch: Watch) -> None:
    for nonsense in ('{"items": [{"key": "../../x", "label": "No"}, 3]}', "[]", "{", "<p>Hi</p>"):
        watch.says(REHEARSALS, Says(kind="application/json", body=nonsense))
        await watch.add()
        await watch.look()
        found = await watch.opened()
        assert found["has_forms"] is False
        assert found["state"] == "good"
        async with watch.database.sessions() as db:
            await service.remove(db, watch.site, by=watch.site)
            await db.commit()
    assert not any("POST" in each for each in watch.web.asked)


# --- what runs out ------------------------------------------------------------------------------------


async def test_a_certificate_is_said_when_nobody_renewed_it_and_again_near_the_end(
    watch: Watch,
) -> None:
    watch.says("/", Says(good_for=15))
    await watch.add()
    await watch.look()
    assert (await watch.stands())["certificate"][0] == "good"
    watch.says("/", Says(good_for=13))
    await watch.look(after=300)
    state, said = (await watch.stands())["certificate"]
    assert state == "soon"
    assert said is not None
    assert said.endswith("in 13 days.")
    assert (await watch.opened())["state"] == "soon"
    [headline] = watch.heard()
    assert headline.startswith("shop.example: The certificate runs out on ")
    watch.says("/", Says(good_for=5))
    await watch.look(after=300)
    assert not watch.told
    watch.says("/", Says(good_for=2))
    await watch.look(after=300)
    assert len(watch.heard()) == 1
    # Renewed: once is enough, since it's a date.
    watch.says("/", Says(good_for=90))
    await watch.look(after=300)
    assert watch.heard() == ["shop.example: it works again"]


async def test_a_domain_is_asked_about_each_day(watch: Watch) -> None:
    runs_out(watch.web, 22)
    await watch.add()
    await watch.look()
    assert (await watch.stands())["domain"] == ("good", None)
    watch.web.asked.clear()
    await watch.look(after=3600)
    assert not any(REGISTRY in each for each in watch.web.asked)
    runs_out(watch.web, 20)
    await watch.look(after=24 * 3600)
    state, said = (await watch.stands())["domain"]
    assert state == "soon"
    assert said is not None
    assert said.startswith("The domain shop.example runs out on ")
    assert len(watch.heard()) == 1


async def test_a_registry_in_another_time_zone_names_the_same_day(watch: Watch) -> None:
    """The day is UTC's, as the browser says it: here the one before."""
    until = (clock.now() + timedelta(days=10)).replace(hour=20, minute=0, second=0, microsecond=0)
    there = until.astimezone(timezone(timedelta(hours=9)))
    body = {"events": [{"eventAction": "expiration", "eventDate": there.isoformat()}]}
    watch.web.answers[f"{REGISTRY}/domain/shop.example"] = Says(body=json.dumps(body))
    await watch.add()
    await watch.look()
    assert words.date(until) != words.date(there)
    [headline] = watch.heard()
    assert words.date(until) in headline


async def test_a_domain_as_long_as_they_come_is_kept_cut_short(watch: Watch) -> None:
    long = f"{'a' * 60}.{'b' * 60}.example"
    watch.web.answers[f"{REGISTRY}/domain/{'b' * 60}.example"] = Says(status=404)
    runs_out(watch.web, 20, long)
    watch.says("/", html(), at=f"https://{long}")
    await watch.add(long)
    await watch.look()
    state, said = (await watch.stands())["domain"]
    assert state == "soon"
    assert said is not None
    assert said.startswith(f"The domain {long[:99]}… runs out on ")


@pytest.mark.parametrize(
    ("until", "says"),
    [
        ("2029-03-04T23:00", "today"),
        ("2029-03-05T08:00", "in less than a day"),
        ("2029-03-05T10:00", "in 1 day"),
        ("2029-03-07T08:00", "in 2 days"),
    ],
)
def test_today_is_said_of_today_alone(until: str, says: str) -> None:
    now = datetime(2029, 3, 4, 9, tzinfo=UTC)
    when = datetime.fromisoformat(f"{until}+00:00")
    assert words._in_days(when, now) == f"runs out on {words.date(when)}, {says}"


async def test_a_registry_that_doesn_t_say_is_nothing_wrong(watch: Watch) -> None:
    watch.web.answers[IANA] = Says(body='{"services": [[["com"], ["https://r.example/"]], [3]]}')
    await watch.add()
    await watch.look()
    assert (await watch.stands())["domain"] == ("nothing", None)
    assert not watch.told


async def test_a_registry_that_doesn_t_answer_is_asked_again_in_an_hour(watch: Watch) -> None:
    good = watch.web.answers[IANA]
    watch.web.answers[IANA] = Says(status=503)
    await watch.add()
    await watch.look()
    assert "domain" not in await watch.stands()
    watch.web.answers[IANA] = good
    await watch.look(after=1800)
    assert "domain" not in await watch.stands()
    await watch.look(after=1801)
    assert (await watch.stands())["domain"] == ("good", None)


@pytest.mark.parametrize("status", [401, 403, 408, 429, 500])
async def test_a_registry_that_turns_the_look_away_takes_back_nothing(
    watch: Watch, status: int
) -> None:
    """A domain about to run out is still about to."""
    runs_out(watch.web, 20)
    await watch.add()
    await watch.look()
    before = (await watch.stands())["domain"]
    assert before[0] == "soon"
    watch.web.answers[f"{REGISTRY}/domain/shop.example"] = Says(status=status)
    await watch.look(after=24 * 3600)
    assert (await watch.stands())["domain"][0] == "soon"


def test_a_round_has_the_time_for_every_site_there_can_be() -> None:
    rounds = math.ceil(service.MAX_SITES / service.AT_ONCE)
    assert rounds * service.LONGEST < service.ROUND_TIMEOUT


# --- telling people -------------------------------------------------------------------------------------


async def test_one_look_is_one_email_however_much_broke(watch: Watch) -> None:
    await watch.add("shop.example/a")
    await watch.change(paths=["/a", "/b", "/c"])
    await watch.look()
    for path in ("/a", "/b", "/c"):
        watch.says(path, 404)
    await watch.twice(after=300)
    [(key, said)] = watch.told
    assert key == "site-watch.broke"
    assert said["headline"] == "shop.example: 3 things are wrong"
    assert str(said["what"]).count("isn't there any more") == 3
    assert said["last"] == "You'll hear when it works again."


async def test_six_emails_a_day_and_what_s_left_is_said_tomorrow(watch: Watch) -> None:
    await watch.add()
    await watch.look()
    for _ in range(4):
        watch.says("/", 500)
        await watch.twice(after=300)
        watch.fine("/")
        await watch.twice(after=300)
    assert len(watch.told) == 6
    assert "until tomorrow" in str(watch.told[-1][1]["rest"])
    watch.told.clear()
    # It breaks for good past the sixth: the next day says so.
    watch.says("/", 500)
    await watch.twice(after=300)
    assert not watch.told
    await watch.look(after=24 * 3600)
    assert len(watch.heard()) == 1


async def _six(watch: Watch) -> None:
    """Six emails sent today, the last of them that the home page is broken."""
    watch.says("/a", 404)
    await watch.twice(after=300)
    for _ in range(2):
        watch.says("/", 500)
        await watch.twice(after=300)
        watch.fine("/")
        await watch.twice(after=300)
    watch.says("/", 500)
    await watch.twice(after=300)
    assert len(watch.told) == 6
    assert "until tomorrow" in str(watch.told[-1][1]["last"])
    watch.told.clear()


async def test_what_works_again_past_the_sixth_is_said_tomorrow(watch: Watch) -> None:
    """Else the last anyone heard of it is that it's broken."""
    await watch.add()
    await watch.change(paths=["/a"])
    await watch.look()
    await _six(watch)
    watch.fine("/")
    await watch.twice(after=300)
    assert not watch.told
    await watch.look(after=24 * 3600)
    [(key, said)] = watch.told
    assert key == "site-watch.mended"
    assert said["headline"] == "shop.example: it works again"
    assert "The home page" in str(said["what"])
    assert said["rest"] == "Something else on it is still wrong."
    watch.told.clear()
    await watch.look(after=300)
    assert not watch.told


@pytest.mark.parametrize("gone", ["broke again", "switched off"])
async def test_one_that_s_not_so_any_more_isn_t_said_tomorrow(watch: Watch, gone: str) -> None:
    await watch.add()
    await watch.change(paths=["/a"])
    await watch.look()
    await _six(watch)
    watch.fine("/")
    await watch.twice(after=300)
    if gone == "broke again":
        watch.says("/", 500)
        await watch.twice(after=300)
    else:
        await watch.change(on=False)
        watch.fine("/a")
        await watch.change(on=True)
    await watch.look(after=24 * 3600)
    assert [key for key, _ in watch.told if key == "site-watch.mended"] == []


async def test_one_that_broke_and_was_mended_again_is_still_said_tomorrow(watch: Watch) -> None:
    await watch.add()
    await watch.change(paths=["/a"])
    await watch.look()
    await _six(watch)
    for _ in range(2):
        watch.fine("/")
        await watch.twice(after=300)
        watch.says("/", 500)
        await watch.twice(after=300)
    watch.fine("/")
    await watch.twice(after=300)
    assert not watch.told
    await watch.look(after=24 * 3600)
    assert watch.heard() == ["shop.example: it works again"]


# --- changing what's watched ------------------------------------------------------------------------------


async def test_a_site_switched_off_isn_t_looked_at_and_nothing_of_it_is_wrong(watch: Watch) -> None:
    await watch.add()
    watch.says("/", 500)
    await watch.twice()
    watch.told.clear()
    await watch.change(on=False)
    found = await watch.opened()
    assert (found["state"], found["says"], found["wrong"]) == ("off", None, 0)
    assert await watch.troubles() == [
        ("The home page doesn't open: the site answers with an error (error 500).", False)
    ]
    watch.web.asked.clear()
    await watch.look()
    await service.round_(watch.database.sessions)
    assert not watch.web.asked
    assert not watch.told


async def test_a_page_taken_off_the_list_is_forgotten(watch: Watch) -> None:
    await watch.add("shop.example/a")
    watch.says("/a", 404)
    await watch.twice()
    assert (await watch.opened())["state"] == "broken"
    await watch.change(paths=[])
    assert (await watch.opened())["state"] == "good"
    assert [still for _, still in await watch.troubles()] == [False]
    assert await watch.waiting("asked")
    # Nobody chose again for them.
    await watch.look("asked")
    assert (await watch.opened())["paths"] == []


async def test_two_looks_at_a_site_never_overlap(watch: Watch) -> None:
    await watch.add()
    await asyncio.gather(*(watch.look() for _ in range(4)))
    assert watch.web.asked.count(f"GET {SHOP}/") == 1


async def test_one_that_never_ended_is_let_go_of(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    await watch.add()

    async def dies(*_: Any) -> None:
        raise RuntimeError("The process went away.")

    with monkeypatch.context() as patched:
        patched.setattr(service, "_ask", dies)
        with pytest.raises(RuntimeError):
            await watch.look()
    await watch.look()
    assert (await watch.opened())["state"] == "good"

    async with watch.database.sessions() as db:
        site = await db.get(service.Site, watch.site)
        assert site is not None
        site.busy_at = clock.now()
        await db.commit()
    watch.web.asked.clear()
    await watch.look()
    assert not watch.web.asked
    await watch.look(after=301)
    assert watch.web.asked


async def test_one_let_go_of_that_ends_after_all_changes_nothing(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A look nobody waits for any more, with another going on: its news is old, and the
    other's turn isn't its to end."""
    await watch.add()
    await watch.look()
    before = await watch.stands()
    real, turns = service._ask, [asyncio.Event(), asyncio.Event()]

    async def waits(visit: Any, plan: Any, found: Any) -> None:
        await turns[0 if plan.how == "round" else 1].wait()
        await real(visit, plan, found)

    monkeypatch.setattr(service, "_ask", waits)
    watch.says("/", 503)
    old = asyncio.create_task(watch.look())
    await asyncio.sleep(0.2)
    clock.advance(301)
    new = asyncio.create_task(watch.look("asked"))
    await asyncio.sleep(0.2)
    turns[0].set()
    await old
    assert await watch.stands() == before
    assert not (await watch.opened())["checks"][0]["again"]
    assert (await watch.opened())["looking"]
    turns[1].set()
    await new
    assert (await watch.opened())["checks"][0]["again"]
    assert not (await watch.opened())["looking"]


async def test_one_asked_for_while_another_won_t_end_is_asked_for_again(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    await watch.add()
    assert await watch.waiting("asked")
    async with watch.database.sessions() as db:
        site = await db.get(service.Site, watch.site)
        assert site is not None
        site.busy_at = clock.now()
        await db.commit()
    monkeypatch.setattr(service, "WAITS", 1)
    await service.look_when_free(watch.database.sessions, watch.site, "asked")
    assert not watch.web.asked
    assert await watch.waiting("asked")
    clock.advance(301)
    await service.look_when_free(watch.database.sessions, watch.site, "asked")
    assert watch.web.asked
    assert not await watch.waiting("asked")


async def test_the_round_goes_on_past_a_site_that_breaks_it(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    await watch.add("one.example")
    await watch.add("two.example")
    real = service.look

    async def look(sessions: Any, site_id: Any, how: Any = "round") -> None:
        if site_id == watch.site:
            raise RuntimeError("Something here.")
        await real(sessions, site_id, how)

    monkeypatch.setattr(service, "look", look)
    await service.round_(watch.database.sessions)
    assert sorted(each["state"] for each in await watch.listed()) == ["good", "new"]


async def test_how_much_of_the_time_it_was_up(watch: Watch) -> None:
    await watch.add()
    await watch.look()
    assert (await watch.opened())["up"] is None
    watch.says("/", 500)
    await watch.twice(after=9 * 3600 - 61)
    watch.fine("/")
    await watch.look(after=3600 - 61)
    await watch.look("again", after=61)
    clock.advance(10 * 3600)
    # Down for an hour of twenty.
    assert (await watch.opened())["up"] == pytest.approx(95, abs=0.1)


async def test_two_looks_seconds_apart_are_one(watch: Watch) -> None:
    """Look now pressed twice while the site starts again isn't a break."""
    await watch.add()
    await watch.look()
    watch.says("/", 502)
    for _ in range(3):
        await watch.look("asked", after=10)
        assert (await watch.opened())["state"] == "good"
    await watch.look("again", after=30)
    assert (await watch.opened())["state"] == "broken"


async def test_it_knows_when_it_s_asked_to_watch_itself(watch: Watch) -> None:
    await watch.add("www.watcher.example")
    assert (await watch.opened())["own"] is True
    await watch.add("shop.example")
    assert (await watch.opened())["own"] is False


async def test_a_site_nobody_has_looked_at_for_a_while_says_so(watch: Watch) -> None:
    """The jobs worker is down, say: a page that says all is well would be a lie."""
    await watch.add()
    await watch.look()
    clock.advance(19 * 60)
    assert (await watch.opened())["late"] is False
    clock.advance(2 * 60)
    assert (await watch.opened())["late"] is True
