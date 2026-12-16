"""The live socket through a real server (`dev plans/contracts/community.md` §2,
Live; §7): a ticket from `POST /live/ticket`, a socket at
`WEBSOCKET /api/community/live?ticket=` that watches a channel and hears what
another browser posts over HTTP, a visitor's socket without a ticket, and the
refusals: another site's page, a ticket with another session's cookie.
Nothing here imports community."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from .conftest import SITE, Browser, unique

pytestmark = pytest.mark.db

API = "/api/community"
COOKIE = "__Host-mf_session"
WAIT = 10.0


def _socket(port: int, *, ticket: str | None = None, **headers: str) -> Any:
    """A socket to the server at `port` as a browser on the site would open it."""
    path = f"{API}/live" + (f"?ticket={ticket}" if ticket else "")
    return connect(
        f"ws://mechframe.test{path}",
        host="127.0.0.1",
        port=port,
        additional_headers={"Origin": SITE, **headers},
        open_timeout=WAIT,
    )


async def _heard(socket: ClientConnection, kind: str, **where: Any) -> dict[str, Any]:
    async def wait() -> dict[str, Any]:
        while True:
            found: dict[str, Any] = json.loads(await socket.recv())
            if found.get("type") == kind and all(
                found.get(key) == value for key, value in where.items()
            ):
                return found

    return await asyncio.wait_for(wait(), WAIT)


async def _ticket(browser: Browser) -> tuple[str, str]:
    answer = await browser.http.post(f"{API}/live/ticket")
    assert answer.status_code == 200, answer.text
    assert answer.json()["expires_in"] == 60
    cookie = browser.http.cookies.get(COOKIE)
    assert cookie
    return answer.json()["ticket"], cookie


async def _channel(browser: Browser, editor: Browser | None = None) -> str:
    if editor is None:
        editor = browser.stranger()
        await editor.as_new("member", "editor")
    made = await editor.http.post(f"{API}/admin/channels", json={"slug": unique("live")})
    assert made.status_code == 201, made.text
    slug: str = made.json()["slug"]
    return slug


async def test_a_socket_hears_what_another_browser_posts(
    browser: Browser, live_server: int
) -> None:
    slug = await _channel(browser)
    await browser.as_new()
    ticket, cookie = await _ticket(browser)
    author = browser.stranger()
    await author.as_new()
    async with (
        _socket(live_server, ticket=ticket, Cookie=f"{COOKIE}={cookie}") as member,
        _socket(live_server) as visitor,
    ):
        for socket in (member, visitor):
            await _heard(socket, "online")
            await socket.send(json.dumps({"watch": slug}))
        await asyncio.sleep(
            0.5
        )  # the watches are read before the post commits: nothing answers one
        posted = await author.http.post(f"{API}/channels/{slug}/messages", json={"body": "Live"})
        assert posted.status_code == 201, posted.text
        for socket in (member, visitor):
            new = await _heard(socket, "message.new")
            assert new["message"]["id"] == posted.json()["id"]
            assert new["message"]["html"] == "<p>Live</p>"
            assert not new["message"]["mine"]
        await member.send(json.dumps({"typing": slug}))
        assert (await _heard(visitor, "typing"))["thread"] is None


async def test_a_socket_hears_how_many_are_pinned(browser: Browser, live_server: int) -> None:
    """`community-pins.md` §2, Live: every reader of the channel, whatever they watch."""
    editor = browser.stranger()
    await editor.as_new("member", "editor")
    slug = await _channel(browser, editor)
    posted = await editor.http.post(f"{API}/channels/{slug}/messages", json={"body": "Keep"})
    path = f"{API}/messages/{posted.json()['id']}/pin"
    async with _socket(live_server) as watching, _socket(live_server) as elsewhere:
        for socket in (watching, elsewhere):
            await _heard(socket, "online")
        await watching.send(json.dumps({"watch": slug}))
        await asyncio.sleep(0.5)  # as above
        for method, pins in (("PUT", 1), ("DELETE", 0)):
            answer = await editor.http.request(method, path)
            assert answer.status_code < 300, answer.text
            for socket in (watching, elsewhere):
                heard = await _heard(socket, "channel.pins")
                assert heard == {"type": "channel.pins", "channel": slug, "pins": pins}
            changed = await _heard(watching, "message.changed")  # the message, to who watches it
            assert changed["message"]["pinned"] is bool(pins)


async def test_another_sites_page_and_another_sessions_ticket_are_refused(
    browser: Browser, live_server: int
) -> None:
    with pytest.raises(InvalidStatus) as refused:
        async with _socket(live_server, Origin="https://evil.example"):
            pass
    assert refused.value.response.status_code == 403
    await browser.as_new()
    ticket, _ = await _ticket(browser)
    other = browser.stranger()
    await other.as_new()
    elsewhere = other.http.cookies.get(COOKIE)
    async with _socket(live_server, ticket=ticket, Cookie=f"{COOKIE}={elsewhere}") as socket:
        with pytest.raises(ConnectionClosed) as closed:
            await asyncio.wait_for(socket.recv(), WAIT)
    assert closed.value.rcvd is not None
    assert closed.value.rcvd.code == 4401
