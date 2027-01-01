"""Disputes: a buyer tells their bank they want a payment back
(`dev plans/contracts/chargebacks.md` §2, decision 0153).

**Heard** from Stripe's three notices, `charge.dispute.created`, `.updated` and
`.closed`. Each is signed and says the whole dispute, so it's believed as it
is and nothing is read back: the owner's key needs no new permission. Notices
come in any order, so the newest by Stripe's own time wins, and of two in the
same second the one further along.

**What was bought is held** while any dispute on its payment is `open` (the
bank has the money while it decides) or `lost`, unless a person let it go. An
`inquiry`, the bank only asking, holds nothing: no money was taken. Nothing is
revoked, since a bank can change its mind long after ("late win").

Each change is told once with `payments.dispute.changed`. A seller that hears
it asks `held` for how the payment stands now, so the order it hears two in
doesn't matter. `lost` tells the ones the bank gave to the buyer from the ones
it's still deciding, for the words a seller's page uses.

**Answering.** `answer` puts evidence on the dispute in Stripe as a draft,
`submit` false, always: a response goes to the bank once and can't be taken
back, so a person sends it, in Stripe.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, cast

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, audit, clock, events
from payments import service, stripe_api
from payments.events import DisputeChanged
from payments.models import Checkout
from payments.models import Dispute as Row

log = logging.getLogger(__name__)

State = Literal["inquiry", "open", "lost", "won", "over"]

#: Stripe's status, as what it means here. Any other `warning_` is an inquiry,
#: and any other at all is `open`: while it isn't known, nothing is given away.
STATES: Mapping[str, State] = {
    "needs_response": "open",
    "under_review": "open",
    "lost": "lost",
    "won": "won",
    "warning_closed": "over",
    "prevented": "over",
}
#: The ones the bank waits on the site for.
ANSWERABLE = ("needs_response", "warning_needs_response")
HOLDING = ("open", "lost")
ENDED = ("lost", "won", "over")
#: The evidence `answer` may stage, each text (Stripe's names).
EVIDENCE = (
    "access_activity_log",
    "billing_address",
    "customer_email_address",
    "customer_name",
    "customer_purchase_ip",
    "product_description",
    "service_date",
    "shipping_address",
    "shipping_carrier",
    "shipping_date",
    "shipping_tracking_number",
    "uncategorized_text",
)
#: Stripe's limit on a long field, and on all of them together.
MAX_FIELD = 20_000
MAX_EVIDENCE = 150_000
PER_PAGE = 50
#: The most one page shows waiting for an answer at once.
MAX_WAITING = 200


@dataclass(frozen=True)
class Dispute:
    """A dispute as it stands. `held` is the payment's: another dispute on it counts too."""

    id: str
    checkout_id: str
    purpose: str
    live: bool
    amount: int
    currency: str
    #: Stripe's word for what the buyer told their bank: `fraudulent`, `product_not_received`.
    reason: str
    status: str
    state: State
    #: The bank waits for the site's answer, until `due_by`.
    answerable: bool
    due_by: datetime | None
    opened_at: datetime
    closed_at: datetime | None
    held: bool
    let_go_at: datetime | None
    #: The payment in Stripe's dashboard, where the answer is read and sent.
    stripe_url: str


def state_of(status: str) -> State:
    known = STATES.get(status)
    if known is not None:
        return known
    if status.startswith("warning_"):
        return "inquiry"
    if not status.startswith("appeal_"):
        log.warning("Stripe has a dispute status payments doesn't know: %s", status[:40])
    return "open"


def _rank(status: str) -> int:
    """How far along a status is, for two notices in the same second."""
    if state_of(status) in ENDED:
        return 2
    return 0 if status in ANSWERABLE else 1


def _time(value: Any) -> datetime | None:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value, UTC)
    except (OverflowError, OSError, ValueError):
        return None


