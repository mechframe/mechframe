"""payments' calls to Stripe against the harness's fake, with no database
(`dev plans/contracts/marketplace.md` §2 A, §7): a notice's signature and
Stripe's window, what each refusal becomes (never Stripe's words about a key),
Stripe's retries, and the fake's own reading of Stripe's form encoding."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from payments import stripe_api

from harness.stripe_fake import (
    LIMITED_KEY,
    LIVE_KEY,
    NO_REFUNDS_KEY,
    REFUSED_KEY,
    TEST_KEY,
    FakeStripe,
    _nest,
    sign,
)
from kernel import clock

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
SECRET = "whsec_" + "signingSecretForTheUnitTests01"
BODY = b'{"id": "evt_test_1", "type": "checkout.session.completed"}'


@pytest.fixture
def fake() -> Iterator[FakeStripe]:
    found = FakeStripe()
    before = stripe_api.use_transport(found.transport)
    yield found
    stripe_api.use_transport(before)


def _at(seconds: int) -> int:
    return int(NOW.timestamp()) + seconds


# --- a notice's signature -------------------------------------------------------------------


def test_a_notice_signed_with_the_secret_in_the_window_is_taken() -> None:
    for age in (0, 299, 300, -300):
        header = sign(BODY, SECRET, _at(-age))
        assert stripe_api.verified(BODY, header, SECRET, now=NOW, tolerance=300), age


def test_a_notice_outside_the_window_or_signed_otherwise_is_refused() -> None:
    assert not stripe_api.verified(
        BODY, sign(BODY, SECRET, _at(-301)), SECRET, now=NOW, tolerance=300
    )
    assert not stripe_api.verified(
        BODY, sign(BODY, SECRET, _at(301)), SECRET, now=NOW, tolerance=300
    )
    other = "whsec_" + "anotherSitesSigningSecret01"
    assert not stripe_api.verified(BODY, sign(BODY, other, _at(0)), SECRET, now=NOW, tolerance=300)
    changed = BODY.replace(b"evt_test_1", b"evt_test_2")
    assert not stripe_api.verified(
        changed, sign(BODY, SECRET, _at(0)), SECRET, now=NOW, tolerance=300
    )


def test_a_header_that_isnt_stripes_is_refused() -> None:
    good = sign(BODY, SECRET, _at(0))
    stamp, signature = good.split(",")
    for header in (
        None,
        "",
        signature,  # no time
        stamp,  # no signature
        f"t=abc,{signature}",
        f"{stamp},v0={signature.removeprefix('v1=')}",
        good + "," + "x" * 2_000,
        f"t={'9' * 400},{signature}",  # a time too large for a float
        f"t={chr(0xB2)},{signature}",  # a digit int() can't read
        f"t={chr(0xFF11)}{chr(0xFF12)},{signature}",  # digits, but not ASCII ones
        f"{stamp},v1={chr(0xE9) * 64}",  # a signature compare_digest can't take
        f"{stamp},v1={signature.removeprefix('v1=').upper()}",
    ):
        assert not stripe_api.verified(BODY, header, SECRET, now=NOW, tolerance=300), header


def test_any_v1_signature_may_match_while_a_secret_is_rolled() -> None:
    stamp = _at(0)
    old = hmac.new(b"whsec_old", f"{stamp}.".encode() + BODY, hashlib.sha256).hexdigest()
    new = sign(BODY, SECRET, stamp).split("v1=")[1]
    assert stripe_api.verified(BODY, f"t={stamp},v1={old},v1={new}", SECRET, now=NOW, tolerance=300)
    # The first time counts: a second t= can't move the window.
    late = f"t={_at(-900)},t={stamp},v1={new}"
    assert not stripe_api.verified(BODY, late, SECRET, now=NOW, tolerance=300)


def test_id_of_reads_an_id_or_the_object_it_names() -> None:
    assert stripe_api.id_of("pi_test_1") == "pi_test_1"
    assert stripe_api.id_of({"id": "pi_test_1", "object": "payment_intent"}) == "pi_test_1"
    assert stripe_api.id_of(None) is None
    assert stripe_api.id_of({"object": "payment_intent"}) is None


# --- the calls, against the fake ------------------------------------------------------------


async def test_a_refused_or_limited_key_is_its_kind_and_never_stripes_words(
    fake: FakeStripe,
) -> None:
    with pytest.raises(stripe_api.Failed) as refused:
        await stripe_api.check_key(REFUSED_KEY)
    assert refused.value.kind == "refused"
    assert REFUSED_KEY not in str(refused.value)
    with pytest.raises(stripe_api.Failed) as limited:
        await stripe_api.check_key(LIMITED_KEY)
    assert limited.value.kind == "limited"
    await stripe_api.check_key(TEST_KEY)
    assert [(asked.method, asked.path, asked.mode) for asked in fake.asked][-1] == (
        "GET",
        "/v1/checkout/sessions",
        "test",
    )


async def test_a_key_that_cant_refund_is_limited_though_it_sells(fake: FakeStripe) -> None:
    await stripe_api.check_key(NO_REFUNDS_KEY)
    with pytest.raises(stripe_api.Failed) as limited:
        await stripe_api.check_refunds(NO_REFUNDS_KEY)
    assert limited.value.kind == "limited"
    assert NO_REFUNDS_KEY not in str(limited.value)


async def test_the_refund_check_names_no_real_payment_and_refunds_nothing(
    fake: FakeStripe,
) -> None:
    await stripe_api.check_refunds(TEST_KEY)
    (asked,) = fake.asked
    assert (asked.method, asked.path) == ("POST", "/v1/refunds")
    # Stripe's ids are letters and digits after `pi_`: this one can't be a payment's.
    assert asked.sent == {"payment_intent": stripe_api.NO_PAYMENT}
    assert not stripe_api.NO_PAYMENT.removeprefix("pi_").isalnum()
    assert fake.refunds == {}


async def test_the_refund_check_says_when_the_key_is_refused_or_stripe_is_down(
    fake: FakeStripe,
) -> None:
    with pytest.raises(stripe_api.Failed) as refused:
        await stripe_api.check_refunds(REFUSED_KEY)
    assert refused.value.kind == "refused"
    fake.trouble.extend(["down", "down", "down"])
    with pytest.raises(stripe_api.Failed) as down:
        await stripe_api.check_refunds(TEST_KEY)
    assert down.value.kind == "down"


async def test_the_refund_check_takes_only_the_missing_payment_for_a_yes(
    fake: FakeStripe,
) -> None:
    """Any other refusal says nothing of the permission, so it isn't a pass (cubic on #310)."""
    fake.trouble.append("refuse")
    with pytest.raises(stripe_api.Failed) as other:
        await stripe_api.check_refunds(TEST_KEY)
    assert (other.value.kind, other.value.code) == ("invalid", None)
    assert "can't make refunds yet" in str(other.value)


