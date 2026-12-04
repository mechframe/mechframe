"""A checkout that's refused keeps no row (CodeRabbit on #211). `start()` with
Stripe not connected, and with Stripe refusing the session, raises before it
adds anything, so even the caller's open transaction holds no checkout. A
start that works shows its row in the same count. The contract tests read HTTP
only; this is the database's side of their two refusals.

Each test saves the settings in its own session and rolls back, so the shared
row never changes. With no app built, the site's address is the one an app
would give the kernel's mail."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from payments import service, stripe_api
from payments.models import Checkout
from payments.schemas import Line, Settings
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from harness.stripe_fake import TEST_KEY, FakeStripe
from kernel import Database, Problem, email
from kernel import settings as module_settings

pytestmark = pytest.mark.db

SIGNING = "whsec_" + "aSigningSecretForTheKeepsNothingTests"


@pytest.fixture
def fake() -> Iterator[FakeStripe]:
    found = FakeStripe()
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
def site(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(email, "site_url", lambda: "https://site.test")


@pytest_asyncio.fixture(loop_scope="session")
async def session(database: Database, registered: None, site: None) -> AsyncIterator[AsyncSession]:
    async with database.sessions() as found:
        yield found
        await found.rollback()


async def _settings(db: AsyncSession, key: str, secret: str) -> None:
    form = await module_settings.form(db, service.MODULE)
    await module_settings.save(
        db,
        service.MODULE,
        {"stripe_secret_key": key, "stripe_webhook_secret": secret, "open": True},
        version=form["version"],
        via="payments.connect",
        commit=False,
    )


async def _start(db: AsyncSession, purpose: str) -> None:
    await service.start(
        db,
        purpose=purpose,
        lines=[Line("CD", 1500)],
        user_id=None,
        email=None,
        success_path="/paid",
        cancel_path="/cart",
    )


async def _rows(db: AsyncSession, purpose: str) -> int:
    found = await db.execute(
        select(func.count()).select_from(Checkout).where(Checkout.purpose == purpose)
    )
    return found.scalar_one()


def _purpose() -> str:
    return f"probe-buyer.order:keeps-{uuid.uuid4().hex[:12]}"


async def test_not_connected_keeps_no_checkout(session: AsyncSession, fake: FakeStripe) -> None:
    purpose = _purpose()
    await _settings(session, "", "")
    with pytest.raises(Problem) as refused:
        await _start(session, purpose)
    assert refused.value.code == "payments.not_connected"
    assert await _rows(session, purpose) == 0
    assert fake.asked == []


async def test_stripe_refusing_keeps_no_checkout_and_a_start_that_works_does(
    session: AsyncSession, fake: FakeStripe
) -> None:
    purpose = _purpose()
    await _settings(session, TEST_KEY, SIGNING)
    fake.trouble.append("refuse")
    with pytest.raises(Problem) as refused:
        await _start(session, purpose)
    assert refused.value.code == "payments.stripe_failed"
    assert await _rows(session, purpose) == 0
    # The positive control: the same count sees a checkout Stripe made.
    await _start(session, purpose)
    assert await _rows(session, purpose) == 1
