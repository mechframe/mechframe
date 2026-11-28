"""Comments over HTTP only (`dev plans/contracts/comments.md` §2, §7): who may call
each route, a guest's comment waiting and approved, a member's first and second,
a report into the kernel's queue, a closed post, and the post's server copy
holding its comments. Blog's posts are the things. Nothing here imports comments."""

from __future__ import annotations

from typing import Any

import pytest

from .conftest import Browser, unique

pytestmark = pytest.mark.db

API = "/api/comments"
POSTS = "/api/blog/admin/posts"
BOT = {"website": "", "elapsed_ms": 5000}


async def _live(browser: Browser, **fields: Any) -> tuple[str, str, Browser]:
    """A post an editor writes and publishes, in a browser of its own: its id, its slug and the editor."""
    editor = browser.stranger()
    await editor.as_new("member", "editor")
    slug = unique("p")
    made = await editor.http.post(
        POSTS, json={"title": "Catalyst is out", "slug": slug, "body": "Some words.", **fields}
    )
    assert made.status_code == 201, made.text
    post: dict[str, Any] = made.json()
    published = await editor.http.post(f"{POSTS}/{post['id']}/publish", json={})
    assert published.status_code == 200, published.text
    return str(post["id"]), slug, editor


def _guest(post: str, body: str = "Loved it.", **given: Any) -> dict[str, Any]:
    return {
        "type": "blog.post",
        "id": post,
        "body": body,
        "name": "Ama",
        "email": f"{unique('g')}@site.test",
        "bot": BOT,
        **given,
    }


async def _thread(browser: Browser, post: str, sort: str = "newest") -> dict[str, Any]:
    answer = await browser.http.get(API, params={"type": "blog.post", "id": post, "sort": sort})
    assert answer.status_code == 200, answer.text
    found: dict[str, Any] = answer.json()
    return found


async def _waiting(editor: Browser) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        answer = await editor.http.get(
            f"{API}/admin", params={"status": "waiting", **({"cursor": cursor} if cursor else {})}
        )
        assert answer.status_code == 200, answer.text
        body = answer.json()
        found += body["items"]
        cursor = body["next_cursor"]
        if cursor is None:
            return found


async def test_a_guests_comment_waits_until_staff_approve_it(browser: Browser) -> None:
    post, _, editor = await _live(browser)
    guest = browser.stranger()
    posted = await guest.http.post(API, json=_guest(post))
    assert posted.status_code == 201, posted.text
    assert posted.json()["shown"] is False
    assert (await _thread(guest, post))["items"] == []
    (queued,) = [each for each in await _waiting(editor) if each["id"] == posted.json()["id"]]
    assert (queued["kind"], queued["reason"], queued["on"]["title"]) == (
        "guest",
        "Guests always wait for approval",
        "Catalyst is out",
    )
    approved = await editor.http.post(f"{API}/admin/{queued['id']}/approve")
    assert approved.status_code == 200, approved.text
    again = await editor.http.post(f"{API}/admin/{queued['id']}/spam")
    assert again.status_code == 409
    assert again.json()["code"] == "comments.decided"
    (shown,) = (await _thread(guest, post))["items"]
    assert (shown["name"], shown["html"], shown["hearts"]) == ("Ama", "<p>Loved it.</p>", 0)


async def test_a_members_first_waits_and_then_theirs_show(browser: Browser) -> None:
    post, _, editor = await _live(browser)
    await browser.as_new()
    first = await browser.http.post(API, json={"type": "blog.post", "id": post, "body": "First"})
    assert first.status_code == 201
    assert first.json()["shown"] is False
    assert (await _thread(browser, post))["waits"] is True
    assert (await editor.http.post(f"{API}/admin/{first.json()['id']}/approve")).status_code == 200
    second = await browser.http.post(
        API,
        json={"type": "blog.post", "id": post, "body": "Second", "parent_id": first.json()["id"]},
    )
    assert second.status_code == 201
    assert second.json()["shown"] is True
    found = await _thread(browser, post)
    assert found["waits"] is False
    assert [reply["html"] for reply in found["items"][0]["replies"]] == ["<p>Second</p>"]


