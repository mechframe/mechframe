"""seo's routes over HTTP (`dev plans/contracts/seo.md` §2 and §6), on the harness's own
site: who may look and who may make a picture, that what a look finds is what a visitor
gets, a picture from the button to the page's own head, and what's refused."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

BLOG = "/blog"


async def test_who_may_see_it_and_who_may_make_a_picture(browser: Browser) -> None:
    asked = (
        ("GET", "/site", None),
        ("GET", "/pages", None),
        ("POST", "/look", None),
        ("POST", "/pages/look", {"path": BLOG}),
        ("PUT", "/pictures", {"path": BLOG}),
        ("DELETE", f"/pictures?path={BLOG}", None),
        ("PUT", "/pictures/rule", {"on": False}),
    )
    await browser.as_new("member")
    for method, path, body in asked:
        refused = await browser.http.request(method, f"{API}{path}", json=body)
        assert refused.status_code == 403, f"{method} {path}: {refused.text}"
        stranger = await browser.stranger().http.request(method, f"{API}{path}", json=body)
        assert stranger.status_code == 401
    for role in ("editor", "admin"):
        staff = browser.stranger()
        await staff.as_new(role)
        assert (await staff.http.get(f"{API}/site")).status_code == 200
        off = await staff.http.put(f"{API}/pictures/rule", json={"on": False})
        assert off.status_code == 200, off.text


async def test_a_look_finds_what_the_sitemap_lists_as_a_visitor_gets_it(browser: Browser) -> None:
    await browser.as_new("editor")
    site = await browser.looked()
    assert site["looked"]["failed"] is None
    assert site["looked"]["at"] is not None
    assert site["looked"]["running"] is False
    pages = {page["path"]: page for page in await browser.pages()}
    listed = (await browser.http.get("/sitemap.xml")).text
    assert site["pages"] == len(pages) == listed.count("<loc>")
    assert site["ready"] == sum(1 for page in pages.values() if not page["faults"])
    blog = pages[BLOG]
    head = (await browser.http.get(BLOG)).text
    assert f"<title>{blog['title']}</title>" in head
    assert (blog["status"], blog["kind"], blog["owner_name"]) == (200, "page", "Blog")
    # A page of a kind is one that says so, and one with nothing wrong is ready.
    for fault, count in site["faults"].items():
        asked = await browser.pages(show=fault)
        assert len(asked) == count
        assert all(fault in page["faults"] for page in asked)
    assert all(not page["faults"] for page in await browser.pages(show="ready"))
    assert {page["path"] for page in await browser.pages(q="BLOG")} >= {BLOG}


async def test_a_picture_from_the_button_to_the_page_s_own_head(browser: Browser) -> None:
    await browser.as_new("editor")
    await browser.looked()
    colours = {"ground": "#0d0d10", "ink": "#f4efe6", "accent": "#ffb000"}
    made = await browser.http.put(f"{API}/pictures", json={"path": BLOG, "colours": colours})
    assert made.status_code == 200, made.text
    page = made.json()
    assert page["image_from"] == "made"
    assert "picture" not in page["faults"]
    visitor = browser.stranger()
    assert (
        f'<meta property="og:image" content="{page["image"]}"'
        in (await visitor.http.get(BLOG)).text
    )
    off = await browser.http.delete(f"{API}/pictures", params={"path": BLOG})
    assert off.status_code == 200, off.text
    assert off.json()["image_from"] != "made"
    assert page["image"] not in (await visitor.http.get(BLOG)).text
    again = await browser.http.delete(f"{API}/pictures", params={"path": BLOG})
    assert (again.status_code, again.json()["code"]) == (404, "seo.no_picture")


async def test_what_can_t_be_asked(browser: Browser) -> None:
    await browser.as_new("editor")
    for path in ("/admin/seo", "/no-such-page-here", "//elsewhere.example"):
        for method, where, body in (
            ("POST", "/pages/look", {"path": path}),
            ("PUT", "/pictures", {"path": path}),
        ):
            refused = await browser.http.request(method, f"{API}{where}", json=body)
            assert (refused.status_code, refused.json()["code"]) == (404, "seo.page_not_found")
    for body in (
        {"path": "https://elsewhere.example/"},
        {"path": BLOG, "colours": {"ground": "red", "ink": "#000000", "accent": "#000000"}},
        {"path": BLOG, "title": "Not the page's own"},
    ):
        refused = await browser.http.put(f"{API}/pictures", json=body)
        assert refused.status_code == 422, body
    for asked in ({"show": "everything"}, {"cursor": "yesterday"}, {"q": "x" * 201}):
        refused = await browser.http.get(f"{API}/pages", params=asked)
        assert refused.status_code == 422, asked


async def test_the_switch_isn_t_saved_from_settings(browser: Browser) -> None:
    """Turned on there, no picture would be drawn, and the colours would be the default's."""
    await browser.as_new("owner")
    where = "/api/kernel/admin/settings/seo"
    form = (await browser.http.get(where)).json()
    refused = await browser.http.put(
        where, json={"version": form["version"], "changes": {"make_pictures": True}}
    )
    assert refused.status_code == 422, refused.text
    assert "SEO" in json.dumps(refused.json()["errors"])


def test_the_committed_spec_has_every_route() -> None:
    spec = json.loads((Path(__file__).parents[2] / "openapi.json").read_text(encoding="utf-8"))
    assert set(spec["paths"]) == {
        f"{API}/{each}"
        for each in ("site", "pages", "look", "pages/look", "pictures", "pictures/rule")
    }
