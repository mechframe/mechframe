"""Community over HTTP only (`dev plans/contracts/community.md` §2, §7): who may
call each route, each refusal, slow mode, a thread, edits within 15 minutes,
deletes, a report into the kernel's queue, the admin's channels, a published
post's card in a channel that announces it, and the server copy. Blog's posts
are the things. Nothing here imports community."""

from __future__ import annotations

from typing import Any

import pytest

from .conftest import Browser, unique

pytestmark = pytest.mark.db

API = "/api/community"
ADMIN = f"{API}/admin/channels"
POSTS = "/api/blog/admin/posts"


async def _staff(browser: Browser) -> Browser:
    """An editor, who runs the channels, in a browser of its own."""
    editor = browser.stranger()
    await editor.as_new("member", "editor")
    return editor


async def _channel(editor: Browser, **fields: Any) -> dict[str, Any]:
    made = await editor.http.post(ADMIN, json={"slug": unique("c"), **fields})
    assert made.status_code == 201, made.text
    found: dict[str, Any] = made.json()
    return found


async def _post(browser: Browser, slug: str, body: str = "Hello", **extra: Any) -> Any:
    return await browser.http.post(f"{API}/channels/{slug}/messages", json={"body": body, **extra})


async def _page(browser: Browser, slug: str) -> Any:
    return await browser.http.get(f"{API}/channels/{slug}/messages")


async def test_who_may_call_each_route(browser: Browser) -> None:
    editor = await _staff(browser)
    channel = await _channel(editor)
    slug, ident = channel["slug"], channel["id"]
    visitor = browser.stranger()
    assert (await visitor.http.get(API)).status_code == 200
    assert (await _page(visitor, slug)).status_code == 200
    message = "00000000-0000-4000-8000-000000000000"
    for method, path, body in (
        ("POST", f"{API}/channels/{slug}/messages", {"body": "x"}),
        ("PATCH", f"{API}/messages/{message}", {"body": "x"}),
        ("DELETE", f"{API}/messages/{message}", None),
        ("GET", f"{API}/channels/{slug}/people", None),
        ("POST", f"{API}/channels/{slug}/read", {"message": None}),
        ("PUT", f"{API}/messages/{message}/pin", None),
        ("DELETE", f"{API}/messages/{message}/pin", None),
        ("POST", f"{API}/live/ticket", None),
        ("GET", ADMIN, None),
        ("POST", ADMIN, {"slug": unique("c")}),
        ("PUT", f"{ADMIN}/order", {"ids": [ident]}),
        ("PUT", f"{ADMIN}/{ident}", {"slug": slug}),
        ("POST", f"{ADMIN}/{ident}/archive", None),
        ("POST", f"{ADMIN}/{ident}/restore", None),
    ):
        answer = await visitor.http.request(method, path, json=body)
        assert answer.status_code == 401, (method, path, answer.text)
    await browser.as_new()
    assert (await browser.http.get(ADMIN)).status_code == 403
    assert (await browser.http.post(f"{API}/live/ticket")).status_code == 200


async def test_a_member_is_refused_every_admin_write(browser: Browser) -> None:
    """The v1.0 gate's ask: 403 on each of the five writes, not only the list."""
    editor = await _staff(browser)
    channel = await _channel(editor)
    slug, ident = channel["slug"], channel["id"]
    await browser.as_new()
    for method, path, body in (
        ("POST", ADMIN, {"slug": unique("c")}),
        ("PUT", f"{ADMIN}/order", {"ids": [ident]}),
        ("PUT", f"{ADMIN}/{ident}", {"slug": slug, "version": channel["version"]}),
        ("POST", f"{ADMIN}/{ident}/archive", None),
        ("POST", f"{ADMIN}/{ident}/restore", None),
    ):
        answer = await browser.http.request(method, path, json=body)
        assert answer.status_code == 403, (method, path, answer.text)
    after = (await editor.http.get(ADMIN)).json()["items"]
    assert next(each for each in after if each["id"] == ident) == channel


async def test_a_member_posts_replies_in_a_thread_and_a_visitor_reads(browser: Browser) -> None:
    editor = await _staff(browser)
    channel = await _channel(editor, topic="Talk")
    await browser.as_new()
    root = await _post(browser, channel["slug"], "First")
    assert root.status_code == 201, root.text
    reply = await _post(browser, channel["slug"], "In the thread", thread=root.json()["id"])
    assert reply.status_code == 201, reply.text
    visitor = browser.stranger()
    page = (await _page(visitor, channel["slug"])).json()
    assert [each["html"] for each in page["items"]] == ["<p>First</p>"]
    assert page["items"][0]["thread"]["count"] == 1
    thread = await visitor.http.get(f"{API}/messages/{root.json()['id']}/thread")
    assert [each["html"] for each in thread.json()["items"]] == ["<p>In the thread</p>"]
    assert thread.json()["channel"] == channel["slug"]
    overview = (await visitor.http.get(API)).json()
    card = next(each for each in overview["channels"] if each["slug"] == channel["slug"])
    assert card["topic"] == "Talk"
    assert card["can_read"]
    assert not card["can_post"]
    assert card["post"] == "members"  # so a visitor is asked to join, not told nobody posts


