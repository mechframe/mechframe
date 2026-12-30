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
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pyotp
import pytest
import pytest_asyncio

from kernel.config import reset_config

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
REVISIONS = "/api/kernel/admin/revisions"
TRASH = "/api/kernel/admin/trash"
MODULES = Path(__file__).parents[1] / "modules"
#: What moves with any save, so says nothing of what came back.
MOVES = frozenset({"version", "updated_at", "updated_by"})


@dataclass(frozen=True)
class Recipe:
    """How the test writes one of a type's things."""

    #: Where the module's admin makes one; `<list>/<id>` reads, saves and deletes it.
    list: str
    #: What it's made with, different every time.
    made: Callable[[], dict[str, Any]]
    #: A second person's save, of every field the editor may change.
    changed: Callable[[], dict[str, Any]]
    #: What puts it on the site, as `<list>/<id>/<publish>`, or None where a
    #: test can't: a thing of nothing but words has no sign-off to wait for.
    publish: str | None = "publish"
    #: Fields of its answer that a restored thing may read otherwise.
    also_moves: frozenset[str] = field(default_factory=frozenset)


def _word() -> str:
    return uuid.uuid4().hex[:12]


RECIPES: dict[str, Recipe] = {
    "blog.post": Recipe(
        list="/api/blog/admin/posts",
        made=lambda: {
            "title": "Spring tour",
            "slug": f"post-{_word()}",
            "summary": "Every date.",
            "body": "Twelve nights.",
            "search_title": "Tour dates",
            "search_description": "Where to see us.",
        },
        changed=lambda: {
            "title": "Summer tour",
            "slug": f"post-{_word()}",
            "summary": "",
            "body": "Nine nights.",
            "search_title": None,
            "search_description": None,
            "allow_comments": False,
        },
    ),
    "pages.page": Recipe(
        list="/api/pages/admin/pages",
        made=lambda: {
            "title": "About",
            "address": f"/page-{_word()}",
            "body": "We make music.",
            "in_footer": True,
            "menu_order": 3,
            "search_title": "About us",
            "search_description": "Who we are.",
        },
        changed=lambda: {
            "title": "Who we are",
            "address": f"/page-{_word()}",
            "body": "We make films.",
            "in_footer": False,
            "menu_order": 0,
            "search_title": None,
            "search_description": None,
        },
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
    reset_config()
    async with app.router.lifespan_context(app):
        yield httpx.ASGITransport(app=app, raise_app_exceptions=False)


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
    found = Browsers(server)
    yield found
    await found.close()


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
    browsers: Browsers, kind: str
) -> None:
    recipe = RECIPES[kind]
    same = MOVES | recipe.also_moves

    def but(thing: dict[str, Any], *also: str) -> dict[str, Any]:
        return {key: value for key, value in thing.items() if key not in same | set(also)}

    staff, other = await browsers.signed_in(), await browsers.signed_in()
    made = await staff.post(recipe.list, json=recipe.made())
    assert made.status_code == 201, made.text
    ident = made.json()["id"]
    one = f"{recipe.list}/{ident}"
    first = await _read(staff, one)

    # Somebody else's save is a version of its own, and shows what it changed.
    change = recipe.changed()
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
        live = await staff.post(f"{one}/{recipe.publish}", json={})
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
    assert but(now, "status") == but(was, "status")
    if recipe.publish is not None:
        assert (was["status"], now["status"]) == ("published", "draft")
    assert await _held(staff, kind, ident) == []

    # Deleted forever, nothing of it is left.
    assert (await staff.delete(one)).status_code == 204
    [held] = await _held(staff, kind, ident)
    assert (await staff.delete(f"{TRASH}/{held['id']}")).status_code == 204
    assert await _held(staff, kind, ident) == []
    assert (await staff.get(f"{REVISIONS}/{older}")).status_code == 404


@pytest.mark.db
@pytest.mark.parametrize("kind", sorted(RECIPES))
async def test_a_member_sees_no_version_and_no_trash(browsers: Browsers, kind: str) -> None:
    recipe, staff = RECIPES[kind], await browsers.signed_in()
    made = await staff.post(recipe.list, json=recipe.made())
    ident = made.json()["id"]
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
