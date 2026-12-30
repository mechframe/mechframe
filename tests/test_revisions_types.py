"""Hook 15 on every type of the modules' own that says its versions are kept
(decision 0134; `dev plans/contracts/revisions.md` §7), over HTTP only and
through each module's own routes: saved, changed, brought back, deleted,
undone, and deleted forever. What the hook does whatever the type is in the
kernel's contract suite, `test_hook_revisions.py`, on the probe's notes, and
what each type leaves out or puts off in its module's own tests.

A type a module adds needs its recipe here: `test_every_type_has_its_recipe`
fails without one."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import text

from kernel import Database, storage
from kernel.config import reset_config

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
REVISIONS = "/api/kernel/admin/revisions"
TRASH = "/api/kernel/admin/trash"
MODULES = Path(__file__).parents[1] / "modules"
#: What moves with any save, so says nothing of what came back.
MOVES = frozenset({"version", "updated_at", "updated_by"})


class Things:
    """What a recipe's thing names of another module's, made for one test."""

    def __init__(self, database: Database, staff: httpx.AsyncClient) -> None:
        self._database = database
        self._staff = staff

    async def image(self) -> str:
        """An image in the media library: a row as an upload leaves one."""
        ident = uuid.uuid4()
        async with self._database.sessions() as db:
            await db.execute(
                text(
                    "INSERT INTO media_image (id, version, file_version, content_type, sha256, "
                    "width, height, bytes, filename, alt, created_at, updated_at) VALUES (:id, 1, "
                    "1, 'image/png', :sha, 1200, 900, 1000, 'one.png', 'One', now(), now())"
                ),
                {"id": ident, "sha": ident.hex * 2},
            )
            await db.commit()
        return str(ident)

    async def term(self, vocabulary: str) -> str:
        """A term of the kernel's taxonomy: its slug."""
        slug = f"t-{_word()}"
        made = await self._staff.post(
            "/api/kernel/admin/terms",
            json={"vocabulary": vocabulary, "slug": slug, "label": slug, "position": 0},
        )
        assert made.status_code == 201, made.text
        return slug

    async def file(self) -> dict[str, str]:
        """A thing of the harness's own that others may point at (hook 11)."""
        made = await self._staff.post("/api/probe-delivery/files", json={"title": "Stems"})
        assert made.status_code == 201, made.text
        return {"type": "probe-delivery.file", "id": made.json()["id"]}

    async def account(self) -> str:
        """Somebody's account, holding every permission a thing's person needs."""
        email = f"types-{_word()}@site.test"
        made = await self._staff.post(
            "/api/_test/users", json={"email": email, "verified": True, "roles": ["admin"]}
        )
        assert made.status_code == 201, made.text
        return str(made.json()["id"])


Fields = dict[str, Any]


@dataclass(frozen=True)
class Recipe:
    """How the test writes one of a type's things."""

    #: Where the module's admin makes one; `<list>/<id>` reads, saves and deletes it.
    list: str
    #: What it's made with, different every time.
    made: Callable[[Things], Awaitable[Fields]]
    #: A second person's save, of every field the editor may change, given the thing as it is.
    changed: Callable[[Things, Fields], Awaitable[Fields]]
    #: What the first person saves right after making it, for a type made with less than it holds.
    filled: Callable[[Things], Awaitable[Fields]] | None = None
    #: What puts it on the site, `<list>/<id>/<publish>`; None for `shown` instead.
    publish: str | None = "publish"
    #: Fields of its answer that a restored thing may read otherwise.
    also_moves: frozenset[str] = field(default_factory=frozenset)


def _word() -> str:
    return uuid.uuid4().hex[:12]


async def _post(things: Things) -> Fields:
    return {
        "title": "Spring tour",
        "slug": f"post-{_word()}",
        "summary": "Every date.",
        "body": "Twelve nights.",
        "search_title": "Tour dates",
        "search_description": "Where to see us.",
    }


async def _post_changed(things: Things, now: Fields) -> Fields:
    return {
        "title": "Summer tour",
        "slug": f"post-{_word()}",
        "summary": "",
        "body": "Nine nights.",
        "search_title": None,
        "search_description": None,
        "allow_comments": False,
    }


