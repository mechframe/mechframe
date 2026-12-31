"""download-codes over HTTP (`dev plans/contracts/download-codes.md` §2 and §6), on the
harness's own site: who may, what a stranger with a card gets, what's refused, what a
crawler reads, and the manifest."""

from __future__ import annotations

import json
from base64 import b64decode
from pathlib import Path
from typing import Any

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

NOWHERE = "00000000-0000-4000-8000-000000000000"
NONE = "K7TM-2XWP-9BHQ"


async def test_who_may(browser: Browser) -> None:
    fields = {"name": "Tour CD", "files": [NOWHERE], "uses": 5}
    asked: list[tuple[str, str, Any]] = [
        ("GET", "/admin/batches", None),
        ("POST", "/admin/batches", {**fields, "shared": False, "count": 1}),
        ("PUT", f"/admin/batches/{NOWHERE}", {**fields, "version": 1}),
        ("DELETE", f"/admin/batches/{NOWHERE}", None),
        ("POST", f"/admin/batches/{NOWHERE}/stop", None),
        ("POST", f"/admin/batches/{NOWHERE}/start", None),
        ("POST", f"/admin/batches/{NOWHERE}/cards", None),
        ("POST", f"/admin/batches/{NOWHERE}/list", None),
        ("POST", "/admin/find", {"code": NONE}),
        ("POST", "/admin/more", {"code": NONE}),
        ("GET", "/admin/files", None),
    ]
    stranger = browser.stranger()
    # What gives files away is an admin's to start with, not an editor's.
    await browser.as_new("editor")
    for method, path, body in asked:
        refused = await browser.http.request(method, f"{API}{path}", json=body)
        assert refused.status_code == 403, f"{method} {path}: {refused.text}"
        refused = await stranger.http.request(method, f"{API}{path}", json=body)
        assert refused.status_code == 401, f"{method} {path}: {refused.text}"
    admin = browser.stranger()
    await admin.as_new("admin")
    for method, path, body in asked:
        answered = await admin.http.request(method, f"{API}{path}", json=body)
        assert answered.status_code in (200, 404, 422), f"{method} {path}: {answered.text}"


async def test_from_a_card_to_an_account(browser: Browser) -> None:
    await browser.as_new("admin")
    song = await browser.file("Night Drive (WAV)")
    batch = await browser.make(song, count=3, note="Thanks for coming out.")
    assert (batch["state"], batch["count"], batch["code"]) == ("on", 3, None)

    listed = await browser.http.post(f"{API}/admin/batches/{batch['id']}/list")
    assert (listed.json()["filename"], listed.json()["content_type"]) == (
        "download-codes.csv",
        "text/csv",
    )
    code = b64decode(listed.json()["base64"]).decode().splitlines()[1].split(",")[0]
    cards = await browser.http.post(f"{API}/admin/batches/{batch['id']}/cards")
    assert cards.status_code == 200, cards.text
    assert b64decode(cards.json()["base64"]).startswith(b"%PDF-")

    # A stranger, with a card and no account.
    visitor = browser.stranger()
    opened = await visitor.http.post(f"{API}/open", json={"code": code.lower()})
    assert opened.status_code == 200, opened.text
    [file] = opened.json()["files"]
    assert (file["title"], file["uses_left"]) == ("Night Drive (WAV)", 5)
    assert opened.json()["in_account"] is False
    # Storage is off on this site, so there's no link, and no download is spent on it.
    asked = {"code": code, "file_id": song}
    link = await visitor.http.post(f"{API}/link", json=asked)
    assert (link.status_code, link.json()["code"]) == (503, "downloads.storage_off")
    again = await visitor.http.post(f"{API}/open", json={"code": code})
    assert again.json()["files"][0]["uses_left"] == 5

    # They sign up later, and open it once more: it's in the account.
    await visitor.as_new("member")
    assert (await visitor.http.post(f"{API}/open", json={"code": code})).status_code == 200
    mine = (await visitor.http.get("/api/downloads/mine")).json()["items"]
    assert [each["title"] for each in mine] == ["Night Drive (WAV)"]
    assert mine[0]["order_number"] is None

    found = await browser.http.post(f"{API}/admin/find", json={"code": code})
    assert (found.json()["opened"], found.json()["name"]) == (1, "Tour CD")
    more = await browser.http.post(f"{API}/admin/more", json={"code": code})
    assert more.json()["files"][0]["uses_left"] == 10


