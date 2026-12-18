"""A buyer who backs out gets their stock back (`dev plans/contracts/shop-stock-hold.md`,
VM Website's SP13). Stripe's Back link (`<path>/cart?back=<key>`) and a next
checkout from the same browser (`replaces`) end the checkout before it, its stock
back at once; the quote counts the buyer's own hold as theirs and says what
other checkouts hold (`held`). Stock goes back only once Stripe has ended the
page: one paid meanwhile is never ended, and its stock stays held."""

from __future__ import annotations

import time
import uuid
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from .conftest import API, Browser, Checkout

pytestmark = pytest.mark.db

US = {"label": "Standard", "amount": 500, "countries": ["US"], "min_days": 3, "max_days": 7}


async def _one_of_one(browser: Browser, stock: int = 1) -> tuple[dict[str, Any], str]:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "Original", "price": 90000, "stock": stock}])
    variant: str = made["variants"][0]["id"]
    return made, variant


def _body(variant: str, quantity: int, replaces: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"lines": [{"variant_id": variant, "quantity": quantity}]}
    if replaces is not None:
        body["replaces"] = replaces
    return body


async def _quote_line(
    buyer: Browser, variant: str, quantity: int, replaces: str | None = None
) -> dict[str, Any]:
    response = await buyer.http.post(f"{API}/quote", json=_body(variant, quantity, replaces))
    assert response.status_code == 200, response.text
    line: dict[str, Any] = response.json()["lines"][0]
    return line


async def _stripe_status(browser: Browser, made: Checkout) -> str:
    status: str = (await browser.session_by_url(made.url))["status"]
    return status


async def _pay_refused(browser: Browser, made: Checkout) -> bool:
    response = await browser.http.post(f"/api/_test/stripe/sessions/{made.session['id']}/pay")
    return response.status_code != 200


def _notice(kind: str, session: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"evt_test_{uuid.uuid4().hex}",
        "object": "event",
        "created": int(time.time()),
        "livemode": False,
        "type": kind,
        "data": {"object": session},
    }


async def test_checkout_answers_its_key_and_stripe_s_back_link_carries_it(browser: Browser) -> None:
    _, variant = await _one_of_one(browser)
    buyer = browser.stranger()
    response = await buyer.http.post(f"{API}/checkout", json=_body(variant, 1))
    assert response.status_code == 201, response.text
    key = response.json()["key"]
    session = await browser.session_by_url(response.json()["url"])
    assert parse_qs(urlparse(session["success_url"]).query)["order"] == [key]
    cancel = urlparse(session["cancel_url"])
    assert cancel.path.endswith("/cart")
    assert parse_qs(cancel.query)["back"] == [key]


async def test_back_from_stripe_gives_the_stock_back_at_once(browser: Browser) -> None:
    made, variant = await _one_of_one(browser)
    buyer = browser.stranger()
    first = await buyer.checkout((variant, 1))
    assert await browser.held(made["id"]) == [(1, 1)]

    ended = await buyer.http.post(f"{API}/checkout/end", json={"key": first.key})

    assert ended.status_code == 204, ended.text
    assert await browser.held(made["id"]) == [(1, 0)]
    assert (await browser.order(first.order_id))["status"] == "expired"
    assert await _stripe_status(browser, first) == "expired"
    assert await _pay_refused(browser, first)
    # Bought again at once, and Stripe's own notice for the first changes nothing.
    again = await buyer.checkout((variant, 1))
    assert await browser.held(made["id"]) == [(1, 1)]
    session = await browser.session_by_url(first.url)
    await browser.send(_notice("checkout.session.expired", session))
    assert await browser.held(made["id"]) == [(1, 1)]
    assert (await browser.order(again.order_id))["status"] == "pending"
    # Ending it twice does nothing more.
    twice = await buyer.http.post(f"{API}/checkout/end", json={"key": first.key})
    assert twice.status_code == 204
    assert await browser.held(made["id"]) == [(1, 1)]


