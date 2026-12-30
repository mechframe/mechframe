"""docs' routes over HTTP only (`dev plans/contracts/docs.md` §2): the menu, a
guide, an address that moved, site search once the worker has run, and what a
crawler reads. Nothing here imports docs."""

from __future__ import annotations

import json
import re

import httpx
import pytest

pytestmark = pytest.mark.db

MENU = "/api/docs/menu"
PAGE = "/api/docs/page"


async def test_anyone_reads_the_menu_and_a_guide(http: httpx.AsyncClient) -> None:
    menu = (await http.get(MENU)).json()
    assert [each["title"] for each in menu["sections"]] == ["Start here", "Parts"]
    first = menu["sections"][0]["pages"][0]
    assert first == {"title": "Install", "path": "/docs/install", "pages": []}
    found = await http.get(PAGE, params={"path": first["path"]})
    assert found.status_code == 200, found.text
    guide = found.json()
    assert (guide["title"], guide["next"]["path"]) == ("Install Kettle", "/docs/first-cup")
    assert guide["edit"].endswith("/install.md")
    assert guide["contents"][0] == {"id": "need", "title": "What you need"}
    assert guide["parts"][0] == {
        "kind": "heading",
        "level": 2,
        "id": "need",
        "title": "What you need",
    }


async def test_an_address_that_isnt_there_and_one_that_moved(http: httpx.AsyncClient) -> None:
    gone = await http.get(PAGE, params={"path": "/docs/teapot"})
    assert gone.status_code == 404
    assert gone.json()["code"] == "docs.page_not_found"
    for asked, now in (
        ("/docs", "/docs/install"),
        ("/docs/setup", "/docs/install"),
        ("/docs/parts/flute", "/docs/parts/whistle"),
    ):
        moved = await http.get(PAGE, params={"path": asked})
        assert moved.json()["path"] == now
    assert (await http.get(PAGE)).status_code == 422


async def test_a_crawler_reads_the_same_and_follows_a_move(http: httpx.AsyncClient) -> None:
    page = await http.get("/docs/parts/whistle")
    assert page.status_code == 200
    assert "<h1>Whistle</h1>" in page.text
    assert "kettle whistle --note a" in page.text
    # A link to a place in a guide lands on it with no scripts too.
    assert '<h2 id="use-it-when">Use it when</h2>' in page.text
    assert '<h2 id="need">What you need</h2>' in (await http.get("/docs/install")).text
    (data,) = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page.text)
    assert json.loads(data)["@type"] == "TechArticle"
    for asked, status, now in (
        ("/docs", 302, "/docs/install"),
        ("/docs/setup", 301, "/docs/install"),
    ):
        moved = await http.get(asked)
        assert (moved.status_code, moved.headers["location"]) == (status, now)
    assert (await http.get("/docs/teapot")).status_code == 404
    assert "/docs/parts/timer</loc>" in (await http.get("/sitemap.xml")).text
    assert "Your first cup" in (await http.get("/llms.txt")).text


async def test_site_search_finds_a_guide_once_the_worker_has_run(http: httpx.AsyncClient) -> None:
    queued = await http.post("/api/_test/jobs", json={"name": "docs.sync"})
    assert queued.status_code == 201, queued.text
    assert (await http.post("/api/_test/jobs/run")).status_code == 204
    found = await http.get("/api/kernel/search", params={"type": "docs.page", "q": "oolong"})
    assert [each["path"] for each in found.json()["items"]] == ["/docs/first-cup"]


async def test_a_site_with_no_guides_has_no_docs(without: httpx.AsyncClient) -> None:
    assert (await without.get(MENU)).json() == {"sections": []}
    assert (await without.get(PAGE, params={"path": "/docs"})).status_code == 404
    assert (await without.get("/docs")).status_code == 404
    assert "/docs" not in (await without.get("/sitemap.xml")).text
