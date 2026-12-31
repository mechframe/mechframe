"""A stand-in for Stripe (decision 0086), so no test calls it: payments' unit
tests, the contract suite and the end-to-end server all send payments'
requests through `FakeStripe.transport`, an httpx2 one under Stripe's own SDK.

It answers the nine calls payments makes, as Stripe's API version pinned by
the SDK shapes them: a Checkout Session made (`POST /v1/checkout/sessions`, its
`price_data` and `shipping_rate_data` inline), read (`GET .../{id}`, with the
`expand[]` payments asks for), listed (the key's check, `limit=1`, or by its
`payment_intent`), ended early (`POST .../{id}/expire`, an open one only); a refund made (`POST /v1/refunds`), read, and a charge's
refunds listed; evidence put on a dispute (`POST /v1/disputes/{id}`, kept as
sent, and sent to the bank unless `submit` is false, as Stripe does); and the webhook
endpoints listed (`GET /v1/webhook_endpoints`, the notices' check). Any key
`sk_` or `rk_`, then `test_` or `live_`, is accepted in that mode, but
`REFUSED_KEY` (401, as Stripe refuses a key it doesn't know) and
`LIMITED_KEY` (403, a restricted key without the permissions); `NO_REFUNDS_KEY`
reads and sells but can't make a refund (403 there, a key whose Charges and
refunds are Read), and `NO_DISPUTES_KEY` everything but write to a dispute.

What Stripe does on its own side, a test does through the fake: `pay` (the
buyer pays on Stripe's page: the session complete, a payment and its charge),
`expire`, `refund_in_dashboard`, `settle_refund` (a refund ends succeeded
or failed), `dispute` (the buyer's bank takes the payment back, or only asks)
and `move_dispute` (it decides), each answering the signed event Stripe would send. `signed(event)` signs it with `webhook_secret` (`WEBHOOK_SECRET`
unless a test changes it) at the kernel's clock, so a test that moves the clock
moves Stripe's too; the harness's test routes (`harness.testing`) post it to
the site's webhook. `trouble` makes the next requests go wrong, one way a call:
`down` (a 500, which the SDK retries), `refuse` (a 400 for the next checkout,
expire or refund, as Stripe refuses a parameter), `pending_refund` (the next refund pending, as
when the balance is short) or `failed_refund` (the next refund made, but failed at
once). `endpoints` is what the endpoints list answers.

`page(id)` is Stripe's hosted page for the end-to-end tests: the lines, the
total, a shipping choice, the buyer's address and Pay, at `pay_page/<id>`.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import re
import secrets
from collections import deque
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import httpx2

from kernel import clock

API_HOST = "api.stripe.com"
#: A restricted test key the fake accepts, and the webhook's signing secret the tests connect with.
TEST_KEY = "rk_test_" + "fakeStripeKeyForTheTests0001"
LIVE_KEY = "rk_live_" + "fakeStripeKeyForTheTests0001"
WEBHOOK_SECRET = "whsec_" + "fakeStripeSigningSecretForTheTests0001"
#: A key Stripe doesn't know (401), and a restricted one missing permissions (403).
REFUSED_KEY = "rk_test_" + "refusedStripeKeyForTheTests01"
LIMITED_KEY = "rk_test_" + "limitedStripeKeyForTheTests01"
#: A restricted key that takes payments but can't refund one: Charges and refunds at Read.
NO_REFUNDS_KEY = "rk_test_" + "noRefundsStripeKeyForTheTests1"
#: One that does everything but write to a dispute: Disputes at None or Read.
NO_DISPUTES_KEY = "rk_test_" + "noDisputesStripeKeyForTheTests"
#: How long a bank gives a site to answer, in the fake: 14 days.
DISPUTE_SECONDS = 14 * 24 * 3600
#: The card every fake payment is made with.
CARD_LAST4 = "4242"
#: The tax the fake adds when a session asks Stripe Tax: 5 % of the subtotal.
TAX_RATE = 0.05

_KEY = re.compile(r"(?:sk|rk)_(test|live)_[A-Za-z0-9]+")


def _id(prefix: str, live: bool) -> str:
    mode = "live" if live else "test"
    return f"{prefix}_{mode}_{secrets.token_hex(12)}"


def _now() -> int:
    return int(clock.now().timestamp())


def _nest(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """Stripe's form encoding read back: `line_items[0][price_data][currency]=usd`
    as nested dicts, a run of numbered keys as a list."""
    root: dict[str, Any] = {}
    for key, value in pairs:
        parts = re.findall(r"[^\[\]]+", key)
        place: dict[str, Any] = root
        for here in parts[:-1]:
            place = place.setdefault(here, {})
        if key.endswith("[]"):
            place.setdefault(parts[-1], []).append(value)
        else:
            place[parts[-1]] = value
    nested: dict[str, Any] = _listed(root)
    return nested


def _listed(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    fixed = {key: _listed(each) for key, each in value.items()}
    if fixed and all(key.isdigit() for key in fixed):
        return [fixed[key] for key in sorted(fixed, key=int)]
    return fixed


def sign(payload: bytes, secret: str, at: int) -> str:
    """A `Stripe-Signature` header: `t=<at>,v1=<HMAC-SHA256 of "<at>.<payload>">`."""
    signed = f"{at}.".encode() + payload
    digest = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={at},v1={digest}"


@dataclass
class Asked:
    """One request: its method and path, the key's mode, and what it sent."""

    method: str
    path: str
    mode: str
    sent: dict[str, Any]


