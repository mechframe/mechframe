"""Payments over HTTP only (`dev plans/contracts/marketplace.md` §2 A, §7): who
may reach the page and the keys, a key Stripe refuses, the generic Settings
route refusing the keys, a notice's signature and window, each notice handled
once, a refund from the site and from Stripe's dashboard, closed and not
connected, opening, the currency, the notices' check, the Dashboard, and the
notices' upkeep. Nothing here imports payments: Stripe is the harness's fake,
the seller the harness's `probe-buyer`."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from harness.stripe_fake import (
    LIMITED_KEY,
    LIVE_KEY,
    NO_REFUNDS_KEY,
    REFUSED_KEY,
    TEST_KEY,
    WEBHOOK_SECRET,
)
from kernel import clock, copies

from .conftest import CHECK, CHECKOUTS, MONEY, PAGE, SITE, STRIPE, WEBHOOK, Browser, unique

pytestmark = pytest.mark.db

SETTINGS = "/api/kernel/admin/settings/payments"
NOTICES = [
    "checkout.session.completed",
    "checkout.session.expired",
    "charge.refunded",
    "refund.updated",
    "refund.failed",
    "charge.dispute.created",
    "charge.dispute.updated",
    "charge.dispute.closed",
]
RATES = [
    {"label": "Standard", "amount": 500, "min_days": 3, "max_days": 7},
    {"label": "Express", "amount": 1500, "min_days": 1, "max_days": 2},
]


def _heard(heard: list[dict[str, Any]], event: str, checkout_id: str) -> list[dict[str, Any]]:
    return [each for each in heard if each["event"] == event and each["checkout_id"] == checkout_id]


# --- who may ---------------------------------------------------------------------------------


async def test_only_the_owner_reaches_payments(browser: Browser) -> None:
    # Every admin route, each with a body that passes validation, so a refusal is
    # who's asking, never what's sent (the v1.0 gate's evidence).
    calls: tuple[tuple[str, str, dict[str, Any] | None], ...] = (
        ("GET", PAGE, None),
        ("PUT", STRIPE, {"secret_key": TEST_KEY, "webhook_secret": WEBHOOK_SECRET}),
        ("DELETE", STRIPE, None),
        ("POST", CHECK, None),
        ("PUT", MONEY, {"version": 1, "changes": {"open": False}}),
    )
    for method, path, body in calls:
        anonymous = await browser.http.request(method, path, json=body)
        assert anonymous.status_code == 401, (method, path, anonymous.text)
    admin = browser.stranger()
    await admin.as_new("member", "admin")
    for method, path, body in calls:
        refused = await admin.http.request(method, path, json=body)
        assert refused.status_code == 403, (method, path, refused.text)
    await browser.as_new("owner")
    assert (await browser.http.get(PAGE)).status_code == 200


async def test_the_keys_need_a_recent_sign_in(browser: Browser) -> None:
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    await browser.advance(11 * 60)
    stale = await browser.connect()
    assert stale.status_code == 403, stale.text
    assert stale.json()["code"] == "auth.step_up_required"
    assert (await browser.http.delete(STRIPE)).json()["code"] == "auth.step_up_required"
    assert (await browser.page())["connected"] is False


async def test_a_test_copy_of_the_site_takes_a_test_key_alone(browser: Browser) -> None:
    """Decision 0168: nobody's card is charged from a copy."""
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    with copies.pretend("studio.test", clock.now()):
        refused = await browser.connect(LIVE_KEY)
        assert refused.status_code == 422, refused.text
        assert "test copy" in refused.json()["errors"]["secret_key"][0]
        assert (await browser.page())["connected"] is False
        assert (await browser.connect()).status_code == 200


async def test_a_key_stripe_refuses_is_not_kept(browser: Browser) -> None:
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    for key in (REFUSED_KEY, LIMITED_KEY):
        refused = await browser.connect(key)
        assert refused.status_code == 422, refused.text
        assert refused.json()["code"] == "payments.key_refused"
    shaped = await browser.connect("pk_test_" + "notASecretKey0001", "not-a-signing-secret")
    assert shaped.status_code == 422, shaped.text
    assert set(shaped.json()["errors"]) == {"secret_key", "webhook_secret"}
    page = await browser.page()
    assert page["connected"] is False
    assert page["steps"][0] == {"key": "connect", "done": False}