async def test_stripes_retries_ride_out_one_bad_answer_but_not_three(fake: FakeStripe) -> None:
    fake.trouble.extend(["down"])
    await stripe_api.check_key(TEST_KEY)
    fake.trouble.extend(["down", "down", "down"])
    with pytest.raises(stripe_api.Failed) as down:
        await stripe_api.check_key(TEST_KEY)
    assert down.value.kind == "down"


def _params() -> dict[str, object]:
    return {
        "mode": "payment",
        "payment_method_types": ["card"],
        "line_items": [
            {
                "quantity": 2,
                "price_data": {
                    "currency": "usd",
                    "unit_amount": 1500,
                    "product_data": {"name": "CD"},
                },
            }
        ],
        "success_url": "https://site.test/paid",
        "cancel_url": "https://site.test/cart",
        # The fake reads the kernel's clock, which another suite may have moved.
        "expires_at": int(clock.now().timestamp()) + 31 * 60,
        "metadata": {"checkout_id": "c-1", "purpose": "shop.order:1"},
    }


async def test_a_session_is_made_once_under_its_idempotency_key(fake: FakeStripe) -> None:
    params = _params()
    first = await stripe_api.create_session(TEST_KEY, params, idempotency_key="payments-checkout-1")
    again = await stripe_api.create_session(TEST_KEY, params, idempotency_key="payments-checkout-1")
    assert again == first
    assert len(fake.sessions) == 1
    # Stripe refuses the key with other parameters rather than replay the first answer.
    with pytest.raises(stripe_api.Failed):
        await stripe_api.create_session(
            TEST_KEY,
            {**params, "cancel_url": "https://site.test/other"},
            idempotency_key="payments-checkout-1",
        )
    assert len(fake.sessions) == 1
    assert first.live is False
    assert first.url.endswith(first.id)
    made = fake.made()[0]
    assert made["lines"] == [{"name": "CD", "amount": 1500, "quantity": 2}]
    assert made["payment_method_types"] == ["card"]
    assert made["metadata"] == {"checkout_id": "c-1", "purpose": "shop.order:1"}
    live = await stripe_api.create_session(
        LIVE_KEY, _params(), idempotency_key="payments-checkout-2"
    )
    assert live.live is True
    assert live.id.startswith("cs_live_")


async def test_an_idempotency_key_is_kept_apart_by_mode(fake: FakeStripe) -> None:
    # Stripe keeps test and live apart (CodeRabbit on #211): the same key and
    # parameters with a live key make a live session, never the test one.
    params = _params()
    test = await stripe_api.create_session(TEST_KEY, params, idempotency_key="payments-checkout-9")
    live = await stripe_api.create_session(LIVE_KEY, params, idempotency_key="payments-checkout-9")
    assert (test.live, live.live) == (False, True)
    assert live.id != test.id
    assert len(fake.sessions) == 2
    again = await stripe_api.create_session(LIVE_KEY, params, idempotency_key="payments-checkout-9")
    assert again == live


