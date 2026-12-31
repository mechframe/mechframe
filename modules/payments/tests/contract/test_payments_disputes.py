"""A buyer's bank taking a payment back, over HTTP (`dev plans/contracts/chargebacks.md`
§2, decision 0153): Stripe's three notices, each status to what it means here,
notices late, twice and out of order, and a refund while the bank has the money.
The seller is `probe-buyer`, which hears `payments.dispute.changed`."""

from __future__ import annotations

from typing import Any

import pytest

from .conftest import CHECK, CHECKOUTS, SITE, WEBHOOK, Browser, unique

DISPUTES = ["charge.dispute.created", "charge.dispute.updated", "charge.dispute.closed"]


async def _bought(browser: Browser) -> str:
    await browser.ready()
    made = await browser.start()
    await browser.pay(made["id"])
    return str(made["id"])


async def _changes(browser: Browser, checkout_id: str) -> list[tuple[str, bool]]:
    return [
        (one["state"], one["held"])
        for one in await browser.heard()
        if one["event"] == "payments.dispute.changed" and one["checkout_id"] == checkout_id
    ]


async def _held(browser: Browser, checkout_id: str) -> bool:
    return bool((await browser.shown(checkout_id))["held"])


async def test_the_bank_takes_a_payment_and_gives_it_back(browser: Browser) -> None:
    bought = await _bought(browser)
    assert await _held(browser, bought) is False
    opened = await browser.dispute(bought)
    assert opened["answer"] == {"outcome": "handled"}
    assert await _held(browser, bought) is True
    dispute = opened["event"]["data"]["object"]["id"]
    await browser.bank_says(dispute, "under_review")
    assert await _held(browser, bought) is True
    await browser.bank_says(dispute, "won")
    assert await _held(browser, bought) is False
    # Told when what it means changed, not at each of Stripe's words.
    assert await _changes(browser, bought) == [("open", True), ("won", False)]


async def test_lost_stays_held_and_a_late_win_opens_it(browser: Browser) -> None:
    bought = await _bought(browser)
    dispute = (await browser.dispute(bought))["event"]["data"]["object"]["id"]
    await browser.bank_says(dispute, "lost")
    assert await _held(browser, bought) is True
    await browser.bank_says(dispute, "won")
    assert await _held(browser, bought) is False
    assert await _changes(browser, bought) == [("open", True), ("lost", True), ("won", False)]


@pytest.mark.parametrize("ends", ["warning_closed", "prevented"])
async def test_an_inquiry_holds_nothing(browser: Browser, ends: str) -> None:
    bought = await _bought(browser)
    asked = await browser.dispute(bought, status="warning_needs_response")
    dispute = asked["event"]["data"]["object"]["id"]
    assert await _held(browser, bought) is False
    await browser.bank_says(dispute, "warning_under_review")
    await browser.bank_says(dispute, ends)
    assert await _held(browser, bought) is False
    assert await _changes(browser, bought) == [("inquiry", False), ("over", False)]


async def test_an_inquiry_may_become_a_chargeback(browser: Browser) -> None:
    bought = await _bought(browser)
    asked = await browser.dispute(bought, status="warning_needs_response")
    await browser.bank_says(asked["event"]["data"]["object"]["id"], "needs_response")
    assert await _held(browser, bought) is True
    assert await _changes(browser, bought) == [("inquiry", False), ("open", True)]


async def test_one_that_opens_lost_is_held_at_once(browser: Browser) -> None:
    bought = await _bought(browser)
    await browser.dispute(bought, status="lost")
    assert await _held(browser, bought) is True
    assert await _changes(browser, bought) == [("lost", True)]


async def test_a_status_nobody_knows_yet_holds(browser: Browser) -> None:
    bought = await _bought(browser)
    await browser.dispute(bought, status="appeal_under_review")
    assert await _held(browser, bought) is True


async def test_an_older_notice_heard_late_changes_nothing(browser: Browser) -> None:
    bought = await _bought(browser)
    opened = await browser.dispute(bought, quiet=True)
    dispute = opened["event"]["data"]["object"]["id"]
    await browser.advance(60)
    await browser.bank_says(dispute, "won")
    assert await _held(browser, bought) is False
    late = await browser.send(opened["event"])
    assert late["answer"] == {"outcome": "handled"}
    assert await _held(browser, bought) is False
    assert await _changes(browser, bought) == [("won", False)]


