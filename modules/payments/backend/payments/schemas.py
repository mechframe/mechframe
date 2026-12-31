"""payments' settings, the types its public surface speaks, and its answers
and bodies (`dev plans/contracts/marketplace.md` §2 A, decision 0086).

`Settings` is the section `payments`. The key and the signing secret are
sealed and never answered or kept in a version. Every field is in
`OWN_ROUTE`: the kernel's Settings form can't change any of them, so only
payments' own routes do, for those who hold `payments.settings.manage`, the
key after Stripe has accepted it and a recent sign-in.

The dataclasses are what a selling module hands `payments.public.start` and
gets back: money in integer minor units of the site's currency, never a float.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from kernel import Answer, Id, When

#: A secret or restricted key, in either mode: the mode is the key's own word.
KEY = re.compile(r"(sk|rk)_(test|live)_[A-Za-z0-9]{8,240}")
SIGNING = re.compile(r"whsec_[A-Za-z0-9+/=_-]{8,240}")
CURRENCY = r"^[a-z]{3}$"
#: What a checkout is for: `<module>.<thing>:<id>`, as `shop.order:<uuid>`.
PURPOSE = re.compile(r"[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*:[A-Za-z0-9_-]{1,64}")
COUNTRY = re.compile(r"[A-Z]{2}")

MAX_NAME = 200
MAX_ADDRESS = 400
MAX_URL = 500
#: Stripe's own limits: 100 lines a session, 5 shipping options, an amount of at most 8 digits.
MAX_LINES = 100
MAX_RATES = 5
MAX_AMOUNT = 99_999_999
MAX_QUANTITY = 999

Mode = Literal["test", "live"]
StepKey = Literal["connect", "test_order", "notices", "details", "open"]


def key_problem(key: str) -> str | None:
    """Why a pasted value can't be a Stripe key, or None if it could be. The
    message never repeats the value: errors are shown, and can reach logs."""
    if any(character.isspace() for character in key):
        return "A key has no spaces or line breaks in it. Copy it again from Stripe."
    if key.startswith("pk_"):
        return "That's a publishable key. Paste a restricted key (rk_…) or a secret key (sk_…)."
    if KEY.fullmatch(key) is None:
        return (
            "That isn't a Stripe secret or restricted key: one starts rk_test_, rk_live_, "
            "sk_test_ or sk_live_."
        )
    return None


def signing_problem(secret: str) -> str | None:
    """Why a pasted value can't be a webhook's signing secret, or None."""
    if any(character.isspace() for character in secret):
        return "The signing secret has no spaces or line breaks in it. Copy it again from Stripe."
    if SIGNING.fullmatch(secret) is None:
        return "The signing secret starts whsec_: copy it from the webhook endpoint in Stripe."
    return None


def mode_of(key: str) -> Mode:
    """A key's mode, from its own words: `rk_live_…` is live."""
    return "live" if key.split("_")[1] == "live" else "test"


def _is_address(value: str) -> bool:
    return (
        value == ""
        or value.startswith(("https://", "http://"))
        or (value.startswith("/") and not value.startswith("//"))
    )


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    stripe_secret_key: SecretStr | None = None
    stripe_webhook_secret: SecretStr | None = None
    currency: str = Field(default="usd", pattern=CURRENCY)
    collect_tax: bool = False
    open: bool = False
    seller_name: str = Field(default="", max_length=MAX_NAME)
    seller_address: str = Field(default="", max_length=MAX_ADDRESS)
    policies_url: str = Field(default="", max_length=MAX_URL)

    @field_validator("stripe_secret_key")
    @classmethod
    def _could_be_a_key(cls, key: SecretStr | None) -> SecretStr | None:
        if key is not None and (problem := key_problem(key.get_secret_value())) is not None:
            raise ValueError(problem)
        return key

    @field_validator("stripe_webhook_secret")
    @classmethod
    def _could_be_a_secret(cls, secret: SecretStr | None) -> SecretStr | None:
        if (
            secret is not None
            and (problem := signing_problem(secret.get_secret_value())) is not None
        ):
            raise ValueError(problem)
        return secret

    @field_validator("policies_url")
    @classmethod
    def _an_address(cls, value: str) -> str:
        if not _is_address(value.strip()):
            raise ValueError("A page of this site (/policies) or an address starting https://.")
        return value.strip()


