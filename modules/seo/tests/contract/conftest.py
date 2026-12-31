"""seo over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, its pictures in a fake S3 (moto), and a
browser per test that signs people in as the kernel's contract suite does
(mail-log's, whose fixtures these are)."""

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

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
API = "/api/seo/admin"
STORAGE = {
    "STORAGE_ENDPOINT_URL": "https://r2.mechframe.test",
    "STORAGE_ACCESS_KEY_ID": "seo-key-id-AKIA0000",
    "STORAGE_SECRET_ACCESS_KEY": "seo-secret-do-not-print",
    "STORAGE_BUCKET": "seo-private",
    "STORAGE_PUBLIC_BUCKET": "seo-public",
    "STORAGE_PUBLIC_URL": "https://files.mechframe.test",
}


@contextmanager
def _environment(values: dict[str, str]) -> Iterator[None]:
    from kernel import storage
    from kernel.config import reset_config

    before = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    reset_config()
    storage._client.cache_clear()
    try:
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        reset_config()
        storage._client.cache_clear()


@contextmanager
def _fake_s3() -> Iterator[None]:
    from moto import mock_aws

    from kernel import storage

    with _environment(STORAGE), mock_aws():
        client = storage._client(
            STORAGE["STORAGE_ENDPOINT_URL"],
            "auto",
            STORAGE["STORAGE_ACCESS_KEY_ID"],
            STORAGE["STORAGE_SECRET_ACCESS_KEY"],
        )
        for bucket in (STORAGE["STORAGE_BUCKET"], STORAGE["STORAGE_PUBLIC_BUCKET"]):
            client.create_bucket(
                Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "auto"}
            )
        yield


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def seo_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
    from harness.testing import build_test_app

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HARNESS_TEST_SUPPORT", "1")
        app = build_test_app(migrated_url)
    with _fake_s3():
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
        address = f"seo-{uuid.uuid4().hex[:10]}@site.test"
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

    async def looked(self) -> dict[str, Any]:
        """How the site stands, once a look has been asked for and has run."""
        asked = await self.http.post(f"{API}/look")
        assert asked.status_code == 202, asked.text
        ran = await self.http.post("/api/_test/jobs/run")
        assert ran.status_code == 204, ran.text
        found: dict[str, Any] = (await self.http.get(f"{API}/site")).json()
        return found

    async def pages(self, **asked: str) -> list[dict[str, Any]]:
        """All of them, a page at a time: the run's other suites leave their own things on the
        site, so how many there are isn't this one's to say."""
        found: list[dict[str, Any]] = []
        while True:
            response = await self.http.get(f"{API}/pages", params=asked)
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
    seo_server: httpx.AsyncBaseTransport, database: Database
) -> AsyncIterator[Browser]:
    """`database` empties what the last test's look left."""
    client = Browser(seo_server)
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()
