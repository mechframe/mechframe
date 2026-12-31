"""The proof as a bank reads it (`dev plans/contracts/chargebacks.md` §4): what
the modules know of the sale (`kernel.proof`) and who Stripe says paid, laid
out in Stripe's own fields.

`parts` is what the page shows, and `evidence` is made from those same parts,
so what goes to Stripe is what the owner read. Only what happened is in them:
what a module hasn't done yet (`Proof.gaps`) is told to the owner alone.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from payments import public as payments

from kernel import proof

#: The field the owner's words share with what happened, in order.
STORY = "uncategorized_text"

#: Stripe's fields and what the page calls each, in the order they're read.
LABELS: Mapping[str, str] = {
    "product_description": "What was sold",
    "customer_name": "The buyer's name",
    "customer_email_address": "The buyer's email address",
    "customer_purchase_ip": "Where they bought it from (IP address)",
    "billing_address": "Their billing address",
    "service_date": "When they could first use it",
    "access_activity_log": "What they opened or asked to download",
    "shipping_address": "Where it was sent",
    "shipping_carrier": "Who carried it",
    "shipping_tracking_number": "Its tracking",
    "shipping_date": "When it was sent",
    STORY: "What happened, in order",
}


@dataclass(frozen=True)
class Part:
    key: str
    label: str
    text: str


def day(at: datetime) -> str:
    at = at.astimezone(UTC)
    return f"{at:%B} {at.day}, {at.year}"


def moment(at: datetime) -> str:
    """A time a bank anywhere can read: December 5, 2026, 14:05 UTC."""
    return f"{day(at)}, {at.astimezone(UTC):%H:%M} UTC"


def _address(given: Mapping[str, Any] | None) -> str:
    """Stripe's address (line1, line2, city, state, postal_code, country), as on a parcel."""
    if not given:
        return ""

    def said(name: str) -> str:
        return str(given.get(name) or "").strip()

    town = " ".join(
        each
        for each in (
            f"{said('city')}," if said("city") and said("state") else said("city"),
            said("state"),
            said("postal_code"),
        )
        if each
    )
    return "\n".join(each for each in (said("line1"), said("line2"), town, said("country")) if each)


def _lines(facts: Sequence[proof.Fact], most: int) -> str:
    """The facts in the order they happened, those with no time first, as many as fit."""
    told: list[str] = []
    room = most
    for fact in sorted(facts, key=lambda each: (each.at is not None, each.at or datetime.min)):
        line = f"{moment(fact.at)}: {fact.words}." if fact.at else f"{fact.words}."
        room -= len(line) + 1
        if room < 0:
            break
        told.append(line)
    return "\n".join(told)


def parts(given: proof.Given, buyer: payments.Buyer | None, *, room: int) -> list[Part]:
    """What there is to show, a part for each of Stripe's fields that has
    something. `room` is what the owner's words may leave the story."""
    proofs = [each for _, each in given.proofs]
    parcel = next((each for each in proofs if each.address or each.shipped_at), None)
    used = [fact for each in proofs for fact in each.used]
    delivered = [fact for each in proofs for fact in each.delivered]
    story = [*delivered, *used, *(fact for each in proofs for fact in each.agreed)]
    if buyer and buyer.card_last4:
        story.append(proof.Fact(f"Paid with the card ending {buyer.card_last4}"))
    begun = [fact.at for fact in delivered if fact.at is not None]
    said: dict[str, str] = {
        "product_description": "\n".join(line for each in proofs for line in each.sold),
        "customer_name": buyer.name if buyer else "",
        "customer_email_address": buyer.email if buyer else "",
        "customer_purchase_ip": next((each.ip for each in proofs if each.ip), ""),
        # Stripe gives one address: the parcel's when there was one.
        "billing_address": _address(buyer.address) if buyer and parcel is None else "",
        "service_date": day(min(begun)) if begun and parcel is None else "",
        "access_activity_log": _lines(used, payments.MAX_FIELD),
        STORY: _lines(story, room),
    }
    if parcel is not None and parcel.shipped_at is not None:
        said |= {
            "shipping_address": _address(parcel.address),
            "shipping_carrier": parcel.carrier or "",
            "shipping_tracking_number": parcel.tracking or "",
            "shipping_date": day(parcel.shipped_at),
        }
    return [
        Part(key, label, text[: payments.MAX_FIELD])
        for key, label in LABELS.items()
        if (text := said.get(key, "").strip())
    ]


def evidence(shown: Sequence[Part], words: str) -> dict[str, str]:
    """`shown` as Stripe takes it, the owner's own words ahead of what happened."""
    found = {part.key: part.text for part in shown}
    story = "\n\n".join(each for each in (words.strip(), found.get(STORY, "")) if each)
    if story:
        found[STORY] = story
    return found


__all__ = ["LABELS", "STORY", "Part", "day", "evidence", "moment", "parts"]
