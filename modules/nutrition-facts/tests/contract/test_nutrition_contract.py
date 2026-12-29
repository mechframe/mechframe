"""nutrition-facts' routes over HTTP only (`dev plans/contracts/nutrition-facts.md`
§2, §7): who may call each, a panel from an empty draft to the site, the two
permissions, and that a visitor never gets an exact amount or a draft. Nothing
here imports the module. The things a panel is for are the harness's own,
probe notes."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from .conftest import Browser

pytestmark = pytest.mark.db

ADMIN = "/api/nutrition-facts/admin/panels"
PUBLIC = "/api/nutrition-facts/panels"
NUTRIENTS = "/api/nutrition-facts/admin/nutrients"
ABOUT = "/api/nutrition-facts/admin/about"
MANAGE, PUBLISH = "nutrition-facts.panel.manage", "nutrition-facts.panel.publish"
NOBODY = "00000000-0000-0000-0000-000000000001"
READY: dict[str, Any] = {
    "serving": "1 slice (55 g)",
    "sources": [{"kind": "lab", "name": "Acme Labs", "date": "2026-11-30"}],
    "values": {
        "calories": {"amount": 231.4, "estimated": False},
        "total_fat": {"amount": 12.345},
    },
}


async def _note(browser: Browser, *, live: bool = True) -> str:
    """A probe note, live unless it's a draft: its id."""
    made = await browser.http.post(
        "/api/probe/notes",
        json={"slug": f"n-{uuid.uuid4().hex[:12]}", "title": "Loaf", "body": "Ripe ones."},
    )
    assert made.status_code == 201, made.text
    note = str(made.json()["id"])
    if live:
        shown = await browser.http.post(f"/api/probe/notes/{note}/publish")
        assert shown.status_code == 204, shown.text
    return note


async def _as(browser: Browser, *permissions: str) -> Browser:
    """Another browser, signed in with a site's own role holding `permissions` (dishes')."""
    owner = browser.stranger()
    await owner.as_new("owner")
    role = f"cook-{uuid.uuid4().hex[:8]}"
    made = await owner.http.post(
        "/api/auth/admin/roles",
        json={"id": role, "name": f"Cook {role}", "permissions": list(permissions)},
    )
    assert made.status_code == 201, made.text
    other = browser.stranger()
    await other.as_new(role)
    return other


async def _panel(browser: Browser, note: str, **fields: Any) -> dict[str, Any]:
    """A draft for `note` with all going live takes."""
    made = await browser.http.post(ADMIN, json={"about": {"type": "probe.note", "id": note}})
    assert made.status_code == 201, made.text
    saved = await _save(browser, made.json(), **{**READY, **fields})
    assert saved.status_code == 200, saved.text
    panel: dict[str, Any] = saved.json()
    return panel


async def _save(browser: Browser, panel: dict[str, Any], **fields: Any) -> Any:
    return await browser.http.patch(
        f"{ADMIN}/{panel['id']}", json={"version": panel["version"], **fields}
    )


async def _publish(browser: Browser, panel: dict[str, Any]) -> Any:
    return await browser.http.post(
        f"{ADMIN}/{panel['id']}/publish",
        json={"version": panel["version"], "seen": panel["about"]["changed"]},
    )


async def _seen_by_visitors(browser: Browser, *notes: str) -> list[dict[str, Any]]:
    answer = await browser.stranger().http.get(
        PUBLIC, params={"type": "probe.note", "ids": list(notes)}
    )
    assert answer.status_code == 200, answer.text
    items: list[dict[str, Any]] = answer.json()["items"]
    return items


