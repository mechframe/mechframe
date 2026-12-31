"""hours over HTTP (`dev plans/contracts/hours.md` §2 and §6), on the harness's own site:
who may, what a visitor reads, what's refused, and the manifest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

ALWAYS = [{"opens": "00:00", "closes": "00:00"}]
NEVER: list[dict[str, str]] = []
DAY = {"first": "2199-12-25", "last": "2199-12-25", "kind": "closed", "name": "Christmas Day"}
NOWHERE = "00000000-0000-4000-8000-000000000000"


async def _open(browser: Browser) -> dict[str, Any]:
    now = (await browser.http.get(f"{API}/admin/hours")).json()
    body = {"version": now["version"], "zone": "America/New_York", "week": [ALWAYS] * 7}
    saved = await browser.http.put(f"{API}/admin/hours", json=body)
    assert saved.status_code == 200, saved.text
    found: dict[str, Any] = saved.json()
    return found


async def test_who_may(browser: Browser) -> None:
    asked: list[tuple[str, str, Any]] = [
        ("GET", "/admin/hours", None),
        ("PUT", "/admin/hours", {"version": 0, "holidays": False}),
        ("PUT", "/admin/today", {"on": "2030-01-07", "closed": True}),
        ("POST", "/admin/days", DAY),
        ("PUT", f"/admin/days/{NOWHERE}", {**DAY, "version": 1}),
        ("DELETE", f"/admin/days/{NOWHERE}", None),
    ]
    await browser.as_new("member")
    stranger = browser.stranger()
    for method, path, body in asked:
        refused = await browser.http.request(method, f"{API}{path}", json=body)
        assert refused.status_code == 403, f"{method} {path}: {refused.text}"
        refused = await stranger.http.request(method, f"{API}{path}", json=body)
        assert refused.status_code == 401, f"{method} {path}: {refused.text}"
    for role in ("editor", "admin"):
        staff = browser.stranger()
        await staff.as_new(role)
        assert (await staff.http.get(f"{API}/admin/hours")).status_code == 200


async def test_from_nothing_said_to_closed_today_and_back(browser: Browser) -> None:
    visitor = browser.stranger()
    before = await visitor.http.get(API)
    assert (before.status_code, before.json()["set"]) == (200, False)
    assert (await visitor.http.get("/hours")).status_code == 404

    await browser.as_new("editor")
    page = await _open(browser)
    assert (await visitor.http.get(API)).json()["now"]["words"] == "Open 24 hours"
    assert (await visitor.http.get("/hours")).status_code == 200

    on = page["today"]["on"]
    switch = {"on": on, "closed": True, "note": "Snow."}
    closed = await browser.http.put(f"{API}/admin/today", json=switch)
    assert closed.status_code == 200, closed.text
    now = (await visitor.http.get(API)).json()["now"]
    assert (now["open"], now["words"], now["note"]) == (
        False,
        "Closed today. Opens at midnight",
        "Snow.",
    )
    back = await browser.http.put(f"{API}/admin/today", json={**switch, "closed": False})
    assert back.json()["shown"]["now"]["open"] is True
    gone_by = await browser.http.put(f"{API}/admin/today", json={**switch, "on": "2020-01-01"})
    assert (gone_by.status_code, gone_by.json()["code"]) == (409, "hours.another_day")


async def test_a_day_added_changed_and_taken_away(browser: Browser) -> None:
    await browser.as_new("editor")
    early = await browser.http.post(f"{API}/admin/days", json=DAY)
    assert (early.status_code, early.json()["code"]) == (409, "hours.not_set")
    await _open(browser)
    added = await browser.http.post(f"{API}/admin/days", json=DAY)
    assert added.status_code == 201, added.text
    [day] = added.json()["days"]
    again = await browser.http.post(f"{API}/admin/days", json=DAY)
    assert (again.status_code, again.json()["code"]) == (409, "hours.day_taken")
    other = {**DAY, "first": "2199-12-26", "last": "2199-12-26"}
    assert (await browser.http.post(f"{API}/admin/days", json=other)).status_code == 201
    one = f"{API}/admin/days/{day['id']}"
    crossed = await browser.http.put(one, json={**other, "version": 1})
    assert (crossed.status_code, crossed.json()["code"]) == (409, "hours.day_taken")
    changed = await browser.http.put(one, json={**DAY, "kind": "usual", "version": 1})
    assert changed.status_code == 200, changed.text
    assert [each["words"] for each in changed.json()["days"]] == ["Open as usual", "Closed"]
    stale = await browser.http.put(one, json={**DAY, "version": 1})
    assert (stale.status_code, stale.json()["code"]) == (409, "hours.changed")
    assert (await browser.http.delete(one)).status_code == 200
    gone = await browser.http.delete(one)
    assert (gone.status_code, gone.json()["code"]) == (404, "hours.day_not_found")


async def test_what_can_t_be_sent(browser: Browser) -> None:
    await browser.as_new("editor")
    page = await _open(browser)
    at = {"version": page["version"]}
    for method, path, body in (
        ("PUT", "/admin/hours", {**at, "week": [ALWAYS] * 6}),
        ("PUT", "/admin/hours", {**at, "week": [[{"opens": "9:00", "closes": "17:00"}]] * 7}),
        ("PUT", "/admin/hours", {**at, "week": [[{"opens": "24:00", "closes": "17:00"}]] * 7}),
        ("PUT", "/admin/hours", {**at, "place": {"kind": "Castle"}}),
        ("PUT", "/admin/hours", {**at, "place": {"street": "One\nTwo"}}),
        ("PUT", "/admin/hours", {**at, "place": {"phone": "1" * 41}}),
        ("PUT", "/admin/hours", {**at, "place": {"name": "\x00"}}),
        ("PUT", "/admin/hours", {**at, "holidays": "yes"}),
        ("PUT", "/admin/hours", {"holidays": False}),
        ("PUT", "/admin/today", {"on": "today", "closed": True}),
        ("PUT", "/admin/today", {"on": page["today"]["on"], "closed": True, "note": "n" * 201}),
        ("POST", "/admin/days", {**DAY, "kind": "maybe"}),
        ("POST", "/admin/days", {**DAY, "hours": ALWAYS * 6}),
        ("POST", "/admin/days", {**DAY, "switch": True}),
    ):
        refused = await browser.http.request(method, f"{API}{path}", json=body)
        assert (refused.status_code, refused.json()["code"]) == (
            422,
            "kernel.invalid_request",
        ), (body, refused.text)
    week = [[{"opens": "09:00", "closes": "09:00"}], *[NEVER] * 6]
    refused = await browser.http.put(f"{API}/admin/hours", json={**at, "week": week})
    assert (refused.status_code, refused.json()["errors"]) == (
        422,
        {"week.0": ["These open and close at the same time."]},
    )


def test_the_manifest_is_what_the_module_does() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[2] / "module.json").read_text("utf-8"))
    from hours.schemas import OWN_ROUTE, Settings

    defaults = {each["key"]: each["default"] for each in manifest["settings"]}
    assert Settings().model_dump(mode="json") == defaults
    assert set(OWN_ROUTE) == set(defaults)
    [permission] = manifest["permissions"]
    assert permission["key"] == "hours.hours.manage"
    assert permission["default_roles"] == ["admin", "editor"]
