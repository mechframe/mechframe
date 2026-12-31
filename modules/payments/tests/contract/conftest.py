"""Payments over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, its Stripe the fake (`harness.stripe_fake`),
a seller that's the harness's `probe-buyer` (`harness.probe_payments`), and a
browser per test that signs people in as the kernel's contract suite does.

Payments' settings are one row the whole suite shares, so each test sets what
it needs through the routes (`connect`, `money`) rather than trusting what an
earlier test left.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import httpx
import pyotp
import pytest_asyncio

from harness.stripe_fake import TEST_KEY, WEBHOOK_SECRET

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
PAGE = "/api/payments/admin/payments"
STRIPE = "/api/payments/admin/payments/stripe"
MONEY = "/api/payments/admin/payments/settings"
CHECK = "/api/payments/admin/payments/check"
WEBHOOK = "/api/payments/webhooks/stripe"
CHECKOUTS = "/api/probe-buyer/checkouts"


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
async def payments_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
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

    async def person(self, *roles: str) -> Person:
        email = f"payments-{uuid.uuid4().hex[:10]}@site.test"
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

    async def advance(self, seconds: int) -> None:
        response = await self.http.post("/api/_test/clock", json={"advance": seconds})
        assert response.status_code == 204, response.text

    async def run_job(self, name: str) -> None:
        """A job queued now by name (a scheduled one's run), then every due job."""
        response = await self.http.post("/api/_test/jobs", json={"name": name})
        assert response.status_code in (201, 409), response.text
        await self.run_jobs()

    async def run_jobs(self) -> None:
        response = await self.http.post("/api/_test/jobs/run")
        assert response.status_code == 204, response.text

    # --- payments, through its own routes ---------------------------------------------------

    async def connect(self, key: str = TEST_KEY, secret: str = WEBHOOK_SECRET) -> httpx.Response:
        return await self.http.put(STRIPE, json={"secret_key": key, "webhook_secret": secret})

    async def page(self) -> dict[str, Any]:
        response = await self.http.get(PAGE)
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def money(self, **changes: Any) -> httpx.Response:
        """The money settings saved at the page's version."""
        version = (await self.page())["version"]
        return await self.http.put(MONEY, json={"version": version, "changes": changes})

    async def ready(self, *, open_: bool = False) -> Person:
        """An owner signed in, Stripe connected in test mode, the seller's details
        given and the Marketplace closed (or open, after a paid test order)."""
        owner = await self.as_new("owner")
        connected = await self.connect()
        assert connected.status_code == 200, connected.text
        saved = await self.money(
            open=False,
            currency="usd",
            seller_name="Vibrant Mindz",
            seller_address="1 Harbour St, Boston",
        )
        assert saved.status_code == 200, saved.text
        if open_:
            paid = await self.start()
            await self.pay(paid["id"])
            opened = await self.money(open=True)
            assert opened.status_code == 200, opened.text
        return owner

    # --- the seller, probe-buyer ------------------------------------------------------------

    async def start_raw(self, **body: Any) -> httpx.Response:
        sent = {"lines": [{"name": "Night Drive (CD)", "amount": 1500, "quantity": 2}], **body}
        return await self.http.post(CHECKOUTS, json=sent)

    async def start(self, **body: Any) -> dict[str, Any]:
        """A checkout through the probe seller: `{id, url, purpose}`."""
        response = await self.start_raw(**body)
        assert response.status_code == 201, response.text
        made: dict[str, Any] = response.json()
        return made

    async def shown(self, checkout_id: str) -> dict[str, Any]:
        response = await self.http.get(f"{CHECKOUTS}/{checkout_id}")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def heard(self) -> list[dict[str, Any]]:
        """What the probe seller heard of payments' events, once the jobs have run."""
        await self.run_jobs()
        response = await self.http.get("/api/probe-buyer/heard")
        assert response.status_code == 200, response.text
        found: list[dict[str, Any]] = response.json()["heard"]
        return found

    # --- Stripe's side, the fake's ----------------------------------------------------------

    async def made(self) -> dict[str, Any]:
        """The fake Stripe's sessions (with their lines) and refunds since the reset."""
        response = await self.http.get("/api/_test/stripe")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def session_of(self, checkout_id: str) -> dict[str, Any]:
        """The fake's session for a checkout, by the id kept in its metadata."""
        for session in (await self.made())["sessions"]:
            if session["metadata"]["checkout_id"] == checkout_id:
                found: dict[str, Any] = session
                return found
        raise AssertionError(f"Stripe made no session for {checkout_id}.")

    async def stripe(self, **given: Any) -> None:
        response = await self.http.post("/api/_test/stripe", json=given)
        assert response.status_code == 204, response.text

    async def _side(self, checkout_id: str, action: str, **body: Any) -> dict[str, Any]:
        session = await self.session_of(checkout_id)
        response = await self.http.post(
            f"/api/_test/stripe/sessions/{session['id']}/{action}", json=body or None
        )
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def pay(self, checkout_id: str, **body: Any) -> dict[str, Any]:
        """The buyer pays on Stripe's page: `{status, answer, event}`, the site's answer to the notice."""
        return await self._side(checkout_id, "pay", **body)

    async def expire(self, checkout_id: str) -> dict[str, Any]:
        return await self._side(checkout_id, "expire")

    async def refund_in_dashboard(self, checkout_id: str, **body: Any) -> dict[str, Any]:
        """Someone refunds in Stripe's dashboard: all that's left, or `amount=` of it."""
        return await self._side(checkout_id, "refund", **body)

    async def refunded(self, checkout_id: str) -> dict[str, Any]:
        """Stripe's `charge.refunded` for the charge as it stands."""
        return await self._side(checkout_id, "refunded")

    async def dispute(self, checkout_id: str, **body: Any) -> dict[str, Any]:
        """The buyer's bank takes the payment back, or only asks (`status=`): the
        answer's `event` holds the dispute."""
        return await self._side(checkout_id, "dispute", **body)

    async def bank_says(self, dispute_id: str, status: str, *, quiet: bool = False) -> Any:
        """The dispute goes on: `under_review`, `won`, `lost`, `warning_closed`."""
        response = await self.http.post(
            f"/api/_test/stripe/disputes/{dispute_id}/{status}", params={"quiet": quiet}
        )
        assert response.status_code == 200, response.text
        return response.json()

    async def settle_refund(self, refund_id: str, status: str) -> dict[str, Any]:
        """Stripe's refund reaches `succeeded` or `failed`, and its notice is posted."""
        response = await self.http.post(f"/api/_test/stripe/refunds/{refund_id}/{status}")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    async def attention(self) -> list[str]:
        """The Dashboard's attention items' keys, as this person sees them."""
        response = await self.http.get("/api/kernel/admin/attention")
        assert response.status_code == 200, response.text
        return [one["key"] for one in response.json()["items"]]

    async def send(self, event: dict[str, Any], **how: Any) -> dict[str, Any]:
        """An event posted to the site as Stripe would (`secret`, `age`, `signature`):
        `{status, answer, event}`."""
        response = await self.http.post("/api/_test/stripe/send", json={"event": event, **how})
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found


@pytest_asyncio.fixture(loop_scope="session")
async def browser(payments_server: httpx.AsyncBaseTransport) -> AsyncIterator[Browser]:
    client = Browser(payments_server)
    reset = await client.http.post("/api/_test/reset")
    assert reset.status_code == 204, reset.text
    yield client
    await client.close()


def unique(prefix: str = "c") -> str:
    """A name no other test uses."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"