async def test_changed_stopped_and_deleted(browser: Browser) -> None:
    await browser.as_new("admin")
    song = await browser.file("Song")
    batch = await browser.make(song, shared=True, count=2)
    path = f"{API}/admin/batches/{batch['id']}"
    body = {"version": 1, "name": "Shirts", "files": [song], "uses": 3, "count": 4}
    changed = await browser.http.put(path, json=body)
    assert (changed.status_code, changed.json()["count"]) == (200, 4)
    stale = await browser.http.put(path, json=body)
    assert (stale.status_code, stale.json()["code"]) == (409, "download-codes.changed")

    assert (await browser.http.post(f"{path}/stop")).json()["state"] == "stopped"
    visitor = browser.stranger()
    refused = await visitor.http.post(f"{API}/open", json={"code": batch["code"]})
    assert (refused.status_code, refused.json()["code"]) == (410, "download-codes.stopped")
    assert (await browser.http.post(f"{path}/start")).json()["state"] == "on"
    opened = await visitor.http.post(f"{API}/open", json={"code": batch["code"]})
    assert opened.json()["key"]
    kept = await browser.http.delete(path)
    assert (kept.status_code, kept.json()["code"]) == (409, "download-codes.opened")
    other = await browser.make(song)
    gone = await browser.http.delete(f"{API}/admin/batches/{other['id']}")
    assert gone.status_code == 204

    ids: list[str] = []
    cursor: str | None = None
    while True:
        asked = {"cursor": cursor} if cursor else {}
        page = (await browser.http.get(f"{API}/admin/batches", params=asked)).json()
        ids += [each["id"] for each in page["items"]]
        if not (cursor := page["next_cursor"]):
            break
    assert batch["id"] in ids
    assert other["id"] not in ids


async def test_whats_refused_says_which_field(browser: Browser) -> None:
    await browser.as_new("admin")
    song = await browser.file("Song")
    good = {"name": "Tour CD", "files": [song], "shared": False, "count": 1, "uses": 5}
    for field, value in (
        ("name", "  "),
        ("name", "two\nlines"),
        ("files", []),
        ("files", [NOWHERE]),
        ("count", 0),
        ("count", 5001),
        ("uses", 51),
        ("ends_at", "2020-01-01T00:00:00Z"),
    ):
        refused = await browser.http.post(f"{API}/admin/batches", json={**good, field: value})
        assert refused.status_code == 422, f"{field}={value!r}: {refused.text}"
        [wrong] = refused.json()["errors"]
        assert field in wrong, refused.text


async def test_a_code_that_isnt_one_is_a_404_and_never_said_back(browser: Browser) -> None:
    for typed in (NONE, "hello", ""):
        refused = await browser.http.post(f"{API}/open", json={"code": typed})
        assert (refused.status_code, refused.json()["code"]) == (404, "download-codes.not_found")
        assert NONE not in refused.text


async def test_the_page_for_crawlers(browser: Browser) -> None:
    page = await browser.http.get("/code")
    assert page.status_code == 200
    assert "Use your download code" in page.text
    assert "noindex" in page.text
    assert "/code<" not in (await browser.http.get("/sitemap.xml")).text


def test_the_manifest_says_what_the_module_does() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[2] / "module.json").read_text())
    assert [each["key"] for each in manifest["permissions"]] == ["download-codes.batch.manage"]
    assert manifest["permissions"][0]["default_roles"] == ["admin"]
    assert manifest["routes"]["public"] == ["/code"]
    assert list(manifest["requires"]["modules"]) == ["downloads"]
