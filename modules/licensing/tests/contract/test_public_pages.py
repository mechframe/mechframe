"""What the public's pages read (0.1.3): what the beats for sale can be found by,
site search, the words a crawler reads, and a beat as another module points at it."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from licensing import public, service
from licensing import refs as licensing_refs
from licensing.models import Work
from licensing.options import Options
from licensing.server_copy import PAGES

from kernel import Database, server_copy
from kernel import options as site_options_module

from .conftest import ADMIN, API, Browser, unique
from .test_licensing_contract import code

pytestmark = pytest.mark.asyncio(loop_scope="session")

(BEATS,) = licensing_refs.REFS


async def term(browser: Browser, vocabulary: str, label: str) -> str:
    """A genre or a mood staff made: its slug."""
    made = await browser.http.post(
        "/api/kernel/admin/terms",
        json={"vocabulary": vocabulary, "label": label, "slug": label.lower().replace(" ", "-")},
    )
    assert made.status_code == 201, made.text
    found: str = made.json()["slug"]
    return found


async def filters(browser: Browser) -> dict[str, Any]:
    read = await browser.stranger().http.get(f"{API}/filters")
    assert read.status_code == 200, read.text
    assert read.headers["cache-control"] == "public, max-age=60"
    found: dict[str, Any] = read.json()
    return found


async def search(browser: Browser, words: str) -> list[dict[str, Any]]:
    read = await browser.stranger().http.get("/api/kernel/search", params={"q": words})
    assert read.status_code == 200, read.text
    found: list[dict[str, Any]] = read.json()["items"]
    return found


async def page(database: Database, path: str, **params: str) -> Any:
    assert PAGES is not None
    async with database.sessions() as db:
        return await PAGES.page(db, path, params)


# --- finding a beat ------------------------------------------------------------------------------


async def test_the_filters_are_what_the_beats_for_sale_have(browser: Browser) -> None:
    await browser.ready()
    genre = await term(browser, "licensing_genre", unique("Boom bap"))
    unused = await term(browser, "licensing_genre", unique("Drill"))
    mood = await term(browser, "licensing_mood", unique("Late night"))
    key = f"B{uuid.uuid4().hex[:6]} minor"
    beat = await browser.beat(bpm=399, key=key, genre=genre, moods=[mood])
    await browser.beat(bpm=21, key=key.upper(), genre=genre)
    await browser.beat(publish=False, bpm=400, key="Hidden", genre=unused)

    found = await filters(browser)
    genres = [each["slug"] for each in found["genres"]]
    assert genres.count(genre) == 1
    assert unused not in genres
    assert mood in [each["slug"] for each in found["moods"]]
    # One key however it's written, and none of a draft's.
    assert [each for each in found["keys"] if each.lower() == key.lower()] == [key]
    assert "Hidden" not in found["keys"]
    assert (found["bpm_min"], found["bpm_max"]) == (21, 399)

    await browser.http.post(f"{ADMIN}/works/{beat['id']}/withdraw")
    assert (await filters(browser))["bpm_max"] < 399


async def test_a_closed_store_says_what_staff_may_still_try(browser: Browser) -> None:
    """The owner's test order comes before the store opens, so a page can offer it."""
    await browser.ready()
    beat = await browser.beat(prices={})
    where = f"{API}/works/{beat['slug']}"

    async def offers() -> dict[str, tuple[bool, bool]]:
        shown = (await browser.http.get(where)).json()
        return {each["key"]: (each["available"], each["testable"]) for each in shown["tiers"]}

    assert (await offers())["basic"] == (True, False)
    await browser._money(open=False)
    try:
        now = await offers()
        assert now["basic"] == (False, True)
        assert now["exclusive"] == (False, False)  # it has no price, open or not
        # With no Stripe connected there's no test order to place either (CodeRabbit on #350).
        gone = await browser.http.delete("/api/payments/admin/payments/stripe")
        assert gone.status_code < 300, gone.text
        assert (await offers())["basic"] == (False, False)
    finally:
        await browser.ready()


# --- site search ---------------------------------------------------------------------------------


