"""chargebacks' work (`dev plans/contracts/chargebacks.md` §4): the list, one
opened with its proof, the owner's words, the proof put in Stripe as a draft,
what was bought opened again, and who is told when."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager
from datetime import datetime, timedelta
from typing import Any, Final

from payments import public as payments
from sqlalchemy import ColumnElement, or_, select, update
from sqlalchemy import case as when
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from chargebacks import evidence, reasons
from chargebacks.models import MAX_WORDS, Case, Telling
from kernel import (
    Problem,
    attention,
    audit,
    clock,
    for_saving,
    notifications,
    privacy,
    proof,
    setup,
)

log = logging.getLogger(__name__)

PERMISSION: Final = "chargebacks.dispute.manage"
ADMIN_PATH: Final = "/admin/chargebacks"
PAGE_SIZE: Final = 50
#: How long before the bank stops waiting an owner is reminded.
SOON: Final = timedelta(days=3)
#: What the owner's words may leave what happened: they share one field, and the space between.
ROOM: Final = payments.MAX_FIELD - MAX_WORDS - 2

Sessions = Callable[[], AbstractAsyncContextManager[AsyncSession]]


# --- what's kept of one ---------------------------------------------------------------------


async def _case(db: AsyncSession, dispute_id: str) -> Case:
    """The dispute's own row, made if there is none, held until the caller's transaction ends."""
    ident = uuid.UUID(dispute_id)
    await db.execute(insert(Case).values(dispute_id=ident).on_conflict_do_nothing())
    row = await db.scalar(
        select(Case)
        .where(Case.dispute_id == ident)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:  # the insert just made or found it
        raise RuntimeError("chargebacks_case has no row.")
    return row


async def _cases(db: AsyncSession, found: Sequence[payments.Dispute]) -> dict[str, Case]:
    ids = [uuid.UUID(each.id) for each in found]
    rows = await db.scalars(select(Case).where(Case.dispute_id.in_(ids)))
    return {str(row.dispute_id): row for row in rows}


def sold_words(given: proof.Given) -> str | None:
    """What was bought, short enough for a row: "2 x Night Drive, Vinyl and 1 more"."""
    lines = [line for _, each in given.proofs for line in each.sold]
    if not lines:
        return None
    return lines[0] if len(lines) == 1 else f"{lines[0]} and {len(lines) - 1} more"


async def _written_down(db: AsyncSession, found: payments.Dispute, case: Case) -> None:
    """What was bought and whose it was, asked once and kept: a seller may be
    switched off, or have forgotten the buyer, by the time either is wanted."""
    if case.sold is not None and (case.user_id is not None or case.email is not None):
        return
    given = await proof.about(db, found.purpose)
    if case.sold is None:
        case.sold = sold_words(given)
    for _, each in given.proofs:
        if each.buyer is not None:
            case.user_id = case.user_id or each.buyer.user_id
            case.email = case.email or _normal(each.buyer.email)


def _normal(address: str | None) -> str | None:
    return (address or "").strip().lower() or None


# --- the page ---------------------------------------------------------------------------------


def _at(when: datetime | None) -> str | None:
    return when.isoformat() if when else None


def _row(found: payments.Dispute, case: Case | None, sold: str | None) -> dict[str, Any]:
    return {
        "id": found.id,
        "money": payments.money(found.amount, found.currency),
        "test": not found.live,
        "says": reasons.of(found.reason).says,
        "sold": sold,
        "state": found.state,
        "answerable": found.answerable,
        "due_by": _at(found.due_by),
        "opened_at": _at(found.opened_at),
        "closed_at": _at(found.closed_at),
        "held": found.held,
        "staged_at": _at(case.staged_at) if case else None,
    }


def _after(cursor: str) -> tuple[datetime, str]:
    at, _, ident = cursor.partition("~")
    try:
        when, found = datetime.fromisoformat(at), str(uuid.UUID(ident))
        if when.tzinfo is None:
            raise ValueError(cursor)
        return when, found
    except ValueError:
        raise Problem(
            "kernel.invalid_request",
            422,
            "Some of what was sent isn't valid.",
            errors={"cursor": ["Not a page of the chargebacks."]},
        ) from None


async def page(db: AsyncSession, *, cursor: str | None = None) -> dict[str, Any]:
    """The ones the bank waits on first, the soonest at the top, then the rest, newest first."""
    first = await payments.waiting(db) if cursor is None else []
    rest = await payments.answered(
        db, after=_after(cursor) if cursor is not None else None, limit=PAGE_SIZE + 1
    )
    more, rest = len(rest) > PAGE_SIZE, rest[:PAGE_SIZE]
    found = [*first, *rest]
    cases = await _cases(db, found)
    items = []
    for each in found:
        case = cases.get(each.id)
        sold = case.sold if case else None
        if sold is None:  # heard before this module was here
            sold = sold_words(await proof.about(db, each.purpose))
        items.append(_row(each, case, sold))
    last = rest[-1] if more else None
    return {
        "items": items,
        "next_cursor": f"{last.opened_at.isoformat()}~{last.id}" if last else None,
    }


async def _shown(
    db: AsyncSession, found: payments.Dispute
) -> tuple[proof.Given, list[evidence.Part], list[str]]:
    """What the site can show of the sale, and who couldn't be asked."""
    given = await proof.about(db, found.purpose)
    failed = list(given.failed)
    buyer: payments.Buyer | None = None
    try:
        buyer = await payments.details(db, found.checkout_id)
    except Problem:  # Stripe is down, or isn't connected any more: the site's own proof still shows
        failed.append("stripe")
    return given, evidence.parts(given, buyer, room=ROOM), failed


