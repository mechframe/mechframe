"""chargebacks' contract (`dev plans/contracts/chargebacks.md` §4 and §7) over HTTP:
who may see them, the list and one opened with its proof, the owner's words, the
proof put in Stripe as a draft and never sent, what was bought opened again, and
who is told when. shop sells, and the fake Stripe is the bank."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from chargebacks import privacy
from sqlalchemy.ext.asyncio import AsyncSession

from harness.stripe_fake import NO_DISPUTES_KEY
from kernel.privacy import Subject

from .conftest import API, SITE, Browser

WEBHOOK = f"{SITE}/api/payments/webhooks/stripe"
DISPUTES = ["charge.dispute.created", "charge.dispute.updated", "charge.dispute.closed"]
DAY = 24 * 3600


def _part(found: dict[str, Any], key: str) -> str | None:
    return next((each["text"] for each in found["parts"] if each["key"] == key), None)


async def _stage(browser: Browser, dispute_id: str, version: int = 0) -> Any:
    return await browser.http.post(f"{API}/disputes/{dispute_id}/stage", json={"version": version})


async def _code(answered: Any) -> tuple[int, str]:
    return answered.status_code, answered.json()["code"]


@pytest.mark.parametrize("role", ["member", "editor", "admin"])
async def test_only_the_owner_sees_them(browser: Browser, role: str) -> None:
    await browser.ready()
    dispute, _ = await browser.taken(await browser.sold())
    other = browser.stranger()
    await other.as_new(role)
    one = f"{API}/disputes/{dispute}"
    for method, path, body in (
        ("GET", f"{API}/disputes", None),
        ("GET", one, None),
        ("PUT", f"{one}/words", {"words": "", "version": 0}),
        ("POST", f"{one}/stage", {"version": 0}),
        ("POST", f"{one}/reopen", None),
        ("GET", f"{API}/telling", None),
        ("POST", f"{API}/check", None),
    ):
        refused = await other.http.request(method, path, json=body)
        assert refused.status_code == 403, f"{role} {method} {path}"
    assert (await browser.stranger().http.get(f"{API}/disputes")).status_code == 401


async def test_a_chargeback_with_its_proof(browser: Browser) -> None:
    await browser.ready()
    bought = await browser.sold(title="Unified Vibration")
    shipped = await browser.http.post(
        f"/api/shop/admin/orders/{bought.order_id}/ship", json={"tracking": "USPS 9400"}
    )
    assert shipped.status_code == 200, shipped.text
    order = await browser.order(bought.order_id)
    dispute, _ = await browser.taken(bought, reason="product_not_received")

    row = next(each for each in await browser.disputes() if each["id"] == dispute)
    assert row["sold"] == "1 x Unified Vibration, CD"
    assert row["says"] == "They say it never came"
    assert (row["state"], row["answerable"], row["held"], row["test"]) == (
        "open",
        True,
        True,
        True,
    )
    assert row["due_by"] is not None

    found = await browser.opened(dispute)
    assert _part(found, "product_description") == "1 x Unified Vibration, CD"
    assert _part(found, "customer_name") == "Ada Buyer"
    assert _part(found, "customer_email_address") == order["email"]
    assert _part(found, "shipping_tracking_number") == "USPS 9400"
    assert "1 Harbour" in (_part(found, "shipping_address") or "")
    assert _part(found, "shipping_date")
    assert _part(found, "billing_address") is None  # Stripe gives one address, the parcel's
    assert _part(found, "service_date") is None  # it shipped
    story = _part(found, "uncategorized_text") or ""
    assert f"Order {order['number']} paid." in story
    assert "The parcel was sent." in story
    assert found["gaps"] == []
    assert found["failed"] == []
    assert found["links"] == [f"/admin/shop/orders/{bought.order_id}"]
    assert (found["words"], found["version"], found["changed"]) == ("", 0, False)
    assert found["stripe_url"].startswith("https://dashboard.stripe.com/test/payments/pi_")


async def test_what_was_written_of_a_guest_goes_with_the_account_at_their_address(
    browser: Browser, db: AsyncSession
) -> None:
    await browser.ready()
    made = await browser.product()
    guest = browser.stranger()
    bought = await guest.checkout((made["variants"][0]["id"], 1))
    address = f"{uuid.uuid4().hex[:8]}@example.test"
    await browser.pay(bought, email=address.upper())
    dispute, _ = await browser.taken(bought)
    said = await browser.http.put(
        f"{API}/disputes/{dispute}/words", json={"words": "Ada wrote to us.", "version": 0}
    )
    assert said.status_code == 200, said.text
    # Later they make an account with the address they bought with, and confirm it.
    ada = Subject(uuid.uuid4(), address)
    [mine] = (await privacy.export_user_data(db, ada))["chargebacks"]
    assert mine["written"] == "Ada wrote to us."
    await privacy.delete_user_data(db, ada)
    await db.commit()
    found = await browser.opened(dispute)
    assert (found["words"], found["version"]) == ("", 2)


async def test_what_wasn_t_done_is_told_to_the_owner_alone(browser: Browser) -> None:
    await browser.ready()
    dispute, stripes = await browser.taken(await browser.sold(), reason="product_not_received")
    found = await browser.opened(dispute)
    assert found["gaps"] == ["The parcel hasn't been sent"]
    assert (await _stage(browser, dispute)).status_code == 200
    kept = await _evidence(browser, stripes)
    assert "hasn't" not in str(kept)


async def _evidence(browser: Browser, stripes: dict[str, Any]) -> dict[str, Any]:
    ident = stripes["event"]["data"]["object"]["id"]
    found: dict[str, Any] = next(
        each["evidence"] for each in (await browser.made())["disputes"] if each["id"] == ident
    )
    return found


async def test_the_proof_goes_to_stripe_as_shown_and_is_never_sent(browser: Browser) -> None:
    await browser.ready()
    dispute, stripes = await browser.taken(await browser.sold())
    said = await browser.http.put(
        f"{API}/disputes/{dispute}/words",
        json={"words": "They wrote to thank us.", "version": 0},
    )
    assert said.status_code == 200, said.text
    assert (said.json()["words"], said.json()["version"]) == ("They wrote to thank us.", 1)

    # The page read before those words mustn't put them in unseen.
    assert await _code(await _stage(browser, dispute, 0)) == (409, "chargebacks.changed")
    staged = await _stage(browser, dispute, 1)
    assert staged.status_code == 200, staged.text
    shown = staged.json()
    assert shown["staged_at"] is not None
    assert shown["changed"] is False

    kept = await _evidence(browser, stripes)
    told = {each["key"]: each["text"] for each in shown["parts"]}
    story = told.pop("uncategorized_text")
    assert kept.pop("uncategorized_text") == f"They wrote to thank us.\n\n{story}"
    assert kept == told
    # Never sent to the bank: every request about a dispute says so, and it still waits.
    asked = (await browser.made())["answers"]
    assert asked
    assert all(each["submit"] in (False, "false") for each in asked), asked
    assert (await browser.opened(dispute))["answerable"] is True

    # Written on since: the page says what's in Stripe is older, and it can go again.
    await browser.http.put(
        f"{API}/disputes/{dispute}/words", json={"words": "And again.", "version": 1}
    )
    assert (await browser.opened(dispute))["changed"] is True
    assert (await _stage(browser, dispute, 2)).json()["changed"] is False


async def test_words_someone_saved_meanwhile_aren_t_lost(browser: Browser) -> None:
    await browser.ready()
    dispute, _ = await browser.taken(await browser.sold())
    where = f"{API}/disputes/{dispute}/words"
    first = await browser.http.put(where, json={"words": "Mine", "version": 0})
    assert first.status_code == 200
    late = await browser.http.put(where, json={"words": "Theirs", "version": 0})
    assert await _code(late) == (409, "chargebacks.changed")
    assert (await browser.opened(dispute))["words"] == "Mine"
    again = await browser.http.put(where, json={"words": "Mine", "version": 1})
    assert again.json()["version"] == 1  # nothing changed
    for wrong in ({"words": "x" * 8001, "version": 1}, {"words": "a\x00", "version": 1}):
        assert (await browser.http.put(where, json=wrong)).status_code == 422


async def test_a_key_that_can_t_and_a_bank_that_isn_t_waiting(browser: Browser) -> None:
    await browser.ready(key=NO_DISPUTES_KEY)
    dispute, stripes = await browser.taken(await browser.sold())
    refused = await _stage(browser, dispute)
    assert await _code(refused) == (409, "payments.key_lacks_disputes")
    assert (await browser.opened(dispute))["staged_at"] is None
    await browser.bank_says(stripes, "under_review")
    assert await _code(await _stage(browser, dispute)) == (409, "payments.not_answerable")
    missing = "00000000-0000-4000-8000-000000000000"
    for path in (missing, "not-one"):
        assert await _code(await browser.http.get(f"{API}/disputes/{path}")) == (
            404,
            "payments.dispute_not_found",
        )


async def test_stripe_down_still_shows_the_site_s_own_proof(browser: Browser) -> None:
    await browser.ready()
    dispute, _ = await browser.taken(await browser.sold(title="Night Drive"))
    trouble = await browser.http.post("/api/_test/stripe", json={"trouble": ["down"] * 3})
    assert trouble.status_code == 204
    found = await browser.opened(dispute)
    assert found["failed"] == ["stripe"]
    assert _part(found, "product_description") == "1 x Night Drive, CD"
    assert _part(found, "customer_name") is None


async def test_what_was_bought_opens_again_when_the_owner_says_so(browser: Browser) -> None:
    await browser.ready()
    bought = await browser.sold()
    dispute, _ = await browser.taken(bought)
    assert (await browser.order(bought.order_id))["held_at"] is not None
    opened = await browser.http.post(f"{API}/disputes/{dispute}/reopen")
    assert opened.status_code == 200, opened.text
    assert (opened.json()["held"], opened.json()["let_go_at"] is None) == (False, False)
    await browser.run_jobs()
    assert (await browser.order(bought.order_id))["held_at"] is None

    asked, _ = await browser.taken(await browser.sold(), status="warning_needs_response")
    refused = await browser.http.post(f"{API}/disputes/{asked}/reopen")
    assert await _code(refused) == (409, "payments.not_held")


async def test_the_owner_is_told_once_of_each_turn(browser: Browser) -> None:
    owner = await browser.ready()
    bought = await browser.sold(title="Catalyst")
    dispute, stripes = await browser.taken(bought, status="warning_needs_response")
    [asked] = await browser.notices()
    assert asked["key"] == "chargebacks.asked"
    assert asked["title"] == "A buyer's bank asks about $15.00 (test mode)"
    assert asked["link"] == f"/admin/chargebacks/{dispute}"
    await browser.bank_says(stripes, "needs_response")
    await browser.bank_says(stripes, "under_review")  # sent in Stripe: nothing new to say
    assert [each["title"] for each in await browser.notices()] == [
        "A buyer's bank took $15.00 back (test mode)",
        "A buyer's bank asks about $15.00 (test mode)",
    ]
    await browser.bank_says(stripes, "won")
    told = await browser.notices()
    assert (told[0]["key"], len(told)) == ("chargebacks.decided", 3)
    mail = [each["subject"] for each in await browser.mail(owner.email)]
    assert "The bank decided for you: $15.00 is yours (test mode)" in mail


async def test_the_owner_is_reminded_three_days_ahead_once(browser: Browser) -> None:
    await browser.ready()
    dispute, _ = await browser.taken(await browser.sold())

    async def reminders() -> list[str]:
        return [
            each["title"]
            for each in await browser.notices()
            if each["key"] == "chargebacks.due_soon" and each["link"].endswith(dispute)
        ]

    due = datetime.fromisoformat((await browser.opened(dispute))["due_by"])
    await browser.run_job("chargebacks.watch")
    assert await reminders() == []
    left = (due - datetime.now(UTC)).total_seconds()
    await browser.advance(int(left - 2.5 * DAY))
    owner = await browser.as_new("owner")  # the first one's session has run out by now
    for _ in range(2):
        await browser.run_job("chargebacks.watch")
        [title] = await reminders()
        assert title.startswith("The bank waits until ")
    # Other tests' disputes come due as well: this one's mail, once.
    [reminded] = [each for each in await browser.mail(owner.email) if dispute in each["text"]]
    assert reminded["subject"].startswith("The bank waits until ")


async def test_the_dashboard_says_a_bank_is_waiting(browser: Browser) -> None:
    await browser.ready()
    _, stripes = await browser.taken(await browser.sold())

    async def waiting() -> list[dict[str, Any]]:
        response = await browser.http.get("/api/kernel/admin/attention")
        assert response.status_code == 200, response.text
        return [each for each in response.json()["items"] if each["key"] == "chargebacks.waiting"]

    [item] = await waiting()
    assert item["tone"] == "danger"
    assert item["action"]["to"].startswith("/admin/chargebacks")
    admin = browser.stranger()
    await admin.as_new("admin")
    seen = (await admin.http.get("/api/kernel/admin/attention")).json()["items"]
    assert "chargebacks.waiting" not in [each["key"] for each in seen]
    await browser.bank_says(stripes, "won")


async def test_whether_stripe_tells_the_site(browser: Browser) -> None:
    await browser.ready()

    async def check() -> dict[str, Any]:
        response = await browser.http.post(f"{API}/check")
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        assert found == (await browser.http.get(f"{API}/telling")).json()
        return found

    async def step() -> bool:
        listed = (await browser.http.get("/api/kernel/admin/setup")).json()["items"]
        return bool(next(each["done"] for each in listed if each["key"] == "chargebacks.heard"))

    none = await check()
    assert none["missing"] == DISPUTES  # no endpoint at all
    assert await step() is False
    older = {"url": WEBHOOK, "events": ["checkout.session.completed", DISPUTES[0]]}
    await browser.http.post("/api/_test/stripe", json={"endpoint": older})
    assert (await check())["missing"] == DISPUTES[1:]
    whole = {"url": WEBHOOK, "events": ["*"]}
    await browser.http.post("/api/_test/stripe", json={"endpoint": whole})
    found = await check()
    assert (found["missing"], found["asked_at"] is None) == ([], False)
    assert await step() is True
    # A day Stripe can't answer keeps what it last said.
    await browser.http.post("/api/_test/stripe", json={"trouble": ["down"] * 3})
    assert (await check())["missing"] == []
