"""site-watch's routes over HTTP (`dev plans/contracts/site-watch.md` §4 and §9), on the
harness's own site: who may use them, a site from being added to breaking, being told of
and working again, and what's refused."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

NOBODY = "00000000-0000-0000-0000-000000000001"
SAVE = {"name": "Shop", "paths": [], "on": True, "version": 1}


async def test_who_may_use_it(browser: Browser) -> None:
    asked: tuple[tuple[str, str, Any], ...] = (
        ("GET", "", None),
        ("POST", "", {"address": "shop.example"}),
        ("GET", f"/{NOBODY}", None),
        ("PUT", f"/{NOBODY}", SAVE),
        ("DELETE", f"/{NOBODY}", None),
        ("POST", f"/{NOBODY}/look", None),
    )
    for role in ("member", "editor"):
        other = browser.stranger()
        await other.as_new(role)
        for method, path, body in asked:
            refused = await other.http.request(method, f"{API}{path}", json=body)
            assert refused.status_code == 403, f"{role} {method} {path}: {refused.text}"
    for method, path, body in asked:
        stranger = await browser.stranger().http.request(method, f"{API}{path}", json=body)
        assert stranger.status_code == 401
    await browser.as_new("admin")
    for method, path, body in asked[2:]:
        gone = await browser.http.request(method, f"{API}{path}", json=body)
        assert (gone.status_code, gone.json()["code"]) == (404, "site-watch.site_not_found")


async def test_a_site_breaks_is_told_of_and_works_again(browser: Browser) -> None:
    admin = await browser.as_new("admin")
    site = await browser.watch("https://Shop.Example/tickets")
    found = await browser.opened(site)
    assert (found["name"], found["address"]) == ("shop.example", "https://shop.example")
    assert (found["state"], found["paths"], found["own"]) == ("good", ["/tickets"], False)
    assert found["looking"] is False

    await browser.says(tickets={"status": 500})
    await browser.look(site)
    found = await browser.opened(site)
    assert found["state"] == "broken"
    assert found["says"] == (
        "The page /tickets doesn't open: the site answers with an error (error 500)."
    )
    (trouble,) = found["troubles"]
    assert trouble["ended_at"] is None
    mail = (await browser.http.get("/api/_test/mail", params={"to": admin.email})).json()
    (sent,) = [each for each in mail["messages"] if "shop.example" in each["subject"]]
    assert sent["subject"] == found["says"].rstrip(".").join(("shop.example: ", ""))
    assert f"/admin/watch/{site}" in sent["text"]
    assert "go back to the version before" in sent["text"]
    notices = (await browser.http.get("/api/kernel/notifications")).json()["items"]
    assert notices[0]["link"] == f"/admin/watch/{site}"

    await browser.says(tickets={"status": 200})
    await browser.look(site)
    found = await browser.opened(site)
    assert (found["state"], found["says"], found["wrong"]) == ("good", None, 0)
    assert found["troubles"][0]["ended_at"] is not None
    mail = (await browser.http.get("/api/_test/mail", params={"to": admin.email})).json()
    assert [each["subject"] for each in mail["messages"]][-1] == "shop.example: it works again"


async def test_this_very_site_s_forms_are_tried(browser: Browser) -> None:
    """Nothing in memory stands between the two halves but the way there: what the watched
    site says of itself is what this kernel's own routes answer."""
    listed = await browser.http.get("/api/kernel/rehearsals")
    forms = {each["key"]: each["label"] for each in listed.json()["items"]}
    assert forms["contact.message"] == "The contact form"
    await browser.as_new("admin")
    body = {"kind": "application/json", "body": listed.text}
    answers = {"api/kernel/rehearsals": body}
    for key in forms:
        tried = await browser.http.post(f"/api/kernel/rehearsals/{key}")
        assert tried.status_code == 200, tried.text
        answers[f"api/kernel/rehearsals/{key}"] = {**body, "body": tried.text}
    await browser.says(**answers)
    found = await browser.opened(await browser.watch())
    assert found["has_forms"] is True
    shown = {each["key"]: each for each in found["checks"] if each["kind"] == "form"}
    assert {key: each["name"] for key, each in shown.items()} == forms
    assert shown["contact.message"]["state"] == "good"


