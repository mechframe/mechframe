"""downloads' grants and uses, on the service (`dev plans/contracts/marketplace.md`
§2 C and §7, decision 0088).

**A real race.** Two downloads of a grant's last use: the first spends it and
holds the grant's row; the second waits on that row, and once the first
commits finds none left: 409 `downloads.used_up`. Without the row lock the
second would read the use the first was spending and both would have it.

**Events heard twice and in any order.** shop's paid and refunded each reach
downloads as a job of its own, at least once: a delivery heard twice makes
one grant a file, and a refund heard before its delivery leaves the delivery
nothing to make.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from downloads import service
from downloads.models import Grant, Hold
from sqlalchemy import func, select, text, update

from kernel import Database, Problem, entitlements
from kernel.config import reset_config

from .conftest import a_file, an_account, paid

pytestmark = pytest.mark.db


#: The variables storage needs (kernel.config): without them, storage is off.
_STORAGE = (
    "STORAGE_ENDPOINT_URL",
    "STORAGE_ACCESS_KEY_ID",
    "STORAGE_SECRET_ACCESS_KEY",
    "STORAGE_BUCKET",
)


@pytest.fixture
def storage_off(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # Blank, not unset: a variable set beats `.env`, and a blank one is missing
    # (`kernel.config.storage_missing`), so a `.env` with storage can't turn it on.
    for name in _STORAGE:
        monkeypatch.setenv(name, "")
    reset_config()
    yield
    monkeypatch.undo()
    reset_config()


async def _grants(database: Database, file_id: uuid.UUID) -> list[Grant]:
    async with database.sessions() as db:
        return list((await db.scalars(select(Grant).where(Grant.file_id == file_id))).all())


async def _waits_on_a_lock(database: Database, pid: int, *, seconds: float = 10) -> None:
    """Until the backend `pid` waits on a lock; fails after `seconds`."""
    asked = "SELECT wait_event_type FROM pg_stat_activity WHERE pid = :pid"
    for _ in range(int(seconds / 0.05)):
        async with database.sessions() as db:
            if await db.scalar(text(asked), {"pid": pid}) == "Lock":
                return
        await asyncio.sleep(0.05)
    pytest.fail(f"backend {pid} never waited on a lock")


async def _deliver(database: Database, heard: object) -> int:
    async with database.sessions() as db:
        made = await service.deliver(db, heard)  # type: ignore[arg-type]
        await db.commit()
        return made


async def test_two_downloads_of_the_last_use_give_it_to_one(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    buyer = f"race-{uuid.uuid4().hex[:8]}@example.test"
    await _deliver(database, paid(file_id, email=buyer))
    async with database.sessions() as db:
        await db.execute(update(Grant).where(Grant.file_id == file_id).values(uses_left=1))
        await db.commit()
    subject = entitlements.Subject(None, buyer)
    async with database.sessions() as first, database.sessions() as second:
        pid = await second.scalar(text("SELECT pg_backend_pid()"))
        spent = await service.spend(first, file_id, subject)
        assert spent.uses_left == 0
        waiting = asyncio.create_task(service.spend(second, file_id, subject))
        # Seen waiting on the first's row lock before the first commits, not timed
        # (CodeRabbit on #221).
        await _waits_on_a_lock(database, pid)
        assert not waiting.done()
        await first.commit()
        with pytest.raises(Problem) as refused:
            await waiting
        assert (refused.value.code, refused.value.status) == ("downloads.used_up", 409)
        await second.rollback()
    (grant,) = await _grants(database, file_id)
    assert (grant.uses, grant.uses_left) == (1, 0)


async def test_a_delivery_heard_twice_makes_one_grant_a_file(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    heard = paid(file_id, file_id)
    assert await _deliver(database, heard) == 1
    assert await _deliver(database, heard) == 0
    (grant,) = await _grants(database, file_id)
    assert grant.source == f"shop.order:{heard.order_id}"
    assert grant.uses_left == 5


async def test_a_refund_heard_before_its_delivery_leaves_nothing_to_deliver(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    heard = paid(file_id)
    async with database.sessions() as db:
        assert await service.refunded(db, service.order_source(heard.order_id)) == 0
        await db.commit()
    assert await _deliver(database, heard) == 0
    assert await _grants(database, file_id) == []


async def test_a_refund_revokes_the_orders_grants_once(database: Database, installed: None) -> None:
    file_id = await a_file(database)
    heard = paid(file_id)
    await _deliver(database, heard)
    for expected in (1, 0):
        async with database.sessions() as db:
            assert await service.refunded(db, service.order_source(heard.order_id)) == expected
            await db.commit()
    (grant,) = await _grants(database, file_id)
    assert grant.revoked_at is not None


async def test_a_grant_opens_for_the_account_or_its_confirmed_address_only(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    buyer = f"Mixed.{uuid.uuid4().hex[:8]}@Example.test"
    await _deliver(database, paid(file_id, email=buyer))
    async with database.sessions() as db:
        assert await service.holds(db, entitlements.Subject(None, buyer.upper()), file_id)
        assert not await service.holds(db, entitlements.Subject(uuid.uuid4(), None), file_id)
        assert not await service.holds(db, entitlements.Subject(None, None), file_id)
        stored = await db.scalar(select(Grant.email).where(Grant.file_id == file_id))
        assert stored == buyer.lower()


async def test_a_file_thats_gone_is_skipped_and_others_delivered(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    gone = uuid.uuid4()
    heard = paid(gone, file_id)
    assert await _deliver(database, heard) == 1
    async with database.sessions() as db:
        count = await db.scalar(
            select(func.count()).where(Grant.source == service.order_source(heard.order_id))
        )
        # Not silent (CodeRabbit on #221): the admin's Activity names the file that's gone.
        missing = await db.scalar(
            text(
                "SELECT count(*) FROM kernel_audit_event"
                " WHERE action = 'downloads.file.missing' AND target_id = :id"
            ),
            {"id": str(gone)},
        )
    assert count == 1
    assert missing == 1


async def test_a_key_spends_nothing_while_storage_is_off(
    database: Database, installed: None, storage_off: None
) -> None:
    """The link is signed before the use is spent: with storage off, 503
    `downloads.storage_off`, and the grant keeps every use, even committed."""
    file_id = await a_file(database)
    await _deliver(database, paid(file_id))
    key = "k" * 32
    async with database.sessions() as db:
        await db.execute(
            update(Grant).where(Grant.file_id == file_id).values(key_hash=service._hash(key))
        )
        await db.commit()
    async with database.sessions() as db:
        with pytest.raises(Problem) as refused:
            await service.key_link(db, key)
        await db.commit()
    assert (refused.value.code, refused.value.status) == ("downloads.storage_off", 503)
    [grant] = await _grants(database, file_id)
    assert (grant.uses, grant.uses_left) == (0, 5)


# --- the buyer's bank (`dev plans/contracts/chargebacks.md` §2, decision 0153) -----------------


async def _hold(
    database: Database, source: str, on: bool, minutes: int, *, lost: bool = False
) -> bool:
    at = datetime(2026, 12, 30, 12, tzinfo=UTC) + timedelta(minutes=minutes)
    async with database.sessions() as db:
        changed = await service.held(db, source, on, lost=lost, as_of=at)
        await db.commit()
        return changed


async def test_a_hold_heard_before_its_delivery_holds_what_is_delivered(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database)
    buyer = f"bank-{uuid.uuid4().hex[:8]}@example.test"
    heard = paid(file_id, email=buyer)
    source = service.order_source(heard.order_id)
    assert await _hold(database, source, True, 0) is True
    assert await _deliver(database, heard) == 1
    async with database.sessions() as db:
        with pytest.raises(Problem) as refused:
            await service.spend(db, file_id, entitlements.Subject(None, buyer))
        assert (refused.value.code, refused.value.status) == ("downloads.held", 409)


async def test_the_newest_word_from_the_bank_stands_in_any_order(
    database: Database, installed: None
) -> None:
    source = f"shop.order:{uuid.uuid4()}"
    assert await _hold(database, source, True, 0) is True
    assert await _hold(database, source, True, 0) is False  # the same event again
    assert await _hold(database, source, False, 10) is True
    assert await _hold(database, source, True, 5) is False  # heard late
    assert await _hold(database, source, False, 20) is False
    async with database.sessions() as db:
        assert await db.scalar(select(Hold.held).where(Hold.source == source)) is False
    never = f"shop.order:{uuid.uuid4()}"
    assert await _hold(database, never, False, 0) is False


async def test_a_lost_purchase_is_told_from_one_the_bank_still_has(
    database: Database, installed: None
) -> None:
    """Decision 0164. Two purchases of one file: it's lost once both are, and one bought
    besides that's used up asks for more, since nothing waits for a lost one."""
    file_id = await a_file(database)
    buyer = f"lost-{uuid.uuid4().hex[:8]}@example.test"
    sales = [paid(file_id, email=buyer) for _ in range(3)]
    first, second, third = (service.order_source(each.order_id) for each in sales)
    for each in sales[:2]:
        await _deliver(database, each)

    async def read() -> tuple[bool, bool, str, Any]:
        async with database.sessions() as db:
            [mine] = (await service.mine(db, entitlements.Subject(None, buyer)))["items"]
            with pytest.raises(Problem) as refused:
                await service.spend(db, file_id, entitlements.Subject(None, buyer))
            problem = refused.value
            return mine["held"], mine["lost"], problem.code, problem.extra.get("lost")

    assert await _hold(database, first, True, 0) is True
    assert await _hold(database, first, True, 1, lost=True) is False  # closed already: new words
    assert await _hold(database, first, True, 0) is False  # the older word, heard late
    assert await _hold(database, second, True, 1) is True
    assert await read() == (True, False, "downloads.held", False)
    assert await _hold(database, second, True, 2, lost=True) is False
    assert await read() == (True, True, "downloads.held", True)

    await _deliver(database, sales[2])
    async with database.sessions() as db:
        await db.execute(update(Grant).where(Grant.source == third).values(uses_left=0))
        await db.commit()
    assert await read() == (False, False, "downloads.used_up", None)
    # Opened again, it isn't lost any more.
    assert await _hold(database, first, False, 3, lost=True) is True
    async with database.sessions() as db:
        kept = select(Hold.held, Hold.lost).where(Hold.source == first)
        assert (await db.execute(kept)).one() == (False, False)


