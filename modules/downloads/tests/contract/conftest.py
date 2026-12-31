"""downloads over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, its files in a fake S3 (moto), its Stripe
the fake (`harness.stripe_fake`), and a browser per test that signs people in
as the kernel's contract suite does. A file is sold the way a site sells it:
shop's product whose variant delivers it, paid on the fake Stripe page.

payments' settings and downloads' Rules are one row each that every suite
shares, so a test sets what it needs through their own routes (`ready`,
`rules`) rather than trusting what an earlier test left.
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pyotp
import pytest_asyncio
import requests

from harness.stripe_fake import TEST_KEY, WEBHOOK_SECRET

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
API = "/api/downloads"
ADMIN = "/api/downloads/admin"
SHOP = "/api/shop/admin"
STORAGE = {
    "STORAGE_ENDPOINT_URL": "https://r2.mechframe.test",
    "STORAGE_ACCESS_KEY_ID": "downloads-key-id-AKIA0000",
    "STORAGE_SECRET_ACCESS_KEY": "downloads-secret-do-not-print",
    "STORAGE_BUCKET": "downloads-private",
    "STORAGE_PUBLIC_BUCKET": "downloads-public",
    "STORAGE_PUBLIC_URL": "https://files.mechframe.test",
}
VIDEO = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 64
#: A key's page, as the mail links it.
KEY_LINK = re.compile(r"/downloads/([A-Za-z0-9_-]{20,64})")


@contextmanager
def _environment(values: dict[str, str]) -> Iterator[None]:
    from kernel import storage
    from kernel.config import reset_config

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
        storage._client.cache_clear()


def bucket() -> Any:
    from kernel import storage

    return storage._client(
        STORAGE["STORAGE_ENDPOINT_URL"],
        "auto",
        STORAGE["STORAGE_ACCESS_KEY_ID"],
        STORAGE["STORAGE_SECRET_ACCESS_KEY"],
    )


def stored(name: str, prefix: str = "downloads/") -> list[str]:
    """Every key in the bucket `name` under `prefix`."""
    found = bucket().list_objects_v2(Bucket=name, Prefix=prefix)
    return sorted(each["Key"] for each in found.get("Contents", []))


@contextmanager
def _fake_s3() -> Iterator[None]:
    from moto import mock_aws

    with _environment(STORAGE), mock_aws():
        client = bucket()
        for name in (STORAGE["STORAGE_BUCKET"], STORAGE["STORAGE_PUBLIC_BUCKET"]):
            client.create_bucket(
                Bucket=name, CreateBucketConfiguration={"LocationConstraint": "auto"}
            )
        yield


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def downloads_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
    from harness.testing import build_test_app

    with _environment({**STORAGE, "HARNESS_TEST_SUPPORT": "1"}):
        app = build_test_app(migrated_url)
    async with app.router.lifespan_context(app):
        yield httpx.ASGITransport(app=app, raise_app_exceptions=False)


@dataclass
class Person:
    id: str
    email: str
    totp_secret: str | None


def unique(prefix: str = "d") -> str:
    """A name no other test uses."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@dataclass
