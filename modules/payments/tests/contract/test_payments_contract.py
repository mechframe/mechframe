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

from harness.stripe_fake import LIMITED_KEY, REFUSED_KEY, TEST_KEY, WEBHOOK_SECRET

from .conftest import CHECK, CHECKOUTS, PAGE, SITE, STRIPE, WEBHOOK, Browser, unique

pytestmark = pytest.mark.db

SETTINGS = "/api/kernel/admin/settings/payments"
NOTICES = ["checkout.session.completed", "checkout.session.expired", "charge.refunded"]
RATES = [
    {"label": "Standard", "amount": 500, "min_days": 3, "max_days": 7},
    {"label": "Express", "amount": 1500, "min_days": 1, "max_days": 2},
]


def _heard(heard: list[dict[str, Any]], event: str, checkout_id: str) -> list[dict[str, Any]]:
    return [each for each in heard if each["event"] == event and each["checkout_id"] == checkout_id]


async def _checkouts(db: AsyncSession, purpose: str) -> int:
    found = await db.scalar(
        text("SELECT count(*) FROM payments_checkout WHERE purpose = :purpose"),
        {"purpose": purpose},
    )
    return int(found or 0)


# --- who may ---------------------------------------------------------------------------------


async def test_only_the_owner_reaches_payments(browser: Browser) -> None:
    for method, path in (("GET", PAGE), ("PUT", STRIPE), ("DELETE", STRIPE), ("POST", CHECK)):
        anonymous = await browser.http.request(method, path, json={} if method == "PUT" else None)
        assert anonymous.status_code == 401, (method, path, anonymous.text)
    admin = browser.stranger()
    await admin.as_new("member", "admin")
    for method, path in (("GET", PAGE), ("PUT", STRIPE), ("DELETE", STRIPE), ("POST", CHECK)):
        refused = await admin.http.request(
            method,
            path,
            json=(
                {"secret_key": TEST_KEY, "webhook_secret": WEBHOOK_SECRET}
                if method == "PUT"
                else None
            ),
        )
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


async def test_not_connected_refuses_a_checkout(browser: Browser, db: AsyncSession) -> None:
    await browser.as_new("owner")
    assert (await browser.http.delete(STRIPE)).status_code == 204
    order = unique("order")
    refused = await browser.start_raw(order=order)
    assert refused.status_code == 503, refused.text
    assert refused.json()["code"] == "payments.not_connected"
    assert (await browser.made())["sessions"] == []
    assert await _checkouts(db, f"probe-buyer.order:{order}") == 0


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


async def test_a_stripe_refusal_keeps_no_checkout(browser: Browser, db: AsyncSession) -> None:
    await browser.ready()
    for trouble in (["refuse"], ["down", "down", "down"]):
        await browser.stripe(trouble=trouble)
        order = unique("order")
        refused = await browser.start_raw(order=order)
        assert refused.status_code == 502, refused.text
        assert refused.json()["code"] == "payments.stripe_failed"
        assert await _checkouts(db, f"probe-buyer.order:{order}") == 0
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
        {"age": 301},
        {"age": -301},
        {"signature": "t=1,v1=" + "0" * 64},
        {"signature": ""},
    ):
        refused = await browser.send(event, **how)
        assert refused["status"] == 400, (how, refused)
        assert refused["answer"]["code"] == "payments.bad_signature"
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "open"
    assert _heard(await browser.heard(), "payments.checkout.completed", made["id"]) == []
    # Nothing was kept: the same event, signed in Stripe's window, is new.
    taken = await browser.send(event, age=299)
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
    await browser.stripe(endpoint={"url": f"{SITE}{WEBHOOK}", "events": NOTICES[:2]})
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


async def test_old_notices_are_pruned_but_the_newest_kept(browser: Browser) -> None:
    await browser.ready()
    older, newer = await browser.start(), await browser.start()
    first = await browser.pay(older["id"])
    second = await browser.pay(newer["id"])
    await browser.advance(31 * 24 * 3600)
    await browser.run_job("payments.prune_events")
    # The older notice's id was forgotten, so it's new again; the newest is kept for the page.
    assert (await browser.send(first["event"]))["answer"] == {"outcome": "handled"}
    assert (await browser.send(second["event"]))["answer"] == {"outcome": "repeat"}