async def test_a_members_unread_count_grows_and_goes_as_they_read(browser: Browser) -> None:
    """`dev plans/contracts/community-unread.md` §2, the routes."""
    editor = await _staff(browser)
    channel = await _channel(editor)
    slug = channel["slug"]
    reader = browser.stranger()
    await reader.as_new(verified=False)  # reading takes no verified address
    await browser.as_new()

    async def unread(who: Browser) -> int | None:
        cards = (await who.http.get(API)).json()["channels"]
        found: int | None = next(each for each in cards if each["slug"] == slug)["unread"]
        return found

    async def read(upto: str | None, where: str = slug) -> Any:
        return await reader.http.post(f"{API}/channels/{where}/read", json={"message": upto})

    first = (await _post(browser, slug, "one")).json()
    assert await unread(reader) is None  # never opened
    answer = await read(first["id"])
    assert (answer.status_code, answer.content) == (204, b"")
    assert await unread(reader) == 0
    second = (await _post(browser, slug, "two")).json()
    await _post(browser, slug, "three")
    assert await unread(reader) == 2
    assert (await _page(reader, slug)).json()["new_from"] == {
        "id": second["id"],
        "at": second["at"],
    }
    assert (await _page(browser.stranger(), slug)).json()["new_from"] is None
    assert await unread(browser.stranger()) is None
    assert (await read(second["id"])).status_code == 204
    assert await unread(reader) == 1

    paid = await _channel(editor, read="entitled")
    for answer, status, code in (
        (await read("00000000-0000-4000-8000-000000000000"), 404, "community.not_found"),
        (await read(None, unique("missing")), 404, "community.not_found"),
        (await read(None, paid["slug"]), 403, "community.no_access"),
    ):
        assert (answer.status_code, answer.json()["code"]) == (status, code), answer.text
    assert (await read("not an id")).status_code == 422
    assert (await reader.http.post(f"{API}/channels/{slug}/read", json={})).status_code == 422


async def _pins(browser: Browser, slug: str) -> Any:
    return await browser.http.get(f"{API}/channels/{slug}/pins")


async def _pin(browser: Browser, ident: str, method: str = "PUT") -> Any:
    return await browser.http.request(method, f"{API}/messages/{ident}/pin")


async def _card(browser: Browser, slug: str) -> dict[str, Any]:
    cards = (await browser.http.get(API)).json()["channels"]
    found: dict[str, Any] = next(each for each in cards if each["slug"] == slug)
    return found


async def test_staff_pin_a_message_and_a_visitor_finds_it(browser: Browser) -> None:
    """`dev plans/contracts/community-pins.md` §2, the routes."""
    editor = await _staff(browser)
    slug = (await _channel(editor))["slug"]
    await browser.as_new()
    posted = [(await _post(browser, slug, word)).json() for word in ("one", "two")]
    visitor = browser.stranger()
    assert (await _pins(visitor, slug)).json() == {"items": []}
    assert (await _card(visitor, slug))["pins"] == 0
    assert (await _card(editor, slug))["can_pin"]

    for each in posted:
        answer = await _pin(editor, each["id"])
        assert answer.status_code == 200, answer.text
        assert answer.json()["message"]["pinned"]
    again = await _pin(editor, posted[0]["id"])
    assert (again.status_code, again.json()["message"]["id"]) == (200, posted[0]["id"])
    found = (await _pins(visitor, slug)).json()["items"]
    assert [each["message"]["html"] for each in found] == ["<p>two</p>", "<p>one</p>"]
    assert all(each["by"] and each["pinned_at"] for each in found)
    assert again.json()["pinned_at"] == found[1]["pinned_at"]
    feed = (await _page(visitor, slug)).json()["items"]
    assert [each["pinned"] for each in feed] == [True, True]
    card = await _card(visitor, slug)
    assert (card["pins"], card["can_pin"]) == (2, False)

    for _ in range(2):  # taken off, and once more: the same answer
        answer = await _pin(editor, posted[1]["id"], "DELETE")
        assert (answer.status_code, answer.content) == (204, b"")
    assert (await _card(visitor, slug))["pins"] == 1
    assert (await browser.http.delete(f"{API}/messages/{posted[0]['id']}")).status_code == 204
    assert (await _pins(visitor, slug)).json() == {"items": []}
    assert (await _pin(editor, posted[0]["id"])).status_code == 404


