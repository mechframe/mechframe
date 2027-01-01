"""What a seller and `chargebacks` ask of a dispute (`dev plans/contracts/chargebacks.md`
§2, decision 0153): the lists and their order, one let go on a person's word,
evidence staged in Stripe and never sent, and which notices Stripe doesn't send.

As `test_end`: the settings are saved in the test's own session and rolled
back, and `events.emit` is recorded, not run."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import timedelta
from typing import Any

import pytest
import pytest_asyncio
from payments import disputes, public, service, stripe_api
from payments.models import Dispute as Row
from payments.schemas import Line, Settings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from harness.stripe_fake import LIMITED_KEY, NO_DISPUTES_KEY, TEST_KEY, FakeStripe
from kernel import Database, Problem, audit, clock, email
from kernel import settings as module_settings

pytestmark = pytest.mark.db

SIGNING = "whsec_" + "aSigningSecretForTheDisputes"
URL = "https://site.test/api/payments/webhooks/stripe"


@pytest.fixture
def fake() -> Iterator[FakeStripe]:
    found = FakeStripe()
    found.webhook_secret = SIGNING
    before = stripe_api.use_transport(found.transport)
    yield found
    stripe_api.use_transport(before)


@pytest.fixture
def registered() -> Iterator[None]:
    model = module_settings.models.get(service.MODULE)
    routes = module_settings.own_routes.get(service.MODULE)
    module_settings.register(service.MODULE, Settings)
    yield
    if model is None:
        module_settings.models.pop(service.MODULE, None)
        module_settings.own_routes.pop(service.MODULE, None)
    else:
        module_settings.models[service.MODULE] = model
        module_settings.own_routes[service.MODULE] = routes or {}


@pytest.fixture
def told(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Each `payments.dispute.changed`, recorded instead of delivered."""
    found: list[Any] = []

    async def record(db: AsyncSession, name: str, payload: Any) -> int:
        if name == "payments.dispute.changed":
            found.append(payload)
        return 1

    monkeypatch.setattr(service.events, "emit", record)
    # No app is built, so none told the audit log who may write.
    monkeypatch.setattr(audit, "_owners", audit._owners | {service.MODULE})
    return found


async def _connect(db: AsyncSession, key: str) -> None:
    form = await module_settings.form(db, service.MODULE)
    await module_settings.save(
        db,
        service.MODULE,
        {"stripe_secret_key": key, "stripe_webhook_secret": SIGNING, "open": True},
        version=form["version"],
        via="payments.connect",
        commit=False,
    )


@pytest_asyncio.fixture(loop_scope="session")
async def session(
    database: Database, registered: None, told: list[Any], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncSession]:
    monkeypatch.setattr(email, "site_url", lambda: "https://site.test")
    async with database.sessions() as found:
        await _connect(found, TEST_KEY)
        yield found
        await found.rollback()


async def _hear(db: AsyncSession, fake: FakeStripe, event: dict[str, Any], **changes: Any) -> None:
    event = {**event, **changes}
    payload = json.dumps(event).encode()
    from harness.stripe_fake import sign

    signature = sign(payload, SIGNING, int(clock.now().timestamp()))
    assert await service.receive(db, payload, signature) == "handled"


async def _disputed(
    db: AsyncSession, fake: FakeStripe, *, due_in: timedelta | None = None, **how: Any
) -> tuple[str, str]:
    """A payment made and taken back: the checkout's id and the dispute's."""
    started = await service.start(
        db,
        purpose=f"probe-buyer.order:bank-{uuid.uuid4().hex[:12]}",
        lines=[Line("Painting", 90000)],
        user_id=None,
        email=None,
        success_path="/paid",
        cancel_path="/cart",
    )
    session_id = list(fake.sessions)[-1]
    await _hear(db, fake, fake.pay(session_id))
    event = fake.dispute(session_id, **how)
    if due_in is not None:
        due = int((clock.now() + due_in).timestamp())
        event["data"]["object"]["evidence_details"]["due_by"] = due
    await _hear(db, fake, event)
    found = await db.scalar(select(Row.id).where(Row.checkout_id == uuid.UUID(started.id)))
    return started.id, str(found)


