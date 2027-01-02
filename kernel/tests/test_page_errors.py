"""The errors visitors' browsers hit (`kernel.page_errors`, decision 0166, hook 20): what's
left out, what's taken out, and who hears."""

from __future__ import annotations

import json
import logging
import sys
import textwrap
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from harness.fake_build import built, source_map
from kernel import page_errors, server_copy
from kernel.auth.sessions import device_label
from kernel.modules import InstalledModule, Manifest, load_module
from kernel.page_errors import PageError, said

from .conftest import AppFactory, Client, FakePages, public_module, unique_id

NAME = "index-1a2b.js"
AT = f"https://site.test/assets/{NAME}"
#: The third line of `Cart.tsx`, and a library's.
CART, LIBRARY = f"{AT}:1:105", f"{AT}:1:5"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)
WORDS = "undefined is not an object (evaluating 'cart.lines.length')"

CHROME = f"""TypeError: Cannot read properties of undefined (reading 'length')
    at ce ({CART})
    at async Promise.all (index 0)
    at Ra ({LIBRARY})"""
FIREFOX = f"ce@{CART}\nRa/<@{LIBRARY}\n"
SAFARI = f"ce@{CART}\n@{LIBRARY}\nforEach@[native code]\nmodule code@{AT}:2:1"


class Ears:
    """A module that listens, and what it heard."""

    def __init__(self, *, raises: bool = False) -> None:
        self.heard: list[PageError] = []
        raw = {"id": unique_id("ears"), "name": "Ears", "version": "0.1.0"}

        async def hear(db: AsyncSession, error: PageError) -> None:
            self.heard.append(error)
            if raises:
                await db.execute(text("SELECT nothing FROM nowhere"))

        self.module = InstalledModule(Manifest.from_dict(raw), hear_page_error=hear)

    @property
    def one(self) -> PageError:
        (found,) = self.heard
        return found


Send = Callable[..., Awaitable[httpx.Response]]


def _sends(client: httpx.AsyncClient) -> Send:
    async def send(agent: str = IPHONE, **more: Any) -> httpx.Response:
        report = {
            "saw": "nothing",
            "name": "TypeError",
            "message": WORDS,
            "stack": SAFARI,
            "path": "/",
            "route": "/",
            "build": NAME,
            **more,
        }
        return await client.post(
            "/api/kernel/page-errors", json=report, headers={"user-agent": agent}
        )

    return send


@pytest.fixture
def site(tmp_path: Path, app_factory: AppFactory) -> Callable[..., Client]:
    """A site with a built web app and its maps, whose module `notes` has public pages: one to
    be found, one that isn't, and one that moved."""
    built(tmp_path, NAME, map_=source_map())

    def make(
        *installed: InstalledModule,
        modules: str = "*",
        fails: Exception | None = None,
        **more: Any,
    ) -> Client:
        words = server_copy.h1("Hello")
        pages = FakePages(
            {
                "/notes/hello": server_copy.Page("Hello", "A note.", words),
                "/notes/key-4711": server_copy.Page("Yours", "A note.", words, noindex=True),
                "/notes/moved": server_copy.Moved("/notes/hello"),
            },
            error=fails,
        )
        notes = public_module(
            "notes", public=["/notes/:slug"], member=["/mine/:id"], pages=pages, name="Notes"
        )
        config = {"web_dist": str(tmp_path), "modules": modules, "rate_limit_enabled": False}
        return Client(app_factory([notes, *installed], **{**config, **more}))

    return make


# --- what a module hears --------------------------------------------------------------------


