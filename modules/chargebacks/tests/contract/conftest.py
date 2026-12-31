"""chargebacks over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, its Stripe the fake (`harness.stripe_fake`),
shop the module that sells, and a browser per test that signs people in as the
kernel's contract suite does (shop's, whose fixtures these are).

payments' settings are one row every suite shares, so a test that checks out
sets what it needs through payments' own routes (`ready`) rather than trusting
what an earlier test left.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pyotp
import pytest_asyncio

from harness.stripe_fake import TEST_KEY, WEBHOOK_SECRET

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
SHOP = "/api/shop"
API = "/api/chargebacks/admin"


@contextmanager
def _environment(values: dict[str, str]) -> Iterator[None]:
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


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def chargebacks_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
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


def unique(prefix: str = "c") -> str:
    """A name no other test uses."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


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
        email = f"chargebacks-{uuid.uuid4().hex[:10]}@site.test"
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
        response = await self.http.post("/api/_test/jobs/run")
        assert response.status_code == 204, response.text

    async def mail(self, to: str) -> list[dict[str, Any]]:
        response = await self.http.get("/api/_test/mail", params={"to": to})
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["messages"]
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

    async def ready(self, *, key: str = TEST_KEY) -> Person:
        """An owner signed in, Stripe connected in test mode, the seller's details
        given, and the Marketplace open after a paid test order."""
        owner = await self.as_new("owner")
        connected = await self.http.put(
            "/api/payments/admin/payments/stripe",
            json={"secret_key": key, "webhook_secret": WEBHOOK_SECRET},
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
        await self.pay_checkout(test.json()["id"])
        await self._money(open=True)
        rates = await self.http.get(f"{SHOP}/admin/rates")
        saved = await self.http.put(
            f"{SHOP}/admin/rates",
            json={
                "version": rates.json()["version"],
                "rates": [
                    {"label": "US", "amount": 0, "countries": ["US"], "min_days": 3, "max_days": 5}
                ],
            },
        )
        assert saved.status_code == 200, saved.text
        return owner

    async def disconnect(self) -> None:
        response = await self.http.delete("/api/payments/admin/payments/stripe")
        assert response.status_code in (200, 204), response.text

    # --- shop's admin -------------------------------------------------------------------------

    async def product(self, **body: Any) -> dict[str, Any]:
        """A product made and published: one variant, a CD that ships, unless given."""
        sent: dict[str, Any] = {
            "title": f"Night Drive {uuid.uuid4().hex[:6]}",
            "variants": [{"label": "CD", "price": 1500, "stock": 10}],
            **body,
        }
        publish = sent.pop("publish", True)
        response = await self.http.post(f"{SHOP}/admin/products", json=sent)
        assert response.status_code == 201, response.text
        made: dict[str, Any] = response.json()
        if publish:
            published = await self.http.post(f"{SHOP}/admin/products/{made['id']}/publish")
            assert published.status_code == 200, published.text
            made = published.json()
        return made

    async def order(self, order_id: str) -> dict[str, Any]:
        response = await self.http.get(f"{SHOP}/admin/orders/{order_id}")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    # --- the cart -----------------------------------------------------------------------------

    async def checkout_raw(self, *lines: tuple[str, int], country: str | None = None) -> Any:
        body: dict[str, Any] = {
            "lines": [{"variant_id": variant, "quantity": quantity} for variant, quantity in lines]
        }
        if country is not None:
            body["country"] = country
        return await self.http.post(f"{SHOP}/checkout", json=body)

    async def checkout(self, *lines: tuple[str, int], country: str | None = None) -> Checkout:
        response = await self.checkout_raw(*lines, country=country)
        assert response.status_code == 201, response.text
        url: str = response.json()["url"]
        session = await self.session_by_url(url)
        purpose = session["metadata"]["purpose"]
        key = parse_qs(urlparse(session["success_url"]).query)["order"][0]
        return Checkout(
            url=url,
            session=session,
            checkout_id=session["metadata"]["checkout_id"],
            order_id=purpose.partition(":")[2],
            key=key,
        )

    # --- Stripe's side, the fake's ------------------------------------------------------------

    async def made(self) -> dict[str, Any]:
        response = await self.http.get("/api/_test/stripe")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def session_by_url(self, url: str) -> dict[str, Any]:
        for session in (await self.made())["sessions"]:
            if session["url"] == url:
                found: dict[str, Any] = session
                return found
        raise AssertionError(f"Stripe made no session at {url}.")

    async def _session_of(self, checkout_id: str) -> dict[str, Any]:
        for session in (await self.made())["sessions"]:
            if session["metadata"]["checkout_id"] == checkout_id:
                found: dict[str, Any] = session
                return found
        raise AssertionError(f"Stripe made no session for {checkout_id}.")

    async def _side(self, checkout_id: str, action: str, **body: Any) -> dict[str, Any]:
        session = await self._session_of(checkout_id)
        response = await self.http.post(
            f"/api/_test/stripe/sessions/{session['id']}/{action}", json=body or None
        )
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def pay_checkout(self, checkout_id: str, **body: Any) -> dict[str, Any]:
        """The buyer pays on Stripe's page; its notice is posted; the jobs run."""
        found = await self._side(checkout_id, "pay", **body)
        await self.run_jobs()
        return found

    async def pay(self, made: Checkout, **body: Any) -> dict[str, Any]:
        return await self.pay_checkout(made.checkout_id, **body)

    async def dispute(self, made: Checkout, **body: Any) -> dict[str, Any]:
        """The buyer's bank takes the payment back, or only asks (`status=`)."""
        found = await self._side(made.checkout_id, "dispute", **body)
        await self.run_jobs()
        return found

    async def bank_says(self, dispute: dict[str, Any], status: str, *, quiet: bool = False) -> Any:
        """The dispute goes on: `under_review`, `won`, `lost`, `warning_closed`."""
        response = await self.http.post(
            f"/api/_test/stripe/disputes/{dispute['event']['data']['object']['id']}/{status}",
            params={"quiet": quiet},
        )
        assert response.status_code == 200, response.text
        await self.run_jobs()
        return response.json()

    # --- chargebacks ----------------------------------------------------------------------------

    async def sold(self, **body: Any) -> Checkout:
        """A product made and bought by a guest."""
        made = await self.product(**body)
        bought = await self.checkout((made["variants"][0]["id"], 1))
        await self.pay(bought, email=f"{unique('buyer')}@example.test")
        return bought

    async def disputes(self) -> list[dict[str, Any]]:
        response = await self.http.get(f"{API}/disputes")
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["items"]
        return found

    async def opened(self, dispute_id: str) -> dict[str, Any]:
        response = await self.http.get(f"{API}/disputes/{dispute_id}")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def taken(self, bought: Checkout, **body: Any) -> tuple[str, dict[str, Any]]:
        """The bank takes a payment back: this site's id for it, and Stripe's side."""
        before = {each["id"] for each in await self.disputes()}
        dispute = await self.dispute(bought, **body)
        [found] = [each["id"] for each in await self.disputes() if each["id"] not in before]
        return found, dispute

    async def notices(self) -> list[dict[str, Any]]:
        """This person's own notices, newest first."""
        response = await self.http.get("/api/kernel/notifications")
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["items"]
        return [each for each in found if each["key"].startswith("chargebacks.")]

    async def advance(self, seconds: int) -> None:
        response = await self.http.post("/api/_test/clock", json={"advance": seconds})
        assert response.status_code == 204, response.text

    async def run_job(self, name: str) -> None:
        """A job queued now by name (a scheduled one's run), then every due job."""
        response = await self.http.post("/api/_test/jobs", json={"name": name})
        assert response.status_code in (201, 409), response.text
        await self.run_jobs()


@dataclass
class Checkout:
    url: str
    session: dict[str, Any]
    checkout_id: str
    order_id: str
    #: The key in Stripe's return address, for the thank-you page.
    key: str


@pytest_asyncio.fixture(loop_scope="session")
async def browser(chargebacks_server: httpx.AsyncBaseTransport) -> AsyncIterator[Browser]:
    client = Browser(chargebacks_server)
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()