async def test_a_next_checkout_ends_the_one_before(browser: Browser) -> None:
    """The buyer closed Stripe's page: no Back. The quote counts their own hold
    as theirs, and the next checkout ends the first before it holds again."""
    made, variant = await _one_of_one(browser)
    buyer = browser.stranger()
    first = await buyer.checkout((variant, 1))

    mine = await _quote_line(buyer, variant, 1, replaces=first.key)
    assert (mine["available"], mine["short"], mine["held"]) == (1, False, 0)
    theirs = await _quote_line(browser.stranger(), variant, 1)
    assert (theirs["available"], theirs["short"], theirs["held"]) == (0, True, 1)

    response = await buyer.http.post(f"{API}/checkout", json=_body(variant, 1, first.key))

    assert response.status_code == 201, response.text
    assert await browser.held(made["id"]) == [(1, 1)]
    assert (await browser.order(first.order_id))["status"] == "expired"
    assert await _stripe_status(browser, first) == "expired"
    assert await _pay_refused(browser, first)


async def test_the_last_one_stays_ended_when_the_next_checkout_is_refused(
    browser: Browser,
) -> None:
    """The last checkout is ended in its own transaction, before the next one
    starts: a next one refused (here, sold out) doesn't roll its end back over a
    page Stripe has closed, and the two never hold locks on each other's
    variants at once (cubic and Codex on #274)."""
    made, variant = await _one_of_one(browser)
    other = await browser.product(variants=[{"label": "Original", "price": 50000, "stock": 1}])
    gone: str = other["variants"][0]["id"]
    await browser.stranger().checkout((gone, 1))  # someone else holds the other's one
    buyer = browser.stranger()
    first = await buyer.checkout((variant, 1))

    refused = await buyer.http.post(f"{API}/checkout", json=_body(gone, 1, first.key))

    assert refused.status_code == 409, refused.text
    assert refused.json()["code"] == "shop.sold_out"
    assert (await browser.order(first.order_id))["status"] == "expired"
    assert await browser.held(made["id"]) == [(1, 0)]
    assert await _stripe_status(browser, first) == "expired"


async def test_one_paid_meanwhile_is_never_ended(browser: Browser) -> None:
    """Paid on Stripe's page, its notice not here yet: Stripe won't end it, so
    its stock stays held, the next checkout is sold out and the order is paid."""
    made, variant = await _one_of_one(browser)
    buyer = browser.stranger()
    first = await buyer.checkout((variant, 1))
    paid = await browser.http.post(
        f"/api/_test/stripe/sessions/{first.session['id']}/pay", json={"quiet": True}
    )
    assert paid.status_code == 200, paid.text

    ended = await buyer.http.post(f"{API}/checkout/end", json={"key": first.key})
    assert ended.status_code == 204
    replaced = await buyer.http.post(f"{API}/checkout", json=_body(variant, 1, first.key))

    assert replaced.status_code == 409, replaced.text
    assert replaced.json()["code"] == "shop.sold_out"
    assert await browser.held(made["id"]) == [(1, 1)]
    assert (await browser.order(first.order_id))["status"] == "pending"
    await browser.send(paid.json()["event"])
    assert (await browser.order(first.order_id))["status"] == "paid"
    # Paid, its key no longer counts as the buyer's own hold.
    after = await _quote_line(buyer, variant, 1, replaces=first.key)
    assert (after["available"], after["short"]) == (0, True)


async def test_held_counts_the_other_checkouts_not_the_buyer_s_own(browser: Browser) -> None:
    _, variant = await _one_of_one(browser, stock=3)
    one = browser.stranger()
    first = await one.checkout((variant, 2))

    other = await _quote_line(browser.stranger(), variant, 2)
    assert (other["available"], other["short"], other["held"]) == (1, True, 2)
    own = await _quote_line(one, variant, 2, replaces=first.key)
    assert (own["available"], own["short"], own["held"]) == (3, False, 0)


async def test_a_key_that_ends_nothing_is_204_and_nothing(browser: Browser) -> None:
    made, variant = await _one_of_one(browser)
    first = await browser.stranger().checkout((variant, 1))
    stranger = browser.stranger()

    unknown = await stranger.http.post(f"{API}/checkout/end", json={"key": "x" * 32})
    assert unknown.status_code == 204
    replaced = await stranger.http.post(f"{API}/checkout", json=_body(variant, 1, "y" * 32))
    assert replaced.status_code == 409
    assert await browser.held(made["id"]) == [(1, 1)]
    assert (await browser.order(first.order_id))["status"] == "pending"
    for bad in ("short", "z" * 65, "not a key!" * 3):
        refused = await stranger.http.post(f"{API}/checkout/end", json={"key": bad})
        assert refused.status_code == 422, (bad, refused.text)
