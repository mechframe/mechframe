"""feeds over HTTP (`dev plans/contracts/feeds.md` §2 and §6), on the harness's own site,
whose other modules are the real ones: who may, a post from the editor to a reader's
feed and out of it again, and what's refused."""

from __future__ import annotations

import json
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from .conftest import API, SITE, Browser

pytestmark = pytest.mark.db

CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
RSS = "application/rss+xml"


async def _item(browser: Browser, path: str, title: str) -> ET.Element | None:
    found = await browser.http.get(path)
    assert (found.status_code, found.headers["content-type"]) == (200, f"{RSS}; charset=utf-8")
    items = ET.fromstring(found.content).iter("item")  # noqa: S314 - our own
    return next((item for item in items if item.findtext("title") == title), None)


async def _choices(browser: Browser) -> dict[str, object]:
    now = (await browser.http.get(f"{API}/feeds")).json()
    return {
        "version": now["version"],
        "kinds": [kind["type"] for kind in now["kinds"] if kind["on"]],
        "whole": now["whole"],
        "most": now["most"],
    }


async def test_who_may(browser: Browser) -> None:
    save = {"version": 0, "kinds": [], "whole": True, "most": 20}
    await browser.as_new("member")
    for method, body in (("GET", None), ("PUT", save)):
        refused = await browser.http.request(method, f"{API}/feeds", json=body)
        assert refused.status_code == 403, f"{method}: {refused.text}"
        stranger = await browser.stranger().http.request(method, f"{API}/feeds", json=body)
        assert stranger.status_code == 401
    for role in ("editor", "admin"):
        staff = browser.stranger()
        await staff.as_new(role)
        found = await staff.http.get(f"{API}/feeds")
        assert found.status_code == 200, found.text


async def test_a_post_reaches_a_reader_whole_and_leaves_with_its_kind(browser: Browser) -> None:
    await browser.as_new("editor")
    reader = browser.stranger()
    mark = uuid.uuid4().hex[:8]
    title = f"Fish & chips <{mark}>"
    body = {
        "title": title,
        "slug": f"fish-{mark}",
        "summary": "Friday's special.",
        "body": "Fresh, & [booked](/contact).\n\n## When\n\nFriday.",
    }
    made = await browser.http.post("/api/blog/admin/posts", json=body)
    assert made.status_code == 201, made.text
    post = made.json()["id"]
    assert await _item(reader, "/feed", title) is None
    live = await browser.http.post(f"/api/blog/admin/posts/{post}/publish", json={})
    assert live.status_code == 200, live.text

    # A reader is given the site's address, and finds the feed in the page's head.
    page = (await reader.http.get("/")).text
    assert f'type="{RSS}"' in page
    assert f'href="{SITE}/feed"' in page
    for path in ("/feed", "/feed/blog"):
        item = await _item(reader, path, title)
        assert item is not None, path
        assert item.findtext("link") == f"{SITE}/blog/fish-{mark}"
        assert item.findtext("guid") == f"blog.post:{post}"
        assert item.findtext("description") == "Friday's special."
        assert item.findtext(CONTENT) == (
            f'<p>Fresh, &amp; <a href="{SITE}/contact">booked</a>.</p>\n<h2>When</h2>\n'
            "<p>Friday.</p>"
        )
    sent = await reader.http.get("/feed")
    again = await reader.http.get("/feed", headers={"If-None-Match": sent.headers["etag"]})
    assert (again.status_code, again.content) == (304, b"")

    choices = await _choices(browser)
    kinds = [kind for kind in _strings(choices["kinds"]) if kind != "blog.post"]
    out = await browser.http.put(f"{API}/feeds", json={**choices, "kinds": kinds})
    assert out.status_code == 200, out.text
    assert await _item(reader, "/feed", title) is None
    assert (await reader.http.get("/feed/blog")).status_code == 404
    back = await browser.http.put(
        f"{API}/feeds", json={**choices, "version": out.json()["version"], "whole": False}
    )
    assert back.status_code == 200, back.text
    item = await _item(reader, "/feed/blog", title)
    assert item is not None
    assert item.findtext(CONTENT) is None
    down = await browser.http.post(f"/api/blog/admin/posts/{post}/unpublish", json={})
    assert down.status_code == 200, down.text
    assert await _item(reader, "/feed", title) is None


def _strings(value: object) -> list[str]:
    assert isinstance(value, list)
    return [str(each) for each in value]


async def test_every_kind_the_modules_publish_is_there_by_name(browser: Browser) -> None:
    await browser.as_new("editor")
    kinds = (await browser.http.get(f"{API}/feeds")).json()["kinds"]
    named = {kind["type"]: (kind["name"], kind["on"], kind["url"]) for kind in kinds}
    assert named["blog.post"] == ("Posts", True, f"{SITE}/feed/blog")
    assert named["episodes.episode"] == ("Episodes", True, f"{SITE}/feed/episodes")
    assert named["discography.release"] == ("Albums", True, f"{SITE}/feed/discography")
    assert named["pages.page"] == ("Pages", False, f"{SITE}/feed/pages")
    for kind in kinds:
        found = await browser.http.get(kind["url"].removeprefix(SITE))
        assert found.status_code == (200 if kind["on"] else 404), kind


async def test_what_can_t_be_asked(browser: Browser) -> None:
    await browser.as_new("editor")
    choices = await _choices(browser)
    for wrong in (
        {"most": 9},
        {"most": 51},
        {"most": "20"},
        {"whole": "yes"},
        {"kinds": ["Not a type"]},
        {"extra": 1},
        {"version": -1},
    ):
        refused = await browser.http.put(f"{API}/feeds", json={**choices, **wrong})
        assert (refused.status_code, refused.json()["code"]) == (
            422,
            "kernel.invalid_request",
        ), wrong


def test_the_manifest_names_what_the_routes_ask_for() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[2] / "module.json").read_text("utf-8"))
    [permission] = manifest["permissions"]
    assert permission["key"] == "feeds.feed.manage"
    assert permission["default_roles"] == ["admin", "editor"]
