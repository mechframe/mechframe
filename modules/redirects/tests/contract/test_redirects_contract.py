"""redirects' routes over HTTP (`dev plans/contracts/redirects.md` §2 and §6), on the
harness's own site: who may, an old address from a page not found to one that lands, and
what's refused."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

NOBODY = "00000000-0000-0000-0000-000000000001"
SAVE = {"old": "/about-us", "to": "/"}


async def test_who_may(browser: Browser) -> None:
    asked = (
        ("GET", "/redirects", None),
        ("POST", "/redirects", SAVE),
        ("PUT", f"/redirects/{NOBODY}", {**SAVE, "version": 1}),
        ("DELETE", f"/redirects/{NOBODY}", None),
        ("POST", "/list", {"text": "", "save": False}),
        ("GET", "/missed", None),
        ("POST", "/missed/leave", {"path": "/a"}),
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
        assert (await staff.http.get(f"{API}/redirects")).json() == {
            "items": [],
            "next_cursor": None,
        }
        gone = await staff.http.delete(f"{API}/redirects/{NOBODY}")
        assert (gone.status_code, gone.json()["code"]) == (404, "redirects.redirect_not_found")


async def test_from_a_page_not_found_to_one_that_lands(browser: Browser) -> None:
    await browser.as_new("editor")
    visitor = browser.stranger()
    for _ in range(5):
        lost = await visitor.visit("/Our-Story?from=mail")
        assert lost.status_code == 404
    listed = (await browser.http.get(f"{API}/missed")).json()["items"]
    [ours] = [each for each in listed if each["path"] == "/our-story"]
    assert (ours["people"], ours["searches"]) == (5, 0)
    said = (await browser.http.get("/api/kernel/admin/attention")).json()
    assert "redirects.asked_for" in json.dumps(said)

    made = await browser.http.post(f"{API}/redirects", json={"old": "/our-story", "to": "/blog"})
    assert made.status_code == 201, made.text
    one = made.json()
    assert (one["used"], one["version"], one["trouble"]) == (0, 1, None)
    assert (await browser.http.get(f"{API}/missed")).json()["items"] == []
    lands = await visitor.visit("/Our-Story?from=mail")
    assert (lands.status_code, lands.headers["location"]) == (301, "/blog?from=mail")
    assert lands.headers["cache-control"] == "max-age=3600"
    [listed_one] = (await browser.http.get(f"{API}/redirects", params={"q": "STORY"})).json()[
        "items"
    ]
    assert listed_one["used"] == 1

    where = f"{API}/redirects/{one['id']}"
    changed = await browser.http.put(where, json={"old": "/our-story", "to": "/", "version": 1})
    assert changed.status_code == 200, changed.text
    older = await browser.http.put(where, json={"old": "/our-story", "to": "/a", "version": 1})
    assert (older.status_code, older.json()["code"]) == (409, "redirects.changed")
    assert (await visitor.visit("/our-story")).headers["location"] == "/"
    assert (await browser.http.delete(where)).status_code == 204
    assert (await visitor.visit("/our-story")).status_code == 404


async def test_a_list_and_one_left(browser: Browser) -> None:
    await browser.as_new("editor")
    text = "/old-a, /blog\n/old-b, nowhere"
    read = await browser.http.post(f"{API}/list", json={"text": text, "save": False})
    assert (read.json()["good"], read.json()["saved"]) == (1, 0)
    saved = await browser.http.post(f"{API}/list", json={"text": text, "save": True})
    assert (saved.json()["good"], saved.json()["saved"]) == (1, 1)
    assert len((await browser.http.get(f"{API}/redirects")).json()["items"]) == 1
    await browser.stranger().visit("/lost")
    left = await browser.http.post(f"{API}/missed/leave", json={"path": "/lost"})
    assert left.status_code == 204, left.text
    assert (await browser.http.get(f"{API}/missed")).json()["items"] == []


async def test_what_can_t_be_asked(browser: Browser) -> None:
    await browser.as_new("editor")
    for path, body in (
        ("/redirects", {**SAVE, "used": 5}),
        ("/redirects", {"old": "/a"}),
        ("/redirects", {**SAVE, "under": "yes"}),
        ("/list", {"text": "/a /b"}),
        ("/missed/leave", {}),
    ):
        wrong = await browser.http.post(f"{API}{path}", json=body)
        assert (wrong.status_code, wrong.json()["code"]) == (422, "kernel.invalid_request")
    refused = await browser.http.post(f"{API}/redirects", json={"old": "/admin/x", "to": "x"})
    assert (refused.status_code, refused.json()["code"]) == (422, "redirects.not_usable")
    assert list(refused.json()["errors"]) == ["old"]
    assert (await browser.http.get(f"{API}/redirects?cursor=x")).status_code == 422


def test_the_manifest_names_what_the_routes_ask_for() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[2] / "module.json").read_text("utf-8"))
    [permission] = manifest["permissions"]
    assert permission["key"] == "redirects.redirect.manage"
    assert permission["default_roles"] == ["admin", "editor"]
