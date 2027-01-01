"""error-desk over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, serving a small web app built by hand
(`harness.fake_build`), and a browser per test that signs people in as the kernel's
contract suite does (link-check's, whose fixtures these are)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pyotp
import pytest
import pytest_asyncio
from fastapi import FastAPI

from harness.fake_build import built, source_map
from kernel import Database
from kernel.source_maps import WebBuild

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
API = "/api/error-desk/admin"
CHROME = (
    "Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/141.0.0.0 Mobile Safari/537.36"
)
#: The entry of the built web app, and of the one an update puts in its place.
FIRST, NEXT = "index-first.js", "index-next.js"


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def site(
    migrated_url: str, tmp_path_factory: pytest.TempPathFactory
) -> AsyncIterator[FastAPI]:
    from harness.testing import build_test_app

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HARNESS_TEST_SUPPORT", "1")
        app = build_test_app(migrated_url)
    app.state.built = {
        name: built(tmp_path_factory.mktemp("web"), name, map_=source_map())
        for name in (FIRST, NEXT)
    }
    async with app.router.lifespan_context(app):
        yield app


def stack(build: str = FIRST, *, column: int = 106) -> str:
    """Chrome's way of writing one: in `Cart`, called from a library."""
    at = f"{SITE}/assets/{build}:1"
    return (
        "TypeError: Cannot read properties of undefined (reading 'lines')\n"
        f"    at Cart ({at}:{column})\n    at render ({at}:5)"
    )


@dataclass
class Person:
    id: str
    email: str
    totp_secret: str | None


class Browser:
    """One cookie jar, same-origin headers, and the test-support routes."""

    def __init__(self, transport: httpx.AsyncBaseTransport) -> None:
        self._transport = transport
        self._others: list[Browser] = []
        self.http = httpx.AsyncClient(
            transport=transport,
            base_url=SITE,
            headers={"Origin": SITE, "Sec-Fetch-Site": "same-origin"},
            follow_redirects=False,
        )

    async def person(self, *roles: str) -> Person:
        address = f"desk-{uuid.uuid4().hex[:10]}@site.test"
        response = await self.http.post(
            "/api/_test/users",
            json={
                "email": address,
                "password": PASSWORD,
                "verified": True,
                "roles": list(roles) or ["member"],
                "totp": any(role != "member" for role in roles),
            },
        )
        assert response.status_code == 201, response.text
        made = response.json()
        return Person(made["id"], address, made.get("totp_secret"))

    async def as_new(self, *roles: str) -> Person:
        """A new account with these roles, signed in here."""
        person = await self.person(*roles)
        response = await self.http.post(
            "/api/auth/sign-in", json={"email": person.email, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        if body["status"] == "second_factor":
            assert person.totp_secret
            response = await self.http.post(
                "/api/auth/sign-in/second-factor",
                json={"challenge": body["challenge"], "totp": pyotp.TOTP(person.totp_secret).now()},
            )
            assert response.status_code == 200, response.text
            body = response.json()
        assert body["status"] == "signed_in", body
        return person

    def stranger(self) -> Browser:
        """Another visitor to the same site, signed out, with no cookies of this one's."""
        other = Browser(self._transport)
        self._others.append(other)
        return other

    async def hits(self, *, agent: str = CHROME, **more: Any) -> None:
        """An error in a visitor's browser, sent as the site's own code sends one."""
        report = {
            "saw": "nothing",
            "name": "TypeError",
            "message": "Cannot read properties of undefined (reading 'lines')",
            "stack": stack(),
            "part": "",
            "path": "/",
            "route": "/",
            "build": FIRST,
        }
        visitor = self.stranger()
        sent = await visitor.http.post(
            "/api/kernel/page-errors", json={**report, **more}, headers={"User-Agent": agent}
        )
        assert sent.status_code == 204, sent.text

    async def listed(self, state: str = "open") -> list[dict[str, Any]]:
        found = await self.http.get(f"{API}/errors", params={"state": state})
        assert found.status_code == 200, found.text
        items: list[dict[str, Any]] = found.json()["items"]
        return items

    async def move(self, ident: str, state: str) -> dict[str, Any]:
        moved = await self.http.put(f"{API}/errors/{ident}", json={"state": state})
        assert moved.status_code == 200, moved.text
        found: dict[str, Any] = moved.json()
        return found

    async def close(self) -> None:
        for other in self._others:
            await other.http.aclose()
        await self.http.aclose()


@pytest.fixture
def serves(site: FastAPI) -> Callable[[str], None]:
    """Puts a built web app in place, as an update does."""

    def serve(name: str) -> None:
        root = site.state.built[name]
        index = (root / "index.html").read_text("utf-8")
        site.state.page_errors.build = WebBuild.of(root, index)

    return serve


@pytest_asyncio.fixture(loop_scope="session")
async def browser(
    site: FastAPI, serves: Callable[[str], None], database: Database
) -> AsyncIterator[Browser]:
    """`database` empties the list. The first build is the one in place."""
    before = site.state.page_errors.build
    serves(FIRST)
    client = Browser(httpx.ASGITransport(app=site, raise_app_exceptions=False))
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()
    site.state.page_errors.build = before
