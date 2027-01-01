"""error-desk over HTTP (`dev plans/contracts/error-desk.md` §3 and §4), on the harness's own
site: a visitor's browser says what broke, the site's people see it and say how it stands."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from .conftest import API, NEXT, Browser, stack

pytestmark = pytest.mark.db

NOBODY = "00000000-0000-0000-0000-000000000001"
SAFARI = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/26.1 Mobile/15E148 Safari/604.1"
)


async def test_who_may(browser: Browser) -> None:
    asked = (
        ("GET", "/errors", None),
        ("GET", f"/errors/{NOBODY}", None),
        ("PUT", f"/errors/{NOBODY}", {"state": "fixed"}),
        ("GET", "/text", None),
    )
    for role, status in (("", 401), ("member", 403), ("editor", 403)):
        person = browser.stranger()
        if role:
            await person.as_new(role)
        for method, path, body in asked:
            refused = await person.http.request(method, f"{API}{path}", json=body)
            assert refused.status_code == status, f"{role} {method} {path}: {refused.text}"
    await browser.as_new("admin")
    for method, path, body in asked[1:3]:
        missing = await browser.http.request(method, f"{API}{path}", json=body)
        assert (missing.status_code, missing.json()["code"]) == (404, "error-desk.error_not_found")


async def test_what_a_visitor_s_browser_hits_is_on_the_list(browser: Browser) -> None:
    await browser.as_new("admin")
    await browser.hits(saw="page")
    await browser.hits(
        agent=SAFARI,
        message="undefined is not an object (evaluating 'cart.lines')",
        stack="Cart@https://mechframe.test/assets/index-first.js:1:107\n"
        "render@https://mechframe.test/assets/index-first.js:1:5",
    )
    (found,) = await browser.listed()
    assert found["first_at"] <= found["last_at"]
    assert {key: found[key] for key in found if key not in ("id", "first_at", "last_at")} == {
        "state": "open",
        "saw": "page",
        "name": "TypeError",
        "message": "undefined is not an object (evaluating 'cart.lines')",
        "part": "",
        "file": "src/modules/shop/web/Cart.tsx",
        "line": 3,
        "column": 7,
        "mapped": True,
        "page": "/",
        "more_pages": 0,
        "browser": "Chrome 141 on Android",
        "more_browsers": 1,
        "times": 2,
        "back_at": None,
    }
    opened = (await browser.http.get(f"{API}/errors/{found['id']}")).json()
    assert opened["code"] == "return cart.lines.length;"
    assert [frame["own"] for frame in opened["frames"]] == [True, False]
    assert opened["build"] == "index-first.js"
    # Nothing in it says who: what a browser sent of them never came this far.
    assert "Mozilla" not in str(opened)


async def test_from_open_to_fixed_and_back(browser: Browser, serves: Callable[[str], None]) -> None:
    await browser.as_new("admin")
    await browser.hits()
    (found,) = await browser.listed()
    fixed = await browser.move(found["id"], "fixed")
    assert (fixed["state"], await browser.listed()) == ("fixed", [])
    # A tab that's still open from before: it's the same build, so it stays fixed.
    await browser.hits()
    assert [each["times"] for each in await browser.listed("fixed")] == [2]
    # An update, and it's still there.
    serves(NEXT)
    await browser.hits(build=NEXT, stack=stack(NEXT))
    (back,) = await browser.listed()
    assert (back["id"], back["times"]) == (found["id"], 3)
    assert back["back_at"] == back["last_at"]
    await browser.move(found["id"], "ignored")
    counts = (await browser.http.get(f"{API}/errors")).json()["counts"]
    assert counts == {"open": 0, "fixed": 0, "ignored": 1}
    assert (await browser.move(found["id"], "open"))["state"] == "open"


async def test_what_s_refused(browser: Browser) -> None:
    await browser.as_new("admin")
    await browser.hits()
    (found,) = await browser.listed()
    for body in ({"state": "gone"}, {}, {"state": "fixed", "times": 0}):
        refused = await browser.http.put(f"{API}/errors/{found['id']}", json=body)
        assert refused.status_code == 422, refused.text
    for params in ({"state": "gone"}, {"cursor": "nonsense"}, {"cursor": "x" * 101}):
        refused = await browser.http.get(f"{API}/errors", params=params)
        assert refused.status_code == 422, refused.text


async def test_the_open_ones_as_text_and_on_the_dashboard(browser: Browser) -> None:
    await browser.as_new("admin")
    assert (await browser.http.get(f"{API}/text")).json() == {"text": "", "count": 0, "total": 0}
    await browser.hits()
    told = (await browser.http.get(f"{API}/text")).json()
    assert (told["count"], told["total"]) == (1, 1)
    assert "src/modules/shop/web/Cart.tsx:3:7" in told["text"]
    assert "return cart.lines.length;" in told["text"]
    cards = (await browser.http.get("/api/kernel/admin/attention")).json()
    assert "/admin/errors" in str(cards)


async def test_with_the_module_off_nothing_is_kept(browser: Browser) -> None:
    await browser.as_new("admin")
    off = await browser.http.put("/api/kernel/admin/modules/error-desk", json={"on": False})
    assert off.status_code in (200, 204), off.text
    try:
        await browser.hits()
        assert (await browser.http.get(f"{API}/errors")).status_code == 404
    finally:
        on = await browser.http.put("/api/kernel/admin/modules/error-desk", json={"on": True})
        assert on.status_code in (200, 204), on.text
    assert await browser.listed() == []