async def test_who_may_call_each_route(browser: Browser) -> None:
    post, _, _ = await _live(browser)
    assert (
        await browser.http.get(API, params={"type": "blog.post", "id": post})
    ).status_code == 200
    missing = await browser.http.get(API, params={"type": "shop.thing", "id": post})
    assert missing.status_code == 404
    assert missing.json()["code"] == "comments.unknown_type"
    assert (await browser.http.get(f"{API}/admin")).status_code == 401
    await browser.as_new()
    assert (await browser.http.get(f"{API}/admin")).status_code == 403
    unverified = browser.stranger()
    await unverified.as_new(verified=False)
    refused = await unverified.http.post(API, json={"type": "blog.post", "id": post, "body": "Hi"})
    assert refused.status_code == 403
    assert refused.json()["code"] == "comments.email_unverified"
    bad = await browser.stranger().http.post(
        API, json={"type": "blog.post", "id": post, "body": "Hi"}
    )
    assert bad.status_code == 422
    assert bad.json()["code"] == "comments.guest_details"


async def test_a_closed_post_keeps_its_comments_and_takes_no_more(browser: Browser) -> None:
    post, _, editor = await _live(browser)
    posted = await browser.stranger().http.post(API, json=_guest(post, "Before it closed"))
    assert (await editor.http.post(f"{API}/admin/{posted.json()['id']}/approve")).status_code == 200
    full = await editor.http.get(f"{POSTS}/{post}")
    assert full.status_code == 200, full.text
    closed = await editor.http.patch(
        f"{POSTS}/{post}", json={"version": full.json()["version"], "allow_comments": False}
    )
    assert closed.status_code == 200, closed.text
    refused = await browser.http.post(API, json=_guest(post))
    assert refused.status_code == 409
    assert refused.json()["code"] == "comments.closed"
    found = await _thread(browser, post)
    assert found["open"] is False
    # What was there stays (cubic on #175).
    assert [each["html"] for each in found["items"]] == ["<p>Before it closed</p>"]


async def test_a_shown_comment_can_be_reported_to_the_kernels_queue(browser: Browser) -> None:
    post, _, editor = await _live(browser)
    posted = await browser.stranger().http.post(API, json=_guest(post))
    assert (await editor.http.post(f"{API}/admin/{posted.json()['id']}/approve")).status_code == 200
    await browser.as_new()
    reported = await browser.http.post(
        "/api/kernel/moderation/reports",
        json={"target": {"type": "comments.comment", "id": posted.json()["id"]}, "reason": "spam"},
    )
    assert reported.status_code == 202, reported.text


async def test_the_posts_server_copy_holds_its_approved_comments(browser: Browser) -> None:
    post, slug, editor = await _live(browser)
    posted = await browser.stranger().http.post(API, json=_guest(post, "A word for crawlers"))
    page = await browser.http.get(f"/blog/{slug}")
    assert "A word for crawlers" not in page.text
    assert (await editor.http.post(f"{API}/admin/{posted.json()['id']}/approve")).status_code == 200
    page = await browser.http.get(f"/blog/{slug}")
    assert page.status_code == 200
    assert "<h2>Comments</h2>" in page.text
    assert "A word for crawlers" in page.text


async def test_a_guests_links_answer_404_for_a_token_nobody_gave(browser: Browser) -> None:
    for path in ("/guests/confirm", "/unsubscribe"):
        answer = await browser.http.post(
            f"{API}{path}", json={"token": "not-a-token-we-gave-anyone"}
        )
        assert answer.status_code == 404
        assert answer.json()["code"] == "comments.bad_token"
    assert (await browser.http.get("/comments/confirm")).status_code == 200


async def test_a_mail_clients_one_click_needs_no_session_or_origin(browser: Browser) -> None:
    """RFC 8058: a form POST to the address the header names, from another site."""
    answer = await browser.stranger().http.post(
        f"{API}/webhooks/unsubscribe",
        params={"token": "not-a-token-we-gave-anyone"},
        data={"List-Unsubscribe": "One-Click"},
        headers={"Origin": "https://mail.example.test", "Sec-Fetch-Site": "cross-site"},
    )
    assert answer.status_code == 404, answer.text
    assert answer.json()["code"] == "comments.bad_token"