SEEN = {"version": 1, "seen": None}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", NUTRIENTS, None),
        ("GET", ADMIN, None),
        ("GET", ABOUT, None),
        ("POST", ADMIN, {"about": {"type": "probe.note", "id": NOBODY}}),
        ("GET", f"{ADMIN}/{NOBODY}", None),
        ("PATCH", f"{ADMIN}/{NOBODY}", {"version": 1}),
        ("POST", f"{ADMIN}/{NOBODY}/publish", SEEN),
        ("POST", f"{ADMIN}/{NOBODY}/still-right", SEEN),
        ("POST", f"{ADMIN}/{NOBODY}/unpublish", None),
        ("DELETE", f"{ADMIN}/{NOBODY}", None),
    ],
)
async def test_signed_out_is_401_and_a_member_is_403(
    browser: Browser, method: str, path: str, body: Any
) -> None:
    signed_out = await browser.http.request(method, path, json=body)
    assert signed_out.status_code == 401, signed_out.text
    await browser.as_new("member")
    member = await browser.http.request(method, path, json=body)
    assert member.status_code == 403, member.text
    assert member.json()["code"] == "kernel.forbidden"


async def test_an_owner_puts_a_panel_live_and_a_visitor_gets_it_rounded(browser: Browser) -> None:
    await browser.as_new("owner")
    note = await _note(browser)
    panel = await _panel(browser, note)
    assert (panel["status"], panel["missing"]) == ("draft", [])
    assert panel["values"]["calories"] == {"amount": 231.4, "estimated": False}
    assert await _seen_by_visitors(browser, note) == []
    live = await _publish(browser, panel)
    assert live.status_code == 200, live.text
    assert live.json()["status"] == "published"
    (shown,) = await _seen_by_visitors(browser, note, NOBODY)
    assert shown["about"] == {"type": "probe.note", "id": note}
    assert [(row["name"], row["amount"], row["estimated"]) for row in shown["rows"]] == [
        ("Calories", "230", False),
        ("Total Fat", "12 g", True),
    ]
    assert "231.4" not in json.dumps(shown)
    assert "12.345" not in json.dumps(shown)
    down = await browser.http.post(f"{ADMIN}/{panel['id']}/unpublish")
    assert down.json()["status"] == "draft"
    assert await _seen_by_visitors(browser, note) == []
    assert (await browser.http.delete(f"{ADMIN}/{panel['id']}")).status_code == 204
    assert (await browser.http.get(f"{ADMIN}/{panel['id']}")).status_code == 404


async def test_an_editor_adds_a_panel_but_cant_put_it_live(browser: Browser) -> None:
    await browser.as_new("editor")
    panel = await _panel(browser, await _note(browser))
    refused = await _publish(browser, panel)
    assert (refused.status_code, refused.json()["code"]) == (403, "kernel.forbidden")
    down = await browser.http.post(f"{ADMIN}/{panel['id']}/unpublish")
    assert down.status_code == 200, down.text


async def test_each_permission_does_its_own_part(browser: Browser) -> None:
    await browser.as_new("owner")
    note = await _note(browser)
    cook, checker = await _as(browser, MANAGE), await _as(browser, PUBLISH)
    refused = await checker.http.post(ADMIN, json={"about": {"type": "probe.note", "id": note}})
    assert refused.status_code == 403
    assert (await checker.http.get(ABOUT)).status_code == 403
    panel = await _panel(cook, note)
    assert (await _save(checker, panel, serving="x")).status_code == 403
    assert (await checker.http.get(f"{ADMIN}/{panel['id']}")).json()["serving"] == "1 slice (55 g)"
    assert (await checker.http.get(NUTRIENTS)).status_code == 200
    live = await _publish(checker, panel)
    assert live.status_code == 200, live.text
    # Live, whoever may only edit can't change what visitors read, but can take it down.
    kept = await _save(cook, live.json(), serving="x")
    assert (kept.status_code, kept.json()["code"]) == (403, "nutrition-facts.needs_publish")
    right = await checker.http.post(
        f"{ADMIN}/{panel['id']}/still-right", json={"version": live.json()["version"], "seen": None}
    )
    assert right.status_code == 200, right.text
    assert (await checker.http.delete(f"{ADMIN}/{panel['id']}")).status_code == 403
    assert (await cook.http.post(f"{ADMIN}/{panel['id']}/unpublish")).status_code == 200
    assert (await cook.http.delete(f"{ADMIN}/{panel['id']}")).status_code == 204


