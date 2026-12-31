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
from typing import Any, Literal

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

    async def release(self) -> str:
        """A release to put songs on: its id."""
        made = await self._staff.post(
            "/api/discography/admin/releases",
            json={"title": "Unified Vibration", "slug": f"release-{_word()}"},
        )
        assert made.status_code == 201, made.text
        return str(made.json()["id"])

    async def track(self, release: str) -> str:
        """A song on `release`, by its link: its id."""
        made = await self._staff.post(
            f"/api/discography/admin/releases/{release}/tracks", json=_song()
        )
        assert made.status_code == 201, made.text
        return str(made.json()["id"])

    async def roles(self) -> list[str]:
        """The ids of the roles a credit may give."""
        found = await self._staff.get("/api/discography/admin/roles")
        assert found.status_code == 200, found.text
        return [each["id"] for each in found.json()["items"]]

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
    #: What the first person saves right after making it, given it as made, for a type made with
    #: less than it holds.
    filled: Callable[[Things, Fields], Awaitable[Fields]] | None = None
    #: What else the first person puts in it, given its id, through routes of its own that no
    #: save of its words goes through: an album's photos.
    puts_in: Callable[[Things, httpx.AsyncClient, str], Awaitable[None]] | None = None
    #: What the second person changes the same way, given the thing as it is: the fields it moves.
    changes_in: Callable[[Things, httpx.AsyncClient, Fields], Awaitable[set[str]]] | None = None
    #: Where it's made, when that isn't its list.
    made_at: Callable[[Things], Awaitable[str]] | None = None
    #: The place of the site's one is kept at, for a type that has one a place: `<list>/<place>`
    #: saves it whole, the first time too, and deletes it, and its list reads it.
    place: str | None = None
    #: How it goes on the site, to be deleted there: `<list>/<id>/publish`, or a save of `shown`;
    #: None for one that isn't: a song has no draft of its own, and only a draft of a dish, a
    #: newsletter, a panel or a picker is deleted. Their modules' own tests have the rest.
    shows: Literal["publish", "shown"] | None = "publish"
    #: Fields of its answer, at any depth, that a restored thing may read otherwise.
    also_moves: frozenset[str] = field(default_factory=frozenset)

    def one(self, ident: str) -> str:
        """Its address in the admin's API."""
        return f"{self.list}/{self.place or ident}"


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


async def _profile_filled(things: Things, now: Fields) -> Fields:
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


async def _dish(things: Things) -> Fields:
    return {"name": "Tomato tart", "slug": f"dish-{_word()}"}


async def _dish_filled(things: Things, now: Fields) -> Fields:
    return {
        "tagline": "Late summer.",
        "summary": "A crisp open tart.",
        "allergens": "Contains wheat.",
        "picture": {"image_id": await things.image(), "blink_image_id": await things.image()},
        "parts": [
            {"name": "Crust", "job": "Stays crisp", "picture": {"image_id": await things.image()}},
            {"name": "Tomatoes", "job": "", "picture": None},
        ],
        "versions": [
            {"name": "Dairy-free", "change": "Almond cheese"},
            {"name": "Small plates", "change": ""},
        ],
        "color": "mint",
        "home": "wide",
    }


async def _dish_changed(things: Things, now: Fields) -> Fields:
    return {
        "name": "Plum tart",
        "slug": f"dish-{_word()}",
        "tagline": "",
        "summary": "",
        "allergens": "",
        "picture": None,
        "parts": [],
        "versions": [{"id": now["versions"][1]["id"], "name": "For a crowd", "change": "Four"}],
        "color": None,
        "home": None,
    }


async def _release(things: Things) -> Fields:
    return {
        "title": "Catalyst",
        "slug": f"release-{_word()}",
        "kind": "album",
        "year": 2024,
        "artist_line": "Petro",
        "credit_line": "Produced by Petro.",
        "summary": "The first one.",
        "cover_id": await things.image(),
        "back_cover_id": await things.image(),
        "tracklist_to_come": True,
    }


async def _release_filled(things: Things, now: Fields) -> Fields:
    [role, *_] = await things.roles()
    for _ in range(2):
        await things.track(now["id"])
    return {
        "bandcamp_url": "https://petro.bandcamp.com/album/catalyst#bandcamp-album=11",
        "credits": [{"role_id": role, "name": f"Petro {_word()}"}],
        "links": ["https://open.spotify.com/album/1"],
    }