async def opened(db: AsyncSession, dispute_id: str) -> dict[str, Any]:
    found = await payments.dispute(db, dispute_id)
    given, shown, failed = await _shown(db, found)
    case = (await _cases(db, [found])).get(found.id)
    reason = reasons.of(found.reason)
    return {
        **_row(found, case, sold_words(given) or (case.sold if case else None)),
        "means": reason.means,
        "answers": list(reason.answers),
        "parts": [{"key": each.key, "label": each.label, "text": each.text} for each in shown],
        "gaps": [gap for _, each in given.proofs for gap in each.gaps],
        "failed": failed,
        "links": [each.link for _, each in given.proofs if each.link],
        "words": case.words if case else "",
        "version": case.version if case else 0,
        "changed": bool(
            case and case.staged_version is not None and case.staged_version != case.version
        ),
        "let_go_at": _at(found.let_go_at),
        "stripe_url": found.stripe_url,
    }


# --- what an owner does -------------------------------------------------------------------------


def _changed() -> Problem:
    return Problem("chargebacks.changed", 409, "Someone saved these words since you opened them.")


async def say(db: AsyncSession, dispute_id: str, words: str, *, version: int) -> None:
    """The owner's own words, in the caller's transaction: 409 `chargebacks.changed`
    from an older version."""
    found = await payments.dispute(db, dispute_id)
    case = await _case(db, found.id)
    if case.version != version:
        raise _changed()
    if case.words != words:
        case.words, case.version = words, version + 1
        await _written_down(db, found, case)


async def stage(db: AsyncSession, dispute_id: str, *, version: int, by: uuid.UUID) -> None:
    """The proof and the words at `version` put on the dispute in Stripe, as a
    draft nobody but the owner sees until they send it there."""
    found = await payments.dispute(db, dispute_id)
    _, shown, _ = await _shown(db, found)
    case = await _case(db, found.id)
    if case.version != version:
        raise _changed()
    given = evidence.evidence(shown, case.words)
    if not given:
        raise Problem(
            "chargebacks.nothing_to_put",
            409,
            "The site has nothing to show for this one. Write something first.",
        )
    await payments.answer(db, found.id, given, by=by)
    case.staged_at, case.staged_version = clock.now(), case.version


async def reopen(db: AsyncSession, dispute_id: str, *, by: uuid.UUID) -> None:
    """What was bought opens again, on a person's word: 409 `payments.not_held`."""
    found = await payments.let_go(db, dispute_id, by=by)
    audit.record(
        db, "chargebacks.dispute.reopened", actor=by, target=("payments.dispute", found.id)
    )


# --- whether Stripe tells the site ----------------------------------------------------------------


async def telling(db: AsyncSession) -> dict[str, Any]:
    row = await db.scalar(select(Telling))
    return {
        "missing": row.unheard if row else None,
        "asked_at": _at(row.asked_at) if row else None,
    }


async def check(db: AsyncSession) -> None:
    """Asks Stripe whether its endpoint here sends the three notices, in the
    caller's transaction. An answer kept is not lost to a day Stripe is down."""
    unheard = await payments.unheard(db)
    row = await for_saving(db, Telling)
    if unheard is not None or not await payments.connected(db):
        row.unheard = unheard
    row.asked_at = clock.now()


async def _heard(db: AsyncSession) -> bool:
    row = await db.scalar(select(Telling))
    return row is not None and row.unheard == []


HEARD = setup.Step(
    key="chargebacks.heard",
    title="Let Stripe tell this site about chargebacks",
    why=(
        "When a buyer's bank takes a payment back, what they bought closes and you're told in "
        "time to answer. Stripe has to send three more notices for that."
    ),
    link=ADMIN_PATH,
    permission=PERMISSION,
    done=_heard,
)


# --- telling the owner ------------------------------------------------------------------------------


def _by(found: payments.Dispute) -> str:
    return f" by {evidence.day(found.due_by)}" if found.due_by else ""


