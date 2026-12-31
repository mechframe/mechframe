"""Asking another site about one address (contract §2's table and §3): what's surely
broken, what must never be called broken, and the manners."""

from __future__ import annotations

import asyncio
import ssl
import time

import httpx
import pytest
from link_check import asking
from link_check.asking import Finding, Turns

from harness.fake_outside import FakeOutside, Says
from kernel import outside

ADDRESS = "https://other.example/page"
PICTURE = "https://other.example/loaf.png"


async def _ask(address: str = ADDRESS, *, picture: bool = False) -> Finding:
    async with asking.client() as http:
        return await asking.ask(http, Turns(), address, picture=picture)


async def test_a_good_one_is_asked_once_and_its_body_isn_t(web: FakeOutside) -> None:
    assert await _ask() == Finding(None, 200)
    assert web.asked == [f"HEAD {ADDRESS}"]


@pytest.mark.parametrize(
    ("status", "found"),
    [
        (404, Finding("gone", 404)),
        (410, Finding("gone", 410)),
        (400, Finding("turned_away", 400, sure=False)),
        (401, Finding("turned_away", 401, sure=False)),
        (403, Finding("turned_away", 403, sure=False)),
        (429, Finding("turned_away", 429, sure=False)),
        (999, Finding("their_trouble", 999, sure=False)),  # LinkedIn's
        (500, Finding("their_trouble", 500, sure=False)),
        (503, Finding("their_trouble", 503, sure=False)),
        (304, Finding("unclear", 304, sure=False)),
    ],
)
async def test_only_a_page_that_s_gone_is_surely_broken(
    web: FakeOutside, status: int, found: Finding
) -> None:
    web.answers[ADDRESS] = Says(status=status)
    assert await _ask() == found
    assert web.asked == [f"HEAD {ADDRESS}", f"GET {ADDRESS}"]  # not on HEAD's word alone


async def test_a_site_that_answers_head_badly_is_good(web: FakeOutside) -> None:
    web.answers[ADDRESS] = Says(head=404)
    assert await _ask() == Finding(None, 200)


async def test_moves_are_followed_to_what_s_there(web: FakeOutside) -> None:
    web.answers |= {
        ADDRESS: Says(status=301, to="/new#part"),
        "https://other.example/new": Says(to="https://elsewhere.example/x"),
    }
    assert await _ask() == Finding(None, 200)
    assert web.asked[-1] == "HEAD https://elsewhere.example/x"
    web.answers["https://elsewhere.example/x"] = Says(status=404)
    assert await _ask() == Finding("gone", 404)


async def test_one_that_goes_round_in_circles(web: FakeOutside) -> None:
    web.answers[ADDRESS] = Says(to=ADDRESS)
    assert await _ask() == Finding("loops", 302)
    assert len(web.asked) == 2 * (asking.MAX_MOVES + 1)
    # A browser would have come back with the cookie, and got in.
    web.answers[ADDRESS] = Says(to=ADDRESS, cookie=True)
    assert await _ask() == Finding("loops", 302, sure=False)


@pytest.mark.parametrize(
    ("error", "found"),
    [
        ("no_host", Finding("no_site")),
        ("refused", Finding("down")),
        ("certificate", Finding("certificate")),
        ("slow", Finding("unclear", sure=False)),
    ],
)
async def test_one_that_doesn_t_answer(web: FakeOutside, error: str, found: Finding) -> None:
    web.answers[ADDRESS] = Says(error=error)  # type: ignore[arg-type]
    assert await _ask() == found


