"""The proof laid out as a bank reads it: which of Stripe's fields what's known
goes in, in what order, and what never leaves the site."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from chargebacks import evidence, reasons
from payments import public as payments

from kernel.proof import Fact, Given, Proof

ROOM = 11_998
MADE = datetime(2026, 12, 5, 14, 5, tzinfo=UTC)
HOME = {
    "line1": "1 Harbour St",
    "line2": "",
    "city": "Portland",
    "state": "OR",
    "postal_code": "97201",
    "country": "US",
}


def _buyer(address: dict[str, Any] | None = HOME) -> payments.Buyer:
    return payments.Buyer("ada@example.test", "Ada Buyer", address, None, "4242")


def _said(*proofs: Proof, buyer: payments.Buyer | None = None, room: int = ROOM) -> dict[str, str]:
    given = Given(tuple((f"module-{n}", each) for n, each in enumerate(proofs)))
    return {each.key: each.text for each in evidence.parts(given, buyer, room=room)}


def test_a_download_shows_when_it_could_be_used_and_what_was_fetched() -> None:
    order = Proof(
        sold=("1 x Night Drive, WAV",),
        delivered=(Fact("Order 12 paid", MADE),),
        ip="203.0.113.9",
    )
    files = Proof(
        used=(
            Fact("Mix.wav downloaded", MADE + timedelta(hours=2)),
            Fact("Cover.png downloaded", MADE + timedelta(hours=1)),
        ),
        agreed=(Fact("Accepted the lease's terms", MADE - timedelta(minutes=1)),),
    )
    said = _said(order, files, buyer=_buyer())
    assert list(said) == [key for key in evidence.LABELS if key in said]
    assert said["billing_address"] == "1 Harbour St\nPortland, OR 97201\nUS"
    assert said["service_date"] == "December 5, 2026"
    assert said["customer_purchase_ip"] == "203.0.113.9"
    assert said["access_activity_log"] == (
        "December 5, 2026, 15:05 UTC: Cover.png downloaded.\n"
        "December 5, 2026, 16:05 UTC: Mix.wav downloaded."
    )
    assert said["uncategorized_text"] == (
        "Paid with the card ending 4242.\n"
        "December 5, 2026, 14:04 UTC: Accepted the lease's terms.\n"
        "December 5, 2026, 14:05 UTC: Order 12 paid.\n"
        "December 5, 2026, 15:05 UTC: Cover.png downloaded.\n"
        "December 5, 2026, 16:05 UTC: Mix.wav downloaded."
    )


def test_a_parcel_takes_the_address_and_only_once_it_was_sent() -> None:
    waiting = Proof(sold=("1 x Night Drive, Vinyl",), address=HOME, gaps=("It hasn't been sent",))
    said = _said(waiting, buyer=_buyer())
    # Not sent, so there's no parcel to show, and its address isn't called the card's.
    assert set(said) == {
        "product_description",
        "customer_name",
        "customer_email_address",
        "uncategorized_text",
    }
    assert "hasn't" not in " ".join(said.values())
    sent = Proof(address=HOME, shipped_at=MADE, carrier="USPS", tracking="9400")
    said = _said(sent)
    assert said == {
        "shipping_address": "1 Harbour St\nPortland, OR 97201\nUS",
        "shipping_carrier": "USPS",
        "shipping_tracking_number": "9400",
        "shipping_date": "December 5, 2026",
    }


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"city": "Leeds", "postal_code": "LS1 1AA", "country": "GB"}, "Leeds LS1 1AA\nGB"),
        ({"state": "OR"}, "OR"),
        ({"line1": " ", "city": None}, ""),
        ({}, ""),
        (None, ""),
    ],
)
def test_an_address_says_only_what_it_has(given: Any, said: str) -> None:
    assert _said(buyer=_buyer(address=given)).get("billing_address", "") == said


def test_what_happened_leaves_room_for_the_owner_s_words() -> None:
    long = Proof(delivered=tuple(Fact("x" * 100, MADE + timedelta(days=n)) for n in range(50)))
    story = _said(long, room=1_000)["uncategorized_text"]
    assert len(story) <= 1_000
    assert story.count("\n") == 6  # whole lines, the oldest first
    assert story.startswith("December 5, 2026")
    assert evidence.moment(datetime(2026, 1, 1, 1, tzinfo=timezone(timedelta(hours=2)))) == (
        "December 31, 2025, 23:00 UTC"
    )


def test_the_owner_s_words_go_ahead_of_what_happened() -> None:
    story = evidence.Part(evidence.STORY, "", "Order 12 paid.")
    name = evidence.Part("customer_name", "", "Ada Buyer")
    assert evidence.evidence([name, story], " Thanks. \n") == {
        "customer_name": "Ada Buyer",
        evidence.STORY: "Thanks.\n\nOrder 12 paid.",
    }
    assert evidence.evidence([], "Thanks.") == {evidence.STORY: "Thanks."}
    assert evidence.evidence([name], "  ") == {"customer_name": "Ada Buyer"}
    assert evidence.evidence([], "") == {}


def test_every_part_is_a_field_payments_sends() -> None:
    assert set(evidence.LABELS) <= set(payments.EVIDENCE)


def test_a_reason_stripe_adds_later_is_as_if_there_were_none() -> None:
    assert reasons.of("fraudulent").says == "They say it wasn't them"
    assert reasons.of("something_new") is reasons.GENERAL
    for each in reasons.REASONS.values():
        assert each.answers
        assert len(each.says) <= 40