async def test_two_notices_in_one_second_keep_the_one_further_along(browser: Browser) -> None:
    bought = await _bought(browser)
    opened = await browser.dispute(bought, quiet=True)
    won = await browser.bank_says(opened["event"]["data"]["object"]["id"], "won", quiet=True)
    same: Any = {**opened["event"], "created": won["event"]["created"]}
    await browser.send(won["event"])
    await browser.send(same)
    assert await _held(browser, bought) is False


async def test_the_same_notice_twice_is_told_once(browser: Browser) -> None:
    bought = await _bought(browser)
    opened = await browser.dispute(bought)
    again = await browser.send(opened["event"])
    assert again["answer"] == {"outcome": "repeat"}
    resent = await browser.send({**opened["event"], "id": "evt_test_" + unique("x")[-12:]})
    assert resent["answer"] == {"outcome": "handled"}
    assert await _changes(browser, bought) == [("open", True)]


async def test_two_disputes_on_one_payment_both_have_to_end(browser: Browser) -> None:
    bought = await _bought(browser)
    first = (await browser.dispute(bought, amount=1500))["event"]["data"]["object"]["id"]
    second = (await browser.dispute(bought, amount=1500))["event"]["data"]["object"]["id"]
    await browser.bank_says(first, "won")
    assert await _held(browser, bought) is True
    await browser.bank_says(second, "won")
    assert await _held(browser, bought) is False


async def test_one_heard_before_its_payment_completes_the_checkout_first(browser: Browser) -> None:
    await browser.ready()
    made = await browser.start()
    paid = await browser.pay(made["id"], quiet=True)
    await browser.dispute(made["id"])
    assert (await browser.shown(made["id"]))["checkout"]["status"] == "paid"
    assert await _held(browser, made["id"]) is True
    assert (await browser.send(paid["event"]))["answer"] == {"outcome": "handled"}
    heard = [one["event"] for one in await browser.heard() if one["checkout_id"] == made["id"]]
    assert heard == ["payments.checkout.completed", "payments.dispute.changed"]


async def test_a_payment_this_site_didnt_take_changes_nothing(browser: Browser) -> None:
    bought = await _bought(browser)
    opened = await browser.dispute(bought, quiet=True)
    event: Any = opened["event"]
    event["data"]["object"] = {**event["data"]["object"], "payment_intent": "pi_test_elsewhere"}
    assert (await browser.send(event))["answer"] == {"outcome": "handled"}
    assert await _held(browser, bought) is False


async def test_what_the_bank_has_isnt_refunded(browser: Browser) -> None:
    bought = await _bought(browser)
    opened = await browser.dispute(bought, quiet=True)
    # Before its notice Stripe says so; after it, nothing is asked of Stripe.
    for _ in range(2):
        refused = await browser.http.post(f"{CHECKOUTS}/{bought}/refund")
        assert (refused.status_code, refused.json()["code"]) == (409, "payments.disputed")
        await browser.send(opened["event"])
    dispute = opened["event"]["data"]["object"]["id"]
    await browser.bank_says(dispute, "lost")
    refused = await browser.http.post(f"{CHECKOUTS}/{bought}/refund")
    assert (refused.status_code, refused.json()["code"]) == (409, "payments.disputed")
    assert "gave them this money back" in refused.json()["detail"]
    assert (await browser.made())["refunds"] == []


async def test_an_inquiry_may_be_refunded(browser: Browser) -> None:
    bought = await _bought(browser)
    await browser.dispute(bought, status="warning_needs_response")
    refunded = await browser.http.post(f"{CHECKOUTS}/{bought}/refund")
    assert (refunded.status_code, refunded.json()["status"]) == (200, "succeeded")


async def test_the_check_names_the_dispute_notices_an_older_endpoint_lacks(
    browser: Browser,
) -> None:
    await browser.ready()
    assert (await browser.page())["events"][-3:] == DISPUTES
    five = (await browser.page())["events"][:-3]
    await browser.stripe(endpoint={"url": f"{SITE}{WEBHOOK}", "events": five})
    checked = (await browser.http.post(CHECK)).json()
    assert checked["ok"] is False
    assert checked["missing"] == DISPUTES