async def test_a_key_that_cant_refund_is_not_kept_and_says_so(browser: Browser) -> None:
    """PY15: it would sell, and the first refund would fail."""
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    refused = await browser.connect(NO_REFUNDS_KEY)
    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "payments.key_refused"
    assert "can't make refunds" in refused.json()["detail"]
    assert "Charges and refunds" in refused.json()["detail"]
    assert NO_REFUNDS_KEY not in refused.text
    assert (await browser.page())["connected"] is False

    # Replacing a good key with one leaves the good one as it was.
    assert (await browser.connect()).status_code == 200
    assert (await browser.connect(NO_REFUNDS_KEY)).status_code == 422
    page = await browser.page()
    assert page["connected"] is True
    assert page["key_hint"] == TEST_KEY[-4:]
    assert (await browser.made())["refunds"] == []


async def test_a_key_whose_refund_check_is_unclear_is_not_kept(browser: Browser) -> None:
    """Stripe refused the check for a reason of its own: its words, and no key kept."""
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    await browser.stripe(trouble=["refuse"])
    unclear = await browser.connect()
    assert unclear.status_code == 502, unclear.text
    assert unclear.json()["code"] == "payments.stripe_failed"
    assert "can't make refunds yet" in unclear.json()["detail"]
    assert (await browser.page())["connected"] is False
    assert (await browser.connect()).status_code == 200


async def test_connecting_keeps_the_keys_and_never_shows_them(browser: Browser) -> None:
    await browser.as_new("owner")
    connected = await browser.connect()
    assert connected.status_code == 200, connected.text
    page = connected.json()
    assert page["connected"] is True
    assert page["mode"] == "test"
    assert page["key_hint"] == TEST_KEY[-4:]
    assert page["webhook_url"] == f"{SITE}{WEBHOOK}"
    assert page["events"] == NOTICES
    for answer in (connected, await browser.http.get(PAGE), await browser.http.get(SETTINGS)):
        assert TEST_KEY not in answer.text
        assert WEBHOOK_SECRET not in answer.text


async def test_the_settings_route_refuses_the_keys_and_the_money(browser: Browser) -> None:
    """The generic Settings route can't swap where the payouts go, or open the
    Marketplace past its steps: payments' fields are saved on its own page."""
    await browser.ready()
    admin = browser.stranger()
    await admin.as_new("member", "admin")
    for sender in (browser, admin):
        form = await sender.http.get(SETTINGS)
        assert form.status_code == 200, form.text
        for changes in (
            {"stripe_secret_key": "sk_test_" + "someoneElsesKey00001"},
            {"stripe_webhook_secret": ""},
            {"open": True},
            {"currency": "eur"},
        ):
            refused = await sender.http.put(
                SETTINGS, json={"version": form.json()["version"], "changes": changes}
            )
            assert refused.status_code == 422, (changes, refused.text)
            assert set(refused.json()["errors"]) == set(changes)
    page = await browser.page()
    assert page["key_hint"] == TEST_KEY[-4:]
    assert page["open"] is False


# --- starting ---------------------------------------------------------------------------------


async def test_not_connected_refuses_a_checkout(browser: Browser) -> None:
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    refused = await browser.start_raw(order=unique("order"))
    assert refused.status_code == 503, refused.text
    assert refused.json()["code"] == "payments.not_connected"
    # A checkout is kept only with the session Stripe made for it: none here.
    assert (await browser.made())["sessions"] == []


async def test_closed_refuses_all_but_the_owners_test_order(browser: Browser) -> None:
    await browser.ready()
    for who in ((), ("member", "admin")):
        other = browser.stranger()
        if who:
            await other.as_new(*who)
        refused = await other.start_raw()
        assert refused.status_code == 503, (who, refused.text)
        assert refused.json()["code"] == "payments.closed"
    assert (await browser.made())["sessions"] == []
    made = await browser.start()
    assert made["url"].startswith(f"{SITE}/api/_test/stripe/checkout/cs_test_")


