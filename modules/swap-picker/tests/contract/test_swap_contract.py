"""swap-picker's routes over HTTP only (`dev plans/contracts/swap-picker.md`
§2, §7): who may call each, a picker from its first save to the site, the two
permissions, and that a visitor gets every choice's allergen line and never a
draft. Nothing here imports the module. The things a choice is are the
harness's own, probe notes."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from .conftest import Browser

pytestmark = pytest.mark.db

ADMIN = "/api/swap-picker/admin/pickers"
PUBLIC = "/api/swap-picker/pickers"
ABOUT = "/api/swap-picker/admin/about"
MANAGE, PUBLISH = "swap-picker.picker.manage", "swap-picker.picker.publish"
OAT: dict[str, Any] = {
    "name": "Oat base",
    "picture": {"render": "oat"},
    "color": "mint",
    "notes": [{"heading": "What changes", "text": "Oats in place of wheat."}],
    "allergens": {"heading": "Allergens", "text": "Contains oats."},
}
RYE: dict[str, Any] = {
    "name": "Rye base",
    "picture": {"render": "rye"},
    "allergens": {"text": "Contains rye."},
}


async def _note(browser: Browser) -> str:
    """A probe note on the site: its id."""
    made = await browser.http.post(
        "/api/probe/notes",
        json={"slug": f"s-{uuid.uuid4().hex[:12]}", "title": "Loaf", "body": "Ripe ones."},
    )
    assert made.status_code == 201, made.text
    note = str(made.json()["id"])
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


async def _save(
    browser: Browser, place: str, version: int = 0, *choices: Any, **fields: Any
) -> Any:
    sent = {"title": "Pick your base", "choices": list(choices) or [OAT, RYE], **fields}
    return await browser.http.put(f"{ADMIN}/{place}", json={"version": version, **sent})


async def _publish(browser: Browser, place: str, version: int) -> Any:
    return await browser.http.post(f"{ADMIN}/{place}/publish", json={"version": version})


async def _visitor(browser: Browser, place: str) -> Any:
    return await browser.stranger().http.get(f"{PUBLIC}/{place}")


async def _empty(browser: Browser, place: str) -> None:
    """A place the site names answers `{empty}` while no picker is on the site: a 404 would be
    an error in the browser's console at every visit. Not kept, so one put live shows at once."""
    shown = await _visitor(browser, place)
    assert (shown.status_code, shown.json()) == (200, {"empty": True})
    assert shown.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", ADMIN, None),
        ("GET", ABOUT, None),
        ("PUT", f"{ADMIN}/place-0", {"version": 0, "title": "", "choices": []}),
        ("POST", f"{ADMIN}/place-0/publish", {"version": 1}),
        ("POST", f"{ADMIN}/place-0/still-right", {"version": 1}),
        ("POST", f"{ADMIN}/place-0/unpublish", None),
        ("DELETE", f"{ADMIN}/place-0", None),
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


async def test_an_owner_puts_a_picker_live_and_a_visitor_gets_every_choice(
    browser: Browser, place: str
) -> None:
    await browser.as_new("owner")
    made = await _save(browser, place)
    assert made.status_code == 200, made.text
    assert (made.json()["status"], made.json()["version"], made.json()["missing"]) == (
        "draft",
        1,
        [],
    )
    await _empty(browser, place)
    live = await _publish(browser, place, 1)
    assert live.status_code == 200, live.text
    shown = await _visitor(browser, place)
    assert shown.status_code == 200, shown.text
    assert shown.headers["cache-control"] == "public, max-age=60"
    assert [(each["name"], each["allergens"]["text"]) for each in shown.json()["choices"]] == [
        ("Oat base", "Contains oats."),
        ("Rye base", "Contains rye."),
    ]
    assert shown.json()["choices"][0]["picture"]["blink"]["url"] == "/renders/oat-blink.webp"
    held = await browser.http.delete(f"{ADMIN}/{place}")
    assert (held.status_code, held.json()["code"]) == (409, "swap-picker.live")
    down = await browser.http.post(f"{ADMIN}/{place}/unpublish")
    assert down.json()["status"] == "draft"
    await _empty(browser, place)
    assert (await browser.http.delete(f"{ADMIN}/{place}")).status_code == 204
    listed = (await browser.http.get(ADMIN)).json()
    (mine,) = [each for each in listed["places"] if each["place"] == place]
    assert mine["picker"] is None
    assert [each["key"] for each in listed["colors"]] == ["mint"]
    assert [each["key"] for each in listed["renders"]] == ["oat", "rye"]