class Bought:
    order_id: str
    checkout_id: str
    email: str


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

    async def person(self, *roles: str, email: str | None = None, verified: bool = True) -> Person:
        address = email or f"dl-{uuid.uuid4().hex[:10]}@site.test"
        staff = any(role != "member" for role in roles)
        response = await self.http.post(
            "/api/_test/users",
            json={
                "email": address,
                "password": PASSWORD,
                "verified": verified,
                "roles": list(roles) or ["member"],
                "totp": staff,
            },
        )
        assert response.status_code == 201, response.text
        made = response.json()
        return Person(id=made["id"], email=address, totp_secret=made.get("totp_secret"))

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

    async def as_new(self, *roles: str, **kwargs: Any) -> Person:
        person = await self.person(*roles, **kwargs)
        await self.sign_in(person)
        return person

    def stranger(self) -> Browser:
        """Another visitor to the same site, signed out, with no cookies of this one's."""
        other = Browser(self._transport)
        self._others.append(other)
        return other

    async def close(self) -> None:
        for other in self._others:
            await other.http.aclose()
        await self.http.aclose()

    async def run_jobs(self) -> None:
        # A job's event queues the next listener's job: run until they've all had their turn.
        for _ in range(3):
            response = await self.http.post("/api/_test/jobs/run")
            assert response.status_code == 204, response.text

    async def mail(self, to: str, *, full: bool = False) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"to": to, "full": "true"} if full else {"to": to}
        response = await self.http.get("/api/_test/mail", params=params)
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["messages"]
        return found

    async def ready_mail(self, to: str) -> list[dict[str, Any]]:
        """Every `downloads.ready` mailed to `to`, oldest first."""
        mailed = await self.mail(to, full=True)
        return [each for each in mailed if each["subject"] == "Your downloads are ready"]

    async def keys(self, to: str) -> list[str]:
        """The keys in every `downloads.ready` mailed to `to`, oldest first."""
        found: list[str] = []
        for message in await self.mail(to):
            if message["subject"] == "Your downloads are ready":
                found.extend(KEY_LINK.findall(message["text"]))
        return found

    # --- payments, connected and open ---------------------------------------------------------

    async def _money(self, **changes: Any) -> None:
        page = await self.http.get("/api/payments/admin/payments")
        assert page.status_code == 200, page.text
        saved = await self.http.put(
            "/api/payments/admin/payments/settings",
            json={"version": page.json()["version"], "changes": changes},
        )
        assert saved.status_code == 200, saved.text

    async def ready(self) -> Person:
        """An owner signed in, Stripe connected in test mode, the seller's details
        given, and the Marketplace open after a paid test order; the Rules at
        their defaults."""
        owner = await self.as_new("owner")
        connected = await self.http.put(
            "/api/payments/admin/payments/stripe",
            json={"secret_key": TEST_KEY, "webhook_secret": WEBHOOK_SECRET},
        )
        assert connected.status_code == 200, connected.text
        await self._money(
            open=False, currency="usd", seller_name="Vibrant Mindz", seller_address="1 Harbour St"
        )
        test = await self.http.post(
            "/api/probe-buyer/checkouts",
            json={"lines": [{"name": "Test order", "amount": 100, "quantity": 1}]},
        )
        assert test.status_code == 201, test.text
        await self._pay(test.json()["id"])
        await self._money(open=True)
        await self.rules(per_purchase=5, link_minutes=5, email_guests=True, in_account=True)
        return owner

    async def rules(self, **changes: Any) -> dict[str, Any]:
        read = await self.http.get(f"{ADMIN}/rules")
        assert read.status_code == 200, read.text
        saved = await self.http.put(
            f"{ADMIN}/rules", json={"version": read.json()["version"], "changes": changes}
        )
        assert saved.status_code == 200, saved.text
        found: dict[str, Any] = saved.json()
        return found

    # --- files --------------------------------------------------------------------------------

    async def ticket(
        self, data: bytes = VIDEO, *, name: str = "Night Drive.mp4", kind: str = "video/mp4"
    ) -> httpx.Response:
        return await self.http.post(
            f"{ADMIN}/files/uploads",
            json={"filename": name, "content_type": kind, "size": len(data)},
        )

    async def upload(
        self, title: str = "Night Drive (video)", data: bytes = VIDEO, **kwargs: Any
    ) -> dict[str, Any]:
        """A file uploaded straight to the bucket and kept under `title`."""
        given = await self.ticket(data, **kwargs)
        assert given.status_code == 201, given.text
        await put(given.json(), data)
        made = await self.http.post(
            f"{ADMIN}/files", json={"upload_id": given.json()["id"], "title": title}
        )
        assert made.status_code == 201, made.text
        found: dict[str, Any] = made.json()
        return found

    # --- shop: a product that delivers, and an order paid on the fake Stripe ------------------

    async def product(self, *file_ids: str, price: int = 900) -> dict[str, Any]:
        """A published product, one variant that ships nothing and delivers the files."""
        response = await self.http.post(
            f"{SHOP}/products",
            json={
                "title": f"Night Drive {uuid.uuid4().hex[:6]}",
                "variants": [
                    {
                        "label": "Video",
                        "price": price,
                        "ships": False,
                        "delivers": [{"type": "downloads.file", "id": each} for each in file_ids],
                    }
                ],
            },
        )
        assert response.status_code == 201, response.text
        made: dict[str, Any] = response.json()
        published = await self.http.post(f"{SHOP}/products/{made['id']}/publish")
        assert published.status_code == 200, published.text
        found: dict[str, Any] = published.json()
        return found

    async def buy(self, product: dict[str, Any], *, email: str | None = None) -> Bought:
        """This browser checks the product out and pays on the fake Stripe page
        (as `email`, a guest's, unless signed in); the jobs run."""
        variant = product["variants"][0]["id"]
        started = await self.http.post(
            "/api/shop/checkout", json={"lines": [{"variant_id": variant, "quantity": 1}]}
        )
        assert started.status_code == 201, started.text
        session = await self._session_by_url(started.json()["url"])
        address = email or session["customer_email"] or f"{unique('buyer')}@example.test"
        checkout_id = session["metadata"]["checkout_id"]
        await self._pay(checkout_id, email=address, name="Ada Buyer")
        purpose = session["metadata"]["purpose"]
        return Bought(order_id=purpose.partition(":")[2], checkout_id=checkout_id, email=address)

    async def refund(self, bought: Bought) -> None:
        """Staff refund the order from Orders; payments' notice and shop's event run."""
        refunded = await self.http.post(f"{SHOP}/orders/{bought.order_id}/refund")
        assert refunded.status_code == 200, refunded.text
        await self.run_jobs()

    async def dispute(self, bought: Bought) -> str:
        """The buyer's bank takes the payment back; the notice and shop's event run."""
        for session in (await self._made())["sessions"]:
            if session["metadata"]["checkout_id"] == bought.checkout_id:
                response = await self.http.post(
                    f"/api/_test/stripe/sessions/{session['id']}/dispute", json={}
                )
                assert response.status_code == 200, response.text
                await self.run_jobs()
                return str(response.json()["event"]["data"]["object"]["id"])
        raise AssertionError(f"Stripe made no session for {bought.checkout_id}.")

    async def bank_says(self, dispute_id: str, status: str) -> None:
        response = await self.http.post(f"/api/_test/stripe/disputes/{dispute_id}/{status}")
        assert response.status_code == 200, response.text
        await self.run_jobs()

    async def _made(self) -> dict[str, Any]:
        response = await self.http.get("/api/_test/stripe")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def _session_by_url(self, url: str) -> dict[str, Any]:
        for session in (await self._made())["sessions"]:
            if session["url"] == url:
                found: dict[str, Any] = session
                return found
        raise AssertionError(f"Stripe made no session at {url}.")

    async def _pay(self, checkout_id: str, **body: Any) -> None:
        for session in (await self._made())["sessions"]:
            if session["metadata"]["checkout_id"] == checkout_id:
                response = await self.http.post(
                    f"/api/_test/stripe/sessions/{session['id']}/pay", json=body or None
                )
                assert response.status_code == 200, response.text
                await self.run_jobs()
                return
        raise AssertionError(f"Stripe made no session for {checkout_id}.")


async def put(ticket: dict[str, Any], data: bytes = VIDEO) -> None:
    """The browser's PUT, straight to the fake bucket."""
    sent = await asyncio.to_thread(
        requests.put, ticket["url"], data=data, headers=ticket["headers"], timeout=10
    )
    assert sent.status_code == 200, sent.text


def link_query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


@pytest_asyncio.fixture(loop_scope="session")
async def browser(downloads_server: httpx.AsyncBaseTransport) -> AsyncIterator[Browser]:
    with _fake_s3():
        client = Browser(downloads_server)
        reset = await client.http.post("/api/_test/reset")
        assert reset.status_code == 204, reset.text
        yield client
        await client.close()
