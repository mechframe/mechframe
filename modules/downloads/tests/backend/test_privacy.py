"""downloads' export and erase (hook 7, decision 0088): a person's purchases
are found by their account and by their address, whatever its case; erasing
deletes theirs in the caller's transaction and no one else's.

CodeRabbit on #221: a guest's purchase at an account's confirmed address is
the account's, so it's found after the account moves to another address; and
a purchase paid before an erasure, heard after it, makes nothing."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from downloads import events as downloads_events
from downloads import privacy as downloads_privacy
from downloads import service
from downloads.models import Forgotten, Grant
from sqlalchemy import exists, select, update

from kernel import Database, clock, entitlements, jobs, privacy
from kernel.auth.models import User
from kernel.email import LogMailer
from kernel.models import Job as JobRow

from .conftest import a_file, an_account, paid

pytestmark = pytest.mark.db


async def test_a_person_s_purchases_are_exported_then_erased_and_no_one_else_s(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database, "Night Drive (video)")
    mine = f"erased-{uuid.uuid4().hex[:8]}@example.test"
    theirs = f"kept-{uuid.uuid4().hex[:8]}@example.test"
    async with database.sessions() as db:
        await service.deliver(db, paid(file_id, email=mine, number=1201, name="Ada Buyer"))
        await service.deliver(db, paid(file_id, email=theirs, number=1202))
        await db.commit()

    subject = privacy.Subject(uuid.uuid4(), mine.upper())
    async with database.sessions() as db:
        exported = await downloads_privacy.export_user_data(db, subject)
        # The caller's transaction: rolled back, nothing is gone (CodeRabbit on #221).
        await downloads_privacy.delete_user_data(db, subject)
        await db.rollback()
    async with database.sessions() as db:
        both = (await db.scalars(select(Grant.email).where(Grant.file_id == file_id))).all()
    assert sorted(both) == sorted([mine, theirs])
    async with database.sessions() as db:
        await downloads_privacy.delete_user_data(db, subject)
        await db.commit()

    (bought,) = exported["downloads"]
    assert bought["file"] == "Night Drive (video)"
    assert (bought["email"], bought["name"], bought["order_number"]) == (mine, "Ada Buyer", 1201)
    assert (bought["downloads_used"], bought["downloads_left"], bought["revoked"]) == (0, 5, False)
    async with database.sessions() as db:
        left = (await db.scalars(select(Grant.email).where(Grant.file_id == file_id))).all()
    assert left == [theirs]


async def _moved(database: Database, user_id: uuid.UUID, address: str) -> None:
    async with database.sessions() as db:
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(email=address, email_normal=address.lower(), email_verified_at=clock.now())
        )
        await db.commit()


async def test_a_guest_purchase_at_a_confirmed_address_stays_the_account_s_after_it_moves(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    first = f"first-{uuid.uuid4().hex[:8]}@example.test"
    account = await an_account(database, first)
    async with database.sessions() as db:
        await service.deliver(db, paid(file_id, email=first))  # checked out signed out
        await db.commit()
    later = f"later-{uuid.uuid4().hex[:8]}@example.test"
    await _moved(database, account, later)

    async with database.sessions() as db:
        assert await service.holds(db, entitlements.Subject(account, later), file_id)
        await downloads_privacy.delete_user_data(db, privacy.Subject(account, later))
        await db.commit()
    async with database.sessions() as db:
        assert (await db.scalars(select(Grant).where(Grant.file_id == file_id))).all() == []


async def test_a_purchase_made_before_its_address_is_confirmed_joins_the_account_then(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    first = f"unconfirmed-{uuid.uuid4().hex[:8]}@example.test"
    account = await an_account(database, first, confirmed=False)
    async with database.sessions() as db:
        await service.deliver(db, paid(file_id, email=first))
        await db.commit()
    async with database.sessions() as db:
        await db.execute(
            update(User).where(User.id == account).values(email_verified_at=clock.now())
        )
        await service.joined(db, account)  # auth.user.verified, heard
        await db.commit()
    later = f"moved-{uuid.uuid4().hex[:8]}@example.test"
    await _moved(database, account, later)

    async with database.sessions() as db:
        exported = await downloads_privacy.export_user_data(db, privacy.Subject(account, later))
    assert [each["email"] for each in exported["downloads"]] == [first]


def _heard(user_id: uuid.UUID, v: int, payload: dict[str, str]) -> dict[str, object]:
    """`auth.user.verified`'s delivery, as `emit` writes it and the worker hands it over."""
    return {
        "id": str(uuid.uuid4()),
        "name": "auth.user.verified",
        "v": v,
        "emitted_at": clock.now().isoformat(),
        "payload": {"user_id": str(user_id), **payload},
    }