@pytest.mark.parametrize("stack", [CHROME, FIREFOX, SAFARI])
async def test_a_module_hears_where_it_broke_in_every_browser_s_words(
    site: Callable[..., Client], stack: str
) -> None:
    ears = Ears()
    async with site(ears.module) as client:
        answer = await _sends(client)(stack=stack)
    assert (answer.status_code, answer.content) == (204, b"")
    error = ears.one
    assert (error.saw, error.name, error.message) == ("nothing", "TypeError", WORDS)
    assert (error.page, error.device, error.build) == ("/", "Safari 17 on iPhone", NAME)
    assert error.place is not None
    assert (error.place.file, error.place.line) == ("src/modules/shop/web/Cart.tsx", 3)
    assert error.place.code == "return cart.lines.length;"
    assert [each.file for each in error.frames][:2] == [
        "src/modules/shop/web/Cart.tsx",
        "node_modules/react-dom/index.js",
    ]


async def test_the_place_is_the_first_that_isn_t_a_library_s(site: Callable[..., Client]) -> None:
    ears = Ears()
    async with site(ears.module) as client:
        send = _sends(client)
        await send(stack=f"Ra@{LIBRARY}\nce@{CART}")
        await send(stack=f"Ra@{LIBRARY}")
    places = [each.place.file for each in ears.heard if each.place]
    assert places == ["src/modules/shop/web/Cart.tsx", "node_modules/react-dom/index.js"]


async def test_what_led_there_is_kept_to_ten(site: Callable[..., Client]) -> None:
    ears = Ears()
    async with site(ears.module) as client:
        await _sends(client)(stack="\n".join([f"ce@{CART}"] * 40))
    assert len(ears.one.frames) == page_errors.MAX_FRAMES


async def test_a_part_that_failed_is_named(site: Callable[..., Client]) -> None:
    ears = Ears()
    async with site(ears.module) as client:
        send = _sends(client)
        await send(saw="part", part="blog's part of site.footer")
        # What a visitor saw break is told even when nothing says where.
        await send(saw="page", part="ignored", stack="", name="not/a name")
    part, page = ears.heard
    assert (part.saw, part.part) == ("part", "blog's part of site.footer")
    assert (page.saw, page.part, page.name, page.place, page.frames) == (
        "page",
        "",
        "Error",
        None,
        (),
    )


# --- what's left out ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "more",
    [
        {"stack": f"w@chrome-extension://abcdefgh/content.js:1:20\nce@{CART}"},
        {"stack": f"w@webkit-masked-url://hidden/:1:20\nce@{CART}"},
        # An app's own browser puts its script in the page itself.
        {"stack": f"onReady@https://site.test/:12:4\nce@{CART}"},
        {"stack": ""},
        {"stack": "ce@https://site.test/assets/gone-9z.js:1:5"},
        {"build": "index-old.js"},
        {"build": ""},
        {"name": "AbortError", "message": "The user aborted a request."},
        {"message": "Failed to fetch"},
        {"message": "Load failed"},
        {"message": "NetworkError when attempting to fetch resource."},
        {"message": f"Failed to fetch dynamically imported module: {AT}"},
        {"message": "Importing a module script failed."},
        {"message": "Script error."},
        {"message": "ResizeObserver loop completed with undelivered notifications."},
        {"agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"},
    ],
)
async def test_what_isn_t_the_site_s_fault_is_left_out(
    site: Callable[..., Client], more: dict[str, Any]
) -> None:
    ears = Ears()
    async with site(ears.module) as client:
        assert (await _sends(client)(**more)).status_code == 204
    assert ears.heard == []


async def test_a_site_with_no_build_hears_nothing(
    app_factory: AppFactory,
) -> None:
    ears = Ears()
    async with Client(app_factory([ears.module], modules="*")) as client:
        for build in (NAME, ""):
            assert (await _sends(client)(build=build)).status_code == 204
    assert ears.heard == []


