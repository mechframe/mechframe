"""payments' work (`dev plans/contracts/marketplace.md` §2 A, decision 0086).

**Starting.** `start` makes a Stripe Checkout Session from the seller's own
lines, card only, expiring in 31 minutes (Stripe takes 30 at least, counted by
its own clock), and adds its row to the seller's transaction: a start whose
transaction is rolled back keeps no checkout, and the session Stripe made then
lapses with nobody sent to it. `end` ends an open one early, Stripe's session
expired before its row, so a seller gives back what it held only for a page
that can't be paid. It refuses with 503 `payments.not_connected`
before anything's asked of Stripe, and `payments.closed` unless the
Marketplace is open or the person may make a test order (the lock
`payments.test_order`, which only an owner and `payments.settings.manage`
open: `kernel.entitlements`). Stripe's refusal is 502 `payments.stripe_failed`.

**Notices.** `receive` takes a notice only when its signature is the kept
signing secret's within 300 s of the kernel's clock, then keeps the event's id:
a second delivery finds it kept and changes nothing. The eight events it acts
on, in the caller's one transaction:

- `checkout.session.completed`: the checkout `paid`, with Stripe's amounts
  and payment, and `payments.checkout.completed`;
- `checkout.session.expired`: an open checkout `expired`, and its event;
- `charge.refunded`: the charge's refunds read from Stripe, each first seen
  `succeeded` kept and its `payments.refund.issued` emitted;
- `refund.updated` and `refund.failed`: the refund read again from Stripe, a
  pending one settled, a failed one kept failed (the Dashboard asks for the owner);
- `charge.dispute.created`, `.updated` and `.closed`: a buyer's bank asks about
  the payment, takes it back, or decides (`payments.disputes`).

Notices can come in any order: a refund heard before its payment completes the
checkout from Stripe's session first. A notice about a payment this site has
no row of (a start rolled back, another site's) is kept and ignored.

**Refunds.** `refund` refunds the whole payment once: the checkout row is
locked first, as the notice's handler locks it, so whichever sees a refund
succeed first emits its event and the other finds it done. While one is
pending, or once all of it is back, a call answers that refund; after a part
refunded in Stripe's dashboard, it refunds what's left. A payment the buyer's
bank has isn't refunded: Stripe refuses it, and they would be paid twice.

**The currency** holds for every checkout made in it: `start` holds
`CURRENCY_LOCK` shared to its caller's commit, and a currency change holds it
alone from its check for a checkout to its save.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from pydantic import ValidationError
from sqlalchemy import delete, exists, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from kernel import (
    Problem,
    attention,
    audit,
    clock,
    copies,
    crypto,
    email,
    entitlements,
    events,
    setup,
)
from kernel import settings as module_settings
from payments import stripe_api
from payments.events import CheckoutCompleted, CheckoutExpired, RefundIssued
from payments.models import Checkout, Dispute, Event, Refund
from payments.schemas import (
    MONEY_FIELDS,
    PURPOSE,
    Buyer,
    Line,
    Mode,
    Paid,
    Seller,
    Settings,
    Shipping,
    key_problem,
    mode_of,
    signing_problem,
)
from payments.schemas import Checkout as Started
from payments.schemas import Refund as Refunded

log = logging.getLogger(__name__)

MODULE = "payments"
SECRETS = ("stripe_secret_key", "stripe_webhook_secret")
PERMISSION = "payments.settings.manage"
#: The lock a checkout passes while the Marketplace is closed: a test order.
TEST_ORDER = "payments.test_order"
#: A buyer's bank taking a payment back (decision 0153).
DISPUTE_EVENTS = ("charge.dispute.created", "charge.dispute.updated", "charge.dispute.closed")
#: The notices payments acts on: the endpoint at this site must send them.
EVENTS = (
    "checkout.session.completed",
    "checkout.session.expired",
    "charge.refunded",
    # A refund that starts pending, or fails after it succeeded, ends by one of these.
    "refund.updated",
    "refund.failed",
    *DISPUTE_EVENTS,
)
WEBHOOK_PATH = "/api/payments/webhooks/stripe"
ADMIN_PATH = "/admin/payments"
#: Stripe's own window for a notice's signature, in seconds.
TOLERANCE_SECONDS = 300
#: How long a checkout stays open: Stripe's 30 minutes, and one for the clocks.
LIFETIME = timedelta(minutes=31)
#: An open checkout this long past its end with no notice means notices may be failing.
LAPSED = timedelta(hours=1)
KEEP_EVENTS = timedelta(days=30)
#: How long a failed refund stays on the Dashboard while nothing has refunded its checkout.
FAILED_SHOWN = timedelta(days=30)
#: payments' advisory lock on the currency: a checkout being started holds it
#: shared, from reading the currency to its caller's commit; a currency change
#: holds it alone, from its check for a checkout to its save (CodeRabbit on #211).
CURRENCY_LOCK = {"class": 84712086, "id": 1}
#: payments' advisory lock on its settings: a key's change and a save of the
#: money settings each hold it from their read to their caller's commit, so the
#: Marketplace opens only on the key and details its steps were read with
#: (CodeRabbit on #318). Taken after CURRENCY_LOCK where both are.
SETTINGS_LOCK = {"class": 84712086, "id": 2}

NOT_CONNECTED = "The Marketplace can't take payments yet: Stripe isn't connected."
#: On a test copy of the site (decision 0168): a real card is charged on the live one alone.
NO_LIVE_KEY = (
    "This is a test copy of the site, so it takes a test key only: one starts rk_test_ or sk_test_."
)
CLOSED = "The Marketplace is opening soon: it isn't taking orders yet."
UNREADABLE = (
    "The kept Stripe key can't be read: the site's encryption keys changed. Connect Stripe again."
)


# --- what's kept ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Keys:
    secret_key: str
    webhook_secret: str

    @property
    def mode(self) -> Mode:
        return mode_of(self.secret_key)


@dataclass(frozen=True)
class State:
    """Payments' settings: the version, the plain fields, and the keys opened."""

    version: int
    settings: Settings
    #: Both the key and the signing secret are kept.
    kept: bool
    #: The two, opened; None when not kept or when they can't be opened.
    keys: Keys | None
    unreadable: bool


