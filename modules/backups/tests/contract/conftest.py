"""backups over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, both stores in a fake S3 (moto), and a
browser per test that signs people in as the kernel's contract suite does."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import httpx
import pyotp
import pytest
import pytest_asyncio

from kernel import Database
from kernel.config import reset_config

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
API = "/api/backups/admin"


@contextmanager
def _environment(values: dict[str, str]) -> Iterator[None]:
    before = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    reset_config()
    try:
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        reset_config()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def backups_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
    from harness.testing import build_test_app

    with _environment({"HARNESS_TEST_SUPPORT": "1"}):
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

    async def as_new(self, *roles: str) -> Person:
        """A new account with these roles, signed in here."""
        address = f"bk-{uuid.uuid4().hex[:10]}@site.test"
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
        person = Person(made["id"], address, made.get("totp_secret"))
        response = await self.http.post(
            "/api/auth/sign-in", json={"email": address, "password": PASSWORD}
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
        """Another visitor to the same site, with no cookies of this one's."""
        other = Browser(self._transport)
        self._others.append(other)
        return other

    async def run_jobs(self) -> None:
        # A copy queues its files' run and its test: run until each had its turn.
        for _ in range(3):
            response = await self.http.post("/api/_test/jobs/run")
            assert response.status_code == 204, response.text

    async def mail(self, to: str) -> list[dict[str, Any]]:
        response = await self.http.get("/api/_test/mail", params={"to": to})
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["messages"]
        return found

    async def status(self) -> dict[str, Any]:
        response = await self.http.get(f"{API}/status")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def copies(self) -> list[dict[str, Any]]:
        response = await self.http.get(f"{API}/copies")
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["items"]
        return found

    async def close(self) -> None:
        for other in self._others:
            await other.http.aclose()
        await self.http.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def browser(
    backups_server: httpx.AsyncBaseTransport,
    database: Database,
    buckets: Any,
    migrated_url: str,
    postgres_tools: None,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[Browser]:
    """`database` empties the list of copies, `buckets` makes both stores."""
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    reset_config()
    client = Browser(backups_server)
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()
