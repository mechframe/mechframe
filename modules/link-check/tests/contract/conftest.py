"""link-check over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, the rest of the internet in memory
(`harness.fake_outside`), and a browser per test that signs people in as the
kernel's contract suite does (seo's, whose fixtures these are)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx
import pyotp
import pytest
import pytest_asyncio

from kernel import Database

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
API = "/api/link-check/admin"


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def checked_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
    from harness.testing import build_test_app

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HARNESS_TEST_SUPPORT", "1")
        app = build_test_app(migrated_url)
    async with app.router.lifespan_context(app):
        yield httpx.ASGITransport(app=app, raise_app_exceptions=False)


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
        address = f"links-{uuid.uuid4().hex[:10]}@site.test"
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

    async def outside(self, **answers: dict[str, Any]) -> None:
        """What `https://<name>.example/` answers from now on."""
        told = {f"https://{name}.example/": says for name, says in answers.items()}
        done = await self.http.post("/api/_test/outside", json={"answers": told})
        assert done.status_code == 204, done.text

    async def asked(self) -> list[str]:
        found: list[str] = (await self.http.get("/api/_test/outside")).json()["asked"]
        return found

    async def post(self, body: str) -> str:
        """A live post with these words, by its id."""
        slug = f"links-{uuid.uuid4().hex[:10]}"
        made = await self.http.post(
            "/api/blog/admin/posts", json={"title": "The mill", "slug": slug, "body": body}
        )
        assert made.status_code == 201, made.text
        post: str = made.json()["id"]
        live = await self.http.post(f"/api/blog/admin/posts/{post}/publish", json={})
        assert live.status_code == 200, live.text
        return post

    async def checked(self) -> dict[str, Any]:
        """How the links stand, once a check has been asked for and has run, and what
        didn't answer well has had its second ask, a minute later."""
        asked = await self.http.post(f"{API}/check")
        assert asked.status_code == 202, asked.text
        assert (await self.http.post("/api/_test/jobs/run")).status_code == 204
        later = await self.http.post("/api/_test/clock", json={"advance": 61})
        assert later.status_code == 204, later.text
        assert (await self.http.post("/api/_test/jobs/run")).status_code == 204
        found: dict[str, Any] = (await self.http.get(f"{API}/summary")).json()
        return found

    async def links(self, **asked: str) -> list[dict[str, Any]]:
        """All of them, a page at a time: the run's other suites leave their own things on the
        site, so how many there are isn't this one's to say."""
        found: list[dict[str, Any]] = []
        while True:
            response = await self.http.get(f"{API}/links", params=asked)
            assert response.status_code == 200, response.text
            answer = response.json()
            found += answer["items"]
            if answer["next_cursor"] is None:
                return found
            asked = {**asked, "cursor": answer["next_cursor"]}

    async def close(self) -> None:
        for other in self._others:
            await other.http.aclose()
        await self.http.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def browser(
    checked_server: httpx.AsyncBaseTransport, database: Database
) -> AsyncIterator[Browser]:
    """`database` empties what the last test's check left."""
    client = Browser(checked_server)
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()