async def test_a_hold_queued_before_the_update_reads_as_on_hold() -> None:
    from downloads.events import OrderHeld

    assert OrderHeld.model_validate({"order_id": str(uuid.uuid4()), "held": True}).lost is False


async def test_the_proof_of_a_sale_is_what_was_fetched_and_when(
    database: Database, installed: None
) -> None:
    from downloads.proof import PROOF

    once, never = await a_file(database), await a_file(database)
    buyer = f"proof-{uuid.uuid4().hex[:8]}@example.test"
    heard = paid(once, never, email=buyer)
    source = service.order_source(heard.order_id)
    async with database.sessions() as db:
        assert await PROOF(db, source) is None
    await _deliver(database, heard)
    async with database.sessions() as db:
        await service.spend(db, once, entitlements.Subject(None, buyer))
        found = await PROOF(db, source)
        assert found is not None
        assert len(found.delivered) == 2
        [fetched] = found.used
        # The site gives a link. Whether the file then came down is the bucket's to know.
        assert fetched.words.startswith("The link to download ")
        assert fetched.words.endswith(" was asked for and given")
        assert fetched.at is not None
        await service.spend(db, once, entitlements.Subject(None, buyer))
        found = await PROOF(db, source)
        assert found is not None
        assert found.used[0].words.endswith(" was asked for and given 2 times, the last")
        await db.rollback()