@dataclass
class FakeStripe:
    #: The hosted page's address, `<site>/api/_test/stripe/checkout`; each session's `url` is under it.
    pay_page: str = "http://localhost:8000/api/_test/stripe/checkout"
    webhook_secret: str = WEBHOOK_SECRET
    sessions: dict[str, dict[str, Any]] = field(default_factory=dict)
    payments: dict[str, dict[str, Any]] = field(default_factory=dict)
    charges: dict[str, dict[str, Any]] = field(default_factory=dict)
    refunds: dict[str, dict[str, Any]] = field(default_factory=dict)
    rates: dict[str, dict[str, Any]] = field(default_factory=dict)
    disputes: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: What each session was made with, kept from the request: its lines, for the page.
    lines: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    endpoints: list[dict[str, Any]] = field(default_factory=list)
    trouble: deque[str] = field(default_factory=deque)
    asked: list[Asked] = field(default_factory=list)
    #: Each idempotency key's request and answer, as Stripe replays one for 24 hours.
    #: By mode and idempotency key, as Stripe keeps them: test and live apart.
    replies: dict[tuple[bool, str], tuple[tuple[str, str, str], httpx2.Response]] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:
        self.transport = httpx2.MockTransport(self._answer)

    def forget(self) -> None:
        """Everything made, asked and queued, gone: each test starts with an empty Stripe."""
        for kept in (
            self.sessions,
            self.payments,
            self.charges,
            self.refunds,
            self.rates,
            self.disputes,
        ):
            kept.clear()
        self.lines.clear()
        self.endpoints.clear()
        self.trouble.clear()
        self.asked.clear()
        self.replies.clear()
        self.webhook_secret = WEBHOOK_SECRET

    def endpoint(
        self, url: str, events: list[str], *, status: str = "enabled", live: bool = False
    ) -> None:
        """A webhook endpoint Stripe lists, as the owner adds one in Stripe's dashboard."""
        self.endpoints.append(
            {
                "id": _id("we", live),
                "object": "webhook_endpoint",
                "url": url,
                "status": status,
                "enabled_events": list(events),
                "livemode": live,
            }
        )

    # --- Stripe's API ------------------------------------------------------------------------

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        url = urlsplit(str(request.url))
        if url.hostname != API_HOST:
            return httpx2.Response(
                404, json={"error": {"message": f"No such host: {url.hostname}"}}
            )
        key = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        found = _KEY.fullmatch(key)
        body = request.content.decode() if request.content else ""
        sent = _nest(
            parse_qsl(url.query, keep_blank_values=True) + parse_qsl(body, keep_blank_values=True)
        )
        self.asked.append(Asked(request.method, url.path, found.group(1) if found else "", sent))
        if found is None or key == REFUSED_KEY:
            return _error(401, "invalid_request_error", "Invalid API Key provided.")
        cant_refund = (
            key == NO_REFUNDS_KEY and request.method == "POST" and url.path == "/v1/refunds"
        )
        cant_answer = key == NO_DISPUTES_KEY and url.path.startswith("/v1/disputes")
        if key == LIMITED_KEY or cant_refund or cant_answer:
            return _error(
                403,
                "invalid_request_error",
                "The provided key does not have the required permissions for this endpoint.",
            )
        if self.trouble and self.trouble[0] == "down":
            self.trouble.popleft()
            return _error(500, "api_error", "Something went wrong on Stripe's end.")
        live = found.group(1) == "live"
        repeat = request.headers.get("idempotency-key")
        asked = (request.method, url.path, json.dumps(sent, sort_keys=True))
        if request.method == "POST" and repeat and (live, repeat) in self.replies:
            first, answer = self.replies[(live, repeat)]
            if first != asked:
                # Stripe refuses a key reused with other parameters rather than replay it.
                return _error(
                    400,
                    "idempotency_error",
                    "Keys for idempotent requests can only be used with the same parameters"
                    " they were first used with.",
                )
            return answer
        answered = self._route(request.method, url.path, sent, live)
        if request.method == "POST" and repeat and answered.status_code < 500:
            self.replies[(live, repeat)] = (asked, answered)
        return answered

    def _route(self, method: str, path: str, sent: dict[str, Any], live: bool) -> httpx2.Response:
        parts = path.strip("/").split("/")
        if method == "POST" and path == "/v1/checkout/sessions":
            return self._make_session(sent, live)
        if method == "GET" and path == "/v1/checkout/sessions":
            listed = [each for each in self.sessions.values() if each["livemode"] == live]
            if "payment_intent" in sent:
                listed = [
                    each for each in listed if each["payment_intent"] == sent["payment_intent"]
                ]
            return _list(listed[-int(sent.get("limit", 10)) :], "/v1/checkout/sessions")
        if (
            method == "POST"
            and len(parts) == 5
            and parts[:3] == ["v1", "checkout", "sessions"]
            and parts[4] == "expire"
        ):
            return self._expire_session(parts[3], live)
        if method == "GET" and len(parts) == 4 and parts[:3] == ["v1", "checkout", "sessions"]:
            found = self.sessions.get(parts[3])
            if found is None or found["livemode"] != live:
                return _error(
                    404, "invalid_request_error", f"No such checkout.session: '{parts[3]}'"
                )
            return httpx2.Response(200, json=self._expanded(found, sent.get("expand", [])))
        if method == "POST" and path == "/v1/refunds":
            return self._make_refund(sent, live)
        if method == "GET" and path == "/v1/refunds":
            charge = self.charges.get(sent.get("charge", ""))
            listed = [
                each
                for each in self.refunds.values()
                if charge is not None
                and each["charge"] == charge["id"]
                and charge["livemode"] == live
            ]
            return _list(listed, "/v1/refunds")
        if method == "GET" and len(parts) == 3 and parts[:2] == ["v1", "refunds"]:
            refund = self.refunds.get(parts[2])
            if refund is None or self.charges[refund["charge"]]["livemode"] != live:
                return _error(404, "invalid_request_error", f"No such refund: '{parts[2]}'")
            return httpx2.Response(200, json=refund)
        if method == "POST" and len(parts) == 3 and parts[:2] == ["v1", "disputes"]:
            return self._answer_dispute(parts[2], sent, live)
        if method == "GET" and path == "/v1/webhook_endpoints":
            return _list([each for each in self.endpoints if each["livemode"] == live], path)
        return _error(404, "invalid_request_error", f"Unrecognized request URL ({method}: {path}).")

    def _expire_session(self, session_id: str, live: bool) -> httpx2.Response:
        """`POST /v1/checkout/sessions/{id}/expire`: an open session ended, its page
        unpayable; any other refused, as Stripe refuses it. Stripe's notice
        follows, as for one that lapses: a test sends it (`event`)."""
        if self.trouble and self.trouble[0] == "refuse":
            self.trouble.popleft()
            return _error(400, "invalid_request_error", "This Checkout Session can't be expired.")
        session = self.sessions.get(session_id)
        if session is None or session["livemode"] != live:
            return _error(404, "invalid_request_error", f"No such checkout.session: '{session_id}'")
        if session["status"] == "open" and _now() >= session["expires_at"]:
            # Stripe ended it at its deadline on its own (cubic on #274): it reads expired.
            session["status"] = "expired"
        if session["status"] != "open":
            return _error(
                400,
                "invalid_request_error",
                f'Only Checkout Sessions with a status in ["open"] can be expired. '
                f"This session has a status of \"{session['status']}\".",
            )
        session["status"] = "expired"
        return httpx2.Response(200, json=session)

    def _make_session(self, sent: dict[str, Any], live: bool) -> httpx2.Response:
        if self.trouble and self.trouble[0] == "refuse":
            self.trouble.popleft()
            return _error(400, "invalid_request_error", "Invalid currency: xyz.")
        items = sent.get("line_items") or []
        if not items or sent.get("mode") != "payment":
            return _error(400, "invalid_request_error", "Missing required param: line_items.")
        currencies = {each["price_data"]["currency"] for each in items}
        if len(currencies) != 1:
            return _error(400, "invalid_request_error", "Line items must share one currency.")
        currency = currencies.pop()
        subtotal = 0
        kept_lines: list[dict[str, Any]] = []
        for each in items:
            price = each["price_data"]
            amount, quantity = int(price["unit_amount"]), int(each.get("quantity", "1"))
            if amount < 1 or quantity < 1:
                return _error(400, "invalid_request_error", "Invalid positive integer.")
            subtotal += amount * quantity
            product = price.get("product_data", {})
            kept_lines.append(
                {"name": product.get("name", ""), "amount": amount, "quantity": quantity}
            )
        options = []
        for option in sent.get("shipping_options") or []:
            data = option["shipping_rate_data"]
            rate = {
                "id": _id("shr", live),
                "object": "shipping_rate",
                "display_name": data["display_name"],
                "fixed_amount": {
                    "amount": int(data["fixed_amount"]["amount"]),
                    "currency": data["fixed_amount"]["currency"],
                },
                "delivery_estimate": data.get("delivery_estimate"),
                "livemode": live,
            }
            self.rates[rate["id"]] = rate
            options.append(
                {"shipping_amount": rate["fixed_amount"]["amount"], "shipping_rate": rate["id"]}
            )
        made = _now()
        expires_at = int(sent.get("expires_at") or made + 24 * 3600)
        if not made + 1800 <= expires_at <= made + 24 * 3600:
            return _error(
                400,
                "invalid_request_error",
                "The `expires_at` timestamp must be between 30 minutes and 24 hours from Checkout Session creation.",
            )
        session_id = f"cs_{'live' if live else 'test'}_{secrets.token_hex(16)}"
        session: dict[str, Any] = {
            "id": session_id,
            "object": "checkout.session",
            "livemode": live,
            "mode": "payment",
            "url": f"{self.pay_page}/{session_id}",
            "status": "open",
            "payment_status": "unpaid",
            "currency": currency,
            "amount_subtotal": subtotal,
            "amount_total": subtotal,
            "total_details": {"amount_discount": 0, "amount_shipping": 0, "amount_tax": 0},
            "automatic_tax": {"enabled": sent.get("automatic_tax", {}).get("enabled") == "true"},
            "client_reference_id": sent.get("client_reference_id"),
            "metadata": sent.get("metadata", {}),
            "customer_email": sent.get("customer_email"),
            "customer_details": None,
            "collected_information": None,
            "shipping_address_collection": sent.get("shipping_address_collection"),
            "shipping_options": options,
            "shipping_cost": None,
            "payment_method_types": sent.get("payment_method_types", ["card"]),
            "payment_intent": None,
            "custom_text": sent.get("custom_text"),
            "success_url": sent.get("success_url"),
            "cancel_url": sent.get("cancel_url"),
            "created": made,
            "expires_at": expires_at,
        }
        self.sessions[session_id] = session
        self.lines[session_id] = kept_lines
        return httpx2.Response(200, json=session)

    def _expanded(self, session: dict[str, Any], expand: Any) -> dict[str, Any]:
        wanted = set(expand) if isinstance(expand, list) else {expand} if expand else set()
        shown: dict[str, Any] = json.loads(json.dumps(session))
        if "payment_intent" in wanted or "payment_intent.latest_charge" in wanted:
            payment = self.payments.get(session["payment_intent"] or "")
            if payment is not None:
                payment = dict(payment)
                if "payment_intent.latest_charge" in wanted:
                    payment["latest_charge"] = self.charges[payment["latest_charge"]]
                shown["payment_intent"] = payment
        if "shipping_cost.shipping_rate" in wanted and shown.get("shipping_cost"):
            rate = shown["shipping_cost"]["shipping_rate"]
            shown["shipping_cost"]["shipping_rate"] = self.rates[rate]
        return shown

    def _make_refund(self, sent: dict[str, Any], live: bool) -> httpx2.Response:
        if self.trouble and self.trouble[0] == "refuse":
            self.trouble.popleft()
            return _error(400, "invalid_request_error", "This account can't make refunds yet.")
        payment = self.payments.get(sent.get("payment_intent", ""))
        if payment is None or payment["livemode"] != live:
            return _error(
                404, "invalid_request_error", "No such payment_intent.", "resource_missing"
            )
        charge = self.charges[payment["latest_charge"]]
        if any(
            each["charge"] == charge["id"]
            and each["status"] in ("needs_response", "under_review", "lost")
            for each in self.disputes.values()
        ):
            return _error(
                400,
                "invalid_request_error",
                f"Charge {charge['id']} has been charged back; cannot issue a refund.",
                "charge_disputed",
            )
        left = charge["amount"] - charge["amount_refunded"]
        amount = int(sent.get("amount", left))
        if left < 1 or amount > left:
            return _error(
                400,
                "invalid_request_error",
                "Charge has already been refunded.",
                "charge_already_refunded",
            )
        made = self._refund(charge, amount, sent.get("metadata", {}), status=self._next_status())
        return httpx2.Response(200, json=made)

    def _answer_dispute(self, dispute_id: str, sent: dict[str, Any], live: bool) -> httpx2.Response:
        """`POST /v1/disputes/{id}`: the evidence kept, each field over what was
        there, and sent to the bank unless `submit` is false."""
        if self.trouble and self.trouble[0] == "refuse":
            self.trouble.popleft()
            return _error(400, "invalid_request_error", "This dispute can't be updated.")
        dispute = self.disputes.get(dispute_id)
        if dispute is None or dispute["livemode"] != live:
            return _error(
                404, "invalid_request_error", f"No such dispute: '{dispute_id}'", "resource_missing"
            )
        if dispute["status"] not in ("needs_response", "warning_needs_response"):
            return _error(400, "invalid_request_error", "This dispute is already closed.")
        dispute["evidence"].update(sent.get("evidence") or {})
        dispute["evidence_details"]["has_evidence"] = True
        if sent.get("submit", "true") != "false":
            dispute["evidence_details"]["submission_count"] += 1
            dispute["status"] = dispute["status"].replace("needs_response", "under_review")
        return httpx2.Response(200, json=dispute)

    def _next_status(self) -> str:
        """A new refund's status: pending or failed once a test asks with
        `pending_refund` or `failed_refund`."""
        asked = {"pending_refund": "pending", "failed_refund": "failed"}
        if self.trouble and self.trouble[0] in asked:
            return asked[self.trouble.popleft()]
        return "succeeded"

    def _refund(
        self,
        charge: dict[str, Any],
        amount: int,
        metadata: dict[str, Any],
        *,
        status: str = "succeeded",
    ) -> dict[str, Any]:
        refund = {
            "id": _id("re", charge["livemode"]),
            "object": "refund",
            "amount": amount,
            "currency": charge["currency"],
            "charge": charge["id"],
            "payment_intent": charge["payment_intent"],
            "status": status,
            "metadata": metadata,
            "created": _now(),
        }
        self.refunds[refund["id"]] = refund
        if status == "failed":
            return refund
        charge["amount_refunded"] += amount
        charge["refunded"] = charge["amount_refunded"] >= charge["amount"]
        return refund

    # --- what happens on Stripe's side --------------------------------------------------------

    def event(self, kind: str, data: dict[str, Any]) -> dict[str, Any]:
        """The event Stripe sends about `data`, at the kernel's clock."""
        return {
            "id": _id("evt", bool(data.get("livemode"))),
            "object": "event",
            "created": _now(),
            "livemode": bool(data.get("livemode")),
            "type": kind,
            "data": {"object": json.loads(json.dumps(data))},
        }

    def pay(
        self,
        session_id: str,
        *,
        email: str = "buyer@example.test",
        name: str = "Ada Buyer",
        country: str = "US",
        rate: int = 0,
    ) -> dict[str, Any]:
        """The buyer pays on Stripe's page: the session is complete and paid, with
        the address and the chosen rate. Answers `checkout.session.completed`."""
        session = self.sessions[session_id]
        if session["status"] != "open":
            raise ValueError(f"{session_id} is {session['status']}, not open.")
        if _now() >= session["expires_at"]:
            raise ValueError(f"{session_id} lapsed at {session['expires_at']}; Stripe expires it.")
        live = session["livemode"]
        address = {
            "line1": "1 Harbour Street",
            "line2": None,
            "city": "Boston",
            "state": "MA",
            "postal_code": "02110",
            "country": country,
        }
        shipping = 0
        if session["shipping_options"]:
            chosen = session["shipping_options"][rate]
            shipping = chosen["shipping_amount"]
            session["shipping_cost"] = {
                "amount_total": shipping,
                "shipping_rate": chosen["shipping_rate"],
            }
            session["collected_information"] = {
                "shipping_details": {"name": name, "address": address}
            }
        tax = (
            round(session["amount_subtotal"] * TAX_RATE)
            if session["automatic_tax"]["enabled"]
            else 0
        )
        total = session["amount_subtotal"] + shipping + tax
        payment_id, charge_id = _id("pi", live), _id("ch", live)
        self.charges[charge_id] = {
            "id": charge_id,
            "object": "charge",
            "amount": total,
            "amount_refunded": 0,
            "refunded": False,
            "currency": session["currency"],
            "payment_intent": payment_id,
            "livemode": live,
            "payment_method_details": {
                "type": "card",
                "card": {"brand": "visa", "last4": CARD_LAST4},
            },
        }
        self.payments[payment_id] = {
            "id": payment_id,
            "object": "payment_intent",
            "amount": total,
            "currency": session["currency"],
            "status": "succeeded",
            "latest_charge": charge_id,
            "livemode": live,
        }
        session.update(
            status="complete",
            payment_status="paid",
            payment_intent=payment_id,
            amount_total=total,
            total_details={"amount_discount": 0, "amount_shipping": shipping, "amount_tax": tax},
            customer_details={
                "email": session["customer_email"] or email,
                "name": name,
                "address": address,
            },
        )
        return self.event("checkout.session.completed", session)

    def expire(self, session_id: str) -> dict[str, Any]:
        """The session lapses unpaid. Answers `checkout.session.expired`."""
        session = self.sessions[session_id]
        if session["status"] != "open":
            raise ValueError(f"{session_id} is {session['status']}, not open.")
        session["status"] = "expired"
        return self.event("checkout.session.expired", session)

    def refund_in_dashboard(self, session_id: str, amount: int | None = None) -> dict[str, Any]:
        """Someone refunds the payment in Stripe's dashboard, all that's left or
        `amount` of it. Answers `charge.refunded`."""
        session = self.sessions[session_id]
        charge = self.charges[self.payments[session["payment_intent"]]["latest_charge"]]
        left = charge["amount"] - charge["amount_refunded"]
        if amount is not None and not 0 < amount <= left:
            raise ValueError(f"{amount} isn't between 1 and the {left} left to refund.")
        self._refund(charge, left if amount is None else amount, {}, status=self._next_status())
        return self.event("charge.refunded", charge)

    def settle_refund(self, refund_id: str, status: str) -> dict[str, Any]:
        """A refund reaches its end at Stripe, `succeeded` or `failed` (a pending one
        once the balance allows, or a card refund that fails later). A failed one's
        amount is the charge's again. Answers `refund.updated` or `refund.failed`."""
        refund = self.refunds[refund_id]
        if status == "failed" and refund["status"] != "failed":
            charge = self.charges[refund["charge"]]
            charge["amount_refunded"] -= refund["amount"]
            charge["refunded"] = charge["amount_refunded"] >= charge["amount"]
        refund["status"] = status
        kind = "refund.failed" if status == "failed" else "refund.updated"
        return self.event(kind, {**refund, "livemode": self.charges[refund["charge"]]["livemode"]})

    def dispute(
        self,
        session_id: str,
        *,
        reason: str = "fraudulent",
        amount: int | None = None,
        status: str = "needs_response",
    ) -> dict[str, Any]:
        """The buyer tells their bank they want the money back, all of it or
        `amount`: the bank takes it, or with a `warning_` status only asks.
        Answers `charge.dispute.created`."""
        session = self.sessions[session_id]
        payment = self.payments[session["payment_intent"]]
        live = session["livemode"]
        dispute = {
            "id": _id("du", live),
            "object": "dispute",
            "amount": payment["amount"] if amount is None else amount,
            "currency": session["currency"],
            "charge": payment["latest_charge"],
            "payment_intent": payment["id"],
            "reason": reason,
            "status": status,
            "evidence": {},
            "evidence_details": {
                "due_by": _now() + DISPUTE_SECONDS,
                "has_evidence": False,
                "past_due": False,
                "submission_count": 0,
            },
            "is_charge_refundable": status.startswith("warning_"),
            "created": _now(),
            "livemode": live,
            "metadata": {},
        }
        self.disputes[dispute["id"]] = dispute
        return self.event("charge.dispute.created", dispute)

    def move_dispute(self, dispute_id: str, status: str) -> dict[str, Any]:
        """The dispute goes on: answered in the dashboard (`under_review`), or the
        bank decides (`won`, `lost`, `warning_closed`). Answers the event Stripe
        sends, `charge.dispute.updated` or `.closed`."""
        dispute = self.disputes[dispute_id]
        dispute["status"] = status
        ended = status in ("won", "lost", "warning_closed", "prevented")
        return self.event(f"charge.dispute.{'closed' if ended else 'updated'}", dispute)

    def charge_of(self, session_id: str) -> dict[str, Any]:
        """The session's charge as it stands, for a `charge.refunded` a test sends again."""
        session = self.sessions[session_id]
        return self.charges[self.payments[session["payment_intent"]]["latest_charge"]]

    def signed(
        self, event: dict[str, Any], *, secret: str | None = None, age: int = 0
    ) -> tuple[bytes, str]:
        """The event's body and its `Stripe-Signature`, signed `age` seconds ago."""
        payload = json.dumps(event).encode()
        return payload, sign(payload, secret or self.webhook_secret, _now() - age)

    def made(self) -> list[dict[str, Any]]:
        """The sessions made since the test began, oldest first, with their lines."""
        return [{**session, "lines": self.lines[key]} for key, session in self.sessions.items()]

    # --- Stripe's hosted page, for the end-to-end tests -------------------------------------

    def page(self, session_id: str) -> str:
        """Stripe's page for the session: what's bought, the total, a rate to
        choose when it ships, the buyer's address, and Pay or go back. Closed or
        past its deadline, it says so and offers no Pay."""
        session = self.sessions.get(session_id)
        if session is None:
            return _page("Not found", "<p>This checkout isn't one Stripe made.</p>")
        if session["status"] != "open":
            return _page("Checkout", f"<p>This checkout is {html.escape(session['status'])}.</p>")
        if _now() >= session["expires_at"]:
            # Past its deadline Stripe takes no payment; the expiry notice is the test's to send.
            back = html.escape(session["cancel_url"] or "/")
            return _page(
                "Checkout", f'<p>This checkout has expired.</p><p><a href="{back}">Back</a></p>'
            )
        rows = "".join(
            f"<li>{html.escape(line['name'])} &times; {line['quantity']}: "
            f"{_money(line['amount'] * line['quantity'], session['currency'])}</li>"
            for line in self.lines[session_id]
        )
        rates = "".join(
            f'<label><input type="radio" name="rate" value="{index}"{" checked" if index == 0 else ""}> '
            f"{html.escape(self.rates[option['shipping_rate']]['display_name'])}, "
            f"{_money(option['shipping_amount'], session['currency'])}</label>"
            for index, option in enumerate(session["shipping_options"])
        )
        email = html.escape(session["customer_email"] or "")
        body = (
            f'<p class="sandbox">Test mode: a stand-in for Stripe\'s page</p>'
            f"<ul>{rows}</ul>"
            f"<p>Subtotal {_money(session['amount_subtotal'], session['currency'])}</p>"
            f'<form method="post" action="{html.escape(self.pay_page)}/{session_id}/pay">'
            f'<label>Email <input name="email" type="email" required value="{email}"></label>'
            '<label>Name on card <input name="name" required value="Ada Buyer"></label>'
            f"{'<fieldset><legend>Shipping</legend>' + rates + '</fieldset>' if rates else ''}"
            '<label>Card number <input name="card" value="4242 4242 4242 4242" inputmode="numeric"></label>'
            '<button type="submit">Pay</button>'
            "</form>"
            f'<p><a href="{html.escape(session["cancel_url"] or "/")}">Back</a></p>'
        )
        return _page("Pay", body)


def _money(amount: int, currency: str) -> str:
    return f"{amount / 100:.2f} {currency.upper()}"


def _page(title: str, body: str) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}: Stripe (test)</title></head>"
        f"<body><main><h1>{html.escape(title)}</h1>{body}</main></body></html>"
    )


def _list(data: list[dict[str, Any]], url: str) -> httpx2.Response:
    return httpx2.Response(
        200, json={"object": "list", "data": data, "has_more": False, "url": url}
    )


def _error(status: int, kind: str, message: str, code: str | None = None) -> httpx2.Response:
    error: dict[str, Any] = {"type": kind, "message": message}
    if code is not None:
        error["code"] = code
    return httpx2.Response(status, json={"error": error})