@pytest.mark.parametrize(
    ("code", "found"),
    [
        (10, Finding("certificate")),  # expired
        (62, Finding("certificate")),  # another site's
        (18, Finding("certificate")),  # its own word
        (20, Finding("unclear", sure=False)),  # a part of the chain is missing: browsers fetch it
        (19, Finding("unclear", sure=False)),
    ],
)
async def test_a_certificate_is_bad_only_where_a_browser_would_stop(
    monkeypatch: pytest.MonkeyPatch, web: FakeOutside, code: int, found: Finding
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        cause = ssl.SSLCertVerificationError(1, "no")
        cause.verify_code = code
        error = httpx.ConnectError("no")
        error.__context__ = cause
        raise error

    outside.use(httpx.MockTransport(refuse))
    assert await _ask() == found


@pytest.mark.parametrize(
    ("address", "found"),
    [
        ("http://localhost/", Finding("private")),
        ("https://192.168.1.20/cam", Finding("private")),
        ("https://other.example:8443/", Finding("unclear", sure=False)),
        ("https://me:secret@other.example/", Finding("unclear", sure=False)),
    ],
)
async def test_what_the_guard_won_t_ask(web: FakeOutside, address: str, found: Finding) -> None:
    assert await _ask(address) == found
    assert web.asked == []


async def test_a_picture_that_answers_with_a_page(web: FakeOutside) -> None:
    assert await _ask(PICTURE, picture=True) == Finding(None, 200)
    web.answers[PICTURE] = Says(kind="text/html; charset=utf-8")
    assert await _ask(PICTURE, picture=True) == Finding("not_picture", 200)
    assert await _ask(PICTURE) == Finding(None, 200)  # a link to it opens
    web.answers[PICTURE] = Says(kind="application/octet-stream")
    assert await _ask(PICTURE, picture=True) == Finding(None, 200)
    # A video's page isn't a picture, however well it plays: its player isn't asked.
    video = "https://youtu.be/dQw4w9WgXcQ"
    assert await _ask(video, picture=True) == Finding("not_picture", 200)
    assert all(video in asked for asked in web.asked[-2:])


async def test_a_name_with_an_emoji_in_it_is_asked_like_any_other(web: FakeOutside) -> None:
    emoji = "https://xn--ls8h.example/"
    assert asking.host_of(emoji) == "xn--ls8h.example"
    assert await _ask(emoji) == Finding(None, 200)
    web.answers[emoji] = Says(status=404)
    assert await _ask(emoji) == Finding("gone", 404)
    # httpx reads where an answer moves to by itself, and stops there: never called broken.
    web.answers[ADDRESS] = Says(to=emoji)
    assert await _ask() == Finding("unclear", sure=False)


@pytest.mark.parametrize(
    ("status", "found"),
    [
        (200, Finding(None, 200)),
        (404, Finding("unplayable", 404)),
        (401, Finding("kept", 401)),
        (403, Finding("kept", 403)),
        (400, Finding("turned_away", 400, sure=False)),
        (429, Finding("turned_away", 429, sure=False)),
        (500, Finding("their_trouble", 500, sure=False)),
    ],
)
async def test_a_video_is_asked_of_its_player(
    web: FakeOutside, status: int, found: Finding
) -> None:
    about = (
        "https://www.youtube.com/oembed?format=json"
        "&url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3DdQw4w9WgXcQ"
    )
    web.answers[about] = Says(status=status)
    assert await _ask("https://youtu.be/dQw4w9WgXcQ") == found
    assert web.asked == [f"GET {about}"]
    assert asking.host_of("https://youtu.be/dQw4w9WgXcQ") == "www.youtube.com"


async def test_anything_a_stranger_sends_is_an_answer(web: FakeOutside) -> None:
    web.answers[ADDRESS] = Says(to="https://x.example:99999999/")
    assert (await _ask()).sure is False
    web.answers[ADDRESS] = Says(to="itms-apps://a-shop/1")  # a move into an app
    assert (await _ask()).sure is False

    def breaks(request: httpx.Request) -> httpx.Response:
        raise KeyError("nobody thought of this")

    outside.use(httpx.MockTransport(breaks))
    assert await _ask() == Finding("unclear", sure=False)


async def test_one_that_never_ends_is_let_go(
    monkeypatch: pytest.MonkeyPatch, web: FakeOutside
) -> None:
    async def forever(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(30)
        return httpx.Response(200)

    outside.use(httpx.MockTransport(forever))
    async with asking.client() as http:
        found = await asking.ask(http, Turns(), ADDRESS, picture=False, longest=0.05)
    assert found == Finding("unclear", sure=False)


async def test_a_host_is_asked_one_thing_at_a_time_with_a_wait_between(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(asking, "GAP_SECONDS", 0.05)
    turns, busy, began = Turns(), 0, time.monotonic()
    starts: list[float] = []

    async def one(host: str) -> None:
        nonlocal busy
        async with turns.of(host):
            if host == "a.example":
                busy += 1
                assert busy == 1
                starts.append(time.monotonic() - began)
                await asyncio.sleep(0.01)
                busy -= 1

    await asyncio.gather(*(one("a.example") for _ in range(3)), one("b.example"))
    assert starts[1] - starts[0] >= 0.05
    assert starts[2] - starts[1] >= 0.05


def test_it_says_what_it_is_and_nothing_of_the_site_s() -> None:
    headers = asking.client().headers
    assert headers["user-agent"] == "MechFrame link check"
    assert "referer" not in headers
