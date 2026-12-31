"""Review requests from outside (`dev plans/contracts/review-requests.md` §6):
the routes, who may use each, the switch, one real run of the job, the way
out, and a restored site."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import datetime
from typing import Any

import pytest

from .conftest import Browser

pytestmark = pytest.mark.db

API = "/api/review-requests"
ADMIN = f"{API}/admin"
SETTINGS = "/api/kernel/admin/settings/review-requests"
NOBODY = "00000000-0000-4000-8000-000000000000"
GOOGLE = "https://g.page/r/CabcDEF/review"
ADDRESS = "P.O. Box 12\nBoston, MA 02101"
DAY = 24 * 3600


def _address() -> str:
    return f"customer-{uuid.uuid4().hex[:12]}@example.org"


async def _owner(browser: Browser) -> None:
    browser.forget()
    await browser.as_new("member", "owner")


async def _save(browser: Browser, **values: Any) -> Any:
    form = (await browser.http.get(SETTINGS)).json()
    return await browser.http.put(SETTINGS, json={"version": form["version"], "changes": values})


async def _fresh(browser: Browser, **settings: Any) -> None:
    """Signed in as an owner, everything filled in, switched off, nobody to
    ask, and sending hours that include now."""
    await _owner(browser)
    off = await browser.http.put(f"{ADMIN}/switch", json={"on": False})
    assert off.status_code == 200, off.text
    hour = datetime.fromisoformat(await _now(browser)).hour
    saved = await _save(
        browser,
        **{
            "google_link": GOOGLE,
            "postal_address": ADDRESS,
            "send_hour": hour,
            "wait_days": 3,
            "remind": False,
            "per_day": 500,
            **settings,
        },
    )
    assert saved.status_code == 200, saved.text
    while rows := (await browser.http.get(f"{ADMIN}/requests")).json()["items"]:
        for row in rows:
            gone = await browser.http.delete(f"{ADMIN}/requests/{row['id']}")
            assert gone.status_code == 204, gone.text


async def _now(browser: Browser) -> str:
    """When the site thinks it is, from something it has just made."""
    made = await browser.http.post(f"{ADMIN}/stopped", json={"email": _address()})
    assert made.status_code == 201, made.text
    found: str = made.json()["since"]
    return found


async def _switch(browser: Browser, on: bool = True) -> Any:
    return await browser.http.put(f"{ADMIN}/switch", json={"on": on})


async def _add(browser: Browser, **given: Any) -> dict[str, Any]:
    done_on = given.pop("done_on", None)
    if done_on is None:
        done_on = datetime.fromisoformat(await _now(browser)).date().isoformat()
    made = await browser.http.post(
        f"{ADMIN}/requests",
        json={
            "name": "Dana Whitfield",
            "email": _address(),
            "about": "Kitchen repaint",
            "done_on": done_on,
            **given,
        },
    )
    assert made.status_code == 201, made.text
    found: dict[str, Any] = made.json()
    return found


async def _state(browser: Browser, request_id: str) -> str | None:
    for tab in ("to-ask", "asked"):
        page = await browser.http.get(f"{ADMIN}/requests", params={"tab": tab, "limit": 100})
        for row in page.json()["items"]:
            if row["id"] == request_id:
                found: str = row["state"]
                return found
    return None


# --- who may call each route ------------------------------------------------------------------

ADMIN_ROUTES: list[tuple[str, str, Any]] = [
    ("GET", f"{ADMIN}/overview", None),
    ("POST", f"{ADMIN}/test", None),
    ("GET", f"{ADMIN}/requests", None),
    ("POST", f"{ADMIN}/requests", {"name": "", "email": "", "done_on": "2026-01-01"}),
    ("PATCH", f"{ADMIN}/requests/{NOBODY}", {"version": 1}),
    ("DELETE", f"{ADMIN}/requests/{NOBODY}", None),
    ("POST", f"{ADMIN}/requests/{NOBODY}/ask", None),
    ("POST", f"{ADMIN}/requests/{NOBODY}/reviewed", {"reviewed": True}),
    ("POST", f"{ADMIN}/held/ask", None),
    ("GET", f"{ADMIN}/stopped", None),
    ("POST", f"{ADMIN}/stopped", {"email": ""}),
    ("DELETE", f"{ADMIN}/stopped/{NOBODY}", None),
]
SWITCH = ("PUT", f"{ADMIN}/switch", {"on": False})


async def test_every_admin_route_needs_its_permission(browser: Browser) -> None:
    stranger = browser.stranger()
    for method, path, body in [*ADMIN_ROUTES, SWITCH]:
        answer = await stranger.http.request(method, path, json=body)
        assert answer.status_code == 401, (method, path, answer.text)
    await browser.as_new("member")
    for method, path, body in [*ADMIN_ROUTES, SWITCH]:
        answer = await browser.http.request(method, path, json=body)
        assert answer.status_code == 403, (method, path, answer.text)
    browser.forget()
    await browser.as_new("member", "admin")
    for method, path, body in ADMIN_ROUTES:
        answer = await browser.http.request(method, path, json=body)
        assert answer.status_code not in (401, 403), (method, path, answer.text)


async def test_only_an_owner_can_switch_it_on(browser: Browser) -> None:
    """Not an admin, by its route or by the Settings form, and not even an
    owner by the form."""
    await _fresh(browser)
    by_form = await _save(browser, on=True)
    assert by_form.status_code == 422, by_form.text
    browser.forget()
    await browser.as_new("member", "admin")
    refused = await _switch(browser)
    assert refused.status_code == 403, refused.text
    assert (await _save(browser, on=True)).status_code in (403, 422)
    assert (await browser.http.get(f"{ADMIN}/overview")).json()["on"] is False
    await _owner(browser)
    switched = await _switch(browser)
    assert (switched.status_code, switched.json()["on"]) == (200, True)
    assert (await _switch(browser)).json()["on"] is True
    assert (await _switch(browser, False)).json()["on"] is False


async def test_the_module_switched_off_is_404_everywhere(browser: Browser) -> None:
    await _owner(browser)
    switches = "/api/kernel/admin/modules/review-requests"
    off = await browser.http.put(switches, json={"on": False})
    assert off.status_code == 200, off.text
    try:
        for method, path, body in [*ADMIN_ROUTES, SWITCH, ("GET", f"{API}/stop?token=x", None)]:
            answer = await browser.http.request(method, path, json=body)
            assert answer.status_code == 404, (method, path, answer.text)
    finally:
        back = await browser.http.put(switches, json={"on": True})
        assert back.status_code == 200, back.text


# --- the switch, and what it takes ------------------------------------------------------------


async def test_it_can_t_be_switched_on_until_it_has_what_it_needs(browser: Browser) -> None:
    await _fresh(browser, google_link="", postal_address="")
    refused = await _switch(browser)
    assert (refused.status_code, refused.json()["code"]) == (409, "review-requests.not_ready")
    assert refused.json()["missing"] == ["link", "postal_address"]
    assert refused.json()["detail"] == (
        "Review requests can't go out yet. They need a link to where a review is written "
        "and a postal address."
    )
    shown = (await browser.http.get(f"{ADMIN}/overview")).json()
    assert (shown["on"], shown["missing"]) == (False, ["link", "postal_address"])


async def test_nothing_goes_until_the_owner_s_switch_then_only_what_isn_t_late(
    browser: Browser,
) -> None:
    """The contract's first promise, with the real job, queue and mailer."""
    await _fresh(browser)
    late = await _add(browser)
    await browser.advance(DAY)
    await _owner(browser)
    fine = await _add(browser)
    await browser.advance(3 * DAY)  # the first one's day was yesterday, the second's is today
    await browser.run_job("review-requests.send")
    assert await browser.mail(late["email"]) == []
    assert await browser.mail(fine["email"]) == []

    await _owner(browser)  # days later, the owner signs in again
    counted = (await browser.http.get(f"{ADMIN}/overview")).json()["counts"]
    assert (counted["waiting"], counted["passed"], counted["held"]) == (2, 1, 0)
    switched = await _switch(browser)
    assert switched.status_code == 200, switched.text
    assert switched.json()["counts"]["held"] == 1

    await browser.run_job("review-requests.send")
    [message] = await browser.mail(fine["email"])
    assert message["subject"] == "How did it go?"
    assert "Hi Dana Whitfield," in message["text"]
    assert GOOGLE in message["text"]
    assert "P.O. Box 12, Boston, MA 02101" in message["text"]
    assert message["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert await browser.mail(late["email"]) == []
    assert await _state(browser, fine["id"]) == "asked"
    assert await _state(browser, late["id"]) == "held"

    keys = [
        each["key"]
        for each in (await browser.http.get("/api/kernel/admin/attention")).json()["items"]
    ]
    assert "review-requests.held" in keys
    asked = await browser.http.post(f"{ADMIN}/requests/{late['id']}/ask")
    assert (asked.status_code, asked.json()["state"]) == (200, "asked")
    assert len(await browser.mail(late["email"])) == 1
    await _switch(browser, False)
    refused = await browser.http.post(f"{ADMIN}/requests/{late['id']}/ask")
    assert (refused.status_code, refused.json()["code"]) == (409, "review-requests.off")


async def test_two_runs_at_once_send_one_email(browser: Browser) -> None:
    await _fresh(browser, wait_days=0)
    await _switch(browser)
    row = await _add(browser)
    await browser.advance(DAY)
    await asyncio.gather(*(browser.run_job("review-requests.send") for _ in range(3)))
    assert len(await browser.mail(row["email"])) == 1


# --- the way out ------------------------------------------------------------------------------


def _token(message: dict[str, Any]) -> str:
    found = re.search(r"/review-requests/stop\?token=(\S+)", message["text"])
    assert found, message["text"]
    assert message["headers"]["List-Unsubscribe"].endswith(f"{API}/webhooks/stop?token={found[1]}>")
    return found[1]


async def test_the_stop_link_changes_nothing_opened_and_everything_pressed(
    browser: Browser,
) -> None:
    await _fresh(browser, remind=True, remind_days=3)
    await _switch(browser)
    row = await _add(browser)
    asked = await browser.http.post(f"{ADMIN}/requests/{row['id']}/ask")
    assert asked.json()["remind_on"] is not None
    [message] = await browser.mail(row["email"])
    token = _token(message)

    stranger = browser.stranger()
    local, _, domain = row["email"].partition("@")
    for _ in range(2):
        opened = await stranger.http.get(f"{API}/stop", params={"token": token})
        assert (opened.status_code, opened.json()) == (
            200,
            {"email_hint": f"{local[0]}…@{domain}", "stopped": False},
        )
    # A mail app's own one click (RFC 8058): a form body and no cookie, from
    # its servers with no Origin, or from its own page with that page's.
    for sent_from in ({}, {"Origin": "https://mail.example", "Sec-Fetch-Site": "cross-site"}):
        mail_app = browser.stranger()
        mail_app.http.headers.pop("Origin")
        mail_app.http.headers.pop("Sec-Fetch-Site")
        clicked = await mail_app.http.post(
            f"{API}/webhooks/stop",
            params={"token": token},
            content=b"List-Unsubscribe=One-Click",
            headers={"Content-Type": "application/x-www-form-urlencoded", **sent_from},
        )
        assert clicked.status_code == 204, clicked.text
    shown = await stranger.http.get(f"{API}/stop", params={"token": token})
    assert shown.json()["stopped"] is True
    again = await stranger.http.post(f"{API}/stop", params={"token": token})
    assert (again.status_code, again.json()["stopped"]) == (200, True)

    await browser.advance(4 * DAY)
    await browser.run_job("review-requests.send")
    assert len(await browser.mail(row["email"])) == 1  # no reminder
    await _owner(browser)
    assert await _state(browser, row["id"]) == "stopped"
    refused = await browser.http.post(
        f"{ADMIN}/requests",
        json={"name": "Dana", "email": row["email"], "done_on": row["done_on"]},
    )
    assert refused.status_code == 422
    assert refused.json()["errors"] == {"email": ["They asked not to get these emails."]}


async def test_a_customer_removed_after_the_email_can_still_press_stop(browser: Browser) -> None:
    await _fresh(browser)
    await _switch(browser)
    row = await _add(browser)
    await browser.http.post(f"{ADMIN}/requests/{row['id']}/ask")
    [message] = await browser.mail(row["email"])
    gone = await browser.http.delete(f"{ADMIN}/requests/{row['id']}")
    assert gone.status_code == 204, gone.text
    assert await _state(browser, row["id"]) is None
    pressed = await browser.stranger().http.post(f"{API}/stop", params={"token": _token(message)})
    assert (pressed.status_code, pressed.json()["stopped"]) == (200, True)
    [listed] = [
        each
        for each in (await browser.http.get(f"{ADMIN}/stopped")).json()["items"]
        if each["email"] == row["email"].lower()
    ]
    assert listed["why"] == "asked"
    refused = await browser.http.delete(f"{ADMIN}/stopped/{listed['id']}")
    assert (refused.status_code, refused.json()["code"]) == (409, "review-requests.not_yours")


async def test_a_link_the_site_didn_t_sign_is_404(browser: Browser) -> None:
    for token in ("x", "A" * 140):
        for method in ("GET", "POST"):
            answer = await browser.http.request(method, f"{API}/stop", params={"token": token})
            assert (answer.status_code, answer.json()["code"]) == (
                404,
                "review-requests.unknown_link",
            )


async def test_the_stop_page_s_server_copy_is_noindex_and_says_nobody_s_address(
    browser: Browser,
) -> None:
    page = await browser.http.get("/review-requests/stop?token=abc")
    assert page.status_code == 200, page.text
    assert "noindex" in page.headers.get("x-robots-tag", "") + page.text
    assert "<h1>Stop review emails</h1>" in page.text
    assert "abc" not in page.text
    assert "review-requests" not in (await browser.http.get("/sitemap.xml")).text


# --- the lists, over HTTP -----------------------------------------------------------------------


async def test_the_lists_and_the_don_t_ask_list(browser: Browser) -> None:
    await _fresh(browser)
    row = await _add(browser)
    changed = await browser.http.patch(
        f"{ADMIN}/requests/{row['id']}", json={"version": row["version"], "about": "Fence"}
    )
    assert (changed.status_code, changed.json()["about"]) == (200, "Fence")
    crossed = await browser.http.patch(
        f"{ADMIN}/requests/{row['id']}", json={"version": row["version"], "about": "Trim"}
    )
    assert (crossed.status_code, crossed.json()["code"]) == (409, "review-requests.changed")
    first = await browser.http.get(f"{ADMIN}/requests", params={"limit": 1})
    assert [each["id"] for each in first.json()["items"]] == [row["id"]]

    put = await browser.http.post(f"{ADMIN}/stopped", json={"email": row["email"]})
    assert (put.status_code, put.json()["why"]) == (201, "staff")
    assert await _state(browser, row["id"]) is None
    listed = (await browser.http.get(f"{ADMIN}/stopped")).json()["items"]
    assert put.json()["id"] in [each["id"] for each in listed]
    off = await browser.http.delete(f"{ADMIN}/stopped/{put.json()['id']}")
    assert off.status_code == 204, off.text
    again = await _add(browser, email=row["email"])
    seen = await browser.http.post(
        f"{ADMIN}/requests/{again['id']}/reviewed", json={"reviewed": True}
    )
    assert (seen.status_code, seen.json()["code"]) == (409, "review-requests.not_asked")
    held = await browser.http.post(f"{ADMIN}/held/ask")
    assert (held.status_code, held.json()["code"]) == (409, "review-requests.off")
    await _switch(browser)
    held = await browser.http.post(f"{ADMIN}/held/ask")
    assert (held.status_code, held.json()) == (200, {"asking": 0})


async def test_a_test_goes_only_to_the_person_asking(browser: Browser) -> None:
    await _fresh(browser)
    browser.forget()
    asker = await browser.as_new("member", "admin")
    sent = await browser.http.post(f"{ADMIN}/test")
    assert (sent.status_code, sent.json()) == (200, {"to": asker.email})
    [message] = [
        each for each in await browser.mail(asker.email) if each["subject"].startswith("[Test]")
    ]
    assert message["headers"] in ({}, None)
    shown = (await browser.http.get(f"{ADMIN}/overview")).json()["email"]
    assert message["subject"] == f"[Test] {shown['subject']}"
    for paragraph in shown["paragraphs"]:
        assert paragraph in message["text"]


# --- the nightly prune, and a restored site -------------------------------------------------------


async def test_the_prune_is_a_job_of_its_own(browser: Browser) -> None:
    await browser.run_job("review-requests.prune")


async def test_a_body_with_a_number_for_a_day_is_422(browser: Browser) -> None:
    await _fresh(browser)
    refused = await browser.http.post(
        f"{ADMIN}/requests",
        json={"name": "Dana", "email": "dana@example.org", "done_on": 1_804_636_800},
    )
    assert refused.status_code == 422, refused.text


async def test_a_restored_site_is_off_and_asks_nobody_by_itself(browser: Browser) -> None:
    """Hook 13 (decision 0126): the copy may have forgotten who was asked or said stop."""
    await _fresh(browser)
    await _switch(browser)
    row = await _add(browser)
    done = await browser.http.post("/api/_test/restored", json={})
    assert done.status_code == 200, done.text
    assert "review-requests" in done.json()["modules"]
    left = " ".join(done.json()["left"])
    assert "Review requests are switched off" in left
    assert "Customers who were waiting to be asked are held" in left
    await _owner(browser)  # the restore signed everyone out
    assert (await browser.http.get(f"{ADMIN}/overview")).json()["on"] is False
    assert await _state(browser, row["id"]) == "held"
    await _switch(browser)
    await browser.advance(3 * DAY)
    await browser.run_job("review-requests.send")
    assert await browser.mail(row["email"]) == []
    # Off already, a second restore has nothing to say.
    await _owner(browser)
    await _switch(browser, False)
    again = await browser.http.post("/api/_test/restored", json={})
    assert "Review requests" not in " ".join(again.json()["left"])
