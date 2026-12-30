"""An unsent email's earlier saves and the trash (`campaigns.revisions`, hook 15,
decision 0134): one brought back whole, on a scheduled email too and never on a
sent one; and a deleted draft back as it was, still knowing who had it."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from campaigns import recovery, service
from campaigns.models import Delivery, Email
from campaigns.schemas import CampaignEmailChange, NewCampaignEmail
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions
from kernel.models import Revision, Trash

from ..conftest import make_staff
from .test_service import Queued, _address, _row, _run, _send_now, _subscribed, queued, quiet

pytestmark = pytest.mark.db
__all__ = ["queued", "quiet"]

TYPE = service.EMAIL_TYPE
#: What a save moves, so says nothing of what came back.
MOVES = {"version", "updated_at"}
FIRST = {
    "kind": "release",
    "subject": "Winter shows",
    "preview": "Three nights",
    "body": "Three nights in **December**.",
}


async def _writer(db: AsyncSession) -> uuid.UUID:
    return await make_staff(db, "Ana Writer", service.EMAIL_PERMISSION)


async def _draft(db: AsyncSession, by: uuid.UUID | None, **fields: Any) -> Email:
    row = await service.create(db, NewCampaignEmail(**{**FIRST, **fields}), by=by)
    await db.commit()
    return row


async def _save(db: AsyncSession, row: Email, by: uuid.UUID, **fields: Any) -> Email:
    body = CampaignEmailChange(version=row.version, **fields)
    saved = await service.change(db, row.id, body, by=by)
    await db.commit()
    return saved


async def _version(db: AsyncSession, email_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == email_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(db: AsyncSession, by: uuid.UUID, email_id: uuid.UUID, number: int) -> Email:
    now = await service.get(db, email_id)
    restored = await revisions.bring_back(
        db, by, await _version(db, email_id, number), version=now.version
    )
    await db.commit()
    row = await service.get(db, email_id)
    assert (restored.version, list(restored.left_out)) == (row.version, [])
    return row


async def _delete(db: AsyncSession, by: uuid.UUID, email_id: uuid.UUID) -> Trash:
    """Deletes the draft, and gives its row in the trash."""
    await service.remove(db, email_id, by=by)
    await db.commit()
    found = await db.scalar(select(Trash).where(Trash.type == TYPE, Trash.thing_id == email_id))
    assert found is not None
    return found


async def _read(db: AsyncSession, row: Email) -> dict[str, Any]:
    """The email as the admin reads it, without what any save moves."""
    shown = await service.full(db, row)
    return {key: value for key, value in shown.items() if key not in MOVES}


# --- an earlier save -------------------------------------------------------------------------


async def test_an_earlier_save_shows_what_changed_and_comes_back_whole(db: AsyncSession) -> None:
    ana, ben = await _writer(db), await _writer(db)
    row = await _draft(db, ana)
    before = await _read(db, row)
    await _save(db, row, ben, kind="newsletter", subject="Spring shows", preview="", body="Two.")
    _, changes, live = await revisions.shown(db, ana, await _version(db, row.id, 1))
    assert not live
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Subject", "Winter shows", "Spring shows"),
        ("Preview text", "Three nights", ""),
        ("Kind", "Release announcement", "Newsletter"),
        ("Email body", "Three nights in **December**.", "Two."),
    ]
    assert await _read(db, await _bring_back(db, ana, row.id, 1)) == before


async def test_a_scheduled_email_goes_out_as_it_was_brought_back(
    db: AsyncSession, queued: Queued
) -> None:
    ana, ben = await _writer(db), await _writer(db)
    address = _address()
    await _subscribed(db, queued, address)
    row = await _draft(db, ana)
    row = await _save(db, row, ben, subject="Spring shows")
    at = clock.now() + timedelta(minutes=5)
    await service.send(db, row.id, at.isoformat(), by=ana)
    await db.commit()
    row = await _bring_back(db, ana, row.id, 1)
    assert (row.status, row.send_at) == ("scheduled", at)
    clock.advance(301)
    assert await _run(db) == 1
    assert queued.to(address)[-1]["subject"] == "Winter shows"


async def test_a_sent_email_takes_none_back(db: AsyncSession, queued: Queued) -> None:
    ana, ben = await _writer(db), await _writer(db)
    await _subscribed(db, queued, _address())
    row = await _save(db, await _draft(db, ana), ben, subject="Spring shows")
    ident = row.id
    await _send_now(db, row)
    for _ in range(2):  # sending, then sent
        with pytest.raises(Problem) as caught:
            await _bring_back(db, ana, ident, 1)
        assert caught.value.code == "campaigns.sent"
        await db.rollback()
        await _run(db)
    assert (await service.get(db, ident)).status == "sent"


async def test_a_subject_from_before_the_mailers_rule_comes_back_on_one_line(
    db: AsyncSession,
) -> None:
    ana = await _writer(db)
    row = await _draft(db, ana)
    for number, (kept, line) in enumerate(
        [("Winter\u2028shows\u0085tonight", "Winter shows tonight"), ("\u0085", "Untitled email")]
    ):
        # As a site from before saved it: its first save since keeps what stood.
        await db.execute(update(Email).where(Email.id == row.id).values(subject=kept))
        await db.commit()
        await db.refresh(row)
        row = await _save(db, row, ana, subject=f"Spring shows {number}")
        held = await db.scalar(
            select(Revision.number)
            .where(Revision.thing_id == row.id, Revision.fields["subject"].astext == kept)
            .order_by(Revision.number.desc())
        )
        assert held is not None
        row = await _bring_back(db, ana, row.id, held)
        assert row.subject == line


async def test_a_posts_email_is_kept_too(db: AsyncSession) -> None:
    """Nobody subscribed, so it waits as a draft for someone to write more and send."""
    ana = await _writer(db)
    row = await service.from_post(
        db, post_id=uuid.uuid4(), title="Tour", summary="Twelve nights.", path="/blog/tour"
    )
    await db.commit()
    assert row is not None
    body = row.body
    row = await _save(db, row, ana, body="Come along.")
    page = await revisions.listed(db, ana, TYPE, row.id, cursor=None, limit=20)
    assert [each.by_id for each in page.rows] == [ana, None]
    assert (await _bring_back(db, ana, row.id, 1)).body == body


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_draft_comes_back_as_it_was(db: AsyncSession) -> None:
    ana = await _writer(db)
    post = uuid.uuid4()
    row = await service.create(db, NewCampaignEmail(**FIRST), by=ana, post_id=post)
    await db.commit()
    before, ident, was = await _read(db, row), row.id, row.version
    held = await _delete(db, ana, ident)
    assert held.title == "Winter shows"
    row_, _source, restored = await revisions.restore(db, ana, held.id)
    await db.commit()
    assert (row_.title, list(restored.left_out)) == ("Winter shows", [])
    back = await service.get(db, ident)
    assert back.version > was  # an editor left open on it is asked, never let over it
    assert (back.status, back.post_id) == ("draft", post)
    assert await _read(db, back) == before


async def test_a_post_with_another_email_since_keeps_that_one(db: AsyncSession) -> None:
    ana, post = await _writer(db), uuid.uuid4()
    first = await service.create(db, NewCampaignEmail(**FIRST), by=ana, post_id=post)
    await db.commit()
    ident = first.id
    held = await _delete(db, ana, ident)
    second = await service.from_post(db, post_id=post, title="Tour", summary="", path="/blog/tour")
    await db.commit()
    assert second is not None
    await revisions.restore(db, ana, held.id)
    await db.commit()
    assert (await service.get(db, ident)).post_id is None
    assert (await service.get(db, second.id)).post_id == post


async def test_a_half_sent_email_still_skips_who_had_it(
    db: AsyncSession, queued: Queued, campaigns_settings: dict[str, Any]
) -> None:
    """A restore's draft (decision 0126) deleted, then brought back and sent again."""
    campaigns_settings["send_per_hour"] = 60
    ana = await _writer(db)
    people = [_address(f"h{each}") for each in range(4)]
    await _subscribed(db, queued, *people)
    row = await _draft(db, ana, subject="Half sent")
    ident = row.id
    await _send_now(db, row)
    for _ in range(2):
        assert await _run(db) == 1
        clock.advance(61)
    had = {each["to"] for each in queued.messages if each["subject"] == "Half sent"}
    assert len(had) == 2
    await recovery.settle(db, clock.now() - timedelta(hours=2))
    await db.commit()

    held = await _delete(db, ana, ident)
    kept = str(held.aside)
    assert not any(address in kept for address in people), "the trash keeps no address"
    # One of the two asks to be forgotten meanwhile.
    gone = sorted(had)[0]
    leaving = await _row(db, gone)
    assert leaving is not None
    await service.forget(db, leaving, "Removed at their request")
    await revisions.restore(db, ana, held.id)
    await service.go_on(db, by=ana)
    await db.commit()
    rows = await db.scalar(
        select(func.count()).select_from(Delivery).where(Delivery.email_id == ident)
    )
    assert rows == 1

    await db.refresh(back := await service.get(db, ident))
    assert back.sent_to == 2
    await _send_now(db, back)
    for _ in range(4):
        clock.advance(61)
        await _run(db)
    for address in people:
        copies = [each for each in queued.to(address) if each["subject"] == "Half sent"]
        assert len(copies) == 1, address
    await db.refresh(back)
    assert (back.status, back.sent_to) == ("sent", 4)


async def test_a_deleted_draft_goes_for_good_after_its_days(db: AsyncSession) -> None:
    ana = await _writer(db)
    held = await _delete(db, ana, (await _draft(db, ana)).id)
    thing = held.thing_id
    await revisions.delete_forever(db, ana, held.id)
    await db.commit()
    assert await db.scalar(select(Trash.id).where(Trash.thing_id == thing)) is None
    assert await db.scalar(select(Revision.id).where(Revision.thing_id == thing)) is None