async def _page(things: Things) -> Fields:
    return {
        "title": "About",
        "address": f"/page-{_word()}",
        "body": "We make music.",
        "in_footer": True,
        "menu_order": 3,
        "search_title": "About us",
        "search_description": "Who we are.",
    }


async def _page_changed(things: Things, now: Fields) -> Fields:
    return {
        "title": "Who we are",
        "address": f"/page-{_word()}",
        "body": "We make films.",
        "in_footer": False,
        "menu_order": 0,
        "search_title": None,
        "search_description": None,
    }


async def _piece(things: Things) -> Fields:
    return {
        "title": "Harbour at dusk",
        "slug": f"piece-{_word()}",
        "discipline": await things.term("portfolio_discipline"),
        "image_id": await things.image(),
        "year": 2024,
        "about": "Oil on canvas.",
        "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    }


async def _piece_changed(things: Things, now: Fields) -> Fields:
    return {
        "title": "Harbour at dawn",
        "slug": f"piece-{_word()}",
        "discipline": await things.term("portfolio_discipline"),
        "image_id": await things.image(),
        "artist_id": None,
        "year": None,
        "about": "",
        "video_url": None,
    }


async def _profile(things: Things) -> Fields:
    return {"name": "Petro", "slug": f"member-{_word()}", "line": "Painter"}


async def _profile_filled(things: Things) -> Fields:
    return {
        "disciplines": [await things.term("roster_discipline")],
        "bio": "Paints boats.",
        "badge": "Founder",
        "photo_id": await things.image(),
        "links": ["https://example.com/petro"],
        "work": [await things.file()],
        "user_id": await things.account(),
        "on_ring": True,
    }


async def _profile_changed(things: Things, now: Fields) -> Fields:
    return {
        "name": "Petro the painter",
        "slug": f"member-{_word()}",
        "line": "",
        "disciplines": [],
        "bio": "",
        "badge": "",
        "photo_id": None,
        "links": [],
        "work": [],
        "user_id": None,
        "on_ring": False,
    }


async def _product(things: Things) -> Fields:
    return {
        "title": "Night Drive",
        "slug": f"product-{_word()}",
        "line": "300 pressed",
        "description": "The first pressing.",
        "category": await things.term("shop_category"),
        "tags": [await things.term("shop_tag")],
        "images": [await things.image(), await things.image()],
        "about": await things.file(),
        "variants": [
            {"label": "CD", "price": 1500, "stock": 10, "delivers": [await things.file()]},
            {"label": "Download", "price": 900, "ships": False},
        ],
    }


async def _product_changed(things: Things, now: Fields) -> Fields:
    kept = {"label", "price", "stock", "preorder", "ships"}
    return {
        "title": "Night Drive, again",
        "slug": f"product-{_word()}",
        "line": "",
        "description": "",
        "category": None,
        "tags": [],
        "images": [await things.image()],
        "about": None,
        # The same two, since one taken off comes back with no stock: shop's own tests say so.
        "variants": [
            {
                "id": each["id"],
                **{key: each[key] for key in kept},
                "price": each["price"] + 500,
                "delivers": [],
            }
            for each in reversed(now["variants"])
        ],
    }


RECIPES: dict[str, Recipe] = {
    "blog.post": Recipe(list="/api/blog/admin/posts", made=_post, changed=_post_changed),
    "pages.page": Recipe(list="/api/pages/admin/pages", made=_page, changed=_page_changed),
    "portfolio.piece": Recipe(
        list="/api/portfolio/admin/pieces",
        made=_piece,
        changed=_piece_changed,
        also_moves=frozenset({"path"}),  # none while it's a draft
    ),
    "roster.profile": Recipe(
        list="/api/roster/admin/profiles",
        made=_profile,
        filled=_profile_filled,
        changed=_profile_changed,
        publish=None,
        also_moves=frozenset({"path"}),  # none while it's off the site
    ),
    "shop.product": Recipe(
        list="/api/shop/admin/products", made=_product, changed=_product_changed
    ),
}


def _kept() -> set[str]:
    """Every type a module of this repo says is kept."""
    manifests = (
        json.loads(path.read_text("utf-8"))
        for path in MODULES.glob("*/module.json")
        if not path.parent.name.startswith("_")
    )
    return {
        each["key"]
        for manifest in manifests
        for each in manifest["content_types"]
        if each.get("revisions") is True
    }


def test_every_type_has_its_recipe() -> None:
    assert _kept() == set(RECIPES)


@pytest_asyncio.fixture(scope="module", loop_scope="session")
async def server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
    """The harness's test app, every module in it, on the migrated database."""
    from harness.testing import build_test_app

    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(os.environ, "HARNESS_TEST_SUPPORT", "1")
        reset_config()
        app = build_test_app(migrated_url)
        patch.undo()
        reset_config()
        # The media library's files have addresses, as on a site with storage.
        patch.setattr(storage, "public_url", lambda key: f"https://files.site.test/{key}")
        async with app.router.lifespan_context(app):
            yield httpx.ASGITransport(app=app, raise_app_exceptions=False)


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    found = Database(migrated_url, pool_size=1, max_overflow=1)
    yield found
    await found.dispose()


class Browsers:
    """A browser for each person signed in, closed with the test."""

    def __init__(self, transport: httpx.AsyncBaseTransport) -> None:
        self._transport = transport
        self._open: list[httpx.AsyncClient] = []

    async def signed_in(self, role: str = "admin") -> httpx.AsyncClient:
        """A new account with `role`, in a browser of its own."""
        http = httpx.AsyncClient(
            transport=self._transport,
            base_url=SITE,
            headers={"Origin": SITE, "Sec-Fetch-Site": "same-origin"},
        )
        self._open.append(http)
        email = f"types-{_word()}@site.test"
        made = await http.post(
            "/api/_test/users",
            json={
                "email": email,
                "password": PASSWORD,
                "verified": True,
                "roles": [role],
                "totp": role != "member",
            },
        )
        assert made.status_code == 201, made.text
        answer = await http.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})
        assert answer.status_code == 200, answer.text
        if answer.json()["status"] == "second_factor":
            code = pyotp.TOTP(made.json()["totp_secret"]).now()
            answer = await http.post(
                "/api/auth/sign-in/second-factor",
                json={"challenge": answer.json()["challenge"], "totp": code},
            )
            assert answer.status_code == 200, answer.text
        assert answer.json()["status"] == "signed_in"
        return http

    async def close(self) -> None:
        for each in self._open:
            await each.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def browsers(server: httpx.AsyncBaseTransport) -> AsyncIterator[Browsers]:
    async with httpx.AsyncClient(transport=server, base_url=SITE) as http:
        reset = await http.post("/api/_test/reset")  # no sign-in counts against the next
        assert reset.status_code == 204, reset.text
    found = Browsers(server)
    yield found
    await found.close()