def _kept(values: dict[str, Any], name: str) -> bool:
    return bool((values.get(name) or {}).get("kept"))


async def state(db: AsyncSession) -> State:
    form = await module_settings.form(db, MODULE)
    values: dict[str, Any] = form["values"]
    plain = Settings.model_validate_json(
        json.dumps({name: values[name] for name in MONEY_FIELDS if name in values})
    )
    kept = _kept(values, "stripe_secret_key") and _kept(values, "stripe_webhook_secret")
    keys: Keys | None = None
    unreadable = False
    if kept:
        try:
            opened = cast(Settings, await module_settings.for_module(db, MODULE))
        except crypto.SealError:
            unreadable = True
        else:
            if opened.stripe_secret_key is not None and opened.stripe_webhook_secret is not None:
                keys = Keys(
                    opened.stripe_secret_key.get_secret_value(),
                    opened.stripe_webhook_secret.get_secret_value(),
                )
    return State(form["version"], plain, kept, keys, unreadable)


async def _alone(db: AsyncSession) -> None:
    await db.execute(text("SELECT pg_advisory_xact_lock(:class, :id)"), SETTINGS_LOCK)


async def _keys(db: AsyncSession) -> Keys:
    found = await state(db)
    if found.keys is None:
        raise Problem(
            "payments.not_connected", 503, UNREADABLE if found.unreadable else NOT_CONNECTED
        )
    return found.keys


def _stripe_failed(error: stripe_api.Failed) -> Problem:
    if error.kind == "unreachable" or error.kind == "down":
        return Problem(
            "payments.stripe_failed", 502, "Stripe didn't answer. Try again in a moment."
        )
    return Problem("payments.stripe_failed", 502, f"Stripe refused it: {error}")


def _absolute(path: str) -> str:
    if not path.startswith("/") or path.startswith("//"):
        raise ValueError(f"{path!r} isn't a path on this site.")
    return email.site_url().rstrip("/") + path


def webhook_url() -> str:
    return _absolute(WEBHOOK_PATH)


# --- the public surface -----------------------------------------------------------------------


async def connected(db: AsyncSession) -> bool:
    return (await state(db)).keys is not None


async def is_open(db: AsyncSession) -> bool:
    return (await state(db)).settings.open


async def currency(db: AsyncSession) -> str:
    return (await state(db)).settings.currency


async def seller(db: AsyncSession) -> Seller:
    found = (await state(db)).settings
    return Seller(found.seller_name, found.seller_address, found.policies_url)


async def _may_test(db: AsyncSession, user_id: uuid.UUID | None) -> bool:
    if user_id is None:
        return False
    subject = entitlements.Subject(user_id, None)
    return (
        await entitlements.check(db, TEST_ORDER, "closed", subject, permission=PERMISSION)
        is not None
    )


