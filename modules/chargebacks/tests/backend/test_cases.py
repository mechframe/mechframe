"""What chargebacks keeps and says of a dispute, with payments' answers given to
it: the list a page at a time, the words for each way one can stand, the
Dashboard's line, and what's a person's own."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from chargebacks import privacy, service
from chargebacks.models import Case
from payments import public as payments
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem
from kernel.auth.models import User
from kernel.privacy import Subject, by_account
from kernel.proof import Buyer, Given, Proof

pytestmark = pytest.mark.db

DAY = timedelta(days=1)
OPENED = datetime(2026, 12, 5, 14, 5, tzinfo=UTC)


def _dispute(**changes: Any) -> payments.Dispute:
    given: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "checkout_id": str(uuid.uuid4()),
        "purpose": "shop.order:1",
        "live": True,
        "amount": 4999,
        "currency": "usd",
        "reason": "fraudulent",
        "status": "needs_response",
        "state": "open",
        "answerable": True,
        "due_by": OPENED + 9 * DAY,
        "opened_at": OPENED,
        "closed_at": None,
        "held": True,
        "let_go_at": None,
        "stripe_url": "https://dashboard.stripe.com/payments/pi_1",
    }
    return payments.Dispute(**{**given, **changes})


class _Payments:
    """payments' answers, as this test gives them."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.waits: list[payments.Dispute] = []
        self.rest: list[payments.Dispute] = []
        #: The ones on a person's own payments: every one of `rest`, unless a test says.
        self.own: list[payments.Dispute] | None = None
        self.notices: list[tuple[str, dict[str, str]]] = []
        self.given = Given()
        self.asked: list[Any] = []

        async def waiting(db: Any) -> list[payments.Dispute]:
            return self.waits

        async def answered(db: Any, *, after: Any, limit: int) -> list[payments.Dispute]:
            self.asked.append(after)
            return [
                each for each in self.rest if after is None or (each.opened_at, each.id) < after
            ][:limit]

        async def dispute(db: Any, dispute_id: str) -> payments.Dispute:
            return next(each for each in [*self.waits, *self.rest] if each.id == dispute_id)

        async def disputed_by(db: Any, user_id: Any) -> list[payments.Dispute]:
            return self.rest if self.own is None else self.own

        async def about(db: Any, purpose: str) -> Given:
            return self.given

        async def details(db: Any, checkout_id: str) -> payments.Buyer:
            raise Problem("payments.not_connected", 503, "Stripe isn't connected.")

        async def told(db: Any, permission: str, key: str, given: Any, *, link: str) -> None:
            assert permission == "chargebacks.dispute.manage"
            self.notices.append((key, given))

        for name, stand_in in {
            "waiting": waiting,
            "answered": answered,
            "dispute": dispute,
            "disputed_by": disputed_by,
            "details": details,
        }.items():
            monkeypatch.setattr(payments, name, stand_in)
        monkeypatch.setattr(service.proof, "about", about)
        monkeypatch.setattr(service.notifications, "notify_holders", told)


@pytest.fixture
def bank(monkeypatch: pytest.MonkeyPatch) -> _Payments:
    return _Payments(monkeypatch)


async def test_the_list_a_page_at_a_time(
    db: AsyncSession, bank: _Payments, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "PAGE_SIZE", 2)
    bank.waits = [_dispute()]
    bank.rest = [_dispute(opened_at=OPENED - n * DAY, state="won") for n in range(5)]
    bank.given = Given((("shop", Proof(sold=("1 x Vinyl", "2 x CD", "1 x Poster"))),))
    db.add(Case(dispute_id=uuid.UUID(bank.rest[0].id), sold="1 x Tape"))
    await db.flush()
    seen: list[str] = []
    cursor: str | None = None
    for _ in range(3):
        found = await service.page(db, cursor=cursor)
        seen += [each["id"] for each in found["items"]]
        if cursor is None:
            assert [each["sold"] for each in found["items"]] == [
                "1 x Vinyl and 2 more",  # not written down yet, so asked
                "1 x Tape",
                "1 x Vinyl and 2 more",
            ]
        cursor = found["next_cursor"]
    assert cursor is None
    assert seen == [each.id for each in [*bank.waits, *bank.rest]]
    assert bank.asked[1] == (bank.rest[1].opened_at, bank.rest[1].id)


@pytest.mark.parametrize("wrong", ["", "x", "2026-12-05~x", f"2026-12-05T14:05~{uuid.uuid4()}"])
async def test_a_page_nobody_was_given(db: AsyncSession, bank: _Payments, wrong: str) -> None:
    with pytest.raises(Problem) as refused:
        await service.page(db, cursor=wrong)
    assert refused.value.status == 422


@pytest.mark.parametrize(
    ("how", "headline", "next_step"),
    [
        (
            {"state": "inquiry"},
            "A buyer's bank asks about $49.99",
            "They say it wasn't them. Answer it, or refund it by December 14, 2026, or the bank "
            "may take the money for good.",
        ),
        (
            {"due_by": None},
            "A buyer's bank took $49.99 back",
            "They say it wasn't them. Answer it, or the bank may give the buyer the money for "
            "good.",
        ),
        (
            {"answerable": False, "live": False},
            "A buyer's bank took $49.99 back (test mode)",
            "They say it wasn't them. It's with the bank now.",
        ),
        (
            {"state": "won"},
            "The bank decided for you: $49.99 is yours",
            "What they bought is open to them again.",
        ),
        (
            {"state": "lost", "amount": 5000, "currency": "jpy"},
            "The bank gave 5,000 JPY to the buyer",
            "What they bought stays closed to them.",
        ),
        (
            {"state": "over"},
            "A buyer's bank closed its question about $49.99",
            "No money was taken, and there's nothing to answer.",
        ),
    ],
)
async def test_what_the_owner_is_told(
    db: AsyncSession, bank: _Payments, how: dict[str, Any], headline: str, next_step: str
) -> None:
    bank.rest = [_dispute(**how)]
    for _ in range(2):  # told once of a state, however often it's heard
        await service.heard(db, bank.rest[0].id)
    [(_, said)] = bank.notices
    assert said == {
        "headline": headline,
        "sold": "The site can't say what was bought.",
        "next": next_step,
    }