async def _release_changed(things: Things, now: Fields) -> Fields:
    return {
        "title": "Catalyst, again",
        "slug": f"release-{_word()}",
        "kind": "ep",
        "year": None,
        "artist_line": "",
        "credit_line": "",
        "summary": "",
        "cover_id": None,
        "back_cover_id": None,
        "tracklist_to_come": False,
        "bandcamp_url": None,
        "credits": [],
        "links": [],
        "track_ids": [each["id"] for each in reversed(now["tracks"])],
    }


def _song() -> Fields:
    return {
        "title": "Gather Around",
        "soundcloud_url": f"https://soundcloud.com/petro/{_word()}",
    }


async def _track(things: Things) -> Fields:
    return _song()


async def _track_filled(things: Things, now: Fields) -> Fields:
    [role, *_] = await things.roles()
    return {
        "slug": f"track-{_word()}",
        "explicit": True,
        "lyrics": "Gather around.",
        "bandcamp_url": "https://petro.bandcamp.com/track/gather#bandcamp-track=22",
        "duration_ms": 222_000,
        "credits": [{"role_id": role, "name": f"Petro {_word()}"}],
    }


async def _track_changed(things: Things, now: Fields) -> Fields:
    return {
        "title": "Gather Around, again",
        "slug": f"track-{_word()}",
        "explicit": False,
        "lyrics": None,
        "soundcloud_url": None,
        "bandcamp_url": None,
        "duration_ms": None,
        "credits": [],
    }


async def _on_a_release(things: Things) -> str:
    return f"/api/discography/admin/releases/{await things.release()}/tracks"


async def _episode(things: Things) -> Fields:
    return {
        "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "title": "Banana bread",
        "slug": f"episode-{_word()}",
        "date": "2026-11-02",
        "summary": "One bowl, one pan.",
        "about": await things.file(),
        "image_id": await things.image(),
    }


async def _episode_changed(things: Things, now: Fields) -> Fields:
    return {
        "video_url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
        "title": "Banana bread, again",
        "slug": f"episode-{_word()}",
        "date": "2026-12-14",
        "summary": "",
        "about": None,
        "image_id": None,
    }


async def _album(things: Things) -> Fields:
    return {
        "title": "Open day",
        "slug": f"album-{_word()}",
        "date": "2026-07-04",
        "place": "The north field",
        "credit": "Sam",
        "about": "Four hundred people.",
    }


async def _album_changed(things: Things, now: Fields) -> Fields:
    return {
        "title": "Harvest day",
        "slug": f"album-{_word()}",
        "date": "2026-10-03",
        "place": "",
        "credit": "",
        "about": "",
    }


async def _photo_route(
    staff: httpx.AsyncClient, method: str, ident: str, path: str, body: Fields
) -> list[Fields]:
    """One change to an album's photos, and the photos after it."""
    where = f"/api/galleries/admin/albums/{ident}/{path}"
    answer = await staff.request(method, where, json=body)
    assert answer.status_code == 200, answer.text
    photos: list[Fields] = answer.json()["photos"]
    return photos


async def _album_photos(things: Things, staff: httpx.AsyncClient, ident: str) -> None:
    images = [await things.image(), await things.image()]
    first, second = await _photo_route(staff, "POST", ident, "photos", {"image_ids": images})
    await _photo_route(staff, "PATCH", ident, f"photos/{first['id']}", {"caption": "The gate"})
    await _photo_route(staff, "PUT", ident, "cover", {"photo_id": second["id"]})


async def _album_photos_changed(things: Things, staff: httpx.AsyncClient, now: Fields) -> set[str]:
    ident, covered = now["id"], {"ids": [now["cover_id"]]}
    await _photo_route(staff, "POST", ident, "photos", {"image_ids": [await things.image()]})
    await _photo_route(staff, "POST", ident, "photos/remove", covered)
    return {"photos", "cover_id"}


async def _email(things: Things) -> Fields:
    return {
        "kind": "release",
        "subject": "Winter shows",
        "preview": "Three nights in December",
        "body": "Three nights in **December**.",
    }


async def _email_changed(things: Things, now: Fields) -> Fields:
    return {"kind": "newsletter", "subject": "Spring shows", "preview": "", "body": ""}


async def _picker(things: Things) -> Fields:
    return {
        "title": "Pick your base",
        "lead": "The filling stays the same.",
        "choices": [
            {
                "name": "Oat base",
                "picture": {"image_id": await things.image()},
                "color": "mint",
                "notes": [{"heading": "What changes", "text": "Oats in place of wheat."}],
                "allergens": {"heading": "Allergens", "text": "Contains oats and sesame."},
                "about": {**await things.file(), "seen": None},
            },
            {
                "name": "Rye base",
                "picture": {"render": "tart"},
                "color": None,
                "notes": [],
                "allergens": {"heading": "", "text": "Contains rye."},
                "about": None,
            },
        ],
    }


