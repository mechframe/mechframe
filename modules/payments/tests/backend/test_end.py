"""`end` closes an open checkout early (`dev plans/contracts/shop-stock-hold.md`
§2, VM Website's SP13): Stripe's session expired first, then the row and one
`payments.checkout.expired`, as Stripe's own notice would. A row that isn't open
answers False with no call to Stripe; a Stripe that won't end it (the buyer paid
meanwhile, or it can't be reached) answers False and leaves the row open, so a
seller never gives stock back for a page that can still be paid. Stripe's notice
for the session, when it comes, changes nothing.

Each test saves the settings in its own session and rolls back, as
`test_start_keeps_nothing` does; `events.emit` is recorded, not run: no app is
built, so no listener is either."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import pytest_asyncio
from payments import service, stripe_api
from payments.models import Checkout
from payments.schemas import Line, Settings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from harness.stripe_fake import TEST_KEY, FakeStripe
from kernel import Database, email
from kernel import settings as module_settings

pytestmark = pytest.mark.db

SIGNING = "whsec_" + "aSigningSecretForTheEndTests"


@pytest.fixture
def fake() -> Iterator[FakeStripe]:
    found = FakeStripe()
    found.webhook_secret = SIGNING
    before = stripe_api.use_transport(found.transport)
    yield found
    stripe_api.use_transport(before)


@pytest.fixture
def registered() -> Iterator[None]:
    """payments' settings in the registry, and what stood before put back."""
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
def emitted(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    """What payments emits, recorded instead of delivered."""
    found: list[tuple[str, Any]] = []

    async def record(db: AsyncSession, name: str, payload: Any) -> int:
        found.append((name, payload))
        return 1

    monkeypatch.setattr(service.events, "emit", record)
    return found


@pytest_asyncio.fixture(loop_scope="session")
async def session(
    database: Database, registered: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncSession]:
    monkeypatch.setattr(email, "site_url", lambda: "https://site.test")
    async with database.sessions() as found:
        form = await module_settings.form(found, service.MODULE)
        await module_settings.save(
            found,
            service.MODULE,
            {"stripe_secret_key": TEST_KEY, "stripe_webhook_secret": SIGNING, "open": True},
            version=form["version"],
            via="payments.connect",
            commit=False,
        )
        yield found
        await found.rollback()


async def _start(db: AsyncSession) -> str:
    started = await service.start(
        db,
        purpose=f"probe-buyer.order:end-{uuid.uuid4().hex[:12]}",
        lines=[Line("Painting", 90000)],
        user_id=None,
        email=None,
        success_path="/paid",
        cancel_path="/cart",
    )
    return started.id


async def _row(db: AsyncSession, checkout_id: str) -> Checkout:
    found = await db.scalar(
        select(Checkout)
        .where(Checkout.id == uuid.UUID(checkout_id))
        .execution_options(populate_existing=True)
    )
    assert found is not None
    return found


def _expires(fake: FakeStripe) -> list[str]:
    return [
        each.path for each in fake.asked if each.method == "POST" and each.path.endswith("/expire")
    ]


async def _notice(db: AsyncSession, fake: FakeStripe, event: dict[str, Any]) -> str:
    payload, signature = fake.signed(event)
    return await service.receive(db, payload, signature)


async def test_end_expires_an_open_checkout_once(
    session: AsyncSession, fake: FakeStripe, emitted: list[tuple[str, Any]]
) -> None:
    checkout_id = await _start(session)
    row = await _row(session, checkout_id)

    assert await service.end(session, checkout_id) is True

    assert fake.sessions[row.provider_id]["status"] == "expired"
    assert _expires(fake) == [f"/v1/checkout/sessions/{row.provider_id}/expire"]
    assert (await _row(session, checkout_id)).status == "expired"
    assert [(name, payload.checkout_id) for name, payload in emitted] == [
        ("payments.checkout.expired", checkout_id)
    ]
    # A second end, and Stripe's own notice after it, change nothing.
    assert await service.end(session, checkout_id) is False
    assert len(_expires(fake)) == 1
    session_now = fake.sessions[row.provider_id]
    assert (
        await _notice(session, fake, fake.event("checkout.session.expired", session_now))
        == "handled"
    )
    assert len(emitted) == 1
    # Stripe's page can't be paid once ended.
    with pytest.raises(ValueError, match="not open"):
        fake.pay(row.provider_id)


async def test_a_paid_checkout_answers_false_without_asking_stripe(
    session: AsyncSession, fake: FakeStripe, emitted: list[tuple[str, Any]]
) -> None:
    checkout_id = await _start(session)
    row = await _row(session, checkout_id)
    await _notice(session, fake, fake.pay(row.provider_id))
    assert (await _row(session, checkout_id)).status == "paid"
    emitted.clear()

    assert await service.end(session, checkout_id) is False

    assert _expires(fake) == []
    assert (await _row(session, checkout_id)).status == "paid"
    assert emitted == []


async def test_paid_at_stripe_before_its_notice_stays_open(
    session: AsyncSession, fake: FakeStripe, emitted: list[tuple[str, Any]]
) -> None:
    """The buyer paid; Stripe's notice isn't here yet. Stripe won't expire a
    complete session, so the row stays open for the notice to make it paid."""
    checkout_id = await _start(session)
    row = await _row(session, checkout_id)
    fake.pay(row.provider_id)  # its notice held back

    assert await service.end(session, checkout_id) is False

    assert len(_expires(fake)) == 1
    assert fake.sessions[row.provider_id]["status"] == "complete"
    assert (await _row(session, checkout_id)).status == "open"
    assert emitted == []


@pytest.mark.parametrize(("trouble", "asked"), [("down", stripe_api.RETRIES + 1), ("refuse", 1)])
async def test_stripe_failing_leaves_it_open(
    session: AsyncSession,
    fake: FakeStripe,
    emitted: list[tuple[str, Any]],
    trouble: str,
    asked: int,
) -> None:
    """Stripe down is asked again, as the SDK retries a 500; a refusal once (cubic on #274)."""
    checkout_id = await _start(session)
    row = await _row(session, checkout_id)
    fake.trouble.extend([trouble] * asked)

    assert await service.end(session, checkout_id) is False

    assert len(_expires(fake)) == asked
    assert fake.sessions[row.provider_id]["status"] == "open"
    assert (await _row(session, checkout_id)).status == "open"
    assert emitted == []


async def test_one_stripe_ended_already_is_ended_here_too(
    session: AsyncSession, fake: FakeStripe, emitted: list[tuple[str, Any]]
) -> None:
    """Stripe ended the session (its deadline passed, or an earlier end whose
    transaction rolled back), its notice not here yet: Stripe refuses to end it
    again, reads it `expired`, and the row follows, once (cubic on #274)."""
    checkout_id = await _start(session)
    row = await _row(session, checkout_id)
    fake.sessions[row.provider_id]["expires_at"] = 0  # past its deadline at Stripe

    assert await service.end(session, checkout_id) is True

    assert fake.sessions[row.provider_id]["status"] == "expired"
    assert (await _row(session, checkout_id)).status == "expired"
    assert [name for name, _ in emitted] == ["payments.checkout.expired"]
    assert await service.end(session, checkout_id) is False
    assert len(emitted) == 1


def test_end_is_public() -> None:
    from payments import public

    assert "end" in public.__all__
    assert public.end is service.end