async def test_the_dashboard_s_line(db: AsyncSession, bank: _Payments) -> None:
    assert await service.items(db) == []
    bank.waits = [_dispute()]
    [one] = await service.items(db)
    assert one.to == f"/admin/chargebacks/{bank.waits[0].id}"
    assert one.why.startswith("It has to be in by December 14, 2026.")
    bank.waits.append(_dispute())
    [two] = await service.items(db)
    assert (two.what, two.to) == (
        "2 buyers' banks are waiting for your answer",
        "/admin/chargebacks",
    )
    assert two.why.startswith("The first has to be in by")
    bank.waits = [_dispute(due_by=None)]
    [unsaid] = await service.items(db)
    assert unsaid.why == "With no answer the buyer keeps the money."


async def test_nothing_to_show_and_nothing_written_puts_nothing_in_stripe(
    db: AsyncSession, bank: _Payments
) -> None:
    bank.waits = [_dispute()]
    with pytest.raises(Problem) as refused:
        await service.stage(db, bank.waits[0].id, version=0, by=uuid.uuid4())
    assert refused.value.code == "chargebacks.nothing_to_put"
    opened = await service.opened(db, bank.waits[0].id)
    assert (opened["failed"], opened["parts"], opened["sold"]) == (["stripe"], [], None)


async def test_what_was_written_is_exported_and_erased(db: AsyncSession, bank: _Payments) -> None:
    bank.rest = [
        _dispute(state="lost", closed_at=OPENED + DAY),
        _dispute(opened_at=OPENED + DAY),
    ]
    ident = uuid.UUID(bank.rest[0].id)
    db.add(Case(dispute_id=ident, words="Ada wrote to us.", version=3, sold="1 x Vinyl"))
    await db.flush()
    who = Subject(uuid.uuid4(), "ada@example.test")
    mine = (await privacy.export_user_data(db, who))["chargebacks"]
    assert [(each["written"], each["bought"]) for each in mine] == [
        ("Ada wrote to us.", "1 x Vinyl"),
        ("", None),
    ]
    assert mine[0]["closed_at"] == (OPENED + DAY).isoformat()
    await privacy.delete_user_data(db, who)
    kept = await db.scalar(
        select(Case).where(Case.dispute_id == ident).execution_options(populate_existing=True)
    )
    assert kept is not None
    # The version moves, so a page still showing the words can't put them back.
    assert (kept.words, kept.version, kept.sold) == ("", 4, "1 x Vinyl")


@pytest.mark.parametrize("written_first", [True, False])
async def test_a_guest_s_is_found_by_the_address_they_bought_with(
    db: AsyncSession, bank: _Payments, written_first: bool
) -> None:
    """payments knows a buyer by their account alone, and a guest had none (Codex on #375)."""
    [hers, his] = bank.rest = [_dispute(), _dispute(opened_at=OPENED + DAY)]
    bank.own = []
    for each, buyer in ((hers, "Ada@Example.test"), (his, "bob@example.test")):
        bank.given = Given((("shop", Proof(sold=("1 x Vinyl",), buyer=Buyer(None, buyer))),))
        if written_first:  # one heard before this module was here
            await service.say(db, each.id, f"{buyer} wrote to us.", version=0)
            await service.heard(db, each.id)
        else:
            await service.heard(db, each.id)
            await service.say(db, each.id, f"{buyer} wrote to us.", version=0)
    ada = Subject(uuid.uuid4(), "ada@example.test")
    # An account whose address isn't confirmed is no one's address.
    assert (await privacy.export_user_data(db, by_account(ada.user_id)))["chargebacks"] == []
    [mine] = (await privacy.export_user_data(db, ada))["chargebacks"]
    assert mine["written"] == "Ada@Example.test wrote to us."
    await privacy.delete_user_data(db, ada)
    db.expire_all()
    kept = {str(each.dispute_id): each for each in await db.scalars(select(Case))}
    assert (kept[hers.id].words, kept[hers.id].email) == ("", None)
    assert kept[his.id].words == "bob@example.test wrote to us."
    assert (await privacy.export_user_data(db, ada))["chargebacks"] == []


async def test_a_guest_s_is_the_account_s_that_took_the_sale_since(
    db: AsyncSession, bank: _Payments
) -> None:
    """A seller gives a guest's purchase to the account that confirmed its address, which
    may have changed that address since."""
    bank.rest, bank.own = [_dispute()], []
    ada = uuid.uuid4()
    db.add(User(id=ada, email="new@example.test", email_normal=f"{ada.hex}@example.test"))
    await db.flush()
    old = Buyer(ada, "old@example.test")
    bank.given = Given((("licensing", Proof(buyer=old)),))
    await service.heard(db, bank.rest[0].id)
    await service.say(db, bank.rest[0].id, "Ada wrote to us.", version=0)
    who = Subject(ada, "new@example.test")
    [mine] = (await privacy.export_user_data(db, who))["chargebacks"]
    assert mine["written"] == "Ada wrote to us."
    await privacy.delete_user_data(db, who)
    db.expire_all()
    kept = await db.scalar(select(Case))
    assert kept is not None
    assert (kept.words, kept.user_id, kept.email) == ("", None, None)
