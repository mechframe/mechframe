"""dishes' routes over HTTP only (`dev plans/contracts/dishes.md` §2, §7): who
may call each, a dish private until it's signed off and gone once it's taken
down, the preview for whoever edits or signs, the public reads in one picture
shape, and that nothing in the API is named for an amount. Nothing here
imports dishes."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from .conftest import Browser, slug, unique_image

pytestmark = pytest.mark.db

ADMIN = "/api/dishes/admin/dishes"
PUBLIC = "/api/dishes/dishes"
PREVIEW = "/api/dishes/admin/preview"
ORDER = "/api/dishes/admin/order"
CHOICES = "/api/dishes/admin/choices"
MANAGE, SIGN_OFF = "dishes.dish.manage", "dishes.dish.sign_off"
ALLERGENS = "Contains wheat and milk. Made near nuts."
READY: dict[str, Any] = {
    "summary": "A crisp open tart.",
    "allergens": ALLERGENS,
    "picture": {"render": "tart"},
}


async def _as(browser: Browser, *permissions: str) -> Browser:
    """Another browser, signed in with a site's own role holding `permissions`."""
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


async def _dish(browser: Browser, **fields: Any) -> dict[str, Any]:
    """A draft with all a sign-off needs."""
    made = await browser.http.post(ADMIN, json={"name": "Tomato tart", "slug": slug()})
    assert made.status_code == 201, made.text
    saved = await _save(browser, made.json(), **{**READY, **fields})
    assert saved.status_code == 200, saved.text
    body: dict[str, Any] = saved.json()
    return body


async def _save(browser: Browser, dish: dict[str, Any], **fields: Any) -> Any:
    return await browser.http.patch(
        f"{ADMIN}/{dish['id']}", json={"version": dish["version"], **fields}
    )


async def _sign(browser: Browser, dish: dict[str, Any]) -> Any:
    return await browser.http.post(
        f"{ADMIN}/{dish['id']}/sign-off", json={"version": dish["version"]}
    )


async def _listed(browser: Browser, dish: dict[str, Any]) -> bool:
    items = (await browser.http.get(PUBLIC)).json()["items"]
    return dish["id"] in [each["id"] for each in items]


async def _places(browser: Browser, dish: dict[str, Any]) -> list[bool]:
    """Whether a stranger finds the dish in the public reads, search, the
    sitemap and the page crawlers read."""
    stranger = browser.stranger()
    await browser.run_jobs()
    page = await stranger.http.get(f"/dishes/{dish['slug']}")
    search = await stranger.http.get("/api/kernel/search", params={"q": dish["name"]})
    assert search.status_code == 200, search.text
    return [
        await _listed(stranger, dish),
        (await stranger.http.get(f"{PUBLIC}/{dish['slug']}")).status_code == 200,
        dish["slug"] in search.text,
        f"/dishes/{dish['slug']}<" in (await stranger.http.get("/sitemap.xml")).text,
        page.status_code == 200 and ALLERGENS in page.text,
    ]


# --- a dish's life ---------------------------------------------------------------------------


async def test_a_dish_shows_everywhere_once_its_signed_off_and_nowhere_before_or_after(
    browser: Browser,
) -> None:
    me = await browser.as_new("owner")
    dish = await _dish(browser, name=f"Tart {uuid.uuid4().hex[:8]}")
    assert (dish["status"], dish["missing"], dish["path"]) == ("draft", [], None)
    assert await _places(browser, dish) == [False] * 5
    signed = await _sign(browser, dish)
    assert signed.status_code == 200, signed.text
    body = signed.json()
    assert body["status"] == "published"
    assert body["signed_off"]["by"]["id"] == me.id
    assert body["path"] == f"/dishes/{dish['slug']}"
    assert await _places(browser, dish) == [True] * 5
    down = await browser.http.post(f"{ADMIN}/{dish['id']}/take-down")
    assert down.status_code == 200, down.text
    assert (down.json()["status"], down.json()["signed_off"]) == ("draft", None)
    assert await _places(browser, dish) == [False] * 5