# --- what's taken out -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "left"),
    [
        (WORDS, WORDS),
        (
            "Cannot read properties of undefined (reading 'length')",
            "Cannot read properties of undefined (reading 'length')",
        ),
        ("Can't find variable: gtag", "Can't find variable: gtag"),
        ("No order for weaver@example.com", "No order for [address]"),
        (
            "Unexpected token 'J', \"John Smith, 12 Oak St\" is not valid JSON",
            "Unexpected token 'J', \"…\" is not valid JSON",
        ),
        # What JSON couldn't be read of may be a name alone, and hold quotes of its own.
        ('"Alice" is not valid JSON', '"…" is not valid JSON'),
        (
            'JSON Parse error: Unexpected identifier "Alice"',
            'JSON Parse error: Unexpected identifier "…"',
        ),
        (
            'Unexpected token \'S\', ...""name": Smith"... is not valid JSON',
            "Unexpected token 'S', ...\"…\"... is not valid JSON",
        ),
        ('"undefined" is not valid JSON', '"undefined" is not valid JSON'),
        ("Unexpected token } in JSON at position 41", "Unexpected token } in JSON at position 41"),
        ("Couldn't call +1 (555) 010-9999 back", "Couldn't call [number] back"),
        ("Order 1234567 isn't paid", "Order [number] isn't paid"),
        (
            "Minified React error #185; visit https://react.dev/errors/185?args[]=me",
            "Minified React error #185; visit https://react.dev/errors/185?[redacted]",
        ),
        ("No thread 7f0c1d2e-0000-4000-8000-0123456789ab", "No thread [id]"),
        ("Two\nlines\u202e and\x00 more", "Two lines and more"),
        ("x" * 9 + " word" * 200, None),
    ],
)
def test_the_message_says_nothing_a_person_typed(message: str, left: str | None) -> None:
    found = said(message)
    assert len(found) <= page_errors.MAX_MESSAGE
    assert found == left if left is not None else found.endswith("…")


@pytest.mark.parametrize(
    ("path", "route", "page"),
    [
        ("/", "/", "/"),
        ("/cart", "/cart", "/cart"),
        # A page to be found goes by its own address.
        ("/notes/hello", "/notes/:slug", "/notes/hello"),
        # One kept out of search, one that moved, one that isn't there: by its shape.
        ("/notes/key-4711", "/notes/:slug", "/notes/:slug"),
        ("/notes/moved", "/notes/:slug", "/notes/:slug"),
        ("/notes/none", "/notes/:slug", "/notes/:slug"),
        ("/mine/8c1f", "/mine/:id", "/mine/:id"),
        ("/admin/shop/orders/12", "/admin/shop/orders/:id", "/admin/shop/orders/:id"),
        ("/docs/a/b", "/docs/*", "/docs/*"),
        ("/wp-login.php", "*", "*"),
        # A shape that isn't the address's own, or isn't one.
        ("/notes/hello", "/mine/:id", ""),
        ("/notes/hello", "/notes/:slug/more", ""),
        ("/notes/hello", "javascript:alert(1)", ""),
        ("notes", "/notes", ""),
        ("", "", ""),
    ],
)
async def test_only_a_page_to_be_found_goes_by_its_own_address(
    site: Callable[..., Client], path: str, route: str, page: str
) -> None:
    ears = Ears()
    async with site(ears.module) as client:
        await _sends(client)(path=path, route=route)
    assert ears.one.page == page


async def test_a_page_that_can_t_be_read_goes_by_its_shape(site: Callable[..., Client]) -> None:
    ears = Ears()
    async with site(ears.module, fails=RuntimeError("no rows")) as client:
        await _sends(client)(path="/notes/hello", route="/notes/:slug")
    assert ears.one.page == "/notes/:slug"


@pytest.mark.parametrize(
    ("agent", "label"),
    [
        (IPHONE, "Safari 17 on iPhone"),
        (
            "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/141.0.0.0 Mobile Safari/537.36",
            "Chrome 141 on Android",
        ),
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/141.0.0.0 Safari/537.36 Edg/141.0.3537.57",
            "Edge 141 on Windows",
        ),
        (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:144.0) Gecko/20100101 Firefox/144.0",
            "Firefox 144 on Mac",
        ),
        ("curl/8.5.0", "An unknown device"),
    ],
)
def test_a_browser_goes_by_its_name_and_number(agent: str, label: str) -> None:
    assert device_label(agent, version=True) == label
    assert device_label(agent) == label.replace(" 17", "").replace(" 141", "").replace(" 144", "")