async def test_stripes_refusal_is_invalid_with_its_code(fake: FakeStripe) -> None:
    fake.trouble.append("refuse")
    with pytest.raises(stripe_api.Failed) as refused:
        await stripe_api.create_session(TEST_KEY, _params(), idempotency_key="payments-checkout-3")
    assert refused.value.kind == "invalid"
    made = await stripe_api.create_session(
        TEST_KEY, _params(), idempotency_key="payments-checkout-4"
    )
    fake.pay(made.id)
    payment = fake.sessions[made.id]["payment_intent"]
    whole = await stripe_api.refund(TEST_KEY, payment=payment, idempotency_key="r-1", metadata={})
    assert (whole.status, whole.amount) == ("succeeded", 3000)
    with pytest.raises(stripe_api.Failed) as twice:
        await stripe_api.refund(TEST_KEY, payment=payment, idempotency_key="r-2", metadata={})
    assert (twice.value.kind, twice.value.code) == ("invalid", "charge_already_refunded")
    charge = fake.charge_of(made.id)["id"]
    assert [each.id for each in await stripe_api.refunds_of(TEST_KEY, charge)] == [whole.id]


async def test_a_paid_session_reads_back_with_its_charge_and_rate(fake: FakeStripe) -> None:
    params = {
        **_params(),
        "shipping_address_collection": {"allowed_countries": ["US"]},
        "shipping_options": [
            {
                "shipping_rate_data": {
                    "type": "fixed_amount",
                    "display_name": "Standard",
                    "fixed_amount": {"amount": 500, "currency": "usd"},
                }
            }
        ],
    }
    made = await stripe_api.create_session(TEST_KEY, params, idempotency_key="payments-checkout-5")
    fake.pay(made.id, name="Ada Buyer")
    found = await stripe_api.session(TEST_KEY, made.id)
    assert found["amount_total"] == 3500
    assert (
        found["payment_intent"]["latest_charge"]["payment_method_details"]["card"]["last4"]
        == "4242"
    )
    assert found["shipping_cost"]["shipping_rate"]["display_name"] == "Standard"
    assert found["collected_information"]["shipping_details"]["name"] == "Ada Buyer"


async def test_endpoints_are_listed_in_the_keys_mode(fake: FakeStripe) -> None:
    fake.endpoint("https://site.test/hook", ["checkout.session.completed"])
    fake.endpoint("https://site.test/live-hook", ["*"], live=True)
    assert await stripe_api.endpoints(TEST_KEY) == [
        {
            "url": "https://site.test/hook",
            "status": "enabled",
            "events": ["checkout.session.completed"],
        }
    ]
    assert [each["url"] for each in await stripe_api.endpoints(LIVE_KEY)] == [
        "https://site.test/live-hook"
    ]


# --- the fake's reading of Stripe's form encoding -------------------------------------------


def test_the_fake_reads_nested_and_listed_fields() -> None:
    assert _nest(
        [
            ("mode", "payment"),
            ("line_items[0][quantity]", "2"),
            ("line_items[0][price_data][unit_amount]", "1500"),
            ("line_items[1][quantity]", "1"),
            ("payment_method_types[0]", "card"),
            ("expand[]", "payment_intent"),
            ("expand[]", "shipping_cost.shipping_rate"),
            ("metadata[purpose]", "shop.order:1"),
        ]
    ) == {
        "mode": "payment",
        "line_items": [{"quantity": "2", "price_data": {"unit_amount": "1500"}}, {"quantity": "1"}],
        "payment_method_types": ["card"],
        "expand": ["payment_intent", "shipping_cost.shipping_rate"],
        "metadata": {"purpose": "shop.order:1"},
    }


async def test_a_refund_and_a_payments_session_read_back(fake: FakeStripe) -> None:
    made = await stripe_api.create_session(TEST_KEY, _params(), idempotency_key="payments-c-5")
    assert await stripe_api.session_of_payment(TEST_KEY, "pi_test_none") is None
    fake.pay(made.id)
    payment = fake.sessions[made.id]["payment_intent"]
    found = await stripe_api.session_of_payment(TEST_KEY, payment)
    assert found is not None
    assert (found["id"], found["payment_status"]) == (made.id, "paid")
    fake.trouble.append("pending_refund")
    pending = await stripe_api.refund(TEST_KEY, payment=payment, idempotency_key="r-3", metadata={})
    assert pending.status == "pending"
    fake.settle_refund(pending.id, "failed")
    assert await stripe_api.refund_of(TEST_KEY, pending.id) == stripe_api.MadeRefund(
        pending.id, "failed", 3000
    )