def _session_params(
    checkout_id: uuid.UUID,
    *,
    purpose: str,
    lines: Sequence[Line],
    email_address: str | None,
    success_path: str,
    cancel_path: str,
    shipping: Shipping | None,
    settings: Settings,
    expires_at: datetime,
) -> dict[str, Any]:
    money = settings.currency
    items = []
    for line in lines:
        product: dict[str, Any] = {"name": line.name.strip()}
        if line.image is not None:
            product["images"] = [line.image]
        items.append(
            {
                "quantity": line.quantity,
                "price_data": {
                    "currency": money,
                    "unit_amount": line.amount,
                    "product_data": product,
                },
            }
        )
    params: dict[str, Any] = {
        "mode": "payment",
        "payment_method_types": ["card"],
        "line_items": items,
        "success_url": _absolute(success_path),
        "cancel_url": _absolute(cancel_path),
        "expires_at": int(expires_at.timestamp()),
        "client_reference_id": str(checkout_id),
        "metadata": {"checkout_id": str(checkout_id), "purpose": purpose},
        "payment_intent_data": {"metadata": {"checkout_id": str(checkout_id), "purpose": purpose}},
        "automatic_tax": {"enabled": settings.collect_tax},
    }
    if email_address:
        params["customer_email"] = email_address
    if shipping is not None:
        params["shipping_address_collection"] = {"allowed_countries": list(shipping.countries)}
        params["shipping_options"] = [
            {
                "shipping_rate_data": {
                    "type": "fixed_amount",
                    "display_name": rate.label.strip(),
                    "fixed_amount": {"amount": rate.amount, "currency": money},
                    "delivery_estimate": {
                        "minimum": {"unit": "business_day", "value": rate.min_days},
                        "maximum": {"unit": "business_day", "value": rate.max_days},
                    },
                }
            }
            for rate in shipping.rates
        ]
    if settings.seller_name.strip() and settings.policies_url:
        params["custom_text"] = {
            "submit": {
                "message": (
                    f"Sold by {settings.seller_name.strip()}. Shipping, returns and refunds: "
                    f"{_policies(settings.policies_url)}"
                )[:1200]
            }
        }
    return params


def _policies(url: str) -> str:
    return _absolute(url) if url.startswith("/") else url


