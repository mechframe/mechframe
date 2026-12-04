"""What a selling module may hand payments, and what a pasted key may be
(`dev plans/contracts/marketplace.md` §2 A): money in whole minor units, Stripe's
limits, and a key's problems said without repeating it."""

from __future__ import annotations

import pytest
from payments.schemas import (
    MONEY_FIELDS,
    OWN_ROUTE,
    PURPOSE,
    Line,
    Rate,
    Settings,
    Shipping,
    key_problem,
    mode_of,
    signing_problem,
)
from pydantic import ValidationError

KEY = "rk_test_" + "aKeyForTheSchemaTests0001"


def test_a_line_is_whole_minor_units_within_stripes_limits() -> None:
    assert Line("CD", 1500, 2).quantity == 2
    for amount in (0, -1, 100_000_000, 15.0, True):
        with pytest.raises(ValueError, match="A line's amount"):
            Line("CD", amount)  # type: ignore[arg-type]
    for quantity in (0, 1_000, 2.0, True):
        with pytest.raises(ValueError, match="A line's quantity"):
            Line("CD", 1500, quantity)  # type: ignore[arg-type]
    for name in ("", "   ", "x" * 201):
        with pytest.raises(ValueError, match="A line's name"):
            Line(name, 1500)
    assert Line("CD", 1500, image="https://cdn.site.test/cd.jpg").image
    with pytest.raises(ValueError, match="A line's picture"):
        Line("CD", 1500, image="http://cdn.site.test/cd.jpg")


def test_a_rate_and_shipping_keep_to_stripes_shape() -> None:
    free = Rate("Free", 0, 3, 7)
    assert free.amount == 0
    assert Rate("Slow", 500, 3, 7).max_days == 7
    for wrong in (
        ("", 500, 3, 7),
        ("Slow", -1, 3, 7),
        ("Slow", 500, 7, 3),
        ("Slow", 500, 0, 3),
        ("Slow", 5.0, 3, 7),
        ("Slow", 500, True, 7),
        ("Slow", 500, 3, 7.5),
        ("Slow", 500, 3.0, 7),
    ):
        with pytest.raises(ValueError, match="A rate"):
            Rate(*wrong)  # type: ignore[arg-type]
    assert Shipping(("US", "CA"), (free,)).countries == ("US", "CA")
    for countries, rates in (
        ((), (free,)),
        (("us",), (free,)),
        (("US",), ()),
        (("US",), (free,) * 6),
    ):
        with pytest.raises(ValueError, match="Shipping"):
            Shipping(countries, rates)


def test_a_purpose_names_a_module_a_thing_and_an_id() -> None:
    assert PURPOSE.fullmatch("shop.order:3f1c9a2e-1111-4a4a-8b8b-000000000001")
    assert PURPOSE.fullmatch("probe-buyer.order:abc_123")
    for wrong in ("shop:1", "shop.order", "Shop.order:1", "shop.order:", "shop.order:a b"):
        assert PURPOSE.fullmatch(wrong) is None, wrong


def test_a_keys_problem_never_repeats_it() -> None:
    assert key_problem(KEY) is None
    assert key_problem("sk_live_" + "aKeyForTheSchemaTests0001") is None
    for pasted in ("pk_test_" + "aKeyForTheSchemaTests0001", KEY + " ", "rk_test_short", "whsec_x"):
        problem = key_problem(pasted)
        assert problem is not None
        assert pasted.strip() not in problem
    assert signing_problem("whsec_" + "aSigningSecretForTests01") is None
    assert signing_problem("whsec_ spaced") is not None
    assert signing_problem(KEY) is not None
    assert mode_of(KEY) == "test"
    assert mode_of("rk_live_" + "aKeyForTheSchemaTests0001") == "live"


def test_settings_check_the_keys_and_the_policies_address() -> None:
    assert Settings.model_validate({"stripe_secret_key": KEY}).stripe_secret_key is not None
    with pytest.raises(ValidationError):
        Settings.model_validate({"stripe_secret_key": "pk_test_" + "aKeyForTheSchemaTests0001"})
    for url in ("", "/policies", "https://site.test/policies", " /policies "):
        assert Settings.model_validate({"policies_url": url}).policies_url == url.strip()
    for url in ("javascript:alert(1)", "//elsewhere.test", "policies"):
        with pytest.raises(ValidationError):
            Settings.model_validate({"policies_url": url})
    with pytest.raises(ValidationError):
        Settings.model_validate({"currency": "USD"})


def test_every_field_is_saved_on_payments_own_page() -> None:
    assert set(OWN_ROUTE) == set(Settings.model_fields)
    assert set(MONEY_FIELDS) == set(Settings.model_fields) - {
        "stripe_secret_key",
        "stripe_webhook_secret",
    }