async def test_a_checkout_is_made_from_the_sellers_lines(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start(
        lines=[
            {"name": "Night Drive (CD)", "amount": 1500, "quantity": 2},
            {"name": "Poster", "amount": 2000},
        ],
        email="buyer@example.test",
        countries=["US", "CA"],
        rates=RATES,
    )
    session = await browser.session_of(made["id"])
    assert session["lines"] == [
        {"name": "Night Drive (CD)", "amount": 1500, "quantity": 2},
        {"name": "Poster", "amount": 2000, "quantity": 1},
    ]
    assert session["amount_subtotal"] == 5000
    assert session["currency"] == "usd"
    assert session["payment_method_types"] == ["card"]
    assert session["customer_email"] == "buyer@example.test"
    assert session["success_url"] == f"{SITE}/probe/paid"
    assert session["cancel_url"] == f"{SITE}/probe/cart"
    assert session["metadata"] == {"checkout_id": made["id"], "purpose": made["purpose"]}
    assert session["shipping_address_collection"] == {"allowed_countries": ["US", "CA"]}
    assert len(session["shipping_options"]) == 2
    assert 30 * 60 <= session["expires_at"] - session["created"] <= 32 * 60
    shown = await browser.shown(made["id"])
    assert shown["checkout"]["status"] == "open"
    assert shown["checkout"]["purpose"] == made["purpose"]
    assert shown["buyer"] is None


async def test_a_stripe_refusal_keeps_no_checkout(browser: Browser) -> None:
    await browser.ready()
    for trouble in (["refuse"], ["down", "down", "down"]):
        await browser.stripe(trouble=trouble)
        refused = await browser.start_raw(order=unique("order"))
        assert refused.status_code == 502, refused.text
        assert refused.json()["code"] == "payments.stripe_failed"
        # A checkout is kept only with the session Stripe made for it: none here.
        assert (await browser.made())["sessions"] == []
    # Stripe's own retries ride out one bad answer.
    await browser.stripe(trouble=["down"])
    assert (await browser.start_raw()).status_code == 201


# --- notices ----------------------------------------------------------------------------------


async def test_a_paid_checkout_is_kept_and_heard_once(browser: Browser) -> None:
    await browser.ready(open_=True)
    buyer = browser.stranger()
    made = await buyer.start(email="buyer@example.test", countries=["US"], rates=RATES)
    paid = await browser.pay(made["id"], name="Ada Buyer", rate=1)
    assert paid["status"] == 200, paid
    assert paid["answer"] == {"outcome": "handled"}
    shown = await browser.shown(made["id"])
    checkout = shown["checkout"]
    assert checkout["status"] == "paid"
    assert (checkout["subtotal"], checkout["shipping"], checkout["tax"]) == (3000, 1500, 0)
    assert checkout["total"] == 4500
    assert checkout["live"] is False
    assert checkout["paid_at"] is not None
    assert shown["buyer"] == {
        "email": "buyer@example.test",
        "name": "Ada Buyer",
        "address": {
            "line1": "1 Harbour Street",
            "line2": None,
            "city": "Boston",
            "state": "MA",
            "postal_code": "02110",
            "country": "US",
        },
        "rate_label": "Express",
        "card_last4": "4242",
    }
    again = await browser.send(paid["event"])
    assert again["status"] == 200
    assert again["answer"] == {"outcome": "repeat"}
    heard = await browser.heard()
    assert _heard(heard, "payments.checkout.completed", made["id"]) == [
        {
            "event": "payments.checkout.completed",
            "checkout_id": made["id"],
            "purpose": made["purpose"],
        }
    ]


def _completed(session: dict[str, Any], event_id: str) -> dict[str, Any]:
    """Stripe's notice that `session` was paid, by hand: never delivered by the fake."""
    return {
        "id": event_id,
        "object": "event",
        "livemode": False,
        "type": "checkout.session.completed",
        "data": {
            "object": {
                **session,
                "status": "complete",
                "payment_status": "paid",
                "payment_intent": "pi_test_" + event_id[-12:],
                "amount_total": session["amount_subtotal"],
            }
        },
    }


async def test_a_bad_or_stale_signature_is_refused_and_changes_nothing(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    event = _completed(await browser.session_of(made["id"]), "evt_test_" + unique("sig")[-12:])
    for how in (
        {"secret": "whsec_" + "notThisSitesSigningSecret01"},
        # Stripe's window is 300 s. 301 catches a wider window: a second boundary
        # between signing and checking only adds to its gap. The future side stays
        # at -330: signed and checked in whole seconds, -301 could read as 300.
        {"age": 301},
        {"age": 330},
        {"age": -330},
        {"signature": "t=1,v1=" + "0" * 64},
        {"signature": ""},
    ):
        refused = await browser.send(event, **how)
        assert refused["status"] == 400, (how, refused)
        assert refused["answer"]["code"] == "payments.bad_signature"
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "open"
    assert _heard(await browser.heard(), "payments.checkout.completed", made["id"]) == []
    # Nothing was kept: the same event, signed in Stripe's window, is new.
    taken = await browser.send(event, age=290)
    assert taken["answer"] == {"outcome": "handled"}
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "paid"


async def test_a_notice_that_isnt_stripes_shape_is_refused(browser: Browser) -> None:
    await browser.ready()
    refused = await browser.send({"id": "evt_test_" + unique("shape")[-12:], "type": "x"})
    assert refused["status"] == 400, refused
    assert refused["answer"]["code"] == "payments.bad_event"
    ignored = await browser.send(
        {
            "id": "evt_test_" + unique("other")[-12:],
            "type": "customer.created",
            "livemode": False,
            "data": {"object": {"id": "cus_test_1"}},
        }
    )
    assert ignored["answer"] == {"outcome": "ignored"}


async def test_stripes_page_past_the_deadline_takes_no_payment(browser: Browser) -> None:
    """Past `expires_at` Stripe's page offers no Pay and a late form pays nothing
    (CodeRabbit on #211). The expiry notice stays the test's to send
    (`test_an_expired_checkout_is_heard_once`): one sent here, at the moved
    clock, would be the newest notice the pruning test meets."""
    await browser.ready()
    made = await browser.start()
    page = made["url"].removeprefix(SITE)
    await browser.advance(32 * 60)
    shown = await browser.http.get(page)
    assert shown.status_code == 200
    assert "has expired" in shown.text
    assert "<form" not in shown.text
    late = await browser.http.post(
        f"{page}/pay", data={"email": "late@example.test", "name": "Late"}
    )
    assert late.status_code == 409
    assert "has expired" in late.text
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "open"
    assert len((await browser.made())["sessions"]) == 1


async def test_an_expired_checkout_is_heard_once(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    expired = await browser.expire(made["id"])
    assert expired["answer"] == {"outcome": "handled"}
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "expired"
    assert (await browser.send(expired["event"]))["answer"] == {"outcome": "repeat"}
    heard = await browser.heard()
    assert len(_heard(heard, "payments.checkout.expired", made["id"])) == 1


# --- refunds ----------------------------------------------------------------------------------


async def test_a_refund_in_stripes_dashboard_is_heard_once(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    refunded = await browser.refund_in_dashboard(made["id"])
    assert refunded["answer"] == {"outcome": "handled"}
    # Stripe sends a charge's notice again, under a new id, with each later change.
    again = await browser.send({**refunded["event"], "id": "evt_test_" + unique("again")[-12:]})
    assert again["answer"] == {"outcome": "handled"}
    heard = _heard(await browser.heard(), "payments.refund.issued", made["id"])
    assert len(heard) == 1
    assert heard[0]["amount"] == 3000
    assert heard[0]["full"] is True
    assert heard[0]["purpose"] == made["purpose"]


async def test_a_refund_from_the_site_then_stripes_notice_is_heard_once(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    first = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "succeeded"
    assert first.json()["amount"] == 3000
    notice = await browser.refunded(made["id"])
    assert notice["answer"] == {"outcome": "handled"}
    second = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert second.json() == first.json()
    assert len((await browser.made())["refunds"]) == 1
    assert len(_heard(await browser.heard(), "payments.refund.issued", made["id"])) == 1


async def test_a_part_refunded_in_stripe_isnt_taken_for_the_whole(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    part = await browser.refund_in_dashboard(made["id"], amount=1000)
    assert part["answer"] == {"outcome": "handled"}
    [issued] = _heard(await browser.heard(), "payments.refund.issued", made["id"])
    assert (issued["amount"], issued["full"]) == (1000, False)
    rest = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert rest.status_code == 200, rest.text
    assert (rest.json()["amount"], rest.json()["status"]) == (2000, "succeeded")
    assert [each["amount"] for each in (await browser.made())["refunds"]] == [1000, 2000]
    heard = _heard(await browser.heard(), "payments.refund.issued", made["id"])
    assert [(each["amount"], each["full"]) for each in heard] == [(1000, False), (2000, True)]
    # All of it is back now: asked again, the refund that finished it answers.
    again = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert again.json()["id"] == rest.json()["id"]
    assert len((await browser.made())["refunds"]) == 2


async def test_a_refund_heard_before_its_payment_completes_the_checkout_first(
    browser: Browser,
) -> None:
    # Stripe doesn't promise its notices' order: the refund's can come first.
    await browser.ready()
    made = await browser.start()
    paid = await browser.pay(made["id"], quiet=True)
    assert paid["answer"] is None
    refunded = await browser.refund_in_dashboard(made["id"])
    assert refunded["answer"] == {"outcome": "handled"}
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "paid"
    late = await browser.send(paid["event"])
    assert late["answer"] == {"outcome": "handled"}
    heard = [one for one in await browser.heard() if one["checkout_id"] == made["id"]]
    assert [one["event"] for one in heard] == [
        "payments.checkout.completed",
        "payments.refund.issued",
    ]
    assert heard[1]["full"] is True


async def test_a_refund_of_a_payment_this_site_didnt_take_changes_nothing(
    browser: Browser,
) -> None:
    await browser.ready()
    elsewhere = await browser.send(
        {
            "id": "evt_test_" + unique("else")[-12:],
            "object": "event",
            "type": "charge.refunded",
            "livemode": False,
            "data": {
                "object": {
                    "id": "ch_test_elsewhere",
                    "object": "charge",
                    "payment_intent": "pi_test_elsewhere",
                    "amount": 500,
                    "amount_refunded": 500,
                }
            },
        }
    )
    assert elsewhere["answer"] == {"outcome": "handled"}


async def test_a_pending_refund_is_heard_once_it_succeeds(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    await browser.stripe(trouble=["pending_refund"])
    first = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert first.json()["status"] == "pending"
    assert (await browser.refunded(made["id"]))["answer"] == {"outcome": "handled"}
    assert _heard(await browser.heard(), "payments.refund.issued", made["id"]) == []
    [stripes] = (await browser.made())["refunds"]
    settled = await browser.settle_refund(stripes["id"], "succeeded")
    assert settled["answer"] == {"outcome": "handled"}
    again = await browser.send({**settled["event"], "id": "evt_test_" + unique("again")[-12:]})
    assert again["answer"] == {"outcome": "handled"}
    issued = _heard(await browser.heard(), "payments.refund.issued", made["id"])
    assert len(issued) == 1
    assert issued[0]["full"] is True
    now = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert now.json() == {**first.json(), "status": "succeeded"}


async def test_a_failed_refund_is_kept_failed_and_may_be_tried_again(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    await browser.stripe(trouble=["pending_refund"])
    first = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    [stripes] = (await browser.made())["refunds"]
    failed = await browser.settle_refund(stripes["id"], "failed")
    assert failed["answer"] == {"outcome": "handled"}
    assert failed["event"]["type"] == "refund.failed"
    assert _heard(await browser.heard(), "payments.refund.issued", made["id"]) == []
    assert "payments.refund_failed" in await browser.attention()
    second = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert second.status_code == 200, second.text
    assert second.json()["id"] != first.json()["id"]
    assert second.json()["status"] == "succeeded"
    assert len(_heard(await browser.heard(), "payments.refund.issued", made["id"])) == 1


async def test_a_dashboard_refund_first_heard_failed_is_kept_failed(browser: Browser) -> None:
    # Made in Stripe's dashboard, pending, then failed: the site first keeps it on
    # `refund.failed` (CodeRabbit on #211), and the Dashboard asks for the owner.
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    await browser.stripe(trouble=["pending_refund"])
    pending = await browser.refund_in_dashboard(made["id"])
    assert pending["answer"] == {"outcome": "handled"}
    assert "payments.refund_failed" not in await browser.attention()
    [stripes] = (await browser.made())["refunds"]
    failed = await browser.settle_refund(stripes["id"], "failed")
    assert failed["answer"] == {"outcome": "handled"}
    assert _heard(await browser.heard(), "payments.refund.issued", made["id"]) == []
    assert "payments.refund_failed" in await browser.attention()
    # Asked from the site, the payment is refunded anew under a key of its own.
    again = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert again.status_code == 200, again.text
    assert again.json()["id"] != stripes["id"]
    assert again.json()["status"] == "succeeded"


async def test_a_refund_that_fails_after_it_succeeded_asks_for_the_owner(
    browser: Browser,
) -> None:
    # A card refund can show succeeded, then fail minutes later: the money is back in the
    # owner's balance and the buyer must be refunded another way.
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    first = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert first.json()["status"] == "succeeded"
    [stripes] = (await browser.made())["refunds"]
    failed = await browser.settle_refund(stripes["id"], "failed")
    assert failed["answer"] == {"outcome": "handled"}
    # A late `refund.updated` from before the failure changes nothing.
    stale = {**failed["event"], "id": "evt_test_" + unique("late")[-12:], "type": "refund.updated"}
    stale["data"]["object"]["status"] = "succeeded"
    assert (await browser.send(stale))["answer"] == {"outcome": "handled"}
    assert len(_heard(await browser.heard(), "payments.refund.issued", made["id"])) == 1
    assert "payments.refund_failed" in await browser.attention()


async def test_only_a_paid_checkout_is_refunded_and_only_by_the_owner(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    unpaid = await browser.http.post(f"{CHECKOUTS}/{made['id']}/refund")
    assert unpaid.status_code == 409, unpaid.text
    assert unpaid.json()["code"] == "payments.not_paid"
    await browser.pay(made["id"])
    admin = browser.stranger()
    await admin.as_new("member", "admin")
    assert (await admin.http.post(f"{CHECKOUTS}/{made['id']}/refund")).status_code == 403
    assert (await browser.made())["refunds"] == []


# --- the money settings and opening ----------------------------------------------------------


async def test_opening_needs_the_steps(browser: Browser) -> None:
    await browser.ready()
    assert (await browser.money(seller_address="")).status_code == 200
    refused = await browser.money(open=True)
    assert refused.status_code == 409, refused.text
    assert refused.json()["code"] == "payments.not_ready"
    assert "details" in refused.json()["errors"]["open"][0]
    made = await browser.start()
    await browser.pay(made["id"])
    opened = await browser.money(open=True, seller_address="1 Harbour St, Boston")
    assert opened.status_code == 200, opened.text
    steps = opened.json()["steps"]
    assert [step["key"] for step in steps] == [
        "connect",
        "test_order",
        "notices",
        "details",
        "open",
    ]
    assert all(step["done"] for step in steps)
    assert (await browser.stranger().start_raw()).status_code == 201
    closed = await browser.money(open=False)
    assert closed.json()["open"] is False
    assert (await browser.stranger().start_raw()).status_code == 503


async def test_a_test_order_doesnt_count_once_the_key_is_live(browser: Browser) -> None:
    """The owner's call, 2026-12-27: the step's tick follows the key in use, as the
    notices' does, so no shop opens on a live key with no real payment proven."""

    async def done() -> dict[str, bool]:
        return {step["key"]: step["done"] for step in (await browser.page())["steps"]}

    await browser.ready()
    tried = await browser.start()
    await browser.pay(tried["id"])
    assert (await done())["test_order"] is True

    assert (await browser.connect(LIVE_KEY)).status_code == 200
    assert (await browser.page())["mode"] == "live"
    assert (await done())["test_order"] is False
    refused = await browser.money(open=True)
    assert refused.status_code == 409, refused.text
    assert "test_order" in refused.json()["errors"]["open"][0]

    real = await browser.start()
    await browser.pay(real["id"])
    assert (await done())["test_order"] is True
    # The owner refunds it after: a payment that was taken stays proven.
    back = await browser.http.post(f"{CHECKOUTS}/{real['id']}/refund")
    assert back.status_code == 200, back.text
    assert (await done())["test_order"] is True
    opened = await browser.money(open=True)
    assert opened.status_code == 200, opened.text
    assert (await browser.money(open=False)).status_code == 200

    # No key in use, nothing proven for it; the test key again, its own order counts.
    assert (await browser.http.delete(STRIPE)).status_code == 204
    assert (await done())["test_order"] is False
    assert (await browser.connect()).status_code == 200
    assert (await done())["test_order"] is True


async def test_the_currency_is_fixed_once_a_checkout_exists(browser: Browser) -> None:
    await browser.ready()
    await browser.start()
    refused = await browser.money(currency="eur")
    assert refused.status_code == 409, refused.text
    assert refused.json()["code"] == "payments.currency_fixed"
    page = await browser.page()
    assert page["currency"] == "usd"
    assert page["currency_fixed"] is True


async def test_the_money_settings_refuse_the_keys_and_bad_values(browser: Browser) -> None:
    await browser.ready()
    keys = await browser.money(stripe_secret_key="sk_test_" + "someoneElsesKey00001")
    assert keys.status_code == 422, keys.text
    assert set(keys.json()["errors"]) == {"stripe_secret_key"}
    url = await browser.money(policies_url="javascript:alert(1)")
    assert url.status_code == 422, url.text
    saved = await browser.money(policies_url="/policies", collect_tax=True)
    assert saved.status_code == 200, saved.text
    made = await browser.start()
    session = await browser.session_of(made["id"])
    assert session["automatic_tax"] == {"enabled": True}
    assert f"{SITE}/policies" in session["custom_text"]["submit"]["message"]
    assert (await browser.money(collect_tax=False)).status_code == 200


# --- the notices' check, the Dashboard and upkeep --------------------------------------------


async def test_the_check_finds_the_endpoint_at_this_sites_address(browser: Browser) -> None:
    await browser.ready()
    nothing = (await browser.http.post(CHECK)).json()
    assert nothing["ok"] is False
    assert nothing["missing"] == NOTICES
    assert nothing["webhook_url"] == f"{SITE}{WEBHOOK}"
    sent = [one for one in NOTICES if one != "charge.refunded"]
    await browser.stripe(endpoint={"url": f"{SITE}{WEBHOOK}", "events": sent})
    short = (await browser.http.post(CHECK)).json()
    assert short["ok"] is False
    assert short["missing"] == ["charge.refunded"]
    assert (
        await browser.http.post("/api/_test/reset")
    ).status_code == 204  # Stripe's endpoints, gone
    await browser.stripe(
        endpoint={"url": f"{SITE}{WEBHOOK}", "events": NOTICES, "status": "disabled"}
    )
    await browser.stripe(endpoint={"url": "https://elsewhere.test/hook", "events": ["*"]})
    off = (await browser.http.post(CHECK)).json()
    assert off["ok"] is False
    assert "switched off" in off["problem"]
    await browser.stripe(endpoint={"url": f"{SITE}{WEBHOOK}", "events": ["*"]})
    good = (await browser.http.post(CHECK)).json()
    assert good == {"ok": True, "webhook_url": f"{SITE}{WEBHOOK}", "problem": None, "missing": []}


async def test_the_dashboard_asks_to_connect_and_warns_of_lapsed_checkouts(
    browser: Browser,
) -> None:
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    setup = (await browser.http.get("/api/kernel/admin/setup")).json()["items"]
    step = next(one for one in setup if one["key"] == "payments.connect")
    assert step["done"] is False
    await browser.ready()
    setup = (await browser.http.get("/api/kernel/admin/setup")).json()["items"]
    assert next(one for one in setup if one["key"] == "payments.connect")["done"] is True
    await browser.start()
    await browser.advance((31 + 61) * 60)
    items = (await browser.http.get("/api/kernel/admin/attention")).json()["items"]
    item = next(one for one in items if one["key"] == "payments.notices")
    assert item["action"]["to"] == "/admin/payments"
    admin = browser.stranger()
    await admin.as_new("member", "admin")
    seen = (await admin.http.get("/api/kernel/admin/attention")).json()["items"]
    assert all(one["key"] != "payments.notices" for one in seen)


async def test_disconnecting_stops_checkouts_and_notices(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    session = await browser.session_of(made["id"])
    assert (await browser.http.delete(STRIPE)).status_code == 204
    assert (await browser.page())["connected"] is False
    refused = await browser.start_raw()
    assert refused.json()["code"] == "payments.not_connected"
    notice = await browser.send(_completed(session, "evt_test_" + unique("gone")[-12:]))
    assert notice["status"] == 400
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "open"


async def test_old_notices_are_pruned_but_the_newest_kept(
    browser: Browser, db: AsyncSession
) -> None:
    # The database is every suite's, and a test that moved the clock on leaves a newer notice.
    await db.execute(text("DELETE FROM payments_event"))
    await db.commit()
    await browser.ready()
    older, newer = await browser.start(), await browser.start()
    first = await browser.pay(older["id"])
    second = await browser.pay(newer["id"])
    await browser.advance(31 * 24 * 3600)
    await browser.run_job("payments.prune_events")
    # The older notice's id was forgotten, so it's new again; the newest is kept for the page.
    assert (await browser.send(first["event"]))["answer"] == {"outcome": "handled"}
    assert (await browser.send(second["event"]))["answer"] == {"outcome": "repeat"}