async def test_search_finds_a_beat_only_while_its_for_sale(browser: Browser) -> None:
    await browser.ready()
    word = f"Zephyr{uuid.uuid4().hex[:8]}"
    beat = await browser.beat(title=f"{word} Drive", publish=False)
    assert await search(browser, word) == []
    await browser.http.post(f"{ADMIN}/works/{beat['id']}/publish")
    await browser.run_jobs()
    (found,) = await search(browser, word)
    assert (found["title"], found["path"]) == (f"{word} Drive", f"/beats/{beat['slug']}")

    # Renamed while it's on sale, it's found by its new name at once.
    renamed = f"Quasar{uuid.uuid4().hex[:8]}"
    version = (await browser.http.get(f"{ADMIN}/works/{beat['id']}")).json()["version"]
    saved = await browser.http.patch(
        f"{ADMIN}/works/{beat['id']}", json={"version": version, "title": renamed}
    )
    assert saved.status_code == 200, saved.text
    await browser.run_jobs()
    assert [each["title"] for each in await search(browser, renamed)] == [renamed]
    assert await search(browser, word) == []

    # Its exclusive sold, it's off the site and out of search.
    await browser.buy(beat["slug"], "exclusive")
    assert await search(browser, renamed) == []


async def test_a_beat_deleted_while_on_sale_leaves_search(browser: Browser) -> None:
    await browser.ready()
    word = f"Comet{uuid.uuid4().hex[:8]}"
    beat = await browser.beat(title=word)
    await browser.run_jobs()
    assert len(await search(browser, word)) == 1
    assert (await browser.http.delete(f"{ADMIN}/works/{beat['id']}")).status_code == 204
    await browser.run_jobs()
    assert await search(browser, word) == []


async def test_search_reads_the_makers_the_genre_and_the_key(
    browser: Browser, database: Database
) -> None:
    from licensing.search import SEARCH

    await browser.ready()
    label = unique("Trap soul")
    beat = await browser.beat(genre=await term(browser, "licensing_genre", label), key="F# minor")
    draft = await browser.beat(publish=False)
    (source,) = SEARCH
    async with database.sessions() as db:
        found = await source.document(db, uuid.UUID(beat["id"]))
        assert found is not None
        for words in ("Ada Keys", "Bo Drums", label, "F# minor", "92 BPM"):
            assert words in found.body
        assert await source.document(db, uuid.UUID(draft["id"])) is None
        listed = [each.id async for each in source.documents(db)]
    assert uuid.UUID(beat["id"]) in listed
    assert uuid.UUID(draft["id"]) not in listed


# --- the words a crawler reads -------------------------------------------------------------------


