"""The Marketplace opens only on the key and the details its steps were read
with (CodeRabbit on #318): a key's change and a save of the money settings each
hold payments' settings lock from their read of the settings to their caller's
commit, so one made while the owner opens is seen by the opening's check."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import cast

import pytest
import pytest_asyncio
from payments import service, stripe_api
from payments.models import Checkout, Event
from payments.schemas import Settings
from sqlalchemy import delete, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from harness.stripe_fake import LIVE_KEY, TEST_KEY, WEBHOOK_SECRET, FakeStripe
from kernel import Database, Problem, clock
from kernel import settings as module_settings

pytestmark = pytest.mark.db

#: Saved by no account: these tests make none.
NOBODY = cast(uuid.UUID, None)
WAIT = "SET LOCAL lock_timeout = '300ms'"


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


async def _money(db: AsyncSession, **changes: object) -> None:
    version = (await service.state(db)).version
    await service.save_money(db, version=version, changes=changes, by=NOBODY)


async def _connect(db: AsyncSession, key: str) -> None:
    await service.connect(db, secret_key=key, webhook_secret=WEBHOOK_SECRET, by=NOBODY)


@pytest_asyncio.fixture(loop_scope="session")
async def ready(
    database: Database, registered: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[None]:
    """Every step done with a test key and the Marketplace closed; put back after."""
    # The audit log takes an installed module's actions, and these tests install none.
    monkeypatch.setattr(service.audit, "record", lambda *args, **kept: None)
    before = stripe_api.use_transport(FakeStripe().transport)
    mark = uuid.uuid4()
    now = clock.now()
    async with database.sessions() as db:
        await _connect(db, TEST_KEY)
        await _money(db, open=False, seller_name="Vibrant Mindz", seller_address="1 Harbour St")
        db.add(
            Checkout(
                id=mark,
                provider_id=f"cs_test_{mark.hex}",
                purpose=f"probe-buyer.order:{mark}",
                live=False,
                status="paid",
                currency="usd",
                created_at=now,
                expires_at=now,
                paid_at=now,
            )
        )
        db.add(Event(provider_id=f"evt_{mark.hex}", type="probe", live=False, received_at=now))
        await db.commit()
    yield
    async with database.sessions() as db:
        await _money(db, open=False, seller_name="", seller_address="")
        await service.disconnect(db, by=NOBODY)
        await db.execute(delete(Checkout).where(Checkout.id == mark))
        await db.execute(delete(Event).where(Event.provider_id == f"evt_{mark.hex}"))
        await db.commit()
    stripe_api.use_transport(before)


async def test_an_opening_sees_the_key_changed_beside_it(database: Database, ready: None) -> None:
    """The key taken out, not yet committed, as the owner opens. A key taken out
    rather than a live one, which another test's live order could prove."""
    async with database.sessions() as key, database.sessions() as owner:
        await service.disconnect(key, by=NOBODY)
        opening = asyncio.create_task(_money(owner, open=True))
        await asyncio.sleep(0.5)
        assert not opening.done()
        await key.commit()
        with pytest.raises(Problem) as refused:
            await opening
        await owner.rollback()
    assert refused.value.code == "payments.not_ready"
    async with database.sessions() as db:
        assert (await service.state(db)).settings.open is False


async def test_a_new_key_waits_for_an_opening(database: Database, ready: None) -> None:
    async with database.sessions() as owner, database.sessions() as key:
        await owner.execute(
            text("SELECT pg_advisory_xact_lock(:class, :id)"), service.SETTINGS_LOCK
        )
        await key.execute(text(WAIT))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await _connect(key, LIVE_KEY)
        await key.rollback()
        await owner.rollback()