async def test_the_soonest_to_answer_comes_first_and_the_rest_newest_first(
    session: AsyncSession, fake: FakeStripe
) -> None:
    _, later = await _disputed(session, fake, due_in=timedelta(days=9))
    _, sooner = await _disputed(session, fake, due_in=timedelta(days=2))
    ours = {later, sooner}
    waiting = [each.id for each in await public.waiting(session) if each.id in ours]
    assert waiting == [sooner, later]
    for each in (later, sooner):
        row = await session.get(Row, uuid.UUID(each))
        assert row is not None
        await _hear(session, fake, fake.move_dispute(row.provider_id, "under_review"))
    assert not ours & {each.id for each in await public.waiting(session)}
    row = await session.get(Row, uuid.UUID(sooner))
    assert row is not None
    row.opened_at += timedelta(hours=1)
    await session.flush()
    listed = [each for each in await public.answered(session) if each.id in ours]
    assert [each.id for each in listed] == [sooner, later]
    after = await public.answered(session, after=(listed[0].opened_at, listed[0].id))
    assert [each.id for each in after if each.id in ours] == [later]


async def test_a_dispute_says_how_it_stands(session: AsyncSession, fake: FakeStripe) -> None:
    checkout, dispute = await _disputed(
        session, fake, due_in=timedelta(days=9), reason="product_not_received", amount=4000
    )
    found = await public.dispute(session, dispute)
    assert (found.checkout_id, found.amount, found.currency) == (checkout, 4000, "usd")
    assert (found.reason, found.state) == ("product_not_received", "open")
    assert found.answerable
    assert found.held
    assert not found.live
    assert found.stripe_url.startswith("https://dashboard.stripe.com/test/payments/pi_test_")
    assert found.closed_at is None
    assert found.let_go_at is None


@pytest.mark.parametrize("wrong", ["nonsense", str(uuid.uuid4())])
async def test_no_such_dispute(session: AsyncSession, wrong: str) -> None:
    with pytest.raises(Problem) as refused:
        await public.dispute(session, wrong)
    assert (refused.value.status, refused.value.code) == (404, "payments.dispute_not_found")


async def test_one_let_go_opens_what_was_bought_and_stays_so(
    session: AsyncSession, fake: FakeStripe, told: list[Any]
) -> None:
    checkout, dispute = await _disputed(session, fake)
    by = uuid.uuid4()
    from kernel.auth.models import User

    session.add(User(id=by, email=f"{by.hex}@site.test", email_normal=f"{by.hex}@site.test"))
    await session.flush()
    let = await public.let_go(session, dispute, by=by)
    assert let.held is False
    assert let.let_go_at is not None
    assert await public.held(session, checkout) is False
    again = await public.let_go(session, dispute, by=by)
    assert again.let_go_at == let.let_go_at
    assert [(each.state, each.held) for each in told] == [("open", True), ("open", False)]
    # The bank deciding against the site doesn't close it again; nor is it refunded.
    row = await session.get(Row, uuid.UUID(dispute))
    assert row is not None
    await _hear(session, fake, fake.move_dispute(row.provider_id, "lost"))
    assert await public.held(session, checkout) is False
    with pytest.raises(Problem) as refused:
        await public.refund(session, checkout, by=None)
    assert refused.value.code == "payments.disputed"
    # Whoever let it go is forgotten with their account.
    await service.forget(session, by)
    await session.refresh(row)
    assert row.let_go_by is None
    assert row.let_go_at is not None


async def test_lost_is_told_from_one_still_being_decided(
    session: AsyncSession, fake: FakeStripe
) -> None:
    async def says(dispute: str, status: str) -> None:
        row = await session.get(Row, uuid.UUID(dispute))
        assert row is not None
        await _hear(session, fake, fake.move_dispute(row.provider_id, status))

    lost, one = await _disputed(session, fake)
    await says(one, "lost")
    deciding, _ = await _disputed(session, fake)
    won, two = await _disputed(session, fake)
    await says(two, "won")
    # Settled between people: it's open again, so nothing is lost to say.
    settled, three = await _disputed(session, fake)
    await says(three, "lost")
    from kernel.auth.models import User

    by = uuid.uuid4()
    session.add(User(id=by, email=f"{by.hex}@site.test", email_normal=f"{by.hex}@site.test"))
    await session.flush()
    await public.let_go(session, three, by=by)
    # One lost and another still with the bank: that isn't decided.
    both, four = await _disputed(session, fake)
    await says(four, "lost")
    await _hear(session, fake, fake.dispute(list(fake.sessions)[-1]))

    asked = [lost, deciding, won, settled, both, str(uuid.uuid4())]
    assert await public.lost(session, asked) == {lost}
    assert await public.lost(session, []) == set()