async def _picker_changed(things: Things, now: Fields) -> Fields:
    """The first choice gone, the second changed throughout."""
    return {
        "title": "Which base?",
        "lead": "",
        "choices": [
            {
                "id": now["choices"][1]["id"],
                "name": "Dark rye base",
                "picture": {"render": "bowl"},
                "color": "berry",
                "notes": [{"heading": "", "text": "Denser."}],
                "allergens": {"heading": "Allergens", "text": "Contains rye and nuts."},
                "about": {**await things.file(), "seen": None},
            }
        ],
    }


async def _panel(things: Things) -> Fields:
    return {"about": await things.file()}


async def _panel_filled(things: Things, now: Fields) -> Fields:
    return {
        "serving": "1 slice (55 g)",
        "sources": [
            {
                "kind": "lab",
                "name": "Acme Labs, report 12",
                "url": "https://labs.example/12",
                "date": "2026-11-30",
            }
        ],
        "values": {
            "calories": {"amount": 231.4, "estimated": False},
            "total_fat": {"amount": 12.345, "estimated": True},
        },
    }


async def _panel_changed(things: Things, now: Fields) -> Fields:
    return {
        "serving": "1 bar (40 g)",
        "sources": [{"kind": "database", "name": "USDA FoodData Central"}],
        "values": {"calories": {"amount": 200, "estimated": True}},
    }