async def test_the_dashboard_says_what_s_broken(browser: Browser) -> None:
    await browser.as_new("owner")
    steps = (await browser.http.get("/api/kernel/admin/setup")).json()["items"]
    (step,) = [each for each in steps if each["key"] == "site-watch.site"]
    assert step["done"] is False
    site = await browser.watch()
    steps = (await browser.http.get("/api/kernel/admin/setup")).json()["items"]
    assert all(each["done"] for each in steps if each["key"] == "site-watch.site")
    await browser.says(home={"status": 502})
    await browser.look(site)
    items = (await browser.http.get("/api/kernel/admin/attention")).json()["items"]
    (card,) = [each for each in items if each["key"] == "site-watch.broken"]
    assert card["tone"] == "danger"
    assert card["what"].startswith("shop.example: The home page doesn't open")
    assert card["action"]["to"] == f"/admin/watch/{site}"


async def test_changing_one_looking_now_and_taking_it_off(browser: Browser) -> None:
    await browser.as_new("admin")
    site = await browser.watch()
    opened = await browser.opened(site)
    saved = await browser.http.put(
        f"{API}/{site}",
        json={
            "name": " The shop ",
            "paths": ["/a", "https://www.shop.example/b?c=d", "a", "", "/"],
            "on": True,
            "version": opened["version"],
        },
    )
    assert saved.status_code == 200, saved.text
    found = saved.json()
    assert (found["name"], found["paths"]) == ("The shop", ["/a", "/b?c=d"])
    assert found["looking"] is True
    late = await browser.http.put(f"{API}/{site}", json={**SAVE, "version": opened["version"]})
    assert (late.status_code, late.json()["code"]) == (409, "site-watch.changed")
    await browser.later(0)
    assert (await browser.opened(site))["looking"] is False

    looked = await browser.http.post(f"{API}/{site}/look")
    assert (looked.status_code, looked.json()["looking"]) == (202, True)
    off = await browser.http.put(
        f"{API}/{site}", json={**SAVE, "on": False, "version": found["version"]}
    )
    assert (off.status_code, off.json()["state"]) == (200, "off")
    refused = await browser.http.post(f"{API}/{site}/look")
    assert (refused.status_code, refused.json()["code"]) == (409, "site-watch.off")

    assert (await browser.http.delete(f"{API}/{site}")).status_code == 204
    assert (await browser.http.get(API)).json()["items"] == []


async def test_what_isn_t_a_site(browser: Browser) -> None:
    await browser.as_new("admin")
    for typed in (
        "shop",
        "localhost",
        "127.0.0.1",
        "http://[::1]/",
        "ftp://shop.example",
        "shop.example:8443",
        "shop.example:80",
        "http://shop.example:443",
        "https://me:secret@shop.example",
        "javascript://shop.example/%0aalert(1)",
        "two words.example",
        "https://",
        "   ",
    ):
        refused = await browser.http.post(API, json={"address": typed})
        assert refused.status_code == 422, f"{typed}: {refused.text}"
        assert "body.address" in refused.json()["errors"], typed
    site = await browser.watch()
    again = await browser.http.post(API, json={"address": "https://shop.example/elsewhere"})
    assert (again.status_code, again.json()["code"]) == (409, "site-watch.already_watched")
    for wrong in (
        {"paths": ["https://other.example/a"]},
        {"paths": ["/" + "a" * 300]},
        {"paths": [f"/{each}" for each in range(20)]},
        {"name": " "},
        {"name": "Two\nlines"},
        {"version": 0},
    ):
        refused = await browser.http.put(f"{API}/{site}", json={**SAVE, **wrong})
        assert refused.status_code == 422, f"{wrong}: {refused.text}"


async def test_an_address_in_another_alphabet_is_read_as_it_is_written(browser: Browser) -> None:
    await browser.as_new("admin")
    one = await browser.opened(await browser.watch("bücher.example"))
    assert (one["name"], one["address"]) == ("bücher.example", "https://xn--bcher-kva.example")


def test_the_committed_spec_has_every_route() -> None:
    spec = json.loads((Path(__file__).parents[2] / "openapi.json").read_text(encoding="utf-8"))
    assert set(spec["paths"]) == {API, f"{API}/{{site_id}}", f"{API}/{{site_id}}/look"}