async def held_checkouts(db: AsyncSession, ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    return set(
        await db.scalars(
            select(Row.checkout_id)
            .where(Row.checkout_id.in_(ids), Row.state.in_(HOLDING), Row.let_go_at.is_(None))
            .distinct()
        )
    )


async def held(db: AsyncSession, checkout_id: str) -> bool:
    """Whether the buyer's bank has this payment, so what it bought stays closed."""
    row = await service._checkout(db, checkout_id)
    return row.id in await held_checkouts(db, [row.id])


async def lost(db: AsyncSession, checkout_ids: Sequence[str]) -> set[str]:
    """The payments among these the bank gave to the buyer: held still, with
    nothing left for a bank to decide. For a seller's words alone: what's held
    is `held`'s to say, and a bank may yet change its mind."""
    ids = [uuid.UUID(each) for each in checkout_ids]
    if not ids:
        return set()
    found = await db.scalars(
        select(Row.checkout_id)
        .where(Row.checkout_id.in_(ids), Row.state.in_(HOLDING), Row.let_go_at.is_(None))
        .group_by(Row.checkout_id)
        .having(func.bool_and(Row.state == "lost"))
    )
    return {str(each) for each in found}


async def _tell(db: AsyncSession, row: Row, checkout: Checkout) -> None:
    await events.emit(
        db,
        "payments.dispute.changed",
        DisputeChanged(
            dispute_id=str(row.id),
            checkout_id=str(checkout.id),
            purpose=checkout.purpose,
            state=row.state,
            held=checkout.id in await held_checkouts(db, [checkout.id]),
        ),
    )


async def heard(
    db: AsyncSession, given: Mapping[str, Any], told_at: datetime, keys: service.Keys
) -> None:
    """One of Stripe's dispute notices: the dispute kept as it says, unless a
    newer one was heard first, and told when its state changed."""
    dispute_id, status = given.get("id"), given.get("status")
    payment = stripe_api.id_of(given.get("payment_intent"))
    if not isinstance(dispute_id, str) or not isinstance(status, str) or payment is None:
        return
    checkout = await service._checkout_of(db, payment, keys)
    if checkout is None:
        return
    # The checkout's row is locked, so two notices about one payment take turns.
    row = await db.scalar(
        select(Row)
        .where(Row.provider_id == dispute_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is not None and (told_at, _rank(status)) < (row.heard_at, _rank(row.status)):
        return
    before = None if row is None else row.state
    state = state_of(status)
    details = given.get("evidence_details") or {}
    if row is None:
        row = Row(
            id=uuid.uuid4(),
            checkout_id=checkout.id,
            provider_id=dispute_id[:255],
            opened_at=_time(given.get("created")) or told_at,
        )
        db.add(row)
    row.amount = int(given.get("amount") or 0)
    row.currency = str(given.get("currency") or checkout.currency)[:3]
    row.reason = str(given.get("reason") or "general")[:60]
    row.status, row.state = status[:40], state
    row.due_by = _time(details.get("due_by"))
    row.heard_at = told_at
    if state not in ENDED:
        row.closed_at = None
    elif before != state:
        row.closed_at = told_at
    await db.flush()
    if before != state:
        audit.record(
            db,
            "payments.dispute.changed",
            actor=None,
            target=("payments.dispute", row.id),
            details={"state": state},
        )
        await _tell(db, row, checkout)


# --- the public surface -----------------------------------------------------------------------


def _shown(row: Row, checkout: Checkout, holding: set[uuid.UUID]) -> Dispute:
    test = "" if checkout.live else "test/"
    return Dispute(
        id=str(row.id),
        checkout_id=str(checkout.id),
        purpose=checkout.purpose,
        live=checkout.live,
        amount=row.amount,
        currency=row.currency,
        reason=row.reason,
        status=row.status,
        state=cast(State, row.state),
        answerable=row.status in ANSWERABLE,
        due_by=row.due_by,
        opened_at=row.opened_at,
        closed_at=row.closed_at,
        held=checkout.id in holding,
        let_go_at=row.let_go_at,
        stripe_url=f"https://dashboard.stripe.com/{test}payments/{checkout.payment_ref}",
    )


async def _read(db: AsyncSession, statement: Any) -> list[Dispute]:
    found = list((await db.execute(statement)).all())
    holding = await held_checkouts(db, [checkout.id for _, checkout in found])
    return [_shown(row, checkout, holding) for row, checkout in found]


_JOINED = select(Row, Checkout).join(Checkout, Checkout.id == Row.checkout_id)


async def waiting(db: AsyncSession) -> list[Dispute]:
    """The disputes the bank waits on the site for, the soonest to answer first."""
    return await _read(
        db,
        _JOINED.where(Row.status.in_(ANSWERABLE))
        .order_by(Row.due_by.asc().nulls_last(), Row.opened_at, Row.id)
        .limit(MAX_WAITING),
    )


async def answered(
    db: AsyncSession, *, after: tuple[datetime, str] | None = None, limit: int = PER_PAGE
) -> list[Dispute]:
    """The rest, newest first: with the bank, or decided. `after` is the last
    one's `opened_at` and `id`."""
    statement = _JOINED.where(Row.status.not_in(ANSWERABLE))
    if after is not None:
        at, ident = after[0], uuid.UUID(after[1])
        statement = statement.where(
            or_(Row.opened_at < at, (Row.opened_at == at) & (Row.id < ident))
        )
    return await _read(db, statement.order_by(Row.opened_at.desc(), Row.id.desc()).limit(limit))


def _not_found() -> Problem:
    return Problem("payments.dispute_not_found", 404, "There's no such chargeback.")


async def _both(db: AsyncSession, dispute_id: str, *, lock: bool = False) -> tuple[Row, Checkout]:
    try:
        wanted = uuid.UUID(dispute_id)
    except ValueError:
        raise _not_found() from None
    checkout_id = await db.scalar(select(Row.checkout_id).where(Row.id == wanted))
    if checkout_id is None:
        raise _not_found()
    # The checkout first, as a notice locks it.
    checkout = await service._checkout(db, str(checkout_id), lock=lock)
    statement = select(Row).where(Row.id == wanted)
    row = await db.scalar(
        (statement.with_for_update() if lock else statement).execution_options(
            populate_existing=True
        )
    )
    if row is None:
        raise _not_found()
    return row, checkout


async def disputed_by(db: AsyncSession, user_id: uuid.UUID) -> list[Dispute]:
    """The disputes on a person's own payments, for a module that keeps something
    of them to export or erase (hook 7)."""
    return await _read(
        db, _JOINED.where(Checkout.user_id == user_id).order_by(Row.opened_at, Row.id)
    )


async def dispute(db: AsyncSession, dispute_id: str) -> Dispute:
    row, checkout = await _both(db, dispute_id)
    return _shown(row, checkout, await held_checkouts(db, [checkout.id]))


async def let_go(db: AsyncSession, dispute_id: str, *, by: uuid.UUID) -> Dispute:
    """What this payment bought opens again, whatever the bank says of this
    dispute: a person's word, for one settled between people. Another dispute
    on the payment still holds it. 409 `payments.not_held` when this one
    holds nothing."""
    row, checkout = await _both(db, dispute_id, lock=True)
    if row.let_go_at is None:
        if row.state not in HOLDING:
            raise Problem("payments.not_held", 409, "Nothing is on hold for this chargeback.")
        row.let_go_at, row.let_go_by = clock.now(), by
        await db.flush()
        audit.record(db, "payments.dispute.let_go", actor=by, target=("payments.dispute", row.id))
        await _tell(db, row, checkout)
    return _shown(row, checkout, await held_checkouts(db, [checkout.id]))


async def answer(
    db: AsyncSession, dispute_id: str, evidence: Mapping[str, str], *, by: uuid.UUID
) -> None:
    """`evidence` put on the dispute in Stripe as a draft, never sent to the
    bank: a person reads it in Stripe and sends it there. Each key is one of
    `EVIDENCE`. 409 `payments.not_answerable` once the bank isn't waiting, and
    409 `payments.key_lacks_disputes` when the Stripe key may not."""
    unknown = sorted(set(evidence) - set(EVIDENCE))
    if unknown:
        raise ValueError(f"Not evidence payments puts in Stripe: {', '.join(unknown)}.")
    if any(len(each) > MAX_FIELD for each in evidence.values()):
        raise ValueError(f"Evidence is at most {MAX_FIELD} characters a field.")
    if sum(len(each) for each in evidence.values()) > MAX_EVIDENCE:
        raise ValueError(f"Evidence is at most {MAX_EVIDENCE} characters in all.")
    row, _ = await _both(db, dispute_id)
    if row.status not in ANSWERABLE:
        raise Problem(
            "payments.not_answerable", 409, "The bank isn't waiting for an answer to this one."
        )
    keys = await service._keys(db)
    try:
        await stripe_api.stage_evidence(keys.secret_key, row.provider_id, dict(evidence))
    except stripe_api.Failed as error:
        if error.kind == "limited":
            raise Problem(
                "payments.key_lacks_disputes",
                409,
                "The Stripe key can't write to disputes. In Stripe, edit the key and set its "
                "Disputes permission to Write.",
            ) from None
        raise service._stripe_failed(error) from None
    audit.record(db, "payments.dispute.staged", actor=by, target=("payments.dispute", row.id))


async def unheard(db: AsyncSession) -> list[str] | None:
    """The dispute notices Stripe's endpoint at this site's address doesn't
    send, none when it sends all three; None when it can't be told: Stripe
    isn't connected, didn't answer, or the key can't read its endpoints."""
    found = await service.state(db)
    if found.keys is None:
        return None
    try:
        listed = await stripe_api.endpoints(found.keys.secret_key)
    except stripe_api.Failed:
        return None
    url = service.webhook_url()
    here = [each["events"] for each in listed if each["url"] == url and each["status"] == "enabled"]
    lacking = [
        [] if "*" in sent else [each for each in service.DISPUTE_EVENTS if each not in sent]
        for sent in here
    ]
    return min(lacking, key=len, default=list(service.DISPUTE_EVENTS))


async def bank_has(db: AsyncSession, checkout_id: uuid.UUID) -> str | None:
    """`open` or `lost` while the bank has this payment, whatever was let go:
    Stripe refunds neither. None otherwise."""
    if await db.scalar(select(exists().where(Row.checkout_id == checkout_id, Row.state == "open"))):
        return "open"
    lost = await db.scalar(
        select(exists().where(Row.checkout_id == checkout_id, Row.state == "lost"))
    )
    return "lost" if lost else None
