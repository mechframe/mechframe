"""link-check's routes over HTTP (`dev plans/contracts/link-check.md` §2 and §6), on the
harness's own site: who may look and who may call a link fine, a broken link from a post to
the list and off it again once the post is put right, and what's refused."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

NOBODY = "00000000-0000-0000-0000-000000000001"
WORDS = "We buy from [the mill](https://mill.example/) and [the farm](https://farm.example/)."


async def test_who_may_see_them_and_who_may_call_one_fine(browser: Browser) -> None:
    asked = (
        ("GET", "/summary", None),
        ("GET", "/links", None),
        ("GET", f"/links/{NOBODY}", None),
        ("POST", "/check", None),
        ("POST", f"/links/{NOBODY}/check", None),
        ("PUT", f"/links/{NOBODY}/fine", {"fine": True}),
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
        assert (await staff.http.get(f"{API}/summary")).status_code == 200
        gone = await staff.http.put(f"{API}/links/{NOBODY}/fine", json={"fine": True})
        assert (gone.status_code, gone.json()["code"]) == (404, "link-check.link_not_found")


async def test_a_broken_link_is_found_and_is_gone_once_the_post_is_put_right(
    browser: Browser,
) -> None:
    await browser.as_new("editor")
    await browser.outside(mill={"status": 404})
    post = await browser.post(WORDS)
    stands = await browser.checked()
    assert stands["looked"]["failed"] is None
    assert stands["looked"]["running"] is False
    assert stands["waiting"] == 0
    broken = await browser.links(show="broken")
    assert stands["broken"] == len(broken)
    (mill,) = [each for each in broken if each["address"] == "https://mill.example/"]
    assert (mill["why"], mill["status"], mill["on"]) == ("gone", 404, "The mill")
    # The farm's is good, so it isn't among them, but it was asked, and nothing else but
    # the harness's own pages' links was.
    assert not [each for each in broken if "farm" in each["address"]]
    (farm,) = await browser.links(q="farm.example")
    assert farm["state"] == "good"
    assert "HEAD https://farm.example/" in await browser.asked()

    one = (await browser.http.get(f"{API}/links/{mill['id']}")).json()
    (use,) = one["uses"]
    assert (use["says"], use["editor"]) == ("the mill", f"/admin/blog/{post}")

    page = (await browser.http.get(f"/api/blog/admin/posts/{post}")).json()
    fixed = await browser.http.patch(
        f"/api/blog/admin/posts/{post}",
        json={"version": page["version"], "body": "We buy from [the farm](https://farm.example/)."},
    )
    assert fixed.status_code == 200, fixed.text
    again = await browser.http.post(f"{API}/links/{mill['id']}/check")
    assert (again.status_code, again.json()) == (200, {"link": None})
    assert not await browser.links(q="mill.example")


async def test_a_link_to_a_page_that_isn_t_there_and_one_that_s_fine(browser: Browser) -> None:
    await browser.as_new("editor")
    await browser.post("Read [the other one](/blog/no-such-post-here).")
    await browser.checked()
    (link,) = await browser.links(q="no-such-post-here")
    assert (link["inside"], link["state"], link["why"]) == (True, "broken", "no_page")
    where = f"{API}/links/{link['id']}/fine"
    fine = await browser.http.put(where, json={"fine": True})
    assert (fine.status_code, fine.json()["fine"]) == (200, True), fine.text
    assert link["id"] not in [each["id"] for each in await browser.links(show="broken")]
    assert link["id"] in [each["id"] for each in await browser.links(show="fine")]
    back = await browser.http.put(where, json={"fine": False})
    assert (back.status_code, back.json()["fine"]) == (200, False)

    good, *_ = [each for each in await browser.links() if each["state"] == "good"]
    refused = await browser.http.put(f"{API}/links/{good['id']}/fine", json={"fine": True})
    assert (refused.status_code, refused.json()["code"]) == (409, "link-check.nothing_wrong")


async def test_what_can_t_be_asked(browser: Browser) -> None:
    await browser.as_new("editor")
    for asked in ({"show": "everything"}, {"cursor": "yesterday"}, {"q": "x" * 201}):
        refused = await browser.http.get(f"{API}/links", params=asked)
        assert refused.status_code == 422, asked
    for method, path in (("GET", ""), ("POST", "/check")):
        gone = await browser.http.request(method, f"{API}/links/{NOBODY}{path}")
        assert (gone.status_code, gone.json()["code"]) == (404, "link-check.link_not_found")
    for body in ({}, {"fine": "yes"}, {"fine": True, "why": "it is"}):
        refused = await browser.http.put(f"{API}/links/{NOBODY}/fine", json=body)
        assert refused.status_code == 422, body


def test_the_committed_spec_has_every_route() -> None:
    spec = json.loads((Path(__file__).parents[2] / "openapi.json").read_text(encoding="utf-8"))
    one = "links/{link_id}"
    routes = ("summary", "links", "check", one, f"{one}/check", f"{one}/fine")
    assert set(spec["paths"]) == {f"{API}/{each}" for each in routes}
