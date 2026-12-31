"""payments' calls to Stripe, through Stripe's own SDK (decision 0086), and the
check of a notice's signature.

Each call makes a `StripeClient` for the key it's given, over an httpx client
of its own that's closed after; the tests and the harness hand in a transport
(`use_transport`, `harness.stripe_fake`), so no suite calls Stripe. POSTs carry
an idempotency key, so a retried one (the SDK retries twice) makes nothing
twice. A failure is a `Failed` with its kind, never Stripe's message for a
key, which could name it.

The signature is Stripe's scheme (`t=<time>,v1=<HMAC-SHA256>`), checked here
against the kernel's clock rather than the SDK's `time.time()`, so a test that
moves the clock moves the window too.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

import stripe

#: Seconds a call waits for Stripe.
TIMEOUT_SECONDS = 20
RETRIES = 2
#: No payment's id: Stripe's are letters and digits after `pi_`. The key's check
#: asks to refund it, so nothing is ever refunded.
NO_PAYMENT = "pi_mechframe_key_check"

Kind = Literal["refused", "limited", "invalid", "down", "unreachable"]


class Failed(Exception):
    """Stripe said no, or couldn't be reached. `kind`: `refused` (the key),
    `limited` (a restricted key without the permission), `invalid` (Stripe
    refused what was asked), `down` (Stripe's fault) or `unreachable`."""

    def __init__(self, kind: Kind, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.kind: Kind = kind
        self.code = code


@dataclass
class _Installed:
    #: Tests and the harness hand in an httpx2 transport; None is the real network.
    transport: Any = None


_installed = _Installed()


def use_transport(transport: Any) -> Any:
    """Every call goes through `transport` (an httpx2 one) from now on: a fake
    Stripe, for the tests and the harness. Answers the one it replaces."""
    before = _installed.transport
    _installed.transport = transport
    return before


class _Http(stripe.HTTPXClient):
    """Stripe's httpx client, over the installed transport when there is one."""

    def __init__(self, transport: Any) -> None:
        super().__init__(timeout=TIMEOUT_SECONDS)
        if transport is not None:
            self._client_async = self.httpx.AsyncClient(transport=transport)


@asynccontextmanager
async def _client(key: str) -> AsyncIterator[stripe.StripeClient]:
    http = _Http(_installed.transport)
    try:
        yield stripe.StripeClient(key, http_client=http, max_network_retries=RETRIES)
    except stripe.StripeError as error:
        raise _failed(error) from None
    finally:
        await http.close_async()  # type: ignore[no-untyped-call]  # Stripe's has no annotations


def _failed(error: stripe.StripeError) -> Failed:
    if isinstance(error, stripe.AuthenticationError):
        return Failed("refused", "Stripe doesn't accept this key.")
    if isinstance(error, stripe.PermissionError):
        return Failed("limited", "This key isn't allowed to do that.")
    if isinstance(error, stripe.APIConnectionError):
        return Failed("unreachable", "Stripe couldn't be reached.")
    if isinstance(error, stripe.InvalidRequestError | stripe.CardError):
        return Failed(
            "invalid", error.user_message or "Stripe refused the request.", code=error.code
        )
    return Failed("down", "Stripe had a problem on its side.")


def id_of(value: Any) -> str | None:
    """An id Stripe answers either as itself or as the object it names, expanded."""
    if value is None or isinstance(value, str):
        return value
    found = value.get("id")
    return found if isinstance(found, str) else None


# --- the calls ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Session:
    id: str
    url: str
    live: bool
    expires_at: int


async def create_session(key: str, params: dict[str, Any], *, idempotency_key: str) -> Session:
    async with _client(key) as client:
        made = await client.v1.checkout.sessions.create_async(
            params=params,  # type: ignore[arg-type]
            options={"idempotency_key": idempotency_key},
        )
    return Session(made.id, str(made.url), bool(made.livemode), int(made.expires_at))


async def expire_session(key: str, session_id: str) -> None:
    """Stripe ends an open session early: its page can't be paid from then on.
    A session that isn't open (paid, or ended already) is refused: `Failed`."""
    async with _client(key) as client:
        await client.v1.checkout.sessions.expire_async(session_id)


async def session(key: str, session_id: str) -> dict[str, Any]:
    """The session, its payment's charge and its shipping rate expanded, as plain data."""
    async with _client(key) as client:
        found = await client.v1.checkout.sessions.retrieve_async(
            session_id,
            params={"expand": ["payment_intent.latest_charge", "shipping_cost.shipping_rate"]},
        )
    plain: dict[str, Any] = found.to_dict()
    return plain


@dataclass(frozen=True)
class MadeRefund:
    id: str
    status: str
    amount: int


async def refund(
    key: str, *, payment: str, idempotency_key: str, metadata: dict[str, str]
) -> MadeRefund:
    async with _client(key) as client:
        made = await client.v1.refunds.create_async(
            params={"payment_intent": payment, "metadata": metadata},
            options={"idempotency_key": idempotency_key},
        )
    return MadeRefund(made.id, str(made.status), int(made.amount))


async def refunds_of(key: str, charge: str) -> list[MadeRefund]:
    async with _client(key) as client:
        listed = await client.v1.refunds.list_async(params={"charge": charge, "limit": 100})
    return [MadeRefund(each.id, str(each.status), int(each.amount)) for each in listed.data]


async def refund_of(key: str, refund_id: str) -> MadeRefund:
    """One refund as Stripe has it now."""
    async with _client(key) as client:
        found = await client.v1.refunds.retrieve_async(refund_id)
    return MadeRefund(found.id, str(found.status), int(found.amount))


async def stage_evidence(key: str, dispute_id: str, evidence: dict[str, str]) -> None:
    """Evidence put on a dispute as a draft, seen in Stripe's dashboard and not
    sent to the bank. `submit` is Stripe's own word for sending it, true unless
    it's told otherwise, so it's said here and nowhere lets it be anything else."""
    async with _client(key) as client:
        await client.v1.disputes.update_async(
            dispute_id,
            params={"evidence": evidence, "submit": False},  # type: ignore[arg-type]
        )


async def session_of_payment(key: str, payment: str) -> dict[str, Any] | None:
    """The Checkout Session that took `payment`, as plain data, or None."""
    async with _client(key) as client:
        listed = await client.v1.checkout.sessions.list_async(
            params={"payment_intent": payment, "limit": 1}
        )
    if not listed.data:
        return None
    plain: dict[str, Any] = listed.data[0].to_dict()
    return plain


async def check_key(key: str) -> None:
    """Whether Stripe takes the key for checkouts: a list of one. Raises `Failed`."""
    async with _client(key) as client:
        await client.v1.checkout.sessions.list_async(params={"limit": 1})


async def check_refunds(key: str) -> None:
    """Whether the key may make refunds. Raises `Failed`, `limited` when it may not.

    Stripe lists no way to read a key's permissions, and reading refunds needs
    less than making one, so this asks for a refund of a payment that can't
    exist: a key without the permission is refused for that, any other for the
    payment, `resource_missing`. No other refusal answers the question, so each
    is raised rather than taken for a yes."""
    try:
        async with _client(key) as client:
            await client.v1.refunds.create_async(params={"payment_intent": NO_PAYMENT})
    except Failed as error:
        if error.kind != "invalid" or error.code != "resource_missing":
            raise


async def endpoints(key: str) -> list[dict[str, Any]]:
    """The webhook endpoints in the key's mode: url, status and events."""
    async with _client(key) as client:
        listed = await client.v1.webhook_endpoints.list_async(params={"limit": 100})
    return [
        {"url": each.url, "status": each.status, "events": list(each.enabled_events or [])}
        for each in listed.data
    ]


# --- a notice's signature -------------------------------------------------------------------


#: A signature's time, ASCII digits only (`str.isdigit` takes others int() can't read),
#: and a `v1` signature, an HMAC-SHA256 in lower-case hex as Stripe writes it.
_STAMP = re.compile(r"[0-9]{1,12}")
_SIGNATURE = re.compile(r"[0-9a-f]{64}")


def verified(
    payload: bytes, header: str | None, secret: str, *, now: datetime, tolerance: int
) -> bool:
    """Whether `header` signs `payload` with `secret`, at a time within `tolerance`
    seconds of `now` either way. Any `v1` signature among several may match
    (Stripe signs with both secrets while one is rolled)."""
    if not header or len(header) > 2_000:
        return False
    stamp: int | None = None
    signatures: list[str] = []
    for part in header.split(","):
        name, _, value = part.strip().partition("=")
        if name == "t" and _STAMP.fullmatch(value) and stamp is None:
            stamp = int(value)
        elif name == "v1" and _SIGNATURE.fullmatch(value):
            signatures.append(value)
    if stamp is None or not signatures:
        return False
    # Whole seconds both sides: a float could overflow, and an int can't.
    if abs(int(now.timestamp()) - stamp) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, each) for each in signatures)


__all__ = [
    "NO_PAYMENT",
    "Failed",
    "MadeRefund",
    "Session",
    "check_key",
    "check_refunds",
    "create_session",
    "endpoints",
    "id_of",
    "refund",
    "refunds_of",
    "session",
    "stage_evidence",
    "use_transport",
    "verified",
]
