"""Direct messages over HTTP only (`dev plans/contracts/community-dms.md` §2, §7):
who may call each route, one conversation per pair, writing and reading both
ways, the unread mark and read marks, edits and deletes, blocks answered the
same both ways, a DM reported to the kernel's queue, and the switch. Nothing
here imports community."""

from __future__ import annotations

from typing import Any

import pytest

from .conftest import Browser, Person

pytestmark = pytest.mark.db

API = "/api/community"
DMS = f"{API}/dms"
SETTINGS = "/api/kernel/admin/settings/community"
NOBODY = "00000000-0000-4000-8000-000000000000"


async def _pair(browser: Browser) -> tuple[Browser, Person, Browser, Person]:
    """Two members, each signed in in a browser of their own."""
    first = await browser.as_new()
    other = browser.stranger()
    second = await other.as_new()
    return browser, first, other, second


async def _open(browser: Browser, to: Person) -> dict[str, Any]:
    answer = await browser.http.post(DMS, json={"to": to.id})
    assert answer.status_code == 200, answer.text
    found: dict[str, Any] = answer.json()
    return found


async def _write(browser: Browser, card: dict[str, Any], body: str = "Hello", **extra: Any) -> Any:
    return await browser.http.post(f"{DMS}/{card['id']}/messages", json={"body": body, **extra})


async def test_who_may_call_each_route(browser: Browser) -> None:
    visitor = browser.stranger()
    for method, path, body in (
        ("GET", DMS, None),
        ("GET", f"{DMS}/unread", None),
        ("POST", DMS, {"to": NOBODY}),
        ("GET", f"{DMS}/{NOBODY}", None),
        ("GET", f"{DMS}/{NOBODY}/messages", None),
        ("POST", f"{DMS}/{NOBODY}/messages", {"body": "x"}),
        ("PATCH", f"{DMS}/{NOBODY}/messages/{NOBODY}", {"body": "x"}),
        ("DELETE", f"{DMS}/{NOBODY}/messages/{NOBODY}", None),
        ("POST", f"{DMS}/{NOBODY}/read", None),
        ("GET", f"{API}/blocks", None),
        ("PUT", f"{API}/blocks/{NOBODY}", None),
        ("DELETE", f"{API}/blocks/{NOBODY}", None),
    ):
        answer = await visitor.http.request(method, path, json=body)
        assert answer.status_code == 401, (method, path, answer.text)
    ada, _, _bo, bo_person = await _pair(browser)
    card = await _open(ada, bo_person)
    said = (await _write(ada, card, "Just us")).json()
    stranger = browser.stranger()
    await stranger.as_new()
    for method, path, body in (
        ("GET", f"{DMS}/{card['id']}", None),
        ("GET", f"{DMS}/{card['id']}/messages", None),
        ("POST", f"{DMS}/{card['id']}/messages", {"body": "Me too"}),
        ("PATCH", f"{DMS}/{card['id']}/messages/{said['id']}", {"body": "Mine"}),
        ("DELETE", f"{DMS}/{card['id']}/messages/{said['id']}", None),
        ("POST", f"{DMS}/{card['id']}/read", None),
    ):
        answer = await stranger.http.request(method, path, json=body)
        assert (answer.status_code, answer.json()["code"]) == (404, "community.not_found"), (
            method,
            path,
        )


async def test_two_members_write_read_and_mark_read(browser: Browser) -> None:
    ada, ada_person, bo, bo_person = await _pair(browser)
    card = await _open(ada, bo_person)
    assert card["with"]["id"] == bo_person.id
    assert card["last"] is None
    assert (await _open(bo, ada_person))["id"] == card["id"]
    hello = await _write(ada, card, "Hello Bo")
    assert hello.status_code == 201, hello.text
    back = await _write(bo, card, "Hi Ada", reply_to=hello.json()["id"])
    assert back.status_code == 201, back.text
    assert back.json()["reply_to"]["id"] == hello.json()["id"]
    page = (await ada.http.get(f"{DMS}/{card['id']}/messages")).json()
    assert [each["html"] for each in page["items"]] == ["<p>Hello Bo</p>", "<p>Hi Ada</p>"]
    assert page["before"] is None
    assert (await ada.http.get(f"{DMS}/unread")).json() == {"unread": True}
    inbox = (await ada.http.get(DMS)).json()
    assert inbox["items"][0]["id"] == card["id"]
    assert inbox["items"][0]["unread"]
    assert inbox["items"][0]["last"]["excerpt"] == "Hi Ada"
    assert (await ada.http.post(f"{DMS}/{card['id']}/read")).status_code == 204
    assert (await ada.http.get(f"{DMS}/unread")).json() == {"unread": False}
    assert not (await ada.http.get(f"{DMS}/{card['id']}")).json()["unread"]