async def start(
    db: AsyncSession,
    *,
    purpose: str,
    lines: Sequence[Line],
    user_id: uuid.UUID | None,
    email: str | None,
    success_path: str,
    cancel_path: str,
    shipping: Shipping | None = None,
) -> Started:
    """A Stripe Checkout Session for `lines`, and its row in the caller's
    transaction, which the caller commits (or rolls back, keeping none)."""
    if PURPOSE.fullmatch(purpose) is None:
        raise ValueError(f"{purpose!r} isn't a purpose: <module>.<thing>:<id>.")
    if not 1 <= len(lines) <= 100:
        raise ValueError("A checkout has 1 to 100 lines.")
    # Held to the caller's commit, so the currency can't change under this checkout.
    await db.execute(text("SELECT pg_advisory_xact_lock_shared(:class, :id)"), CURRENCY_LOCK)
    found = await state(db)
    if found.keys is None:
        raise Problem(
            "payments.not_connected", 503, UNREADABLE if found.unreadable else NOT_CONNECTED
        )
    if not found.settings.open and not await _may_test(db, user_id):
        raise Problem("payments.closed", 503, CLOSED)
    checkout_id = uuid.uuid4()
    now = clock.now()
    params = _session_params(
        checkout_id,
        purpose=purpose,
        lines=lines,
        email_address=email,
        success_path=success_path,
        cancel_path=cancel_path,
        shipping=shipping,
        settings=found.settings,
        expires_at=now + LIFETIME,
    )
    try:
        made = await stripe_api.create_session(
            found.keys.secret_key, params, idempotency_key=f"payments-checkout-{checkout_id}"
        )
    except stripe_api.Failed as error:
        raise _stripe_failed(error) from None
    expires_at = datetime.fromtimestamp(made.expires_at, UTC)
    db.add(
        Checkout(
            id=checkout_id,
            provider_id=made.id,
            purpose=purpose,
            live=made.live,
            status="open",
            currency=found.settings.currency,
            user_id=user_id,
            created_at=now,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return Started(str(checkout_id), made.url, expires_at)


async def _checkout(db: AsyncSession, checkout_id: str, *, lock: bool = False) -> Checkout:
    try:
        wanted = uuid.UUID(checkout_id)
    except ValueError:
        raise Problem("payments.not_found", 404, "There's no such checkout.") from None
    statement = select(Checkout).where(Checkout.id == wanted)
    if lock:
        statement = statement.with_for_update()
    found = await db.scalar(statement.execution_options(populate_existing=True))
    if found is None:
        raise Problem("payments.not_found", 404, "There's no such checkout.")
    return found


def _paid(row: Checkout) -> Paid:
    return Paid(
        id=str(row.id),
        purpose=row.purpose,
        status=cast(Any, row.status),
        live=row.live,
        currency=row.currency,
        subtotal=row.subtotal,
        shipping=row.shipping,
        tax=row.tax,
        total=row.total,
        paid_at=row.paid_at,
    )


async def checkout(db: AsyncSession, checkout_id: str) -> Paid:
    return _paid(await _checkout(db, checkout_id))


async def details(db: AsyncSession, checkout_id: str) -> Buyer:
    """The buyer, as Stripe has them: payments keeps no one's address."""
    row = await _checkout(db, checkout_id)
    keys = await _keys(db)
    try:
        found = await stripe_api.session(keys.secret_key, row.provider_id)
    except stripe_api.Failed as error:
        raise _stripe_failed(error) from None
    customer = found.get("customer_details") or {}
    shipped = (found.get("collected_information") or {}).get("shipping_details") or {}
    cost = found.get("shipping_cost") or {}
    rate = cost.get("shipping_rate")
    payment = found.get("payment_intent")
    charge = payment.get("latest_charge") if isinstance(payment, dict) else None
    card = (
        ((charge or {}).get("payment_method_details") or {}).get("card")
        if isinstance(charge, dict)
        else None
    )
    return Buyer(
        email=str(customer.get("email") or found.get("customer_email") or ""),
        name=str(shipped.get("name") or customer.get("name") or ""),
        address=shipped.get("address") or customer.get("address"),
        rate_label=rate.get("display_name") if isinstance(rate, dict) else None,
        card_last4=(card or {}).get("last4"),
    )


async def end(db: AsyncSession, checkout_id: str) -> bool:
    """An open checkout ended early (`dev plans/contracts/shop-stock-hold.md`):
    Stripe expires its session first, so its page can't be paid from then on,
    then the row is `expired` and `payments.checkout.expired` emitted once, in
    the caller's transaction, as Stripe's own notice would. False, changing
    nothing, when the row isn't open or Stripe won't end it (paid meanwhile, or
    unreachable): the seller keeps what it holds until Stripe's notice. A session
    Stripe has ended already (its deadline passed, or an earlier end whose
    transaction rolled back), its notice not here yet, is refused, read and found
    `expired`: the row follows it now. The notice, when it comes, finds the row
    not open."""
    row = await _checkout(db, checkout_id, lock=True)
    if row.status != "open":
        return False
    found = await state(db)
    if found.keys is None:
        return False
    try:
        await stripe_api.expire_session(found.keys.secret_key, row.provider_id)
    except stripe_api.Failed as error:
        if error.kind != "invalid" or not await _ended_at_stripe(found.keys, row.provider_id):
            log.warning(
                "Stripe didn't end a checkout early: %s",
                error.kind,
                extra={"checkout": checkout_id},
            )
            return False
    row.status = "expired"
    await db.flush()
    await events.emit(
        db,
        "payments.checkout.expired",
        CheckoutExpired(checkout_id=str(row.id), purpose=row.purpose),
    )
    return True


async def _ended_at_stripe(keys: Keys, session_id: str) -> bool:
    """Whether Stripe has the session `expired`: a refusal to end it was for one
    ended already, not one that's paid."""
    try:
        session = await stripe_api.session(keys.secret_key, session_id)
    except stripe_api.Failed:
        return False
    return session.get("status") == "expired"


def _refunded(row: Refund) -> Refunded:
    return Refunded(str(row.id), cast(Any, row.status), row.amount)


def _disputed(bank: str) -> Problem:
    return Problem(
        "payments.disputed",
        409,
        (
            "The buyer's bank gave them this money back, so there's nothing to refund here."
            if bank == "lost"
            else "The buyer's bank has this payment while it decides, so it can't be refunded."
        ),
    )


async def refund(db: AsyncSession, checkout_id: str, *, by: uuid.UUID | None) -> Refunded:
    """The whole payment back, once. While a refund is under way, or once all of
    it is back, a call answers that refund; after a part refunded in Stripe's
    dashboard, it refunds what's left (Stripe's refund without an amount)."""
    row = await _checkout(db, checkout_id, lock=True)
    if row.status != "paid" or row.payment_ref is None:
        raise Problem("payments.not_paid", 409, "Only a paid checkout can be refunded.")
    earlier = list(
        await db.scalars(
            select(Refund).where(Refund.checkout_id == row.id).order_by(Refund.created_at)
        )
    )
    pending = [each for each in earlier if each.status == "pending"]
    if pending:
        return _refunded(pending[0])
    succeeded = [each for each in earlier if each.status == "succeeded"]
    if succeeded and (row.total is None or sum(each.amount for each in succeeded) >= row.total):
        return _refunded(succeeded[-1])
    from payments import disputes  # it reads this file

    bank = await disputes.bank_has(db, row.id)
    if bank is not None:
        raise _disputed(bank)
    keys = await _keys(db)
    try:
        made = await stripe_api.refund(
            keys.secret_key,
            payment=row.payment_ref,
            # A failed one may be tried again, under a key of its own.
            idempotency_key=f"payments-refund-{row.id}-{len(earlier)}",
            metadata={"checkout_id": str(row.id), "purpose": row.purpose},
        )
    except stripe_api.Failed as error:
        if error.code == "charge_already_refunded":
            raise Problem(
                "payments.already_refunded",
                409,
                "Stripe says it's already refunded: its notice will show it here in a moment.",
            ) from None
        if error.code == "charge_disputed":  # its notice isn't here yet
            raise _disputed("open") from None
        raise _stripe_failed(error) from None
    status = (
        "failed"
        if made.status in ("failed", "canceled")
        else made.status if made.status in ("pending", "succeeded") else "pending"
    )
    kept = Refund(
        id=uuid.uuid4(),
        checkout_id=row.id,
        provider_id=made.id,
        amount=made.amount,
        status="pending",
        by=by,
        created_at=clock.now(),
    )
    db.add(kept)
    await db.flush()
    if status == "succeeded":
        await _settle(db, row, kept)
    elif status == "failed":
        kept.status = "failed"
        kept.settled_at = clock.now()
    audit.record(db, "payments.refund.made", actor=by, target=("payments.checkout", row.id))
    return _refunded(kept)


async def _settle(db: AsyncSession, row: Checkout, refund_row: Refund) -> None:
    """The refund succeeded: kept so, and its event emitted, once."""
    refund_row.status = "succeeded"
    refund_row.settled_at = clock.now()
    await db.flush()
    back = await db.scalar(
        select(func.coalesce(func.sum(Refund.amount), 0)).where(
            Refund.checkout_id == row.id, Refund.status == "succeeded"
        )
    )
    await events.emit(
        db,
        "payments.refund.issued",
        RefundIssued(
            refund_id=str(refund_row.id),
            checkout_id=str(row.id),
            purpose=row.purpose,
            amount=refund_row.amount,
            full=row.total is not None and int(back or 0) >= row.total,
        ),
    )


# --- Stripe's notices -------------------------------------------------------------------------


async def receive(db: AsyncSession, payload: bytes, signature: str | None) -> str:
    """A notice from Stripe, checked and handled in the caller's transaction:
    `handled`, `ignored` (not one payments acts on) or `repeat`. 400
    `payments.bad_signature` for one not signed by the kept secret in time."""
    found = await state(db)
    if found.keys is None or not stripe_api.verified(
        payload,
        signature,
        found.keys.webhook_secret,
        now=clock.now(),
        tolerance=TOLERANCE_SECONDS,
    ):
        raise Problem(
            "payments.bad_signature", 400, "This notice isn't signed by Stripe for this site."
        )
    try:
        event = json.loads(payload)
        event_id, kind = str(event["id"]), str(event["type"])
        data = event["data"]["object"]
        if not isinstance(data, dict):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        raise Problem("payments.bad_event", 400, "This notice isn't one Stripe sends.") from None
    kept = await db.execute(
        insert(Event)
        .values(
            provider_id=event_id[:255],
            type=kind[:100],
            live=bool(event.get("livemode")),
            received_at=clock.now(),
        )
        .on_conflict_do_nothing(index_elements=["provider_id"])
        .returning(Event.provider_id)
    )
    if kept.first() is None:
        return "repeat"
    if kind == "checkout.session.completed":
        await _completed(db, data)
    elif kind == "checkout.session.expired":
        await _expired(db, data)
    elif kind == "charge.refunded":
        await _charge_refunded(db, data, found.keys)
    elif kind in ("refund.updated", "refund.failed"):
        await _refund_changed(db, data, found.keys)
    elif kind in DISPUTE_EVENTS:
        from payments import disputes  # it reads this file

        told = event.get("created")
        known = isinstance(told, int) and not isinstance(told, bool) and 0 < told < 2**33
        told_at = datetime.fromtimestamp(told, UTC) if known else clock.now()
        await disputes.heard(db, data, told_at, found.keys)
    else:
        return "ignored"
    return "handled"


async def _by_session(db: AsyncSession, session_id: Any) -> Checkout | None:
    if not isinstance(session_id, str):
        return None
    found = await db.scalar(
        select(Checkout)
        .where(Checkout.provider_id == session_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if found is None:
        log.warning(
            "A notice named a checkout this site didn't keep.", extra={"session": session_id[:80]}
        )
    return found


async def _completed(db: AsyncSession, session: dict[str, Any]) -> None:
    row = await _by_session(db, session.get("id"))
    if row is None or row.status != "open":
        return
    if session.get("payment_status") != "paid":
        log.warning("A completed checkout wasn't paid.", extra={"checkout": str(row.id)})
        return
    totals = session.get("total_details") or {}
    row.status = "paid"
    row.currency = str(session.get("currency") or row.currency)
    row.subtotal = int(session["amount_subtotal"])
    row.shipping = int(totals.get("amount_shipping") or 0)
    row.tax = int(totals.get("amount_tax") or 0)
    row.total = int(session["amount_total"])
    row.payment_ref = stripe_api.id_of(session.get("payment_intent"))
    row.live = bool(session.get("livemode"))
    row.paid_at = clock.now()
    await db.flush()
    await events.emit(
        db,
        "payments.checkout.completed",
        CheckoutCompleted(checkout_id=str(row.id), purpose=row.purpose),
    )


async def _expired(db: AsyncSession, session: dict[str, Any]) -> None:
    row = await _by_session(db, session.get("id"))
    if row is None or row.status != "open":
        return
    row.status = "expired"
    await db.flush()
    await events.emit(
        db,
        "payments.checkout.expired",
        CheckoutExpired(checkout_id=str(row.id), purpose=row.purpose),
    )


async def _checkout_of(db: AsyncSession, payment: str, keys: Keys) -> Checkout | None:
    """The checkout that took `payment`, locked, or None for a payment this site
    didn't take. Stripe doesn't promise its notices' order: when a refund's or a dispute's comes
    before the payment's, the checkout is still open with no payment, so its
    session is read from Stripe and completed first. A Stripe that can't answer
    raises, so the notice isn't kept and Stripe sends it again later."""
    row = await db.scalar(
        select(Checkout)
        .where(Checkout.payment_ref == payment)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is not None:
        return row
    try:
        session = await stripe_api.session_of_payment(keys.secret_key, payment)
    except stripe_api.Failed as error:
        raise _stripe_failed(error) from None
    if session is None:
        log.warning("A refund or a dispute named a payment this site didn't take.")
        return None
    found = await _by_session(db, session.get("id"))
    if found is None:
        return None
    if found.status == "open":
        await _completed(db, session)
    return found if found.payment_ref == payment else None


async def _take(db: AsyncSession, row: Checkout, made: stripe_api.MadeRefund) -> None:
    """A refund as Stripe has it now: kept and its event emitted the first time
    it's seen succeeded; kept failed when it fails, even after it succeeded (a card
    refund can) or when failed is the first this site hears of it (one made in
    Stripe's dashboard), which the Dashboard shows. A failed one never succeeds
    again, and a pending one this site didn't ask for waits for its end."""
    known = await db.scalar(
        select(Refund)
        .where(Refund.provider_id == made.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if made.status == "succeeded":
        if known is None:
            known = Refund(
                id=uuid.uuid4(),
                checkout_id=row.id,
                provider_id=made.id,
                amount=made.amount,
                status="pending",
                by=None,
                created_at=clock.now(),
            )
            db.add(known)
            await db.flush()
        if known.status == "pending":
            await _settle(db, row, known)
    elif made.status in ("failed", "canceled"):
        if known is None:
            db.add(
                Refund(
                    id=uuid.uuid4(),
                    checkout_id=row.id,
                    provider_id=made.id,
                    amount=made.amount,
                    status="failed",
                    by=None,
                    created_at=clock.now(),
                    settled_at=clock.now(),
                )
            )
        elif known.status != "failed":
            known.status = "failed"
            known.settled_at = clock.now()
        else:
            return
        await db.flush()
        log.warning("A refund failed at Stripe.", extra={"checkout": str(row.id)})


async def _charge_refunded(db: AsyncSession, charge: dict[str, Any], keys: Keys) -> None:
    payment = stripe_api.id_of(charge.get("payment_intent"))
    charge_id = charge.get("id")
    if payment is None or not isinstance(charge_id, str):
        return
    row = await _checkout_of(db, payment, keys)
    if row is None:
        return
    try:
        listed = await stripe_api.refunds_of(keys.secret_key, charge_id)
    except stripe_api.Failed as error:
        # Raised, so the notice isn't kept and Stripe sends it again later.
        raise _stripe_failed(error) from None
    for made in listed:
        await _take(db, row, made)


async def _refund_changed(db: AsyncSession, refund: dict[str, Any], keys: Keys) -> None:
    """`refund.updated` or `refund.failed`: the refund read again from Stripe, since
    notices can arrive out of order and only Stripe's refund says how it stands."""
    refund_id = refund.get("id")
    payment = stripe_api.id_of(refund.get("payment_intent"))
    if not isinstance(refund_id, str) or payment is None:
        return
    row = await _checkout_of(db, payment, keys)
    if row is None:
        return
    try:
        made = await stripe_api.refund_of(keys.secret_key, refund_id)
    except stripe_api.Failed as error:
        raise _stripe_failed(error) from None
    await _take(db, row, made)


# --- the admin page ---------------------------------------------------------------------------


async def _steps(db: AsyncSession, found: State) -> list[dict[str, Any]]:
    # An order and a notice each count in the key's own mode: a test order proves
    # nothing of a live key (the owner, 2026-12-27).
    mode = found.keys.mode if found.keys is not None else None
    tested = mode is not None and await db.scalar(
        select(exists().where(Checkout.status == "paid", Checkout.live.is_(mode == "live")))
    )
    heard = mode is not None and await db.scalar(
        select(exists().where(Event.live.is_(mode == "live")))
    )
    details_done = bool(
        found.settings.seller_name.strip() and found.settings.seller_address.strip()
    )
    return [
        {"key": "connect", "done": found.keys is not None},
        {"key": "test_order", "done": bool(tested)},
        {"key": "notices", "done": bool(heard)},
        {"key": "details", "done": details_done},
        {"key": "open", "done": found.settings.open},
    ]


async def page(db: AsyncSession) -> dict[str, Any]:
    found = await state(db)
    cfg = found.settings
    last = await db.scalar(select(Event).order_by(Event.received_at.desc()).limit(1))
    fixed = await db.scalar(select(exists().where(Checkout.id.is_not(None))))
    return {
        "connected": found.keys is not None,
        "unreadable": found.unreadable,
        "mode": found.keys.mode if found.keys is not None else None,
        "key_hint": found.keys.secret_key[-4:] if found.keys is not None else None,
        "webhook_url": webhook_url(),
        "events": list(EVENTS),
        "open": cfg.open,
        "currency": cfg.currency,
        "currency_fixed": bool(fixed),
        "collect_tax": cfg.collect_tax,
        "seller_name": cfg.seller_name,
        "seller_address": cfg.seller_address,
        "policies_url": cfg.policies_url,
        "version": found.version,
        "steps": await _steps(db, found),
        "last_event": (
            None
            if last is None
            else {"type": last.type, "live": last.live, "received_at": last.received_at.isoformat()}
        ),
    }


def _invalid(errors: dict[str, list[str]]) -> Problem:
    return Problem(
        "kernel.invalid_request", 422, "Some of what was sent isn't valid.", errors=errors
    )


def _key_refused(error: stripe_api.Failed, lacks: str) -> Problem:
    """Why the key isn't kept: Stripe refuses it, or it can't do what `lacks` says."""
    if error.kind == "refused":
        why = "Stripe doesn't accept this key. Copy it again from Stripe's Developers page."
    elif error.kind == "limited":
        why = f"Stripe accepts this key, but it can't {lacks}"
    else:
        return _stripe_failed(error)
    return Problem("payments.key_refused", 422, why)


async def connect(db: AsyncSession, *, secret_key: str, webhook_secret: str, by: uuid.UUID) -> None:
    """The key, once Stripe takes it for checkouts and refunds, and the signing secret, sealed."""
    errors: dict[str, list[str]] = {}
    if (problem := key_problem(secret_key.strip())) is not None:
        errors["secret_key"] = [problem]
    elif copies.quiet() and mode_of(secret_key.strip()) == "live":
        errors["secret_key"] = [NO_LIVE_KEY]
    if (problem := signing_problem(webhook_secret.strip())) is not None:
        errors["webhook_secret"] = [problem]
    if errors:
        raise _invalid(errors)
    try:
        await stripe_api.check_key(secret_key.strip())
    except stripe_api.Failed as error:
        raise _key_refused(error, "make checkouts. Give it the permissions listed here.") from None
    # Said now rather than at the first refund, long after the sales (PY15).
    try:
        await stripe_api.check_refunds(secret_key.strip())
    except stripe_api.Failed as error:
        raise _key_refused(
            error,
            "make refunds. In Stripe, set its Charges and refunds permission to Write.",
        ) from None
    await _alone(db)  # after Stripe answers: nobody waits on Stripe
    found = await state(db)
    await module_settings.save(
        db,
        MODULE,
        {"stripe_secret_key": secret_key.strip(), "stripe_webhook_secret": webhook_secret.strip()},
        version=found.version,
        by=by,
        via="payments.connect",
        commit=False,
    )
    audit.record(
        db, "payments.stripe.connected", actor=by, details={"mode": mode_of(secret_key.strip())}
    )


async def disconnect(db: AsyncSession, *, by: uuid.UUID) -> None:
    await _alone(db)
    found = await state(db)
    await module_settings.save(
        db,
        MODULE,
        {"stripe_secret_key": "", "stripe_webhook_secret": ""},
        version=found.version,
        by=by,
        via="payments.connect",
        commit=False,
    )
    audit.record(db, "payments.stripe.disconnected", actor=by)


async def check(db: AsyncSession) -> dict[str, Any]:
    """Whether Stripe lists an enabled endpoint at this site's address with the events it needs."""
    keys = await _keys(db)
    url = webhook_url()
    try:
        listed = await stripe_api.endpoints(keys.secret_key)
    except stripe_api.Failed as error:
        if error.kind == "limited":
            return {
                "ok": False,
                "webhook_url": url,
                "problem": "The key can't read webhook endpoints: give it Webhook Endpoints, Read.",
                "missing": list(EVENTS),
            }
        raise _stripe_failed(error) from None
    here = [each for each in listed if each["url"] == url]
    if not here:
        return {
            "ok": False,
            "webhook_url": url,
            "problem": "Stripe has no webhook endpoint at this site's address. Add one in Stripe's Developers page.",
            "missing": list(EVENTS),
        }
    best = min(here, key=lambda each: len(_missing(each["events"])) + (each["status"] != "enabled"))
    missing = _missing(best["events"])
    if best["status"] != "enabled":
        problem: str | None = "The endpoint at this site's address is switched off in Stripe."
    elif missing:
        problem = "The endpoint at this site's address doesn't send " + ", ".join(missing) + "."
    else:
        problem = None
    return {"ok": problem is None, "webhook_url": url, "problem": problem, "missing": missing}


def _missing(sent: list[str]) -> list[str]:
    return [] if "*" in sent else [each for each in EVENTS if each not in sent]


async def save_money(
    db: AsyncSession, *, version: int, changes: dict[str, Any], by: uuid.UUID
) -> None:
    unknown = sorted(set(changes) - set(MONEY_FIELDS))
    if unknown:
        raise _invalid({name: ["Not one of the money settings."] for name in unknown})
    if "currency" in changes:
        # Alone, to the save: no checkout can be in the middle of being made in the old one.
        await db.execute(text("SELECT pg_advisory_xact_lock(:class, :id)"), CURRENCY_LOCK)
    await _alone(db)
    found = await state(db)
    cfg = found.settings
    if (
        "currency" in changes
        and changes["currency"] != cfg.currency
        and await db.scalar(select(exists().where(Checkout.id.is_not(None))))
    ):
        raise Problem(
            "payments.currency_fixed",
            409,
            "The currency can't change once a checkout has been made in it.",
        )
    if changes.get("open") is True and not cfg.open:
        merged = {**cfg.model_dump(mode="json", exclude=set(SECRETS)), **changes}
        try:
            after = Settings.model_validate_json(json.dumps(merged))
        except (ValidationError, TypeError):
            after = cfg  # the save below refuses what isn't valid
        missing = [
            step["key"]
            for step in await _steps(
                db, State(found.version, after, found.kept, found.keys, found.unreadable)
            )
            if step["key"] != "open" and not step["done"]
        ]
        if missing:
            raise Problem(
                "payments.not_ready",
                409,
                "Finish the steps before the Marketplace opens: " + ", ".join(missing) + ".",
                errors={"open": [f"Not done yet: {', '.join(missing)}."]},
            )
    await module_settings.save(
        db, MODULE, changes, version=version, by=by, via="payments.money", commit=False
    )
    audit.record(db, "payments.settings.saved", actor=by, details={"changed": sorted(changes)})


# --- the Dashboard ----------------------------------------------------------------------------


async def lapsed_item(db: AsyncSession) -> attention.Item | None:
    """Open checkouts an hour past their end: Stripe's notices may not be arriving."""
    count = await db.scalar(
        select(func.count())
        .select_from(Checkout)
        .where(Checkout.status == "open", Checkout.expires_at < clock.now() - LAPSED)
    )
    if not count:
        return None
    what = (
        "A checkout lapsed with no notice from Stripe"
        if count == 1
        else f"{count} checkouts lapsed with no notice from Stripe"
    )
    return attention.Item(
        key="payments.notices",
        tone="warning",
        what=what,
        why=(
            "Stripe tells the site when a checkout is paid or lapses. When it doesn't, orders may be "
            "paid without the site knowing. Check the payment notices on Payments."
        ),
        label="Check the notices",
        to=ADMIN_PATH,
        permission=PERMISSION,
    )


async def refund_failed_item(db: AsyncSession) -> attention.Item | None:
    """Checkouts whose refund failed at Stripe lately, with none that succeeded since."""
    other = aliased(Refund)
    count = await db.scalar(
        select(func.count(func.distinct(Refund.checkout_id))).where(
            Refund.status == "failed",
            Refund.settled_at > clock.now() - FAILED_SHOWN,
            Refund.checkout_id.not_in(select(other.checkout_id).where(other.status == "succeeded")),
        )
    )
    if not count:
        return None
    what = "A refund failed at Stripe" if count == 1 else f"{count} refunds failed at Stripe"
    return attention.Item(
        key="payments.refund_failed",
        tone="danger",
        what=what,
        why=(
            "The buyer hasn't had their money back: Stripe returned it to your balance. Refund "
            "them again from the order, or another way, and tell them."
        ),
        label="Open Payments",
        to=ADMIN_PATH,
        permission=PERMISSION,
    )


CONNECT = setup.Step(
    key="payments.connect",
    title="Connect Stripe",
    why="Stripe takes the Marketplace's payments: card details never touch this site.",
    link=ADMIN_PATH,
    permission=PERMISSION,
    done=connected,
)


# --- upkeep -----------------------------------------------------------------------------------


async def prune_events(db: AsyncSession) -> int:
    """Notices' ids older than 30 days, but the newest of each mode (the page's last notice)."""
    newest = (
        select(Event.live, func.max(Event.received_at).label("newest"))
        .group_by(Event.live)
        .subquery()
    )
    kept = select(Event.provider_id).join(
        newest, (Event.live == newest.c.live) & (Event.received_at == newest.c.newest)
    )
    gone = await db.execute(
        delete(Event)
        .where(Event.received_at < clock.now() - KEEP_EVENTS, Event.provider_id.not_in(kept))
        .execution_options(synchronize_session=False)
    )
    return int(getattr(gone, "rowcount", 0) or 0)


async def forget(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(update(Checkout).where(Checkout.user_id == user_id).values(user_id=None))
    await db.execute(update(Refund).where(Refund.by == user_id).values(by=None))
    await db.execute(update(Dispute).where(Dispute.let_go_by == user_id).values(let_go_by=None))