async def test_a_draft_opens_as_its_page_for_editors_and_signers_alone(browser: Browser) -> None:
    await browser.as_new("editor")
    dish = await _dish(browser)
    address = f"{PREVIEW}/{dish['slug']}"
    for who in (browser, await _as(browser, SIGN_OFF)):
        seen = await who.http.get(address)
        assert seen.status_code == 200, seen.text
        body = seen.json()
        assert (body["draft"], body["allergens"]) == (True, ALLERGENS)
        assert body["picture"]["url"] == "/renders/tart.webp"
        assert body["path"] == f"/dishes/{dish['slug']}"
    stranger = browser.stranger()
    assert (await stranger.http.get(address)).status_code == 401
    member = browser.stranger()
    await member.as_new("member")
    assert (await member.http.get(address)).status_code == 403
    # The server's own answer at the page's address says nothing of it, to its editor either.
    for who in (browser, stranger):
        page = await who.http.get(f"/dishes/{dish['slug']}")
        assert page.status_code == 404
        assert "noindex" in page.text
        assert ALLERGENS not in page.text
        assert dish["name"] not in page.text
    assert (await browser.http.get(f"{PREVIEW}/{slug()}")).status_code == 404
    assert (await browser.http.get(f"{PREVIEW}/NOT-A-SLUG")).status_code == 404
    signer = await _as(browser, SIGN_OFF)
    assert (await _sign(signer, dish)).status_code == 200
    assert (await browser.http.get(address)).json()["draft"] is False


async def test_what_a_published_dish_answers_and_never_who_signed_it(browser: Browser) -> None:
    await browser.as_new("owner")
    upload = await browser.upload(unique_image(see_through=True), "whole.png")
    second = await browser.upload(unique_image(see_through=True), "blink.png")
    assert (upload.status_code, second.status_code) == (201, 201), upload.text
    photo = {"image_id": upload.json()["id"], "blink_image_id": second.json()["id"]}
    dish = await _dish(
        browser,
        color="mint",
        home="wide",
        picture=photo,
        parts=[
            {"name": "Tomatoes", "job": "Bring the sweetness", "picture": {"render": "tart"}},
            {"name": "Crust", "job": "Stays crisp", "picture": None},
        ],
        versions=[{"name": "Dairy-free", "change": "Almond cheese instead"}],
    )
    assert (await _sign(browser, dish)).status_code == 200
    stranger = browser.stranger()
    read = await stranger.http.get(f"{PUBLIC}/{dish['slug']}")
    assert read.status_code == 200
    body = read.json()
    assert set(body) == {
        "id",
        "slug",
        "name",
        "tagline",
        "summary",
        "color",
        "home",
        "picture",
        "path",
        "parts",
        "versions",
        "allergens",
    }
    assert body["picture"].keys() == body["parts"][0]["picture"].keys()
    assert (body["picture"]["kind"], body["parts"][0]["picture"]["kind"]) == ("photo", "render")
    assert body["picture"]["blink"]["width"] == body["picture"]["width"]
    assert body["parts"][1]["picture"] is None
    assert body["versions"] == dish["versions"]
    uuid.UUID(body["versions"][0]["id"])
    home = (await stranger.http.get(PUBLIC, params={"home": "true"})).json()["items"]
    assert dish["id"] in [each["id"] for each in home]
    assert (await stranger.http.get(f"{PUBLIC}/{slug()}")).json()["code"] == "dishes.dish_not_found"


# --- who may ---------------------------------------------------------------------------------


