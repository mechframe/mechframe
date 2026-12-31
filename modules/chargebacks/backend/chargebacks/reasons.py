"""What a buyer told their bank, in plain words: Stripe's reason for a dispute,
what it means, and what usually answers it (Stripe's own guide,
https://docs.stripe.com/disputes/categories, read 2026-12-31)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Reason:
    #: A few words, for the list and the notices.
    says: str
    #: What the bank is really asking.
    means: str
    #: What usually answers it, a line each.
    answers: tuple[str, ...]


REFUNDED = "That you already sent the money back, if you did."
WITHDREW = "A message where the buyer says they'll drop it."

GENERAL = Reason(
    "The bank didn't say why",
    "No reason came with this one. Ask the buyer why, then answer that.",
    ("What was sold, and that it reached them.", REFUNDED, WITHDREW),
)

REASONS: Mapping[str, Reason] = {
    "fraudulent": Reason(
        "They say it wasn't them",
        "The card's owner told their bank they didn't make this payment. Often that's true and "
        "someone else used their card, so these are the hardest to win.",
        (
            "What shows the card's owner made the payment: their name, their email address and "
            "where they bought it from.",
            "Proof that they opened or downloaded what they bought.",
            "A message where the buyer says it was them after all.",
            REFUNDED,
        ),
    ),
    "unrecognized": Reason(
        "They don't recognize it",
        "The buyer didn't know the name on their card statement. A bank treats it as if they'd "
        "said it wasn't them. Write to them first: it's often a mistake, and only they can tell "
        "their bank so.",
        (
            "What shows the card's owner made the payment: their name, their email address and "
            "where they bought it from.",
            "A message where the buyer says they know it after all.",
            REFUNDED,
        ),
    ),
    "product_not_received": Reason(
        "They say it never came",
        "The buyer says what they paid for never reached them.",
        (
            "Proof that it did: the parcel's tracking, or when the files were downloaded.",
            "That the day you said it would come by hasn't passed yet.",
            REFUNDED,
            WITHDREW,
        ),
    ),
    "product_unacceptable": Reason(
        "They say it wasn't as described",
        "The buyer has it, and says it was damaged, didn't work, or wasn't what the page said.",
        (
            "What the page said about it when they bought it.",
            "Messages or photos that show it wasn't damaged or broken.",
            REFUNDED,
            WITHDREW,
        ),
    ),
    "credit_not_processed": Reason(
        "They say they're owed a refund",
        "The buyer says they sent it back or canceled, and never had their money back.",
        (
            "Your refund policy, and where they saw it before paying.",
            "Why it doesn't cover this one.",
            REFUNDED,
            WITHDREW,
        ),
    ),
    "duplicate": Reason(
        "They say they paid twice",
        "The buyer says they were charged more than once for the same thing.",
        (
            "The payments side by side, each for something different.",
            "That you already sent one of them back, if you did.",
            WITHDREW,
        ),
    ),
    "subscription_canceled": Reason(
        "They say they'd canceled",
        "The buyer says they were charged again after they canceled.",
        (
            "That it hadn't been canceled, and how they could have.",
            REFUNDED,
            WITHDREW,
        ),
    ),
    "noncompliant": Reason(
        "The bank says it broke Visa's rules",
        "This kind is between the banks. Stripe charges an extra fee to argue one, which it gives "
        "back if you win, so read what Stripe says about it before you answer.",
        ("Whatever answers the rule the bank names in Stripe.", REFUNDED),
    ),
    "general": GENERAL,
}


def of(reason: str) -> Reason:
    """What Stripe's `reason` means. One it adds later is as if the bank gave none."""
    return REASONS.get(reason, GENERAL)