async def test_the_store_and_a_beat_are_readable_without_javascript(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    listing = await page(database, "/beats")
    assert "<h1>Beat store</h1>" in listing.words
    assert f'href="/beats/{beat["slug"]}"' in listing.words
    assert listing.data[0]["@type"] == "CollectionPage"

    shown = await page(database, f"/beats/{beat['slug']}", slug=beat["slug"])
    assert beat["title"] in shown.title
    for words in ("92 BPM", "A minor", "Produced by Ada Keys and Bo Drums", "$49.99", "WAV"):
        assert words in shown.words
    assert shown.thing == (service.CONTENT_TYPE, uuid.UUID(beat["id"]))
    (data,) = shown.data
    offers = {each["name"]: each for each in data["offers"]}
    assert (offers["Basic"]["price"], offers["Basic"]["priceCurrency"]) == ("49.99", "USD")
    assert offers["Exclusive"]["price"] == "600.00"
    assert offers["Basic"]["availability"] == "https://schema.org/InStock"


async def test_a_beat_that_isnt_for_sale_has_no_page(browser: Browser, database: Database) -> None:
    await browser.ready()
    draft = await browser.beat(publish=False)
    assert await page(database, f"/beats/{draft['slug']}", slug=draft["slug"]) is None
    assert await page(database, "/beats/nothing-here", slug="nothing-here") is None


async def test_a_buyers_own_pages_are_kept_out_of_search_engines(database: Database) -> None:
    """They say what they're for, and read nothing: a link scanner learns nothing."""
    for path, params in (
        ("/beats/thanks", {}),
        ("/beats/files/not-a-real-key-at-all-0000", {"key": "not-a-real-key-at-all-0000"}),
        ("/license/LIC-AAAA-BBBB-CCCC-DDDD", {"number": "LIC-AAAA-BBBB-CCCC-DDDD"}),
    ):
        shown = await page(database, path, **params)
        assert isinstance(shown, server_copy.Page), path
        assert shown.noindex, path
        assert "<h1>" in shown.words, path


async def test_the_sitemap_lists_what_is_for_sale(browser: Browser, database: Database) -> None:
    await browser.ready()
    beat = await browser.beat()
    draft = await browser.beat(publish=False)
    assert PAGES is not None
    async with database.sessions() as db:
        listed = {each.path for each in await PAGES.sitemap(db)}
    assert {"/beats", f"/beats/{beat['slug']}"} <= listed
    assert f"/beats/{draft['slug']}" not in listed
    assert not [each for each in listed if "thanks" in each or "files" in each]


async def test_a_store_drawn_elsewhere_moves_its_pages_there(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    before = site_options_module._installed
    site_options_module.install({**before, "licensing": Options(path="/music/beats")})
    try:
        for path, params, there in (
            ("/beats", {}, "/music/beats"),
            (f"/beats/{beat['slug']}", {"slug": beat["slug"]}, f"/music/beats/{beat['slug']}"),
            ("/beats/thanks", {}, "/music/beats/thanks"),
            ("/beats/files/a-key", {"key": "a-key"}, "/music/beats/files/a-key"),
        ):
            moved = await page(database, path, **params)
            assert isinstance(moved, server_copy.Moved), path
            assert moved.path == there
        # The check is printed on agreements, so it never moves.
        number = "LIC-AAAA-BBBB-CCCC-DDDD"
        assert isinstance(
            await page(database, f"/license/{number}", number=number), server_copy.Page
        )
        assert PAGES is not None
        async with database.sessions() as db:
            assert list(await PAGES.sitemap(db)) == []
            # The site's own server copy answers with the module's words.
            shown = await public.page(db, beat["slug"])
            assert shown is not None
            assert 'href="/music/beats"' in shown.words
            listed = await public.beats(db)
        assert f"/music/beats/{beat['slug']}" in [each["path"] for each in listed]
    finally:
        site_options_module.install(before)


# --- another module's pointer (hook 11) ------------------------------------------------------------


async def test_a_beat_is_pointed_at_by_its_line_and_page(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    word = f"Tide{uuid.uuid4().hex[:8]}"
    label = unique("Trap")
    live = await browser.beat(
        title=f"{word} one", genre=await term(browser, "licensing_genre", label)
    )
    draft = await browser.beat(title=f"{word} two", publish=False, bpm=None, key=None)
    async with database.sessions() as db:
        ids = [uuid.UUID(live["id"]), uuid.UUID(draft["id"])]
        found = await BEATS.find(db, [*ids, uuid.uuid4()])
        assert set(found) == set(ids)
        shown, hidden = found[ids[0]], found[ids[1]]
        assert (shown.title, shown.line) == (f"{word} one", f"{label}, 92 BPM, A minor")
        assert (shown.live, shown.path) == (True, f"/beats/{live['slug']}")
        assert (hidden.live, hidden.path, hidden.line) == (False, None, "")

        first = await BEATS.pick(db, word, cursor=None, limit=1)
        assert [each.id for each in first["items"]] == [ids[1]]
        rest = await BEATS.pick(db, word, cursor=first["next_cursor"], limit=1)
        assert [each.id for each in rest["items"]] == [ids[0]]
        assert rest["next_cursor"] is None
        with pytest.raises(ValueError, match="a page of"):
            await BEATS.pick(db, word, cursor="not-a-cursor", limit=1)


async def test_a_beat_sold_for_good_is_no_longer_live(browser: Browser, database: Database) -> None:
    await browser.ready()
    beat = await browser.beat()
    await browser.buy(beat["slug"], "exclusive")
    assert code(await browser.http.get(f"{API}/works/{beat['slug']}")) == (
        404,
        "licensing.work_not_found",
    )
    async with database.sessions() as db:
        work = await db.get(Work, uuid.UUID(beat["id"]))
        assert work is not None
        found = await BEATS.find(db, [work.id])
    assert (found[work.id].live, found[work.id].path) == (False, None)
