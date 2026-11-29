"""roster's routes over HTTP only (`dev plans/contracts/roster.md` §2, §7):
who may call each (decision 0076), a member editing their own profile and no
one else's, staff adding, showing, linking and ordering, the public reads,
work from another module through item references, and what the site's server
copy says of a member. Nothing here imports roster."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

import pytest

from .conftest import Browser, slug, unique_image

pytestmark = pytest.mark.db

ADMIN = "/api/roster/admin/profiles"
PUBLIC = "/api/roster/profiles"
UNCHECKED = {"mechframe_unchecked": True}
_LD = re.compile(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', re.S)


def _data(html: str) -> list[dict[str, Any]]:
    """Every JSON-LD object a page holds, a graph's members each on their own."""
    found: list[dict[str, Any]] = []
    for block in _LD.findall(html):
        data = json.loads(block)
        for each in data if isinstance(data, list) else data.get("@graph", [data]):
            found.append(each)
    return found


async def _member_role(browser: Browser) -> str:
    """A site's artist role, made by its owner: `roster.profile.edit`, and
    `media.image.upload` for a photo. The browser ends signed in as the owner."""
    await browser.as_new("owner")
    role = f"artist-{uuid.uuid4().hex[:8]}"
    made = await browser.http.post(
        "/api/auth/admin/roles",
        json={
            "id": role,
            "name": f"Artist {role}",
            "permissions": ["roster.profile.edit", "media.image.upload"],
        },
    )
    assert made.status_code == 201, made.text
    return role


async def _profile(browser: Browser, **fields: Any) -> dict[str, Any]:
    made = await browser.http.post(ADMIN, json={"name": "J Tone", "slug": slug(), **fields})
    assert made.status_code == 201, made.text
    body: dict[str, Any] = made.json()
    return body


async def _save(browser: Browser, profile: dict[str, Any], **fields: Any) -> Any:
    return await browser.http.patch(
        f"{ADMIN}/{profile['id']}", json={"version": profile["version"], **fields}
    )


async def _shown(browser: Browser, **fields: Any) -> dict[str, Any]:
    profile = await _profile(browser)
    saved = await _save(browser, profile, shown=True, line="MC and producer", **fields)
    assert saved.status_code == 200, saved.text
    body: dict[str, Any] = saved.json()
    return body


async def _post(browser: Browser, title: str) -> str:
    """A live blog post, through blog's own routes: something to point at."""
    made = await browser.http.post("/api/blog/admin/posts", json={"title": title, "slug": slug()})
    assert made.status_code == 201, made.text
    post = made.json()
    live = await browser.http.post(f"/api/blog/admin/posts/{post['id']}/publish")
    assert live.status_code == 200, live.text
    return str(post["id"])


# --- who may ---------------------------------------------------------------------------------


async def test_the_admin_routes_need_a_signed_in_person_holding_edit_or_manage(
    browser: Browser,
) -> None:
    for method, path in (
        ("GET", ADMIN),
        ("POST", ADMIN),
        ("GET", "/api/roster/admin/accounts"),
        ("PUT", "/api/roster/admin/order"),
        ("GET", "/api/roster/admin/kinds"),
    ):
        response = await browser.http.request(method, path, json={})
        assert response.status_code == 401, (method, path, response.text)
    await browser.as_new("member")
    response = await browser.http.get(ADMIN)
    assert response.status_code == 403, response.text