async def test_a_module_gives_files_without_selling_them(
    database: Database, installed: None
) -> None:
    """`public.py`'s, as download-codes calls them (decision 0163)."""
    from downloads import public as downloads

    song, art = await a_file(database, "Song"), await a_file(database, "Art")
    gone, source = uuid.uuid4(), f"probe.gift:{uuid.uuid4()}"
    async with database.sessions() as db:
        # Once each, whatever it's asked again, and one that's gone is left out.
        assert await downloads.give(db, source, [song, song, gone], uses=2, name="A gift") == 1
        assert await downloads.give(db, source, [song, art], uses=9) == 1
        await db.commit()
        given = await downloads.given(db, source)
        assert [(each["title"], each["uses_left"]) for each in given] == [("Art", 9), ("Song", 2)]
        with pytest.raises(Problem) as elsewhere:
            await downloads.link(db, "probe.gift:other", song)
        assert elsewhere.value.code == "downloads.file_not_found"

        # An account that comes later has it as its own; another can't take it.
        ada = await an_account(database, f"ada-{uuid.uuid4().hex[:8]}@example.test")
        ben = await an_account(database, f"ben-{uuid.uuid4().hex[:8]}@example.test")
        await downloads.own(db, source, ada)
        await downloads.own(db, source, ben)
        await db.commit()
        assert await service.holds(db, entitlements.Subject(ada, None), song)
        assert not await service.holds(db, entitlements.Subject(ben, None), song)
        mine = await service.mine(db, entitlements.Subject(ada, None))
        assert {each["order_number"] for each in mine["items"]} == {None}

        # What's revoked stays so.
        await db.execute(
            update(Grant)
            .where(Grant.source == source, Grant.file_id == art)
            .values(revoked_at=func.now())
        )
        assert await downloads.allow_more(db, source, 3) == 1
        left = {each["title"]: each["uses_left"] for each in await downloads.given(db, source)}
        assert left == {"Art": 9, "Song": 5}
        with pytest.raises(Problem) as revoked:
            await downloads.link(db, source, art)
        assert revoked.value.code == "downloads.revoked"
        await db.rollback()


async def test_what_was_given_and_ran_out_isnt_on_the_dashboard(
    database: Database, installed: None
) -> None:
    from downloads import public as downloads

    file_id, source = await a_file(database), f"probe.gift:{uuid.uuid4()}"
    async with database.sessions() as db:
        await db.execute(update(Grant).where(Grant.uses_left == 0).values(uses_left=1))
        await downloads.give(db, source, [file_id], uses=1)
        spent = update(Grant).where(Grant.file_id == file_id)
        await db.execute(spent.values(uses_left=0, used_at=func.now()))
        assert await service.used_up_item(db) is None
        await db.execute(spent.values(order_number=7))
        assert await service.used_up_item(db) is not None
        await db.rollback()