async def test_each_pin_refused_answers_its_code(browser: Browser) -> None:
    editor = await _staff(browser)
    slug = (await _channel(editor))["slug"]
    await browser.as_new()
    posted = (await _post(browser, slug)).json()
    reply = (await _post(browser, slug, "In the thread", thread=posted["id"])).json()
    for method in ("PUT", "DELETE"):
        answer = await _pin(browser, posted["id"], method)
        assert (answer.status_code, answer.json()["code"]) == (403, "community.no_pin")
        answer = await _pin(editor, reply["id"], method)
        assert (answer.status_code, answer.json()["code"]) == (404, "community.not_found")
        assert (await _pin(editor, "not-an-id", method)).status_code == 422
    # A channel they can't open: its list is refused as its feed is, its number is 0.
    paid = await _channel(editor, read="members")
    inside = (await _post(browser, paid["slug"])).json()
    assert (await _pin(editor, inside["id"])).status_code == 200
    visitor = browser.stranger()
    assert (await _pins(visitor, paid["slug"])).json()["code"] == "community.members_only"
    assert (await _card(visitor, paid["slug"]))["pins"] == 0
    assert (await _pins(visitor, unique("missing"))).status_code == 404

    for _ in range(10):
        one = (await _post(editor, slug, unique("m"))).json()
        assert (await _pin(editor, one["id"])).status_code == 200
    full = await _pin(editor, posted["id"])
    assert (full.status_code, full.json()["code"]) == (409, "community.pins_full")
    assert full.json()["detail"] == (
        "This channel has 10 pinned messages, the most it can have. Unpin one first."
    )
    assert (await _pin(editor, one["id"], "DELETE")).status_code == 204
    assert (await _pin(editor, posted["id"])).status_code == 200


async def test_an_artist_pins_where_only_they_post(browser: Browser) -> None:
    """The owner, 2026-12-14: the artists too, in the channels only they post in."""
    admin = browser.stranger()
    await admin.as_new("member", "admin")
    role = unique("artist")
    made = await admin.http.post(
        "/api/auth/admin/roles", json={"id": role, "name": f"Artist {role[-8:]}", "permissions": []}
    )
    assert made.status_code == 201, made.text
    theirs = (await _channel(admin, post="roles", post_roles=[role]))["slug"]
    everyones = (await _channel(admin))["slug"]
    artist = browser.stranger()
    await artist.as_new("member", role)
    assert (await _card(artist, theirs))["can_pin"]
    assert not (await _card(artist, everyones))["can_pin"]
    staffs = (await _post(admin, everyones)).json()
    answer = await _pin(artist, staffs["id"])
    assert (answer.status_code, answer.json()["code"]) == (403, "community.no_pin")
    own = (await _post(artist, theirs, "Doors at 8")).json()
    assert (await _pin(admin, own["id"])).status_code == 200
    # They run the channel together: one takes off what staff pinned.
    assert (await _pin(artist, own["id"], "DELETE")).status_code == 204
    assert (await _pin(artist, own["id"])).status_code == 200
    assert len((await _pins(browser.stranger(), theirs)).json()["items"]) == 1


async def test_each_refusal_answers_its_code(browser: Browser) -> None:
    editor = await _staff(browser)
    members = await _channel(editor, read="members")
    closed = await _channel(editor, post="nobody")
    open_ = await _channel(editor)
    visitor = browser.stranger()
    assert (await _page(visitor, members["slug"])).json()["code"] == "community.members_only"
    assert (await _page(visitor, unique("missing"))).status_code == 404
    unverified = browser.stranger()
    await unverified.as_new(verified=False)
    answer = await _post(unverified, open_["slug"])
    assert answer.status_code == 403
    assert answer.json()["code"] == "community.email_unverified"
    await browser.as_new()
    answer = await _post(browser, closed["slug"])
    assert (answer.status_code, answer.json()["code"]) == (403, "community.may_not_post")
    elsewhere = await _post(browser, members["slug"], "elsewhere")
    answer = await _post(browser, open_["slug"], "x", reply_to=elsewhere.json()["id"])
    assert (answer.status_code, answer.json()["code"]) == (422, "community.bad_reply")
    assert (await _post(browser, open_["slug"], "")).status_code == 422