async def test_each_permission_does_its_own_part(browser: Browser, place: str) -> None:
    cook, checker = await _as(browser, MANAGE), await _as(browser, PUBLISH)
    assert (await _save(checker, place)).status_code == 403
    assert (await checker.http.get(ABOUT)).status_code == 403
    assert (await _save(cook, place)).status_code == 200
    assert (await _publish(cook, place, 1)).status_code == 403
    assert (await checker.http.get(ADMIN)).status_code == 200
    live = await _publish(checker, place, 1)
    assert live.status_code == 200, live.text
    # Live, whoever may only edit can't change what visitors read, but can take it down.
    kept = await _save(cook, place, live.json()["version"])
    assert (kept.status_code, kept.json()["code"]) == (403, "swap-picker.needs_publish")
    right = await checker.http.post(
        f"{ADMIN}/{place}/still-right", json={"version": live.json()["version"]}
    )
    assert right.status_code == 200, right.text
    assert (await checker.http.delete(f"{ADMIN}/{place}")).status_code == 403
    assert (await cook.http.post(f"{ADMIN}/{place}/unpublish")).status_code == 200
    assert (await cook.http.delete(f"{ADMIN}/{place}")).status_code == 204


async def test_a_choice_that_is_something_on_the_site_links_to_it(
    browser: Browser, place: str
) -> None:
    await browser.as_new("owner")
    note = await _note(browser)
    found = await browser.http.get(ABOUT, params={"type": "probe.note", "q": "Loaf"})
    assert found.status_code == 200, found.text
    thing = next(each for each in found.json()["items"] if each["id"] == note)
    about = {"type": "probe.note", "id": note, "seen": thing["changed"]}
    made = await _save(browser, place, 0, {**OAT, "about": about}, RYE)
    assert made.status_code == 200, made.text
    choice = made.json()["choices"][0]
    assert (choice["about"]["title"], choice["about"]["state"]) == ("Loaf", "live")
    live = await browser.http.post(
        f"{ADMIN}/{place}/publish",
        json={"version": 1, "seen": {choice["id"]: choice["about"]["changed"]}},
    )
    assert (live.status_code, live.json()["needs_look"]) == (200, False)
    shown = (await _visitor(browser, place)).json()["choices"]
    assert set(shown[0]["about"]) == {"type", "id", "title", "path"}
    assert shown[1]["about"] is None


async def test_refusals_say_what_to_put_right(browser: Browser, place: str) -> None:
    await browser.as_new("owner")
    assert (await _publish(browser, place, 1)).status_code == 404
    blank = {**RYE, "allergens": {"text": ""}}
    assert (await _save(browser, place, 0, OAT, blank)).status_code == 200
    refused = await _publish(browser, place, 1)
    assert (refused.status_code, refused.json()["code"]) == (422, "swap-picker.not_ready")
    assert set(refused.json()["errors"]) == {"choices.1.allergens"}
    stale = await _save(browser, place, 0)
    assert (stale.status_code, stale.json()["code"]) == (409, "swap-picker.changed")
    assert stale.json()["picker"]["choices"][1]["allergens"]["text"] == ""
    for wrong in ({"amount": "200 g"}, {"ratio": 2}, {"id": "", "name": "x"}):
        assert (await _save(browser, place, 1, {**OAT, **wrong}, RYE)).status_code == 422
    nowhere = await _save(browser, "nowhere")
    assert (nowhere.status_code, nowhere.json()["code"]) == (422, "swap-picker.unknown_place")
    gone = await _visitor(browser, "nowhere")
    assert (gone.status_code, gone.json()["code"]) == (404, "swap-picker.picker_not_found")
    assert (await _visitor(browser, "Not A Place")).status_code == 422


def test_nothing_in_the_api_is_named_for_an_amount() -> None:
    """The module can't take a recipe: no field of any body or answer is one's part."""
    spec = json.loads((Path(__file__).resolve().parents[2] / "openapi.json").read_text("utf-8"))
    names: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            names.update(node.get("properties", {}))
            for each in node.values():
                walk(each)
        elif isinstance(node, list):
            for each in node:
                walk(each)

    walk(spec)
    assert {"allergens", "notes", "choices"} <= names
    recipe = ("amount", "ratio", "ingredient", "quantity", "gram", "yield", "method", "step")
    assert [name for name in names for word in recipe if word in name.lower()] == []