async def test_who_may_call_each_admin_route(browser: Browser) -> None:
    await browser.as_new("owner")
    dish = await _dish(browser)
    one = f"{ADMIN}/{dish['id']}"
    version = {"version": dish["version"]}
    calls: list[tuple[str, str, Any, set[str]]] = [
        ("GET", ADMIN, None, {MANAGE, SIGN_OFF}),
        ("GET", one, None, {MANAGE, SIGN_OFF}),
        ("GET", CHOICES, None, {MANAGE, SIGN_OFF}),
        ("GET", f"{PREVIEW}/{dish['slug']}", None, {MANAGE, SIGN_OFF}),
        ("POST", ADMIN, {"name": ""}, {MANAGE}),
        ("PATCH", one, version, {MANAGE}),
        ("PUT", ORDER, {"ids": []}, {MANAGE}),
        ("POST", f"{one}/sign-off", {"version": 9999}, {SIGN_OFF}),
        ("POST", f"{one}/take-down", None, {MANAGE, SIGN_OFF}),
        ("DELETE", f"{ADMIN}/{uuid.uuid4()}", None, {MANAGE}),
    ]
    stranger, member = browser.stranger(), browser.stranger()
    await member.as_new("member")
    holders = {each: await _as(browser, each) for each in (MANAGE, SIGN_OFF)}
    for method, path, body, may in calls:
        said = f"{method} {path}"
        send = {} if body is None else {"json": body}
        assert (await stranger.http.request(method, path, **send)).status_code == 401, said
        assert (await member.http.request(method, path, **send)).status_code == 403, said
        for permission, holder in holders.items():
            answer = await holder.http.request(method, path, **send)
            # Past the guard, what the route itself says: never a 403.
            assert (answer.status_code != 403) is (permission in may), f"{said} {permission}"


async def test_only_a_signer_signs_off_or_changes_whats_showing(browser: Browser) -> None:
    await browser.as_new("editor")
    dish = await _dish(browser)
    refused = await _sign(browser, dish)
    assert (refused.status_code, refused.json()["code"]) == (403, "kernel.forbidden")
    signer = await _as(browser, SIGN_OFF)
    live = (await _sign(signer, dish)).json()
    changed = await _save(browser, live, allergens="Nothing.")
    assert (changed.status_code, changed.json()["code"]) == (403, "dishes.signed_off")
    # Where it stands isn't what it says: the editor still moves it, and its sign-off stays.
    moved = await _save(browser, live, home="wide")
    assert moved.status_code == 200, moved.text
    assert moved.json()["signed_off"] == live["signed_off"]
    ids = [each["id"] for each in (await browser.http.get(ADMIN)).json()["items"]]
    ordered = await browser.http.put(ORDER, json={"ids": ids[::-1]})
    assert [each["id"] for each in ordered.json()["items"]] == ids[::-1]
    both = await _as(browser, MANAGE, SIGN_OFF)
    again = await _save(both, moved.json(), allergens="Contains wheat.")
    assert again.status_code == 200, again.text
    assert again.json()["signed_off"] != live["signed_off"]
    # Anyone who edits dishes can pull a page with a wrong allergen line.
    assert (await browser.http.post(f"{ADMIN}/{dish['id']}/take-down")).status_code == 200


async def test_a_sign_off_or_a_save_read_before_the_dish_moved_changes_nothing(
    browser: Browser,
) -> None:
    """Signing off and taking down each move its `version`: what was read
    before is stale, so a late request can't put a dish back up, nor save
    words onto the site as if it were still a draft (Codex on #324)."""
    await browser.as_new("owner")
    draft = await _dish(browser)
    signed = await _sign(browser, draft)
    assert signed.status_code == 200, signed.text
    again = await _sign(browser, draft)  # a second tap, or the same request sent again
    assert (again.status_code, again.json()) == (200, signed.json())
    as_a_draft = await _save(browser, draft, summary="Half a thought")
    assert (as_a_draft.status_code, as_a_draft.json()["code"]) == (409, "dishes.changed")
    assert as_a_draft.json()["dish"]["status"] == "published"
    down = await browser.http.post(f"{ADMIN}/{draft['id']}/take-down")
    assert down.status_code == 200, down.text
    for read in (draft, signed.json()):
        late = await _sign(browser, read)
        assert (late.status_code, late.json()["code"]) == (409, "dishes.changed")
    assert await _places(browser, draft) == [False] * 5
    assert (await _sign(browser, down.json())).status_code == 200


