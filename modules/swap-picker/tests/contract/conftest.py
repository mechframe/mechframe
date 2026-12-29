"""swap-picker over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process with a site's options for it (hook 12): a
place for each test to fill, a colour and two renders; and a browser per test
that signs people in as the kernel's contract suite does (dishes', whose
fixtures these are)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pyotp
import pytest
import pytest_asyncio

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
#: One place a test: a place holds one picker, and tests share a database.
PLACES = 40


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def swap_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
    from swap_picker.public import Color, Options, Place, Render

    from harness.testing import build_test_app

    given = Options(
        places=tuple(Place(f"place-{n}", f"the home page, section {n}") for n in range(PLACES)),
        colors=(Color("mint", "Mint", "#bfe8d0"),),
        renders=(
            Render(
                "oat",
                "Oat",
                "/renders/oat.webp",
                1200,
                900,
                alt="An oat loaf",
                blink="/renders/oat-blink.webp",
            ),
            Render("rye", "Rye", "/renders/rye.webp", 600, 600),
        ),
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HARNESS_TEST_SUPPORT", "1")
        app = build_test_app(migrated_url, options={"swap-picker": given})
    async with app.router.lifespan_context(app):
        yield httpx.ASGITransport(app=app, raise_app_exceptions=False)


@pytest.fixture(scope="session")
def _places() -> Iterator[str]:
    return iter([f"place-{number}" for number in range(PLACES)])


@pytest.fixture
def place(_places: Iterator[str]) -> str:
    """A place no other test fills."""
    return next(_places)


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
        email = f"swap-{uuid.uuid4().hex[:10]}@site.test"
        staff = any(role != "member" for role in roles)
        response = await self.http.post(
            "/api/_test/users",
            json={
                "email": email,
                "password": PASSWORD,
                "verified": True,
                "roles": list(roles) or ["member"],
                "totp": staff,
            },
        )
        assert response.status_code == 201, response.text
        made = response.json()
        return Person(id=made["id"], email=email, totp_secret=made.get("totp_secret"))

    async def sign_in(self, person: Person) -> None:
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

    async def as_new(self, *roles: str) -> Person:
        person = await self.person(*roles)
        await self.sign_in(person)
        return person

    async def upload(self, data: bytes, name: str = "photo.png", **kwargs: Any) -> httpx.Response:
        return await self.http.post(
            "/api/media/admin/images", files={"file": (name, data, "image/png")}, **kwargs
        )

    def stranger(self) -> Browser:
        """Another visitor to the same site, signed out, with no cookies of this one's."""
        other = Browser(self._transport)
        self._others.append(other)
        return other

    async def close(self) -> None:
        for other in self._others:
            await other.http.aclose()
        await self.http.aclose()

    def forget(self) -> None:
        """Signed out, as a stranger is: no cookies."""
        self.http.cookies.clear()

    async def advance(self, seconds: int) -> None:
        response = await self.http.post("/api/_test/clock", json={"advance": seconds})
        assert response.status_code == 204, response.text

    async def run_jobs(self) -> None:
        response = await self.http.post("/api/_test/jobs/run")
        assert response.status_code == 204, response.text


@pytest_asyncio.fixture(loop_scope="session")
async def browser(swap_server: httpx.AsyncBaseTransport) -> AsyncIterator[Browser]:
    client = Browser(swap_server)
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()
