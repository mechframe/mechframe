"""After a restore (hook 13, decision 0126): what was scheduled or half sent is
a draft again, and nothing goes out until staff press Go on. The restore's
whole, over HTTP, is the contract suite's."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from campaigns import dashboard, recovery, service
from campaigns.models import Delivery, Email, Hold, Subscriber
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock
from kernel.models import AuditEvent

from .test_service import Queued, _address, _email, _run, _send_now, _subscribed, queued, quiet

pytestmark = pytest.mark.db
__all__ = ["queued", "quiet"]


async def _restored(db: AsyncSession) -> list[str]:
    left = await recovery.settle(db, clock.now() - timedelta(hours=2))
    await db.commit()
    return left or []


async def _rows(db: AsyncSession, email_id: uuid.UUID, *where: Any) -> int:
    found = await db.scalar(
        select(func.count()).select_from(Delivery).where(Delivery.email_id == email_id, *where)
    )
    return found or 0


async def test_what_was_scheduled_or_half_sent_is_a_draft_and_nothing_goes(
    db: AsyncSession, queued: Queued, campaigns_settings: dict[str, Any]
) -> None:
    campaigns_settings["send_per_hour"] = 60
    people = [_address(f"r{each}") for each in range(3)]
    await _subscribed(db, queued, *people)
    soon, half, done = await _email(db, "Soon"), await _email(db, "Half"), await _email(db, "Done")
    done.status, done.sent_at = "sent", clock.now()
    await service.send(db, soon.id, (clock.now() + timedelta(minutes=5)).isoformat(), by=None)
    await _send_now(db, half)
    assert await _run(db) == 1
    versions = {row.id: row.version for row in (soon, half)}

    left = await _restored(db)
    assert left[0].startswith("Newsletters are on hold")
    assert left[1].startswith("2 newsletters are drafts again")
    for row in (soon, half, done):
        await db.refresh(row)
    for row in (soon, half):
        assert (row.status, row.send_at, row.started_at) == ("draft", None, None)
        assert row.version == versions[row.id] + 1  # an editor open since is told
    assert done.status == "sent"
    # The copy already queued is remembered; the ones never sent aren't waiting.
    assert await _rows(db, half.id, Delivery.queued_at.is_not(None)) == 1
    assert await _rows(db, half.id, Delivery.queued_at.is_(None)) == 0
    clock.advance(3600)
    assert await _run(db) == 0


async def test_a_send_waits_for_go_on_then_skips_who_had_it(
    db: AsyncSession, queued: Queued, campaigns_settings: dict[str, Any]
) -> None:
    campaigns_settings["send_per_hour"] = 60
    first, second = _address("a"), _address("b")
    await _subscribed(db, queued, first, second)
    row = await _email(db, "Half sent")
    row_id = row.id
    await _send_now(db, row)
    assert await _run(db) == 1
    await _restored(db)
    with pytest.raises(Problem) as refused:
        await service.send(db, row_id, None, by=None)
    assert (refused.value.status, refused.value.code) == (409, "campaigns.held")
    await db.rollback()

    staff = uuid.uuid4()
    await service.go_on(db, by=staff)
    await service.go_on(db, by=staff)  # twice is no error, and one entry
    await db.commit()
    entries = select(func.count()).select_from(AuditEvent)
    entries = entries.where(
        AuditEvent.action == "campaigns.sending.resumed", AuditEvent.actor_id == staff
    )
    assert await db.scalar(entries) == 1
    await db.refresh(row)
    await _send_now(db, row)
    for _ in range(3):
        clock.advance(61)
        await _run(db)
    for address in (first, second):
        copies = [each for each in queued.to(address) if each["subject"] == "Half sent"]
        assert len(copies) == 1, address
    await db.refresh(row)
    assert (row.status, row.sent_to) == ("sent", 2)


async def test_who_had_a_half_sent_email_is_remembered_past_the_prune(
    db: AsyncSession, queued: Queued, campaigns_settings: dict[str, Any]
) -> None:
    """The copy may be old, or the hold long: the daily prune would forget them."""
    campaigns_settings["send_per_hour"] = 60
    people = [_address("old-a"), _address("old-b")]
    await _subscribed(db, queued, *people)
    row = await _email(db, "Half sent, long ago")
    await _send_now(db, row)
    assert await _run(db) == 1
    await _restored(db)
    clock.advance(31 * 24 * 3600)
    await service.prune(db)
    await service.go_on(db, by=uuid.uuid4())
    await db.commit()
    await db.refresh(row)
    await _send_now(db, row)
    for _ in range(3):
        clock.advance(61)
        await _run(db)
    for address in people:
        copies = [each for each in queued.to(address) if each["subject"] == "Half sent, long ago"]
        assert len(copies) == 1, address
    # Its rows are dated a month ahead: the tests after this one would count them in the hour.
    await db.delete(row)
    await db.commit()


async def test_a_post_s_email_waits_as_a_draft_while_on_hold(
    db: AsyncSession, queued: Queued
) -> None:
    await _subscribed(db, queued, _address())
    await _restored(db)
    made = await service.from_post(
        db, post_id=uuid.uuid4(), title="New post", summary="Words", path="/blog/new"
    )
    await db.commit()
    assert made is not None
    assert made.status == "draft"


async def test_a_test_to_oneself_still_goes(db: AsyncSession, queued: Queued) -> None:
    row = await _email(db, "Try me")
    await _restored(db)
    await service.send_test(db, row.id, to="staff@example.org")
    assert [each["subject"] for each in queued.to("staff@example.org")] == ["[Test] Try me"]


async def test_the_page_and_the_dashboard_say_so_until_go_on(
    db: AsyncSession, queued: Queued
) -> None:
    await _subscribed(db, queued, _address())
    copied_at = clock.now() - timedelta(days=1)
    await recovery.settle(db, copied_at)
    page = await service.emails_page(db, "all", None)
    assert page["setup"]["held_from"] == copied_at.isoformat()
    keys = {item.key: item.permission for item in await dashboard.ATTENTION(db, None)}
    assert keys["campaigns.held"] == service.EMAIL_PERMISSION
    await service.go_on(db, by=uuid.uuid4())
    page = await service.emails_page(db, "all", None)
    assert page["setup"]["held_from"] is None
    assert "campaigns.held" not in {item.key for item in await dashboard.ATTENTION(db, None)}
    await db.rollback()


async def test_a_site_with_no_newsletter_has_nothing_to_hold(db: AsyncSession) -> None:
    await db.execute(delete(Email))
    await db.execute(delete(Subscriber))
    assert await recovery.settle(db, clock.now()) is None
    assert await service.held(db) is None
    await db.rollback()


async def test_restored_again_while_on_hold_stays_held_from_the_older_copy(
    db: AsyncSession, queued: Queued
) -> None:
    """The second copy was made while the first restore's hold was on, so it forgot
    who left since the first copy too."""
    await _subscribed(db, queued, _address())
    older = clock.now() - timedelta(days=9)
    await recovery.settle(db, older)
    # Nothing was scheduled: one sentence.
    assert len(await recovery.settle(db, clock.now() - timedelta(hours=1)) or []) == 1
    held = await service.held(db)
    assert held is not None
    assert held.copied_at == older
    assert await db.scalar(select(func.count()).select_from(Hold)) == 1
    await db.rollback()
