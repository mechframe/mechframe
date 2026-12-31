"""snag-list's routes over HTTP (`dev plans/contracts/snag-list.md` §2), on the harness's own
site: who may, one from said to done, and what's refused."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

NOBODY = "00000000-0000-0000-0000-000000000001"
SAFARI = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/26.1 Mobile/15E148 Safari/604.1"
)
NEW = {
    "words": "The cover is cut off.",
    "path": "/blog",
    "query": "?page=2",
    "title": "Blog",
    "selector": "#main > section:nth-of-type(2) > img",
    "thing": "picture",
    "says": "Catalyst",
    "at_x": 0.5,
    "at_y": 1,
    "width": 390,
    "height": 844,
    "theme": "machined-light",
}


async def test_who_may(browser: Browser) -> None:
    asked = (
        ("GET", "/snags", None),
        ("POST", "/snags", NEW),
        ("GET", f"/snags/{NOBODY}", None),
        ("PUT", f"/snags/{NOBODY}", {"words": "A.", "state": "check", "version": 1}),
        ("DELETE", f"/snags/{NOBODY}", None),
        ("GET", "/here?path=/blog", None),
        ("GET", "/text", None),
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
        assert (await staff.http.get(f"{API}/snags")).json() == {
            "items": [],
            "next_cursor": None,
            "counts": {"fix": 0, "check": 0, "done": 0},
        }
        for method in ("GET", "DELETE"):
            gone = await staff.http.request(method, f"{API}/snags/{NOBODY}")
            assert (gone.status_code, gone.json()["code"]) == (404, "snag-list.snag_not_found")


async def test_from_said_to_done(browser: Browser) -> None:
    person = await browser.as_new("editor")
    said = await browser.http.post(f"{API}/snags", json=NEW, headers={"User-Agent": SAFARI})
    assert said.status_code == 201, said.text
    one = said.json()
    assert {key: one[key] for key in NEW} == NEW
    assert (one["state"], one["device"], one["version"]) == ("fix", "Safari on iPhone", 1)
    here = (await browser.http.get(f"{API}/here", params={"path": "/blog"})).json()
    assert here == {"items": [one]}
    text = (await browser.http.get(f"{API}/text")).json()
    assert (text["count"], text["total"]) == (1, 1)
    assert "The cover is cut off." in text["text"]
    seen = json.dumps((await browser.http.get("/api/kernel/admin/attention")).json())
    assert "snag-list.open" in seen
    assert person.email not in json.dumps([one, here, text])

    other = browser.stranger()
    await other.as_new("admin")
    change = {"words": one["words"], "state": "check", "version": 1}
    fixed = await other.http.put(f"{API}/snags/{one['id']}", json=change)
    assert (fixed.status_code, fixed.json()["state"]) == (200, "check")
    late = await browser.http.put(f"{API}/snags/{one['id']}", json=change)
    assert (late.status_code, late.json()["code"]) == (409, "snag-list.changed")
    now = await browser.http.get(f"{API}/snags/{one['id']}")
    assert (now.status_code, now.json()) == (200, fixed.json())
    done = await browser.http.put(
        f"{API}/snags/{one['id']}", json={**change, "state": "done", "version": 2}
    )
    assert done.status_code == 200
    counts = (await browser.http.get(f"{API}/snags", params={"state": "done"})).json()["counts"]
    assert counts == {"fix": 0, "check": 0, "done": 1}
    assert (await browser.http.delete(f"{API}/snags/{one['id']}")).status_code == 204
    assert (await browser.http.get(f"{API}/here?path=/blog")).json() == {"items": []}


async def test_what_s_refused(browser: Browser) -> None:
    await browser.as_new("editor")
    for wrong in (
        {"words": ""},
        {"path": "//evil.example"},
        {"path": "https://evil.example/"},
        {"thing": "wizard"},
        {"at_x": 2},
        {"state": "done"},
    ):
        refused = await browser.http.post(f"{API}/snags", json={**NEW, **wrong})
        assert refused.status_code == 422, f"{wrong}: {refused.text}"
    for asked in ("/snags?state=lost", "/snags?cursor=x", "/here"):
        assert (await browser.http.get(f"{API}{asked}")).status_code == 422
    elsewhere = await browser.http.post(
        f"{API}/snags", json=NEW, headers={"Origin": "https://evil.example"}
    )
    assert elsewhere.status_code == 403


def test_the_manifest_says_what_the_module_has() -> None:
    manifest = json.loads((Path(__file__).parents[2] / "module.json").read_text("utf-8"))
    assert manifest["slots"] == ["nav.admin", "site.tools"]
    assert manifest["data_hooks"] == {"export": True, "delete": True}
    assert manifest["routes"]["admin"] == ["/admin/snags"]