def _context(database: Database) -> jobs.Context:
    return jobs.Context(uuid.uuid4(), downloads_events.VERIFIED.job.name, 1, database, LogMailer())


async def test_the_address_the_event_names_joins_though_the_account_moved_before_it_was_heard(
    database: Database, installed: None
) -> None:
    """Decision 0079: v2 says which address was confirmed, so a move between
    the confirmation and the join can't lose the purchases paid at it."""
    file_id = await a_file(database)
    first = f"confirmed-{uuid.uuid4().hex[:8]}@example.test"
    account = await an_account(database, first, confirmed=False)
    async with database.sessions() as db:
        await service.deliver(db, paid(file_id, email=first))
        await db.commit()
    await _moved(database, account, f"moved-{uuid.uuid4().hex[:8]}@example.test")

    await downloads_events.VERIFIED.job.run(
        _context(database), _heard(account, 2, {"email": first.upper()})
    )

    async with database.sessions() as db:
        owner = await db.scalar(select(Grant.user_id).where(Grant.file_id == file_id))
    assert owner == account


async def test_a_version_1_delivery_still_queued_joins_on_the_account_s_confirmed_address(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    address = f"queued-{uuid.uuid4().hex[:8]}@example.test"
    account = await an_account(database, address, confirmed=False)
    async with database.sessions() as db:
        await service.deliver(db, paid(file_id, email=address))
        await db.execute(
            update(User).where(User.id == account).values(email_verified_at=clock.now())
        )
        await db.commit()

    await downloads_events.VERIFIED.job.run(_context(database), _heard(account, 1, {}))

    async with database.sessions() as db:
        owner = await db.scalar(select(Grant.user_id).where(Grant.file_id == file_id))
    assert owner == account


async def test_a_purchase_paid_before_an_erasure_and_heard_after_makes_nothing(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    address = f"forgotten-{uuid.uuid4().hex[:8]}@example.test"
    account = await an_account(database, address)
    before = clock.now() - timedelta(minutes=5)
    async with database.sessions() as db:
        await downloads_privacy.delete_user_data(db, privacy.Subject(account, address))
        await db.commit()

    async with database.sessions() as db:
        # A guest's checkout at the address, and the member's own: paid before the erasure.
        assert await service.deliver(db, paid(file_id, email=address), emitted_at=before) == 0
        made = await service.deliver(
            db, paid(file_id, email="other@example.test", user_id=account), emitted_at=before
        )
        assert made == 0
        # Bought again after it: that one is theirs.
        assert await service.deliver(db, paid(file_id, email=address), emitted_at=clock.now()) == 1
        await db.commit()
    async with database.sessions() as db:
        kept = (await db.scalars(select(Grant.email).where(Grant.file_id == file_id))).all()
    assert kept == [address]


async def _erase(database: Database) -> uuid.UUID:
    address = f"erased-{uuid.uuid4().hex[:8]}@example.test"
    account = await an_account(database, address)
    async with database.sessions() as db:
        await downloads_privacy.delete_user_data(db, privacy.Subject(account, address))
        await db.commit()
    return account


async def _kept(database: Database, account: uuid.UUID) -> bool:
    async with database.sessions() as db:
        return bool(await db.scalar(select(exists().where(Forgotten.user_id == account))))


async def test_an_erasure_outlives_its_30_days_while_a_delivery_from_before_it_may_run(
    database: Database, installed: None
) -> None:
    """Decision 0100: a purchase queued before an erasure, and heard after its
    30 days (downloads switched off meanwhile, or its delivery dead and retried),
    must still find it, or it gives the erased person their file again."""
    account = await _erase(database)
    waiting = JobRow(
        id=uuid.uuid4(),
        name=downloads_events.PAID.job.name,
        module="downloads",
        payload="{}",
        state="queued",
        run_at=clock.now() - timedelta(days=41),
        created_at=clock.now() - timedelta(days=41),
    )
    async with database.sessions() as db:
        await db.execute(
            update(Forgotten)
            .where(Forgotten.user_id == account)
            .values(erased_at=clock.now() - timedelta(days=40))
        )
        db.add(waiting)
        await db.commit()

    await _erase(database)  # an erasure prunes the old ones
    assert await _kept(database, account)

    async with database.sessions() as db:
        await db.execute(update(JobRow).where(JobRow.id == waiting.id).values(state="done"))
        await db.commit()
    await _erase(database)
    assert not await _kept(database, account)