def _notice(found: payments.Dispute) -> tuple[str, str, str]:
    """The notification's key, its headline and what to do about it."""
    amount = payments.money(found.amount, found.currency)
    says = reasons.of(found.reason).says
    if found.state in ("inquiry", "open"):
        asks = found.state == "inquiry"
        headline = (
            f"A buyer's bank asks about {amount}" if asks else f"A buyer's bank took {amount} back"
        )
        if not found.answerable:
            return "chargebacks.asked", headline, f"{says}. It's with the bank now."
        what = "Answer it, or refund it" if asks else "Answer it"
        lose = "take the money" if asks else "give the buyer the money"
        return (
            "chargebacks.asked",
            headline,
            f"{says}. {what}{_by(found)}, or the bank may {lose} for good.",
        )
    if found.state == "won":
        return (
            "chargebacks.decided",
            f"The bank decided for you: {amount} is yours",
            "What they bought is open to them again.",
        )
    if found.state == "lost":
        return (
            "chargebacks.decided",
            f"The bank gave {amount} to the buyer",
            "What they bought stays closed to them.",
        )
    return (
        "chargebacks.decided",
        f"A buyer's bank closed its question about {amount}",
        "No money was taken, and there's nothing to answer.",
    )


async def heard(db: AsyncSession, dispute_id: str) -> None:
    """A dispute that changed: what was bought written down, and the owner told
    how it stands now, once a state, whatever order the changes are heard in."""
    found = await payments.dispute(db, dispute_id)
    case = await _case(db, found.id)
    await _written_down(db, found, case)
    if case.told_state == found.state:
        return
    case.told_state = found.state
    key, headline, next_step = _notice(found)
    await notifications.notify_holders(
        db,
        PERMISSION,
        key,
        {
            "headline": headline if found.live else f"{headline} (test mode)",
            "sold": case.sold or "The site can't say what was bought.",
            "next": next_step,
        },
        link=f"{ADMIN_PATH}/{found.id}",
    )


async def remind(sessions: Sessions) -> None:
    """The owner told once of each the bank stops waiting for within three days."""
    async with sessions() as db:
        now = clock.now()
        due = [
            each.id
            for each in await payments.waiting(db)
            if each.due_by is not None and now < each.due_by <= now + SOON
        ]
    for dispute_id in due:
        async with sessions() as db:
            found = await payments.dispute(db, dispute_id)
            case = await _case(db, dispute_id)
            if case.reminded_at is not None or not found.answerable or found.due_by is None:
                continue
            case.reminded_at = clock.now()
            amount = payments.money(found.amount, found.currency)
            await notifications.notify_holders(
                db,
                PERMISSION,
                "chargebacks.due_soon",
                {
                    "headline": f"The bank waits until {evidence.day(found.due_by)}: {amount}",
                    "sold": case.sold or "The site can't say what was bought.",
                    "next": (
                        "The proof is in Stripe, and nobody has sent it yet. Open it there and "
                        "send it."
                        if case.staged_at
                        else "Nothing is in Stripe yet. With no answer the buyer keeps the money."
                    ),
                },
                link=f"{ADMIN_PATH}/{dispute_id}",
            )
            await db.commit()


async def items(db: AsyncSession) -> list[attention.Item]:
    """The Dashboard's: a danger while a bank waits for an answer."""
    found = await payments.waiting(db)
    if not found:
        return []
    soonest = next((each.due_by for each in found if each.due_by is not None), None)
    one = len(found) == 1
    return [
        attention.Item(
            key="chargebacks.waiting",
            tone="danger",
            what=(
                "A buyer's bank is waiting for your answer"
                if one
                else f"{len(found)} buyers' banks are waiting for your answer"
            ),
            why=(
                f"{'It has' if one else 'The first has'} to be in by {evidence.day(soonest)}. "
                "With no answer the buyer keeps the money."
                if soonest
                else "With no answer the buyer keeps the money."
            ),
            label="See what it wants" if one else "See what they want",
            to=f"{ADMIN_PATH}/{found[0].id}" if one else ADMIN_PATH,
            permission=PERMISSION,
        )
    ]


# --- a person's own ---------------------------------------------------------------------------------


def _theirs(subject: privacy.Subject) -> ColumnElement[bool]:
    return or_(Case.user_id == subject.user_id, Case.email == _normal(subject.email))


async def kept_of(
    db: AsyncSession, subject: privacy.Subject
) -> list[tuple[payments.Dispute, Case | None]]:
    """The disputes on a person's payments: their account's, and a guest's at their address."""
    found = {each.id: each for each in await payments.disputed_by(db, subject.user_id)}
    for ident in await db.scalars(select(Case.dispute_id).where(_theirs(subject))):
        if str(ident) not in found:
            found[str(ident)] = await payments.dispute(db, str(ident))
    theirs = sorted(found.values(), key=lambda each: (each.opened_at, each.id))
    cases = await _cases(db, theirs)
    return [(each, cases.get(each.id)) for each in theirs]


async def forget(db: AsyncSession, subject: privacy.Subject) -> None:
    """What the owner wrote about a person's payments, which may name them, and
    whose they were. It runs before payments forgets that: erasure goes by module id."""
    ids = [uuid.UUID(each.id) for each in await payments.disputed_by(db, subject.user_id)]
    await db.execute(
        update(Case)
        .where(or_(Case.dispute_id.in_(ids), _theirs(subject)))
        .values(
            words="",
            # A page still showing the words can't put them back.
            version=when((Case.words != "", Case.version + 1), else_=Case.version),
            user_id=None,
            email=None,
        )
        .execution_options(synchronize_session=False)
    )
