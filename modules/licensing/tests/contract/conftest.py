"""licensing over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process, its files in a fake S3 (moto), its Stripe
the fake (`harness.stripe_fake`), and a browser per test that signs people in.
A beat is made, given its files and sold through the module's own routes.

The tiers, the agreements and payments' settings are rows every test shares,
so `ready` puts back the three the owner chose, under an agreement with
nothing left for a lawyer.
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

import httpx
import pyotp
import pytest_asyncio
import requests

from harness.stripe_fake import TEST_KEY, WEBHOOK_SECRET

SITE = "https://mechframe.test"
PASSWORD = "quiet orbit lantern 4471 marsh"
API = "/api/licensing"
ADMIN = "/api/licensing/admin"
STORAGE = {
    "STORAGE_ENDPOINT_URL": "https://r2.mechframe.test",
    "STORAGE_ACCESS_KEY_ID": "licensing-key-id-AKIA0000",
    "STORAGE_SECRET_ACCESS_KEY": "licensing-secret-do-not-print",
    "STORAGE_BUCKET": "licensing-private",
    "STORAGE_PUBLIC_BUCKET": "licensing-public",
    "STORAGE_PUBLIC_URL": "https://files.mechframe.test",
}
#: Each file as its first bytes say what it is.
FILES = {
    "preview": b"ID3\x04\x00" + b"\x00" * 64,
    "mp3": b"ID3\x04\x00" + b"\x01" * 64,
    "wav": b"RIFF\x48\x00\x00\x00WAVEfmt " + b"\x00" * 64,
    "stems": b"PK\x03\x04" + b"\x00" * 64,
}
#: The mailed key's page, and Stripe's Back link.
KEY_LINK = re.compile(r"/beats/files/([A-Za-z0-9_-]{20,64})")
BACK = re.compile(r"[?&]back=([A-Za-z0-9_-]{20,64})")
NAMES = {"legal_name": "Ada Lovelace", "artist_name": "Ada L"}
TIERS: dict[str, dict[str, Any]] = {
    "basic": {"name": "Basic", "price": 4999, "files": ["wav"], "template": "lease"},
    "premium": {
        "name": "Premium",
        "price": 9999,
        "files": ["wav", "stems"],
        "template": "lease",
        "position": 1,
    },
    "exclusive": {
        "name": "Exclusive",
        "price": 49900,
        "per_work": True,
        "files": ["wav", "stems", "mp3"],
        "exclusive": True,
        "template": "exclusive",
        "position": 2,
    },
}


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


def stored(name: str, prefix: str = "licensing/") -> list[str]:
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
async def licensing_server(migrated_url: str) -> AsyncIterator[httpx.AsyncBaseTransport]:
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
class Started:
    """A checkout begun: who, what they accepted, and Stripe's session."""

    email: str
    text: str
    hash: str
    session: dict[str, Any]

    @property
    def checkout_id(self) -> str:
        found: str = self.session["metadata"]["checkout_id"]
        return found

    @property
    def purpose(self) -> str:
        found: str = self.session["metadata"]["purpose"]
        return found

    @property
    def back(self) -> str:
        found = BACK.search(self.session["cancel_url"])
        assert found, self.session["cancel_url"]
        return found[1]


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
        address = email or f"lic-{uuid.uuid4().hex[:10]}@site.test"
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

    async def key(self, to: str) -> str:
        """The key in the last license mailed to `to`."""
        found = [key for each in await self.mail(to) for key in KEY_LINK.findall(each["text"])]
        assert found, f"No license was mailed to {to}."
        return found[-1]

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
        given, the shop open after a paid test order, and the three licenses on sale."""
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
        for key in ("lease", "exclusive"):
            await self.agreement(key)
        for key, tier in TIERS.items():
            await self.tier(key, **tier)
        return owner

    # --- licenses on offer --------------------------------------------------------------------

    async def _version(self, what: str, key: str) -> int:
        read = await self.http.get(f"{ADMIN}/{what}")
        assert read.status_code == 200, read.text
        return max(
            (each["version"] for each in read.json()["items"] if each["key"] == key), default=0
        )

    async def tier(self, key: str, **fields: Any) -> dict[str, Any]:
        """The license's next version, on sale."""
        saved = await self.http.put(
            f"{ADMIN}/tiers/{key}", json={"version": await self._version("tiers", key), **fields}
        )
        assert saved.status_code == 200, saved.text
        found: dict[str, Any] = saved.json()
        return found

    async def draft(self, key: str, body: str) -> dict[str, Any]:
        """The agreement's next version, not yet in use."""
        saved = await self.http.put(
            f"{ADMIN}/templates/{key}",
            json={"version": await self._version("templates", key), "body": body},
        )
        assert saved.status_code == 200, saved.text
        found: dict[str, Any] = saved.json()
        return found

    async def agreement(self, key: str, body: str | None = None) -> None:
        """An agreement in use: the skeleton with the lawyer's marks written over."""
        from licensing import terms

        written = body or re.sub(r"\[LAWYER:[^\]]*\]", "Agreed.", terms.SKELETON)
        made = await self.draft(key, written)
        used = await self.http.post(f"{ADMIN}/templates/{key}/{made['version']}/activate")
        assert used.status_code == 200, used.text

    # --- beats --------------------------------------------------------------------------------

    async def upload(self, work_id: str, name: str, data: bytes | None = None) -> httpx.Response:
        """A file put in the bucket and kept as the beat's `name`: the answer to the last step."""
        sent = FILES[name] if data is None else data
        given = await self.http.post(
            f"{ADMIN}/works/{work_id}/uploads",
            json={"format": name, "filename": f"night drive.{name}", "size": len(sent)},
        )
        assert given.status_code == 201, given.text
        await put(given.json(), sent)
        return await self.http.post(
            f"{ADMIN}/works/{work_id}/files",
            json={"upload_id": given.json()["id"], "format": name},
        )

    async def beat(self, *, publish: bool = True, **fields: Any) -> dict[str, Any]:
        """A beat with all its files, for sale unless told not to."""
        sent = {
            "title": f"Night Drive {uuid.uuid4().hex[:8]}",
            "bpm": 92,
            "key": "A minor",
            "splits": [{"name": "Ada Keys", "share": 60}, {"name": "Bo Drums", "share": 40}],
            "prices": {"exclusive": 60000},
            **fields,
        }
        made = await self.http.post(f"{ADMIN}/works", json=sent)
        assert made.status_code == 201, made.text
        found: dict[str, Any] = made.json()
        for name in FILES:
            kept = await self.upload(found["id"], name)
            assert kept.status_code == 201, kept.text
            found = kept.json()
        if publish:
            shown = await self.http.post(f"{ADMIN}/works/{found['id']}/publish")
            assert shown.status_code == 200, shown.text
            found = shown.json()
        return found

    # --- buying -------------------------------------------------------------------------------

    async def read(self, slug: str, tier: str, **names: str) -> httpx.Response:
        return await self.http.post(
            f"{API}/works/{slug}/agreement", json={"tier": tier, **NAMES, **names}
        )

    async def try_checkout(
        self, slug: str, tier: str, digest: str, email: str, **names: str
    ) -> httpx.Response:
        return await self.http.post(
            f"{API}/works/{slug}/checkout",
            json={
                "tier": tier,
                **NAMES,
                **names,
                "email": email,
                "hash": digest,
                "accepted": True,
            },
        )

    async def start(self, slug: str, tier: str = "basic", *, email: str | None = None) -> Started:
        """The agreement read and accepted, and Stripe's page open."""
        address = email or f"{unique('buyer')}@example.test"
        shown = await self.read(slug, tier)
        assert shown.status_code == 200, shown.text
        words = shown.json()
        begun = await self.try_checkout(slug, tier, words["hash"], address)
        assert begun.status_code == 201, begun.text
        session = await self._session_by_url(begun.json()["url"])
        return Started(address, words["text"], words["hash"], session)

    async def pay(self, started: Started) -> None:
        await self._pay(started.checkout_id, email=started.email, name="Ada Buyer")

    async def buy(self, slug: str, tier: str = "basic", *, email: str | None = None) -> Started:
        started = await self.start(slug, tier, email=email)
        await self.pay(started)
        return started

    async def dispute(self, started: Started) -> str:
        """The buyer's bank takes the payment back; its notice and the jobs run."""
        response = await self.http.post(
            f"/api/_test/stripe/sessions/{started.session['id']}/dispute", json={}
        )
        assert response.status_code == 200, response.text
        await self.run_jobs()
        return str(response.json()["event"]["data"]["object"]["id"])

    async def bank_says(self, dispute_id: str, status: str) -> None:
        response = await self.http.post(f"/api/_test/stripe/disputes/{dispute_id}/{status}")
        assert response.status_code == 200, response.text
        await self.run_jobs()

    async def licenses(self, slug_title: str) -> list[dict[str, Any]]:
        """Every license of the beat called this, as staff see them."""
        read = await self.http.get(f"{ADMIN}/licenses", params={"q": slug_title})
        assert read.status_code == 200, read.text
        found: list[dict[str, Any]] = read.json()["items"]
        return found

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


async def put(ticket: dict[str, Any], data: bytes) -> None:
    """The browser's PUT, straight to the fake bucket."""
    sent = await asyncio.to_thread(
        requests.put, ticket["url"], data=data, headers=ticket["headers"], timeout=10
    )
    assert sent.status_code == 200, sent.text


@pytest_asyncio.fixture(loop_scope="session")
async def browser(licensing_server: httpx.AsyncBaseTransport) -> AsyncIterator[Browser]:
    with _fake_s3():
        client = Browser(licensing_server)
        reset = await client.http.post("/api/_test/reset")
        assert reset.status_code == 204, reset.text
        yield client
        await client.close()