async def test_a_member_edits_their_own_profile_and_nothing_else(browser: Browser) -> None:
    role = await _member_role(browser)
    member = await browser.person(role)
    mine = await _profile(browser, user_id=member.id)
    theirs = await _profile(browser)
    term = f"d-{uuid.uuid4().hex[:10]}"
    made = await browser.http.post(
        "/api/kernel/admin/terms",
        json={"vocabulary": "roster_discipline", "slug": term, "label": "Poetry"},
    )
    assert made.status_code == 201, made.text
    post = await _post(browser, "Unknown road")
    browser.forget()
    await browser.sign_in(member)

    listed = await browser.http.get(ADMIN)
    assert listed.status_code == 200, listed.text
    assert [each["id"] for each in listed.json()["items"]] == [mine["id"]]
    assert listed.json()["no_photo"] is None

    photo = await browser.upload(unique_image())
    assert photo.status_code == 201, photo.text
    saved = await _save(
        browser,
        mine,
        line="Poet",
        bio="My words.",
        photo_id=photo.json()["id"],
        links=["https://www.instagram.com/jtone"],
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["links"] == [
        {"url": "https://www.instagram.com/jtone", "service": "Instagram"}
    ]
    for fields in ({"shown": True}, {"name": "Someone new"}, {"badge": "Solo work"}):
        refused = await _save(browser, saved.json(), **fields)
        assert refused.status_code == 403, (fields, refused.text)
    # Their own disciplines and work too, and never on another's (cubic on #177).
    owned = await _save(
        browser, saved.json(), disciplines=[term], work=[{"type": "blog.post", "id": post}]
    )
    assert owned.status_code == 200, owned.text
    assert [each["slug"] for each in owned.json()["disciplines"]] == [term]
    assert [each["id"] for each in owned.json()["work"]] == [post]
    again = await browser.http.get(f"{ADMIN}/{mine['id']}")
    assert [each["id"] for each in again.json()["work"]] == [post]
    for fields in ({"disciplines": [term]}, {"work": [{"type": "blog.post", "id": post}]}):
        refused = await _save(browser, theirs, **fields)
        assert refused.status_code == 403, (fields, refused.text)
    other = await _save(browser, theirs, line="Not mine")
    assert other.status_code == 403, other.text
    assert (await browser.http.get(f"{ADMIN}/{theirs['id']}")).status_code == 403
    for method, path in (
        ("POST", ADMIN),
        ("DELETE", f"{ADMIN}/{mine['id']}"),
        ("GET", "/api/roster/admin/accounts"),
        ("PUT", "/api/roster/admin/order"),
    ):
        response = await browser.http.request(method, path, json={"name": "x", "ids": []})
        assert response.status_code == 403, (method, path, response.text)


async def test_a_member_without_edit_any_more_keeps_no_hold_on_their_page(
    browser: Browser,
) -> None:
    role = await _member_role(browser)
    member = await browser.person(role)
    mine = await _profile(browser, user_id=member.id)
    taken_away = await browser.http.put(
        f"/api/auth/admin/roles/{role}",
        json={"name": f"Artist {role}", "permissions": ["media.image.upload"]},
    )
    assert taken_away.status_code == 200, taken_away.text
    browser.forget()
    await browser.sign_in(member)
    assert (await browser.http.get(ADMIN)).status_code == 403
    refused = await _save(browser, mine, line="Still mine?")
    assert refused.status_code == 403, refused.text


async def test_an_account_that_can_t_edit_a_profile_isn_t_linked(browser: Browser) -> None:
    await browser.as_new("owner")
    fan = await browser.person("member")
    profile = await _profile(browser)
    refused = await _save(browser, profile, user_id=fan.id)
    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "roster.not_a_member_account"


# --- staff -----------------------------------------------------------------------------------


async def test_staff_add_show_link_order_and_delete(browser: Browser) -> None:
    role = await _member_role(browser)
    member = await browser.person(role)
    first = await _profile(browser)
    assert (first["shown"], first["path"], first["account"]) == (False, None, None)
    second = await _shown(browser, user_id=member.id, badge="Solo work")
    assert second["account"]["id"] == member.id
    assert second["account"]["may_edit"]
    assert second["path"] == f"/collective/{second['slug']}"

    accounts = await browser.http.get("/api/roster/admin/accounts")
    assert accounts.status_code == 200, accounts.text
    assert {each["id"]: each["profile_id"] for each in accounts.json()["items"]}[member.id] == (
        second["id"]
    )
    taken = await _save(browser, first, user_id=member.id)
    assert taken.status_code == 409
    assert taken.json()["code"] == "roster.account_taken"

    every = [each["id"] for each in (await browser.http.get(ADMIN)).json()["items"]]
    turned = [second["id"], *[each for each in every if each != second["id"]]]
    ordered = await browser.http.put("/api/roster/admin/order", json={"ids": turned})
    assert ordered.status_code == 200, ordered.text
    assert [each["id"] for each in ordered.json()["items"]][:1] == [second["id"]]
    short = await browser.http.put("/api/roster/admin/order", json={"ids": turned[1:]})
    assert short.status_code == 422
    assert short.json()["code"] == "roster.order_mismatch"

    # Two saves from the same version: the second is 409, with the profile now.
    assert (await _save(browser, first, line="Late")).status_code == 200
    stale = await _save(browser, first, line="Later")
    assert stale.status_code == 409
    assert stale.json()["code"] == "roster.changed"
    gone = await browser.http.delete(f"{ADMIN}/{first['id']}")
    assert gone.status_code == 204, gone.text
    assert (await browser.http.get(f"{ADMIN}/{first['id']}")).status_code == 404


# --- the public's ----------------------------------------------------------------------------


async def test_the_public_reads_hold_shown_members_and_never_an_account(
    browser: Browser,
) -> None:
    role = await _member_role(browser)
    member = await browser.person(role)
    shown = await _shown(browser, user_id=member.id, bio="In my own words.")
    hidden = await _profile(browser)
    stranger = browser.stranger()

    listed = await stranger.http.get(PUBLIC)
    assert listed.status_code == 200, listed.text
    ids = [each["id"] for each in listed.json()["items"]]
    assert shown["id"] in ids
    assert hidden["id"] not in ids
    page = await stranger.http.get(f"{PUBLIC}/{shown['slug']}")
    assert page.status_code == 200, page.text
    body = page.json()
    assert (body["name"], body["bio"], body["line"]) == (
        "J Tone",
        "In my own words.",
        "MC and producer",
    )
    words = page.text
    assert member.id not in words
    assert member.email not in words
    assert "user_id" not in body
    assert "account" not in body
    missing = await stranger.http.get(f"{PUBLIC}/{hidden['slug']}")
    assert missing.status_code == 404
    assert missing.json()["code"] == "roster.profile_not_found"

    old = shown["slug"]
    moved = await _save(browser, shown, slug=slug())
    assert moved.status_code == 200, moved.text
    follow = await stranger.http.get(f"{PUBLIC}/{old}")
    assert follow.json() == {"moved_to": f"/collective/{moved.json()['slug']}"}

    settings = await stranger.http.get("/api/roster/page")
    assert settings.status_code == 200
    assert set(settings.json()) == {"title", "lead", "booking_link"}


async def test_disciplines_filter_the_collective(browser: Browser) -> None:
    await browser.as_new("owner")
    term = f"d-{uuid.uuid4().hex[:10]}"
    made = await browser.http.post(
        "/api/kernel/admin/terms",
        json={"vocabulary": "roster_discipline", "slug": term, "label": "Poetry"},
    )
    assert made.status_code == 201, made.text
    tagged = await _shown(browser, disciplines=[term])
    await _shown(browser)
    stranger = browser.stranger()
    found = await stranger.http.get(PUBLIC, params={"discipline": term})
    assert [each["id"] for each in found.json()["items"]] == [tagged["id"]]
    offered = await stranger.http.get("/api/roster/disciplines")
    assert {"slug": term, "label": "Poetry"} in offered.json()["items"]
    unknown = await stranger.http.get(PUBLIC, params={"discipline": "no-such-thing"})
    assert unknown.status_code == 404
    refused = await _save(browser, tagged, disciplines=["no-such-thing"])
    assert refused.status_code == 422
    assert refused.json()["code"] == "roster.unknown_discipline"


async def test_work_from_another_module_shows_under_its_tab_while_live(
    browser: Browser,
) -> None:
    await browser.as_new("owner")
    post = await _post(browser, "Unknown road")
    kinds = await browser.http.get("/api/roster/admin/kinds")
    assert kinds.status_code == 200, kinds.text
    offered = {each["type"] for each in kinds.json()["items"]}
    assert "blog.post" in offered
    assert "roster.profile" not in offered
    picked = await browser.http.get(
        "/api/roster/admin/pick", params={"type": "blog.post", "q": "Unknown road"}
    )
    assert picked.status_code == 200, picked.text
    assert post in [each["id"] for each in picked.json()["items"]]

    shown = await _shown(browser, work=[{"type": "blog.post", "id": post}])
    assert [each["title"] for each in shown["work"]] == ["Unknown road"]
    page = (await browser.stranger().http.get(f"{PUBLIC}/{shown['slug']}")).json()
    assert [(tab["label"], [each["title"] for each in tab["items"]]) for tab in page["tabs"]] == [
        ("Posts", ["Unknown road"])
    ]
    back = await browser.http.post(f"/api/blog/admin/posts/{post}/unpublish")
    assert back.status_code == 200, back.text
    page = (await browser.stranger().http.get(f"{PUBLIC}/{shown['slug']}")).json()
    assert page["tabs"] == []
    unknown = await _save(browser, shown, work=[{"type": "nothing.here", "id": post}])
    assert unknown.status_code == 422
    assert unknown.json()["code"] == "roster.unknown_kind"


async def test_the_server_copy_reads_a_member_s_page(browser: Browser) -> None:
    await browser.as_new("owner")
    shown = await _shown(browser, bio="Rhymes about the river.")
    hidden = await _profile(browser)
    visitor = browser.stranger()
    page = await visitor.http.get(f"/collective/{shown['slug']}", extensions=UNCHECKED)
    assert page.status_code == 200, page.text
    assert "Rhymes about the river." in page.text
    # The JSON-LD itself, read as a crawler reads it (cubic on #177).
    (profile_page,) = [each for each in _data(page.text) if each.get("@type") == "ProfilePage"]
    person = profile_page["mainEntity"]
    assert (person["@type"], person["name"], person["description"]) == (
        "Person",
        "J Tone",
        "MC and producer",
    )
    assert person["url"].endswith(f"/collective/{shown['slug']}")
    listing = await visitor.http.get("/collective", extensions=UNCHECKED)
    assert listing.status_code == 200
    (collection,) = [each for each in _data(listing.text) if each.get("@type") == "CollectionPage"]
    listed = [each["url"] for each in collection["mainEntity"]["itemListElement"]]
    assert any(url.endswith(f"/collective/{shown['slug']}") for url in listed)
    assert not any(url.endswith(f"/collective/{hidden['slug']}") for url in listed)
    sitemap = await visitor.http.get("/sitemap.xml", extensions=UNCHECKED)
    assert sitemap.status_code == 200, sitemap.text
    assert f"/collective/{shown['slug']}<" in sitemap.text
    assert f"/collective/{hidden['slug']}<" not in sitemap.text
    missing = await visitor.http.get(f"/collective/{hidden['slug']}", extensions=UNCHECKED)
    assert missing.status_code == 404