# --- who hears ------------------------------------------------------------------------------


async def test_one_that_raises_leaves_the_others_theirs(
    site: Callable[..., Client], caplog: pytest.LogCaptureFixture
) -> None:
    broken, fine = Ears(raises=True), Ears()
    first, second = sorted((broken, fine), key=lambda each: each.module.id)
    with caplog.at_level(logging.ERROR, logger="kernel.page_errors"):
        async with site(first.module, second.module) as client:
            assert (await _sends(client)()).status_code == 204
    assert (len(broken.heard), len(fine.heard)) == (1, 1)
    assert [each.getMessage() for each in caplog.records] == [
        f"{broken.module.id} couldn't take an error a visitor's browser hit."
    ]


async def test_a_module_that_s_off_hears_nothing(site: Callable[..., Client]) -> None:
    ears = Ears()
    async with site(ears.module, modules="notes") as client:
        assert (await _sends(client)()).status_code == 204
    assert ears.heard == []


async def test_nobody_listening_is_no_trouble(site: Callable[..., Client]) -> None:
    async with site() as client:
        assert (await _sends(client)()).status_code == 204


async def test_one_address_sends_twenty_in_ten_minutes(site: Callable[..., Client]) -> None:
    ears = Ears()
    async with site(ears.module, rate_limit_enabled=True) as client:
        send = _sends(client)
        codes = [(await send()).status_code for _ in range(21)]
    assert codes == [204] * 20 + [429]
    assert len(ears.heard) == 20


@pytest.mark.parametrize(
    "more", [{"saw": "other"}, {"stack": "x" * 8001}, {"email": "me@example.com"}, {"build": None}]
)
async def test_one_in_another_shape_is_refused(
    site: Callable[..., Client], more: dict[str, Any]
) -> None:
    ears = Ears()
    async with site(ears.module) as client:
        answer = await _sends(client)(**more)
    assert (answer.status_code, ears.heard) == (422, [])


async def test_a_source_map_is_never_served(site: Callable[..., Client]) -> None:
    async with site() as client:
        assert (await client.get(f"/assets/{NAME}")).status_code == 200
        ways = (
            ".map",
            ".MAP",
            "%2Emap",
            ".map/",
            ".map//",
            ".map%2F",
            ".map/.",
            ".map/%2E",
            ".map/x/%2E%2E",
        )
        for way in ways:
            answer = await client.get(f"/assets/{NAME}{way}", follow_redirects=True)
            assert (way, answer.status_code) == (way, 404)
            assert "useCart" not in answer.text


def test_what_a_module_gives_is_found_by_its_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = unique_id("ears").replace("-", "_")
    folder = tmp_path / package
    folder.mkdir()
    (folder / "__init__.py").write_text("", "utf-8")
    (folder / "page_errors.py").write_text(
        textwrap.dedent("""
            async def _hear(db, error):
                pass

            HEAR = _hear
            """),
        "utf-8",
    )
    manifest = tmp_path / "module.json"
    manifest.write_text(
        json.dumps({"id": package.replace("_", "-"), "name": "Ears", "version": "0.1.0"}), "utf-8"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = load_module(manifest)
    finally:
        for name in [each for each in sys.modules if each.split(".")[0] == package]:
            del sys.modules[name]
    assert [module for module, _ in page_errors.build([found])] == [found.id]


def test_one_that_isn_t_async_is_refused() -> None:
    raw = {"id": "ears", "name": "Ears", "version": "0.1.0"}
    module = InstalledModule(Manifest.from_dict(raw), hear_page_error=lambda db, error: None)  # type: ignore[arg-type, return-value]
    with pytest.raises(ValueError, match=r"ears's page_errors\.py: HEAR must be async def"):
        page_errors.build([module])