async def test_a_draft_note_shows_no_panel(browser: Browser) -> None:
    await browser.as_new("owner")
    note = await _note(browser, live=False)
    panel = await _panel(browser, note)
    assert (await _publish(browser, panel)).status_code == 200
    assert await _seen_by_visitors(browser, note) == []
    shown = await browser.http.post(f"/api/probe/notes/{note}/publish")
    assert shown.status_code == 204, shown.text
    assert len(await _seen_by_visitors(browser, note)) == 1


async def test_refusals_say_what_to_put_right(browser: Browser) -> None:
    await browser.as_new("owner")
    note = await _note(browser)
    panel = await _panel(browser, note)
    again = await browser.http.post(ADMIN, json={"about": {"type": "probe.note", "id": note}})
    assert (again.status_code, again.json()["code"]) == (409, "nutrition-facts.exists")
    assert again.json()["panel"] == panel["id"]
    stale = await browser.http.patch(f"{ADMIN}/{panel['id']}", json={"version": 1, "serving": "x"})
    assert (stale.status_code, stale.json()["code"]) == (409, "nutrition-facts.changed")
    assert stale.json()["panel"]["serving"] == "1 slice (55 g)"
    wrong = await _save(
        browser, panel, values={"total_fat": {"amount": 5}, "saturated_fat": {"amount": 7}}
    )
    assert (wrong.status_code, wrong.json()["code"]) == (422, "nutrition-facts.doesnt_add_up")
    for body in ({"ingredients": "flour"}, {"values": {"calories": {"amount": 1, "of": "x"}}}):
        assert (await _save(browser, panel, **body)).status_code == 422
    empty = await _save(browser, panel, values={})
    refused = await _publish(browser, empty.json())
    assert (refused.status_code, refused.json()["code"]) == (422, "nutrition-facts.not_ready")
    assert set(refused.json()["errors"]) == {"calories"}
    live = await _publish(browser, (await _save(browser, empty.json(), **READY)).json())
    held = await browser.http.delete(f"{ADMIN}/{panel['id']}")
    assert live.status_code == 200, live.text
    assert (held.status_code, held.json()["code"]) == (409, "nutrition-facts.live")


async def test_a_public_read_asks_for_a_type_and_no_more_than_twenty_things(
    browser: Browser,
) -> None:
    for params in (
        {"type": "probe.note"},
        {"ids": [NOBODY]},
        {"type": "probe.note", "ids": ["loaf"]},
        {"type": "nonsense", "ids": [NOBODY]},
        {"type": "probe.note", "ids": [str(uuid.uuid4()) for _ in range(21)]},
    ):
        answer = await browser.http.get(PUBLIC, params=params)
        assert answer.status_code == 422, answer.text
    none = await browser.http.get(PUBLIC, params={"type": "nobody.thing", "ids": [NOBODY]})
    assert (none.status_code, none.json()) == (200, {"items": []})


def test_nothing_in_the_api_is_named_for_a_recipes_parts() -> None:
    """The module can't take a recipe: no field of any body or answer is one's part."""
    spec = json.loads(
        (Path(__file__).resolve().parents[2] / "openapi.json").read_text(encoding="utf-8")
    )
    names: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            names.update(
                node.get("properties", {}) if isinstance(node.get("properties"), dict) else {}
            )
            for each in node.values():
                walk(each)
        elif isinstance(node, list):
            for each in node:
                walk(each)

    walk(spec)
    assert {"serving", "values", "sources", "amount"} <= names
    parts = re.compile(r"ingredient|recipe|yield|method|step|ratio|percentage|weight|formula")
    assert [name for name in sorted(names) if parts.search(name)] == []
