"""What's in each feed (`dev plans/contracts/feeds.md` §2 and §5): everything new, the
newest first; one module's; what's left out; a page that's gone or broken; the whole
text or not; how many; and how often it's made."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from kernel import Problem, clock, server_copy
from kernel.server_copy import Html

from .conftest import NS, URL, Site

pytestmark = pytest.mark.db


async def test_everything_new_is_in_one_feed_and_each_modules_in_its_own(site: Site) -> None:
    post = site.add("blog.post", "First", hours=1, image="/a.png", image_from="site")
    site.add("discography.release", "Low Tide", hours=3)
    site.add("shop.product", "T-shirt", hours=2)
    site.add("pages.page", "Privacy", hours=9)
    assert await site.titles() == ["Low Tide", "T-shirt", "First"]
    assert await site.titles("/feed/blog") == ["First"]
    channel = await site.feed("/feed/discography")
    assert channel.findtext("title") == "Albums · Example Studio"
    assert channel.findtext("link") == f"{URL}/"
    assert (await site.feed("/feed/shop")).findtext("title") == "Shop · Example Studio"
    whole = await site.feed()
    assert whole.findtext("title") == "Example Studio"
    own = whole.find("atom:link", NS)
    assert own is not None
    assert own.get("href") == f"{URL}/feed"
    [_, _, first] = whole.iter("item")
    assert first.findtext("guid") == f"blog.post:{post}"
    assert first.findtext("link") == f"{URL}/blog/first"
    assert first.findtext("description") == "About First."
    assert first.findtext("category") == "Posts"
    # The site's card says nothing of the post, so it isn't its picture.
    assert first.find("media:content", NS) is None
    assert first.find("content:encoded", NS) is None


async def test_no_feed_of_what_isnt_there(site: Site) -> None:
    for path in ("/feed/notes", "/feed/nothing", "/feed/pages", "/feed/blog/more", "/feed/Blog"):
        await site.get(path, 404)
    assert await site.titles() == []  # nothing's live: a feed with nothing in it
    site.on.discard("blog")
    await site.get("/feed/blog", 404)
    await site.choose(["pages.page"])
    site.add("pages.page", "Privacy")
    assert await site.titles() == await site.titles("/feed/pages") == ["Privacy"]
    await site.get("/feed/shop", 404)


async def test_a_post_carries_its_words_whole_with_its_own_picture_on_top(site: Site) -> None:
    text = Html('<h2>Where</h2><p><a href="/tickets">Get in</a></p>')
    picture: dict[str, Any] = {"image": f"{URL}/m/a.png?w=1&h=2", "image_from": "page"}
    site.add("blog.post", "Worded", hours=3, text=text, **picture)
    site.add("discography.release", "Pictured", hours=2, **picture)
    site.add("blog.post", "Plain", hours=1, text=Html("<p>Hi.</p>"))
    top = f'<p><img src="{URL}/m/a.png?w=1&amp;h=2" alt=""></p>'

    async def said() -> list[tuple[str | None, bool]]:
        return [
            (
                item.findtext("content:encoded", namespaces=NS),
                item.find("media:content", NS) is not None,
            )
            for item in (await site.feed()).iter("item")
        ]

    assert await said() == [
        (f'{top}<h2>Where</h2><p><a href="{URL}/tickets">Get in</a></p>', True),
        (f"{top}<p>About Pictured.</p>", True),
        ("<p>Hi.</p>", False),
    ]
    await site.choose(whole=False)
    assert await said() == [(None, True), (None, True), (None, False)]


async def test_one_whose_page_is_gone_or_broken_is_left_out_and_makes_room(site: Site) -> None:
    await site.choose(most=10)
    for n in range(14):
        site.add("blog.post", f"Post {n:02}", hours=n)
    for n, says in enumerate((None, RuntimeError("no"), OSError("x"))):
        gone = site.add("shop.product", f"Gone {n}", hours=20 + n, says=says or RuntimeError("x"))
        if says is None:
            site.live[gone] = ("shop.product", site.live[gone][1], None)
    assert await site.titles() == [f"Post {n:02}" for n in range(13, 3, -1)]


async def test_a_store_that_isnt_open_keeps_nothing_else_out(site: Site) -> None:
    await site.choose(most=10)
    for n in range(12):
        site.add("blog.post", f"Post {n:02}", hours=n)
    for n in range(40):
        shut = site.add("shop.product", f"Beat {n:02}", hours=20 + n)
        site.live[shut] = ("shop.product", site.live[shut][1], None)
    assert await site.titles() == [f"Post {n:02}" for n in range(11, 1, -1)]


async def test_a_database_thats_down_is_said_not_a_feed_with_holes(site: Site) -> None:
    site.add("blog.post", "First", says=OperationalError("SELECT 1", {}, OSError("down")))
    await site.get(status=503)


async def test_what_goes_live_shows_at_once_and_a_changed_word_within_the_minute(
    site: Site,
) -> None:
    first = site.add("blog.post", "First")
    assert await site.titles() == ["First"]
    assert await site.titles() == ["First"]
    assert site.read == 1
    second = site.add("blog.post", "Second", hours=1)
    assert await site.titles() == ["Second", "First"]
    del site.live[second]
    assert await site.titles() == ["First"]
    kind, at, _ = site.live[first]
    site.live[first] = (kind, at, server_copy.Preview(f"{URL}/blog/first", "Renamed", "", None))
    assert await site.titles() == ["First"]
    clock.advance(61)
    assert await site.titles() == ["Renamed"]
    read = site.read
    assert await site.titles() == ["Renamed"]
    assert site.read == read


async def test_a_page_names_the_feeds_for_readers(site: Site) -> None:
    def named(page: str) -> list[str]:
        return [line.strip() for line in page.splitlines() if 'rel="alternate"' in line]

    def said(title: str, path: str) -> str:
        return (
            f'<link rel="alternate" type="application/rss+xml" title="{title}" '
            f'href="{URL}{path}" />'
        )

    page = (await site.http.get("/")).text
    assert named(page) == [
        said("Example Studio", "/feed"),
        said("Albums · Example Studio", "/feed/discography"),
        said("Posts · Example Studio", "/feed/blog"),
        said("Shop · Example Studio", "/feed/shop"),
    ]
    await site.choose(["blog.post"])
    assert named((await site.http.get("/")).text) == [said("Example Studio", "/feed")]
    await site.choose([])
    assert named((await site.http.get("/")).text) == []
    assert await site.titles() == []


# --- staff's page ------------------------------------------------------------------------


async def test_the_page_says_each_kind_and_its_newest(site: Site) -> None:
    site.add("blog.post", "Older")
    site.add("blog.post", "Newer", hours=5)
    site.add("shop.product", "Broken", says=RuntimeError("no"))
    found = await site.view()
    assert (found["version"], found["url"]) == (0, f"{URL}/feed")
    assert (found["whole"], found["most"]) == (True, 20)
    assert [(kind["name"], kind["module"], kind["on"]) for kind in found["kinds"]] == [
        ("Albums", "Discography", True),
        ("Pages", "Pages", False),
        ("Posts", "Blog", True),
        ("Shop", "Shop", True),
    ]
    [albums, _, posts, shop] = found["kinds"]
    assert (albums["newest"], shop["newest"]) == (None, None)
    assert (posts["newest"]["title"], posts["newest"]["url"]) == ("Newer", f"{URL}/blog/newer")
    assert posts["url"] == f"{URL}/feed/blog"


async def test_a_kind_whose_module_is_off_stays_as_it_was(site: Site) -> None:
    await site.choose(["blog.post", "pages.page"])  # shop and discography out
    site.on -= {"shop"}
    await site.choose(["pages.page"])
    site.on |= {"shop"}
    assert {kind["type"]: kind["on"] for kind in (await site.view())["kinds"]} == {
        "blog.post": False,
        "discography.release": False,
        "pages.page": True,
        "shop.product": False,
    }


async def test_two_people_changing_different_things_both_keep_them(site: Site) -> None:
    version = (await site.view())["version"]
    await site.choose(whole=False, version=version)
    await site.choose(most=50, version=version)
    found = await site.view()
    assert (found["whole"], found["most"]) == (False, 50)
    with pytest.raises(Problem) as refused:
        await site.choose(whole=False, most=10, version=version)
    assert (refused.value.status, refused.value.code) == (409, "kernel.settings_conflict")
    assert (await site.view())["most"] == 50