async def test_slow_mode_answers_429_with_the_wait(browser: Browser) -> None:
    editor = await _staff(browser)
    channel = await _channel(editor, slow_seconds=60)
    await browser.as_new()
    assert (await _post(browser, channel["slug"], "one")).status_code == 201
    again = await _post(browser, channel["slug"], "two")
    assert again.status_code == 429
    assert again.json()["code"] == "community.slow"
    assert 0 < again.json()["wait_seconds"] <= 60
    assert again.headers["Retry-After"] == str(again.json()["wait_seconds"])
    await browser.advance(61)
    assert (await _post(browser, channel["slug"], "three")).status_code == 201


async def test_an_author_edits_within_15_minutes_and_deletes_any_time(browser: Browser) -> None:
    editor = await _staff(browser)
    channel = await _channel(editor)
    await browser.as_new()
    posted = (await _post(browser, channel["slug"], "frist")).json()
    path = f"{API}/messages/{posted['id']}"
    edited = await browser.http.patch(path, json={"body": "first"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["edited"]
    assert (posted["source"], edited.json()["source"]) == ("frist", "first")
    other = browser.stranger()
    await other.as_new()
    assert (await _page(other, channel["slug"])).json()["items"][0]["source"] is None
    answer = await other.http.patch(path, json={"body": "mine now"})
    assert (answer.status_code, answer.json()["code"]) == (403, "community.not_yours")
    assert (await other.http.delete(path)).status_code == 403
    await browser.advance(16 * 60)
    late = await browser.http.patch(path, json={"body": "too late"})
    assert (late.status_code, late.json()["code"]) == (409, "community.too_late")
    assert (await browser.http.delete(path)).status_code == 204
    assert (await _page(browser, channel["slug"])).json()["items"] == []


async def test_a_message_can_be_reported_to_the_kernels_queue(browser: Browser) -> None:
    editor = await _staff(browser)
    channel = await _channel(editor)
    await browser.as_new()
    posted = (await _post(browser, channel["slug"], "rude words")).json()
    reporter = browser.stranger()
    await reporter.as_new()
    reported = await reporter.http.post(
        "/api/kernel/moderation/reports",
        json={"target": {"type": "community.message", "id": posted["id"]}, "reason": "spam"},
    )
    assert reported.status_code == 202, reported.text


async def test_staff_order_archive_and_restore_the_channels(browser: Browser) -> None:
    editor = await _staff(browser)
    channel = await _channel(editor)
    listed = (await editor.http.get(ADMIN)).json()
    open_ids = [each["id"] for each in listed["items"] if not each["archived"]]
    ordered = await editor.http.put(
        f"{ADMIN}/order",
        json={"ids": [channel["id"], *[i for i in open_ids if i != channel["id"]]]},
    )
    assert ordered.status_code == 200, ordered.text
    assert ordered.json()["items"][0]["id"] == channel["id"]
    taken = await editor.http.post(ADMIN, json={"slug": channel["slug"]})
    assert (taken.status_code, taken.json()["code"]) == (409, "community.slug_taken")
    archived = await editor.http.post(f"{ADMIN}/{channel['id']}/archive")
    assert archived.json()["archived"]
    assert (await _page(browser.stranger(), channel["slug"])).status_code == 404
    restored = await editor.http.post(f"{ADMIN}/{channel['id']}/restore")
    assert not restored.json()["archived"]


async def test_a_post_its_writer_sends_to_community_is_announced_and_crawlers_read_it(
    browser: Browser,
) -> None:
    """A blog post is announced only when its writer ticked "Post to community"
    (the owner, 2026-12-03): blog's `blog.post.published` says so."""
    editor = await _staff(browser)
    channel = await _channel(editor, announces=["blog.post"], topic="What's new")
    title = f"Catalyst {unique('t')}"
    for name, sent in ((title, True), (f"Quiet {unique('t')}", False)):
        made = await editor.http.post(
            POSTS,
            json={
                "title": name,
                "slug": unique("p"),
                "body": "Some words.",
                "post_to_community": sent,
            },
        )
        assert made.status_code == 201, made.text
        published = await editor.http.post(f"{POSTS}/{made.json()['id']}/publish", json={})
        assert published.status_code == 200, published.text
    await browser.run_jobs()
    await browser.run_jobs()  # blog's event, heard after the kernel's
    page = (await _page(browser.stranger(), channel["slug"])).json()
    cards = [each for each in page["items"] if each["card"]]
    assert [each["card"]["title"] for each in cards] == [title]
    assert cards[0]["card"]["heading"] == "New on the blog"
    assert cards[0]["author"]["badge"] == "Automatic"
    crawled = await browser.stranger().http.get(f"/community/{channel['slug']}")
    assert crawled.status_code == 200
    assert title in crawled.text
    assert "What's new" in crawled.text or "What&#x27;s new" in crawled.text