async def test_nothing_held_is_nothing_to_let_go(session: AsyncSession, fake: FakeStripe) -> None:
    _, dispute = await _disputed(session, fake, status="warning_needs_response")
    with pytest.raises(Problem) as refused:
        await public.let_go(session, dispute, by=uuid.uuid4())
    assert (refused.value.status, refused.value.code) == (409, "payments.not_held")


async def test_evidence_is_staged_and_never_sent(session: AsyncSession, fake: FakeStripe) -> None:
    _, dispute = await _disputed(session, fake)
    given = {"product_description": "Painting", "uncategorized_text": "They wrote to thank us."}
    await public.answer(session, dispute, given, by=uuid.uuid4())
    [asked] = [each for each in fake.asked if each.path.startswith("/v1/disputes/")]
    assert asked.sent == {"evidence": given, "submit": "false"}
    [kept] = fake.disputes.values()
    assert kept["evidence"] == given
    assert (kept["status"], kept["evidence_details"]["submission_count"]) == ("needs_response", 0)


async def test_evidence_stripe_couldnt_take_is_a_fault_of_the_code(
    session: AsyncSession, fake: FakeStripe
) -> None:
    _, dispute = await _disputed(session, fake)
    for wrong in (
        {"receipt": "file_1"},
        {"product_description": "x" * (disputes.MAX_FIELD + 1)},
        dict.fromkeys(disputes.EVIDENCE, "x" * disputes.MAX_FIELD),
    ):
        with pytest.raises(ValueError, match="vidence"):
            await public.answer(session, dispute, wrong, by=uuid.uuid4())
    assert not [each for each in fake.asked if each.path.startswith("/v1/disputes/")]


async def test_one_the_bank_isnt_waiting_for_isnt_answered(
    session: AsyncSession, fake: FakeStripe
) -> None:
    _, dispute = await _disputed(session, fake, status="under_review")
    with pytest.raises(Problem) as refused:
        await public.answer(session, dispute, {"uncategorized_text": "x"}, by=uuid.uuid4())
    assert (refused.value.status, refused.value.code) == (409, "payments.not_answerable")


async def test_a_key_that_may_not_says_which_permission(
    session: AsyncSession, fake: FakeStripe
) -> None:
    _, dispute = await _disputed(session, fake)
    await _connect(session, NO_DISPUTES_KEY)
    with pytest.raises(Problem) as refused:
        await public.answer(session, dispute, {"uncategorized_text": "x"}, by=uuid.uuid4())
    assert (refused.value.status, refused.value.code) == (409, "payments.key_lacks_disputes")
    assert "Disputes" in str(refused.value.detail)
    await _connect(session, TEST_KEY)
    fake.trouble.append("refuse")
    with pytest.raises(Problem) as failed:
        await public.answer(session, dispute, {"uncategorized_text": "x"}, by=uuid.uuid4())
    assert (failed.value.status, failed.value.code) == (502, "payments.stripe_failed")


async def test_which_notices_stripe_doesnt_send(session: AsyncSession, fake: FakeStripe) -> None:
    three = list(service.DISPUTE_EVENTS)
    assert await public.unheard(session) == three
    fake.endpoint("https://elsewhere.test/hook", ["*"])
    fake.endpoint(URL, ["*"], status="disabled")
    assert await public.unheard(session) == three
    fake.endpoint(URL, ["charge.dispute.created", "charge.refunded"])
    assert await public.unheard(session) == three[1:]
    fake.endpoint(URL, ["*"])
    assert await public.unheard(session) == []


async def test_which_notices_cant_be_told(session: AsyncSession, fake: FakeStripe) -> None:
    await _connect(session, LIMITED_KEY)
    assert await public.unheard(session) is None
    await _connect(session, "")
    assert await public.unheard(session) is None


@pytest.mark.parametrize("wrong", [None, "soon", True, 0, -5, 10**30])
def test_a_time_stripe_never_sends_is_no_time(wrong: Any) -> None:
    assert disputes._time(wrong) is None


async def test_a_notice_without_its_parts_changes_nothing(
    session: AsyncSession, fake: FakeStripe
) -> None:
    keys = (await service.state(session)).keys
    assert keys is not None
    for given in ({}, {"id": "du_1"}, {"id": "du_1", "status": "lost"}):
        await disputes.heard(session, given, clock.now(), keys)
    assert await session.scalar(select(Row.id).where(Row.provider_id == "du_1")) is None