_ON_PAYMENTS = "Change it on Payments."
#: Every field is saved by payments' own routes only (decision 0086).
OWN_ROUTE = {
    "stripe_secret_key": "Connect Stripe on Payments: the key is checked with Stripe before it's kept.",
    "stripe_webhook_secret": "Connect Stripe on Payments.",
    "currency": _ON_PAYMENTS,
    "collect_tax": _ON_PAYMENTS,
    "open": "Open the Marketplace on Payments.",
    "seller_name": _ON_PAYMENTS,
    "seller_address": _ON_PAYMENTS,
    "policies_url": _ON_PAYMENTS,
}
#: The fields the money settings' save takes; the keys have their own route.
MONEY_FIELDS = ("currency", "collect_tax", "open", "seller_name", "seller_address", "policies_url")


# --- what a selling module hands payments, and gets back ----------------------------------


def _whole(value: object) -> bool:
    """An int and not a bool (Python's bool is an int): 2.0 or True never stands for 2."""
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class Line:
    """One line on Stripe's page, priced from the seller's own row."""

    name: str
    #: The unit price, in minor units (cents), more than 0.
    amount: int
    quantity: int = 1
    #: A picture's absolute address, or None.
    image: str | None = None

    def __post_init__(self) -> None:
        if not 1 <= len(self.name.strip()) <= MAX_NAME:
            raise ValueError(f"A line's name is 1 to {MAX_NAME} characters.")
        if not _whole(self.amount):
            raise ValueError("A line's amount is a whole number of minor units.")
        if not 1 <= self.amount <= MAX_AMOUNT:
            raise ValueError(f"A line's amount is 1 to {MAX_AMOUNT} minor units.")
        if not _whole(self.quantity) or not 1 <= self.quantity <= MAX_QUANTITY:
            raise ValueError(f"A line's quantity is 1 to {MAX_QUANTITY}.")
        if self.image is not None and (
            not self.image.startswith("https://") or len(self.image) > MAX_URL
        ):
            raise ValueError("A line's picture is an https address Stripe can fetch.")


@dataclass(frozen=True)
class Rate:
    """A shipping rate Stripe's page offers: a fixed amount and the days it takes."""

    label: str
    amount: int
    min_days: int
    max_days: int

    def __post_init__(self) -> None:
        if not 1 <= len(self.label.strip()) <= 100:
            raise ValueError("A rate's label is 1 to 100 characters.")
        if not _whole(self.amount) or not 0 <= self.amount <= MAX_AMOUNT:
            raise ValueError(f"A rate's amount is 0 to {MAX_AMOUNT} minor units.")
        if not (_whole(self.min_days) and _whole(self.max_days)) or not (
            1 <= self.min_days <= self.max_days <= 365
        ):
            raise ValueError("A rate takes 1 to 365 business days, the fewest first.")


@dataclass(frozen=True)
class Shipping:
    """Where it ships, and the rates the buyer picks from (at most 5)."""

    countries: tuple[str, ...]
    rates: tuple[Rate, ...]

    def __post_init__(self) -> None:
        if not self.countries or any(COUNTRY.fullmatch(each) is None for each in self.countries):
            raise ValueError("Shipping names its countries, two capital letters each (US, GB).")
        if not 1 <= len(self.rates) <= MAX_RATES:
            raise ValueError(f"Shipping offers 1 to {MAX_RATES} rates.")


@dataclass(frozen=True)
class Checkout:
    """A checkout started: send the buyer to `url` before `expires_at`."""

    id: str
    url: str
    expires_at: datetime


