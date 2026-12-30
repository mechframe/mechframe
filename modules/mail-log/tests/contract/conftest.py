"""mail-log over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, and a browser per test that signs people in
as the kernel's contract suite does (nutrition-facts', whose fixtures these are)."""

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
API = "/api/mail-log/admin"


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def mail_log_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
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
        address = f"mail-{uuid.uuid4().hex[:10]}@site.test"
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

    async def log(self, **asked: str) -> list[dict[str, Any]]:
        """What the log says, once every email that's due has gone."""
        ran = await self.http.post("/api/_test/jobs/run")
        assert ran.status_code == 204, ran.text
        response = await self.http.get(f"{API}/mail", params=asked)
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["items"]
        return found

    async def close(self) -> None:
        for other in self._others:
            await other.http.aclose()
        await self.http.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def browser(
    mail_log_server: httpx.AsyncBaseTransport, database: Database
) -> AsyncIterator[Browser]:
    """`database` empties the log first."""
    client = Browser(mail_log_server)
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()