async def test_refusals_say_what_is_wrong(browser: Browser) -> None:
    await browser.as_new("owner")
    dish = await _dish(browser)
    stale = await _sign(browser, {**dish, "version": dish["version"] - 1})
    assert (stale.status_code, stale.json()["code"]) == (409, "dishes.changed")
    assert stale.json()["dish"]["version"] == dish["version"]
    bare = (await browser.http.post(ADMIN, json={"name": "Bare"})).json()
    lacking = await _sign(browser, bare)
    assert (lacking.status_code, lacking.json()["code"]) == (422, "dishes.not_ready")
    assert set(lacking.json()["errors"]) == {"summary", "picture", "allergens"}
    taken = await browser.http.post(ADMIN, json={"name": "Again", "slug": dish["slug"]})
    assert (taken.status_code, taken.json()["code"]) == (409, "dishes.slug_taken")
    live = (await _sign(browser, dish)).json()
    kept = await browser.http.delete(f"{ADMIN}/{dish['id']}")
    assert (kept.status_code, kept.json()["code"]) == (409, "dishes.published")
    fixed = await _save(browser, live, slug=slug())
    assert (fixed.status_code, fixed.json()["code"]) == (409, "dishes.slug_fixed")
    assert (await browser.http.delete(f"{ADMIN}/{bare['id']}")).status_code == 204
    assert (await browser.http.get(f"{ADMIN}/{bare['id']}")).status_code == 404


async def test_an_empty_id_is_refused_rather_than_read_as_none(browser: Browser) -> None:
    """A version's empty id would make a new one and delete the one it meant,
    and a picture's would clear it (cubic on #324)."""
    await browser.as_new("editor")
    dish = await _dish(browser)
    photo = "00000000-0000-4000-8000-000000000000"
    for fields in (
        {"versions": [{"id": "", "name": "Dairy-free", "change": ""}]},
        {"picture": {"image_id": ""}},
        {"picture": {"render": ""}},
        {"picture": {"image_id": photo, "blink_image_id": ""}},
    ):
        refused = await _save(browser, dish, **fields)
        assert (refused.status_code, refused.json()["code"]) == (
            422,
            "kernel.invalid_request",
        ), fields
    now = (await browser.http.get(f"{ADMIN}/{dish['id']}")).json()
    assert (now["versions"], now["choice"]) == (dish["versions"], dish["choice"])


async def test_what_the_site_offers(browser: Browser) -> None:
    await browser.as_new("editor")
    offered = (await browser.http.get(CHOICES)).json()
    assert [each["key"] for each in offered["renders"]] == ["tart", "crust"]
    assert offered["renders"][0]["picture"]["blink"]["url"] == "/renders/tart-blink.webp"
    assert offered["colors"] == [{"key": "mint", "label": "Mint", "swatch": "#bfe8d0"}]
    assert offered["home"] == [{"key": "wide", "label": "Wide tile"}]


# --- no amounts ------------------------------------------------------------------------------


def test_no_word_of_the_api_is_an_amount() -> None:
    spec = json.loads((Path(__file__).resolve().parents[2] / "openapi.json").read_text("utf-8"))
    assert ADMIN in spec["paths"], "the specification answers dishes' routes"
    named: set[str] = set()
    for name, schema in spec["components"]["schemas"].items():
        if re.search(r"Dish", name):
            named |= set(schema.get("properties", {}))
    assert {"allergens", "job", "change"} <= named
    amounts = r"amount|quantity|ratio|gram|weight|measure|temperature|minutes|method|ingredient"
    assert [each for each in named if re.search(amounts, each)] == []


async def test_a_body_that_brings_one_is_refused(browser: Browser) -> None:
    await browser.as_new("editor")
    dish = await _dish(browser)
    for fields in (
        {"ingredients": ["200 g flour"]},
        {"parts": [{"name": "Crust", "job": "", "picture": None, "amount": "200 g"}]},
    ):
        refused = await _save(browser, dish, **fields)
        assert refused.status_code == 422, json.dumps(fields)