@dataclass(frozen=True)
class Paid:
    """A checkout as it stands, the amounts Stripe's once paid (None before)."""

    id: str
    purpose: str
    status: Literal["open", "paid", "expired"]
    live: bool
    currency: str
    subtotal: int | None
    shipping: int | None
    tax: int | None
    total: int | None
    paid_at: datetime | None


@dataclass(frozen=True)
class Buyer:
    """Who paid and where it goes, read from Stripe when asked: payments keeps none of it."""

    email: str
    name: str
    #: Stripe's address: line1, line2, city, state, postal_code, country.
    address: dict[str, Any] | None
    rate_label: str | None
    card_last4: str | None


@dataclass(frozen=True)
class Refund:
    id: str
    status: Literal["pending", "succeeded", "failed"]
    amount: int


@dataclass(frozen=True)
class Seller:
    """Who sells, for receipts: the money settings' words."""

    name: str
    address: str
    policies_url: str


# --- answers ----------------------------------------------------------------------------------


class Step(Answer):
    key: StepKey
    done: bool


class LastEvent(Answer):
    #: Stripe's event type, `checkout.session.completed`.
    type: str
    live: bool
    received_at: When


class PaymentsPage(Answer):
    """Payments, as its admin page draws it. Never a key: where it stands."""

    #: Both the key and the signing secret are kept and can be read.
    connected: bool
    #: A kept key can't be opened (ENCRYPTION_KEYS changed): connect again.
    unreadable: bool
    mode: Mode | None
    #: The key's last four characters, to tell keys apart.
    key_hint: str | None
    #: The address to give Stripe's webhook endpoint, and the events it sends.
    webhook_url: str
    events: list[str]
    open: bool
    currency: str
    #: A checkout exists, so the currency can't change.
    currency_fixed: bool
    collect_tax: bool
    seller_name: str
    seller_address: str
    policies_url: str
    #: The settings' version, for the money settings' save.
    version: int
    steps: list[Step]
    last_event: LastEvent | None


class NoticesChecked(Answer):
    """Whether Stripe lists an enabled endpoint at this site's address sending the events it needs."""

    ok: bool
    webhook_url: str
    #: What's wrong, in words, or None.
    problem: str | None
    #: The events the endpoint at this address doesn't send.
    missing: list[str]


class CheckoutAnswer(Answer):
    """A checkout, as a test page or a seller's own answer shows it."""

    id: Id
    purpose: str
    status: Literal["open", "paid", "expired"]
    live: bool
    currency: str
    subtotal: int | None
    shipping: int | None
    tax: int | None
    total: int | None
    paid_at: When | None


# --- bodies -----------------------------------------------------------------------------------


class Connect(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    secret_key: str = Field(min_length=1, max_length=300)
    webhook_secret: str = Field(min_length=1, max_length=300)


class MoneySave(BaseModel):
    """`{version, changes}`: the money settings changed on Payments, read at `version`."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=0)
    changes: dict[str, Any]


#: Stripe takes these whole, with no hundredths (docs.stripe.com/currencies). UGX
#: and ISK have none either, but it still takes those in hundredths.
WHOLE_CURRENCIES = frozenset(
    [
        "bif",
        "clp",
        "djf",
        "gnf",
        "jpy",
        "kmf",
        "krw",
        "mga",
        "pyg",
        "rwf",
        "vnd",
        "vuv",
        "xaf",
        "xof",
        "xpf",
    ]
)


def money(amount: int, currency: str) -> str:
    """An amount for a person to read: $49.99, 49.99 EUR, or 4,999 JPY."""
    if currency.lower() in WHOLE_CURRENCIES:
        return f"{amount:,} {currency.upper()}"
    whole = f"{amount / 100:,.2f}"
    return f"${whole}" if currency.lower() == "usd" else f"{whole} {currency.upper()}"