RECIPES: dict[str, Recipe] = {
    "blog.post": Recipe(list="/api/blog/admin/posts", made=_post, changed=_post_changed),
    "campaigns.email": Recipe(
        list="/api/campaigns/admin/emails", made=_email, changed=_email_changed, shows=None
    ),
    "dishes.dish": Recipe(
        list="/api/dishes/admin/dishes",
        made=_dish,
        filled=_dish_filled,
        changed=_dish_changed,
        shows=None,
    ),
    "discography.release": Recipe(
        list="/api/discography/admin/releases",
        made=_release,
        filled=_release_filled,
        changed=_release_changed,
        also_moves=frozenset({"person_id"}),  # a name nothing else credits goes, and is made again
    ),
    "discography.track": Recipe(
        list="/api/discography/admin/tracks",
        made=_track,
        made_at=_on_a_release,
        filled=_track_filled,
        changed=_track_changed,
        shows=None,
        also_moves=frozenset({"person_id"}),
    ),
    "episodes.episode": Recipe(
        list="/api/episodes/admin/episodes",
        made=_episode,
        changed=_episode_changed,
        also_moves=frozenset({"path"}),  # none while it's a draft
    ),
    "galleries.album": Recipe(
        list="/api/galleries/admin/albums",
        made=_album,
        puts_in=_album_photos,
        changed=_album_changed,
        changes_in=_album_photos_changed,
        also_moves=frozenset({"path"}),  # none while it's a draft
    ),
    "nutrition-facts.panel": Recipe(
        list="/api/nutrition-facts/admin/panels",
        made=_panel,
        filled=_panel_filled,
        changed=_panel_changed,
        shows=None,
    ),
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
        shows="shown",
        also_moves=frozenset({"path"}),  # none while it's off the site
    ),
    "shop.product": Recipe(
        list="/api/shop/admin/products", made=_product, changed=_product_changed
    ),
    "swap-picker.picker": Recipe(
        list="/api/swap-picker/admin/pickers",
        place="topping",
        made=_picker,
        changed=_picker_changed,
        shows=None,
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
    from harness.options import OPTIONS
    from harness.testing import build_test_app

    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(os.environ, "HARNESS_TEST_SUPPORT", "1")
        reset_config()
        app = build_test_app(migrated_url, options=OPTIONS)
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
    if recipe.place is not None:
        await _save(staff, recipe, recipe.place, 0, await recipe.made(things))
        first = await _read(staff, recipe, recipe.place)
        return first["id"], first
    where = await recipe.made_at(things) if recipe.made_at is not None else recipe.list
    made = await staff.post(where, json=await recipe.made(things))
    assert made.status_code == 201, made.text
    ident = made.json()["id"]
    if recipe.filled is not None:
        fields = await recipe.filled(things, made.json())
        now = await _read(staff, recipe, ident)
        await _save(staff, recipe, ident, now["version"], fields)
    if recipe.puts_in is not None:
        await recipe.puts_in(things, staff, ident)
    return ident, await _read(staff, recipe, ident)


async def _save(
    browser: httpx.AsyncClient, recipe: Recipe, ident: str, version: int, fields: Fields
) -> None:
    send = browser.patch if recipe.place is None else browser.put
    saved = await send(recipe.one(ident), json={"version": version, **fields})
    assert saved.status_code == 200, saved.text


async def _find(browser: httpx.AsyncClient, recipe: Recipe, ident: str) -> dict[str, Any] | None:
    """The thing as the admin reads it, or None while there's none."""
    if recipe.place is not None:
        found = await browser.get(recipe.list)
        assert found.status_code == 200, found.text
        [at] = [each for each in found.json()["places"] if each["place"] == recipe.place]
        kept: dict[str, Any] | None = at["picker"]
        return kept
    found = await browser.get(recipe.one(ident))
    if found.status_code == 404:
        return None
    assert found.status_code == 200, found.text
    thing: dict[str, Any] = found.json()
    return thing


async def _read(browser: httpx.AsyncClient, recipe: Recipe, ident: str) -> dict[str, Any]:
    thing = await _find(browser, recipe, ident)
    assert thing is not None
    return thing


def _but(value: Any, left_out: frozenset[str]) -> Any:
    """`value` without these keys, at any depth."""
    if isinstance(value, dict):
        return {key: _but(each, left_out) for key, each in value.items() if key not in left_out}
    if isinstance(value, list):
        return [_but(each, left_out) for each in value]
    return value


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

    def but(thing: dict[str, Any], *also: str) -> Any:
        return _but(thing, same | set(also))

    staff, other = await browsers.signed_in(), await browsers.signed_in()
    things = Things(database, staff)
    ident, first = await _make(recipe, things, staff)
    one = recipe.one(ident)

    # Somebody else's save is a version of its own, and shows what it changed.
    change = await recipe.changed(things, first)
    await _save(other, recipe, ident, first["version"], change)
    changed = set(change)
    if recipe.changes_in is not None:
        changed |= await recipe.changes_in(things, other, first)
    second = await _read(staff, recipe, ident)
    params = {"type": kind, "id": ident}
    listed = (await staff.get(REVISIONS, params=params)).json()
    assert [each["now"] for each in listed["items"]] == [True, False]
    [newer, older] = [each["id"] for each in listed["items"]]
    shown = await staff.get(f"{REVISIONS}/{older}")
    assert shown.status_code == 200, shown.text
    differ = {each["key"] for each in shown.json()["changes"]}
    assert differ == changed, "every field its editor saves is in its versions"

    # Brought back it reads as it did; an old version of the thing is refused.
    stale = await staff.post(f"{REVISIONS}/{older}/restore", json={"version": 1})
    assert stale.status_code == 409, stale.text
    back = await staff.post(f"{REVISIONS}/{older}/restore", json={"version": second["version"]})
    assert back.status_code == 200, back.text
    assert back.json()["left_out"] == []
    third = await _read(staff, recipe, ident)
    assert back.json()["version"] == third["version"] > second["version"]
    assert but(third) == but(first)
    undone = await staff.get(f"{REVISIONS}/{newer}")
    assert {each["key"] for each in undone.json()["changes"]} == changed

    # Live, then deleted: gone from the admin and in the trash, and back as a draft where it has one.
    state: tuple[str, ...] = ()
    if recipe.shows == "publish":
        state, on, off = ("status",), "published", "draft"
        live = await staff.post(f"{one}/publish", json={})
        assert live.status_code == 200, live.text
    elif recipe.shows == "shown":
        state, on, off = ("shown",), True, False
        live = await staff.patch(one, json={"version": third["version"], "shown": True})
        assert live.status_code == 200, live.text
    was = await _read(staff, recipe, ident)
    gone = await staff.delete(one)
    assert gone.status_code == 204, gone.text
    assert await _find(staff, recipe, ident) is None
    [held] = await _held(staff, kind, ident)
    restored = await staff.post(f"{TRASH}/{held['id']}/restore")
    assert restored.status_code == 200, restored.text
    assert restored.json()["left_out"] == []
    assert restored.json()["link"].endswith(ident)
    now = await _read(staff, recipe, ident)
    assert now["version"] > was["version"], "an editor left open on it is asked about its save"
    assert but(now, *state) == but(was, *state)
    assert all((was[each], now[each]) == (on, off) for each in state)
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
    assert (await staff.delete(recipe.one(ident))).status_code == 204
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
