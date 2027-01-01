"""The checkout tried with nothing kept (hook 18, decision 0165), over HTTP as
whoever watches the site asks for it: a real checkout made at Stripe and ended
there, no stock held, no order left and no order number used."""

from __future__ import annotations

from typing import Any

import pytest

from .conftest import Browser

pytestmark = pytest.mark.db

IT = "/api/kernel/rehearsals/shop.checkout"
US = {"label": "Standard", "amount": 500, "countries": ["US"], "min_days": 3, "max_days": 7}
CANADA = {**US, "label": "To Canada", "countries": ["CA"]}


async def _try(browser: Browser) -> bool | None:
    answer = await browser.stranger().http.post(IT)
    assert answer.status_code == 200, answer.text
    assert answer.json()["label"] == "The checkout"
    worked: bool | None = answer.json()["worked"]
    return worked


async def _advance(browser: Browser, seconds: int) -> None:
    moved = await browser.http.post("/api/_test/clock", json={"advance": seconds})
    assert moved.status_code == 204, moved.text


async def _last_session(browser: Browser) -> dict[str, Any]:
    found: dict[str, Any] = (await browser.made())["sessions"][-1]
    return found


async def _number(browser: Browser, variant: str) -> int:
    """The number of an order made now."""
    made = await browser.stranger().checkout((variant, 1), country="US")
    number: int = (await browser.order(made.order_id))["number"]
    return number


async def test_it_s_bought_up_to_stripe_s_page_and_ended_there(browser: Browser) -> None:
    await browser.ready()
    await browser.rates(US, CANADA)
    # A few cents too, which Stripe would refuse: what costs enough is tried.
    made = await browser.product(
        variants=[
            {"label": "Sticker", "price": 20, "stock": 5},
            {"label": "Patch", "price": 500, "stock": 5},
        ]
    )
    ours = made["variants"][1]["id"]
    before = await _number(browser, ours)
    await browser.run_jobs()
    sessions = len((await browser.made())["sessions"])
    orders = (await browser.orders())["counts"]
    held = await browser.held(made["id"])

    assert await _try(browser) is True

    assert len((await browser.made())["sessions"]) == sessions + 1
    session = await _last_session(browser)
    assert session["status"] == "expired"
    assert session["amount_subtotal"] >= 500
    assert await browser.held(made["id"]) == held
    assert (await browser.orders())["counts"] == orders
    other = await browser.product()
    assert await _number(browser, other["variants"][0]["id"]) == before + 1


async def test_one_stripe_refuses_didn_t_work_and_holds_nothing(browser: Browser) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "Patch", "price": 500, "stock": 1}])
    trouble = await browser.http.post("/api/_test/stripe", json={"trouble": ["refuse"]})
    assert trouble.status_code == 204, trouble.text

    assert await _try(browser) is False

    assert await browser.held(made["id"]) == [(1, 0)]
    # Put right, it works a minute later.
    await _advance(browser, 61)
    assert await _try(browser) is True
    assert await browser.held(made["id"]) == [(1, 0)]


async def test_a_closed_shop_has_nothing_to_try(browser: Browser) -> None:
    await browser.ready(open_=False)
    await browser.product()
    sessions = len((await browser.made())["sessions"])
    assert await _try(browser) is None
    assert len((await browser.made())["sessions"]) == sessions