async def _make(
    recipe: Recipe, things: Things, staff: httpx.AsyncClient
) -> tuple[str, dict[str, Any]]:
    """One of the type's things, made by `staff`: its id, and how it reads."""
    made = await staff.post(recipe.list, json=await recipe.made(things))
    assert made.status_code == 201, made.text
    ident = made.json()["id"]
    if recipe.filled is not None:
        filled = await staff.patch(
            f"{recipe.list}/{ident}",
            json={"version": made.json()["version"], **await recipe.filled(things)},
        )
        assert filled.status_code == 200, filled.text
    return ident, await _read(staff, f"{recipe.list}/{ident}")


async def _read(browser: httpx.AsyncClient, one: str) -> dict[str, Any]:
    found = await browser.get(one)
    assert found.status_code == 200, found.text
    thing: dict[str, Any] = found.json()
    return thing


async def _held(browser: httpx.AsyncClient, kind: str, thing: str) -> list[dict[str, Any]]:
    found = await browser.get(TRASH, params={"type": kind, "thing": thing})
    assert found.status_code == 200, found.text
    items: list[dict[str, Any]] = found.json()["items"]
    return items


@pytest.mark.db
@pytest.mark.parametrize("kind", sorted(RECIPES))
async def test_saved_changed_brought_back_deleted_undone_and_deleted_forever(
    browsers: Browsers, database: Database, kind: str
) -> None:
    recipe = RECIPES[kind]
    same = MOVES | recipe.also_moves

    def but(thing: dict[str, Any], *also: str) -> dict[str, Any]:
        return {key: value for key, value in thing.items() if key not in same | set(also)}

    staff, other = await browsers.signed_in(), await browsers.signed_in()
    things = Things(database, staff)
    ident, first = await _make(recipe, things, staff)
    one = f"{recipe.list}/{ident}"

    # Somebody else's save is a version of its own, and shows what it changed.
    change = await recipe.changed(things, first)
    saved = await other.patch(one, json={"version": first["version"], **change})
    assert saved.status_code == 200, saved.text
    second = await _read(staff, one)
    params = {"type": kind, "id": ident}
    listed = (await staff.get(REVISIONS, params=params)).json()
    assert [each["now"] for each in listed["items"]] == [True, False]
    [newer, older] = [each["id"] for each in listed["items"]]
    shown = await staff.get(f"{REVISIONS}/{older}")
    assert shown.status_code == 200, shown.text
    differ = {each["key"] for each in shown.json()["changes"]}
    assert differ == set(change), "every field its editor saves is in its versions"

    # Brought back it reads as it did; an old version of the thing is refused.
    stale = await staff.post(f"{REVISIONS}/{older}/restore", json={"version": 1})
    assert stale.status_code == 409, stale.text
    back = await staff.post(f"{REVISIONS}/{older}/restore", json={"version": second["version"]})
    assert back.status_code == 200, back.text
    assert back.json()["left_out"] == []
    third = await _read(staff, one)
    assert back.json()["version"] == third["version"] > second["version"]
    assert but(third) == but(first)
    undone = await staff.get(f"{REVISIONS}/{newer}")
    assert {each["key"] for each in undone.json()["changes"]} == set(change)

    # Live, then deleted: gone from the admin and in the trash, and back as a draft.
    if recipe.publish is not None:
        state, on, off = "status", "published", "draft"
        live = await staff.post(f"{one}/{recipe.publish}", json={})
    else:
        state, on, off = "shown", True, False
        live = await staff.patch(one, json={"version": third["version"], "shown": True})
    assert live.status_code == 200, live.text
    was = await _read(staff, one)
    gone = await staff.delete(one)
    assert gone.status_code == 204, gone.text
    assert (await staff.get(one)).status_code == 404
    [held] = await _held(staff, kind, ident)
    restored = await staff.post(f"{TRASH}/{held['id']}/restore")
    assert restored.status_code == 200, restored.text
    assert restored.json()["left_out"] == []
    assert restored.json()["link"].endswith(ident)
    now = await _read(staff, one)
    assert now["version"] > was["version"], "an editor left open on it is asked about its save"
    assert but(now, state) == but(was, state)
    assert (was[state], now[state]) == (on, off)
    assert await _held(staff, kind, ident) == []

    # Deleted forever, nothing of it is left.
    assert (await staff.delete(one)).status_code == 204
    [held] = await _held(staff, kind, ident)
    assert (await staff.delete(f"{TRASH}/{held['id']}")).status_code == 204
    assert await _held(staff, kind, ident) == []
    assert (await staff.get(f"{REVISIONS}/{older}")).status_code == 404


@pytest.mark.db
@pytest.mark.parametrize("kind", sorted(RECIPES))
async def test_a_member_sees_no_version_and_no_trash(
    browsers: Browsers, database: Database, kind: str
) -> None:
    recipe, staff = RECIPES[kind], await browsers.signed_in()
    ident, _ = await _make(recipe, Things(database, staff), staff)
    params = {"type": kind, "id": ident}
    [version] = (await staff.get(REVISIONS, params=params)).json()["items"]
    assert (await staff.delete(f"{recipe.list}/{ident}")).status_code == 204
    [held] = await _held(staff, kind, ident)

    member = await browsers.signed_in("member")
    asked = [
        await member.get(REVISIONS, params=params),
        await member.get(f"{REVISIONS}/{version['id']}"),
        await member.post(f"{REVISIONS}/{version['id']}/restore", json={"version": 1}),
        await member.get(TRASH, params={"type": kind}),
        await member.post(f"{TRASH}/{held['id']}/restore"),
        await member.delete(f"{TRASH}/{held['id']}"),
    ]
    assert [each.status_code for each in asked] == [403] * len(asked)