async def test_each_refusal_answers_its_code(browser: Browser) -> None:
    ada, ada_person, bo, bo_person = await _pair(browser)
    oneself = await ada.http.post(DMS, json={"to": ada_person.id})
    assert (oneself.status_code, oneself.json()["code"]) == (404, "community.not_found")
    nobody = await ada.http.post(DMS, json={"to": NOBODY})
    assert (nobody.status_code, nobody.json()["code"]) == (404, "community.not_found")
    assert (await ada.http.post(DMS, json={"to": "not an id"})).status_code == 422
    unverified = browser.stranger()
    await unverified.as_new(verified=False)
    answer = await unverified.http.post(DMS, json={"to": bo_person.id})
    assert (answer.status_code, answer.json()["code"]) == (403, "community.email_unverified")
    card = await _open(ada, bo_person)
    mention = await _write(ada, card, f"Hi <@{bo_person.id}>")
    assert mention.status_code == 422
    said = (await _write(ada, card, "Helo")).json()
    path = f"{DMS}/{card['id']}/messages/{said['id']}"
    edited = await ada.http.patch(path, json={"body": "Hello"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["edited"]
    theirs = await bo.http.patch(path, json={"body": "Mine"})
    assert (theirs.status_code, theirs.json()["code"]) == (403, "community.not_yours")
    assert (await bo.http.delete(path)).status_code == 403
    await ada.advance(16 * 60)
    late = await ada.http.patch(path, json={"body": "Late"})
    assert (late.status_code, late.json()["code"]) == (409, "community.too_late")
    assert (await ada.http.delete(path)).status_code == 204
    assert (await bo.http.get(f"{DMS}/{card['id']}/messages")).json()["items"] == []


async def test_a_block_stops_both_and_reads_the_same(browser: Browser) -> None:
    ada, ada_person, bo, bo_person = await _pair(browser)
    card = await _open(ada, bo_person)
    assert (await bo.http.put(f"{API}/blocks/{ada_person.id}")).status_code == 204
    blocked = (await bo.http.get(f"{API}/blocks")).json()
    assert [each["id"] for each in blocked["items"]] == [ada_person.id]
    answers = [
        await _write(ada, card, "?"),
        await _write(bo, card, "?"),
        await ada.http.post(DMS, json={"to": bo_person.id}),
        await bo.http.post(DMS, json={"to": ada_person.id}),
    ]
    assert {(each.status_code, each.json()["code"], each.json()["detail"]) for each in answers} == {
        (403, "community.dm_blocked", "You can't message this member.")
    }
    assert (await ada.http.get(f"{DMS}/{card['id']}")).json()["blocked"]
    assert (await bo.http.get(f"{DMS}/{card['id']}")).json()["blocked"]
    assert (await bo.http.delete(f"{API}/blocks/{ada_person.id}")).status_code == 204
    assert (await _write(ada, card, "Again")).status_code == 201


async def test_a_dm_can_be_reported_to_the_kernels_queue(browser: Browser) -> None:
    ada, _, bo, bo_person = await _pair(browser)
    card = await _open(ada, bo_person)
    said = (await _write(ada, card, "rude words")).json()
    reported = await bo.http.post(
        "/api/kernel/moderation/reports",
        json={"target": {"type": "community.dm", "id": said["id"]}, "reason": "spam"},
    )
    assert reported.status_code == 202, reported.text


async def test_with_the_switch_off_every_route_answers_dms_off(browser: Browser) -> None:
    admin = browser.stranger()
    await admin.as_new("member", "admin")
    ada, _, _, bo_person = await _pair(browser)
    card = await _open(ada, bo_person)

    async def switch(on: bool) -> None:
        form = await admin.http.get(SETTINGS)
        assert form.status_code == 200, form.text
        saved = await admin.http.put(
            SETTINGS, json={"version": form.json()["version"], "changes": {"direct_messages": on}}
        )
        assert saved.status_code == 200, saved.text

    await switch(False)
    try:
        for method, path, body in (
            ("GET", DMS, None),
            ("GET", f"{DMS}/unread", None),
            ("POST", DMS, {"to": bo_person.id}),
            ("GET", f"{DMS}/{card['id']}", None),
            ("GET", f"{DMS}/{card['id']}/messages", None),
            ("POST", f"{DMS}/{card['id']}/messages", {"body": "x"}),
            ("POST", f"{DMS}/{card['id']}/read", None),
            ("GET", f"{API}/blocks", None),
            ("PUT", f"{API}/blocks/{bo_person.id}", None),
        ):
            answer = await ada.http.request(method, path, json=body)
            assert (answer.status_code, answer.json()["code"]) == (404, "community.dms_off"), (
                method,
                path,
            )
    finally:
        await switch(True)
    assert (await ada.http.get(f"{DMS}/{card['id']}")).status_code == 200
