"""What goes out and when (`dev plans/contracts/review-requests.md` §4): the
switch, the day, the hours, the most a day, the reminder, late ones held, two
runs at once, and staff's own Ask now and Ask them all."""

from __future__ import annotations

import asyncio
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from review_requests import sending, service
from review_requests.models import ReviewRequest
from review_requests.schemas import NewReviewRequest, Settings
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem, email

from ..conftest import address
from .conftest import At, Heard, Queued

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("nobody")]


async def _add(
    db: AsyncSession, staff: uuid.UUID, at: At, *, name: str = "Dana Whitfield", **given: Any
) -> ReviewRequest:
    row = await service.add(
        db,
        NewReviewRequest(
            name=name,
            email=given.get("email", address()),
            about=given.get("about", "Kitchen repaint"),
            done_on=given.get("done_on", at.now.date()),
        ),
        by=staff,
    )
    await db.commit()
    return row


async def _run(db: AsyncSession) -> int:
    sent = await sending.run(db)
    await db.commit()
    return sent


async def _states(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(select(ReviewRequest.state, func.count()).group_by(ReviewRequest.state))
    return {row[0]: row[1] for row in rows}


async def test_nobody_is_asked_until_it_s_switched_on(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, chosen: dict[str, Any]
) -> None:
    chosen["on"] = False
    row = await _add(db, staff, at)
    at.forward(days=3)
    assert await _run(db) == 0
    assert queued.messages == []
    chosen["on"] = True
    assert await _run(db) == 1
    await db.refresh(row)
    assert (row.state, row.asked_at) == ("asked", at.now)


@pytest.mark.parametrize("gone", ["google_link", "postal_address"])
async def test_nothing_goes_while_something_is_missing(
    db: AsyncSession,
    staff: uuid.UUID,
    at: At,
    queued: Queued,
    chosen: dict[str, Any],
    gone: str,
) -> None:
    await _add(db, staff, at)
    at.forward(days=3)
    chosen[gone] = ""
    assert await _run(db) == 0
    assert queued.messages == []


async def test_nothing_goes_while_the_site_has_no_mail(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _add(db, staff, at)
    at.forward(days=3)
    monkeypatch.setattr(email, "sends", lambda mailer=None: False)
    assert await _run(db) == 0
    assert queued.messages == []


async def test_it_goes_on_its_day_once(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued
) -> None:
    row = await _add(db, staff, at)
    assert row.due_on == at.now.date() + timedelta(days=3)
    at.forward(days=2)
    assert await _run(db) == 0
    at.forward(days=1)
    assert await _run(db) == 1
    assert await _run(db) == 0
    [message] = queued.to(row.email)
    assert message["kind"] == "review-requests.review_request"
    assert message["subject"] == "How did it go?"
    # No reminder unless the owner asked for one.
    at.forward(days=30)
    assert await _run(db) == 0


async def test_it_goes_only_in_the_day_s_hours(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, chosen: dict[str, Any]
) -> None:
    await _add(db, staff, at)
    at.forward(days=3, hours=-3)  # 14:00, an hour before 15:00
    assert await _run(db) == 0
    at.forward(hours=9)  # 23:00, eight hours after it
    assert await _run(db) == 0
    chosen["send_hour"] = 20  # 20:00 to 04:00: past midnight UTC is still that day
    at.forward(hours=4)
    assert await _run(db) == 1


def test_the_hours_past_midnight_belong_to_the_day_they_began(at: At) -> None:
    cfg = Settings(send_hour=20)
    assert sending.sending_day(cfg, at.now.replace(hour=19)) is None
    assert sending.sending_day(cfg, at.now.replace(hour=20)) == date(2027, 3, 10)
    assert sending.sending_day(cfg, at.now.replace(hour=3)) == date(2027, 3, 9)
    assert sending.sending_day(cfg, at.now.replace(hour=4)) is None


async def test_one_that_s_more_than_three_days_late_is_held(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued
) -> None:
    late = await _add(db, staff, at)
    at.forward(days=1)
    fine = await _add(db, staff, at)
    at.forward(days=6)  # 4 days after the first one's day, 3 after the second's
    assert await _run(db) == 1
    await db.refresh(late)
    await db.refresh(fine)
    assert (late.state, fine.state) == ("held", "asked")
    assert queued.to(late.email) == []


async def test_the_most_a_day_and_a_run_s_batch(
    db: AsyncSession,
    staff: uuid.UUID,
    at: At,
    queued: Queued,
    chosen: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sending, "BATCH", 2)
    chosen["per_day"] = 3
    for _ in range(5):
        await _add(db, staff, at)
    at.forward(days=3)
    assert await _run(db) == 2
    assert await _run(db) == 1
    assert await _run(db) == 0
    at.forward(days=1, minutes=1)
    assert await _run(db) == 2
    assert await _states(db) == {"asked": 5}


@pytest.mark.parametrize("per_day", [1, 50, 161, 500])
def test_a_day_s_most_always_fits_in_half_of_its_hours(per_day: int) -> None:
    """Or Ask them all, which fills each day, would fall behind until the last are held again."""
    each = sending.batch(Settings(per_day=per_day))
    runs = sending.WINDOW * sending.RUNS
    assert each * runs // 2 >= per_day
    assert each >= sending.BATCH


async def test_one_added_as_another_was_asked_is_let_go(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, heard: Heard
) -> None:
    """Two people adding the same customer, and one pressing Ask now between the
    other's look and their save: the list's own rules let both in."""

    async def both() -> tuple[ReviewRequest, ReviewRequest]:
        first = await _add(db, staff, at)
        await sending.ask_now(db, first.id, by=staff)
        made = await service._insert(
            db,
            {
                "name": "Dana",
                "email": first.email,
                "email_normal": first.email_normal,
                "done_on": first.done_on,
                "due_on": first.due_on,
                "source": service.STAFF,
            },
        )
        await db.commit()
        assert made is not None
        return first, await service.get(db, made)

    first, second = await both()
    with pytest.raises(Problem) as refused:
        await sending.ask_now(db, second.id, by=staff)
    assert refused.value.code == "review-requests.asked_lately"
    assert refused.value.detail.startswith("They were asked on March 10, 2027.")
    at.forward(days=3)
    assert await _run(db) == 0
    assert len(queued.to(first.email)) == 1
    assert heard.skips == [("review-requests.review_request", first.email, "asked_lately")]
    assert await _states(db) == {"asked": 1}


async def test_one_reminder_when_the_owner_wants_one(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, chosen: dict[str, Any]
) -> None:
    chosen.update(remind=True, remind_days=5)
    row = await _add(db, staff, at)
    seen = await _add(db, staff, at)
    at.forward(days=3)
    assert await _run(db) == 2
    await service.reviewed(db, seen.id, True, by=staff)
    await db.commit()
    at.forward(days=4)
    assert await _run(db) == 0
    at.forward(days=1)
    assert await _run(db) == 1
    first, second = queued.to(row.email)
    assert second["kind"] == "review-requests.review_reminder"
    assert second["subject"] == f"Reminder: {first['subject']}"
    assert "This is the last email you'll get about it." in second["text"]
    assert len(queued.to(seen.email)) == 1
    at.forward(days=30)
    assert await _run(db) == 0


async def test_reminders_stop_with_the_setting_and_never_go_late(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, chosen: dict[str, Any]
) -> None:
    chosen.update(remind=True, remind_days=5)
    row = await _add(db, staff, at)
    at.forward(days=3)
    assert await _run(db) == 1
    chosen["remind"] = False
    at.forward(days=5)
    assert await _run(db) == 0
    chosen["remind"] = True
    at.forward(days=4)  # four days after the reminder's own
    assert await _run(db) == 0
    await db.refresh(row)
    assert row.remind_on is None
    assert len(queued.to(row.email)) == 1


async def test_two_runs_at_once_send_one_email_a_person(
    database: Database, db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued
) -> None:
    rows = [await _add(db, staff, at) for _ in range(4)]
    at.forward(days=3)

    async def once() -> int:
        async with database.sessions() as session:
            return await _run(session)

    assert sum(await asyncio.gather(once(), once(), once())) == 4
    assert [len(queued.to(row.email)) for row in rows] == [1, 1, 1, 1]


async def test_someone_who_stopped_meanwhile_is_let_go(
    db: AsyncSession,
    staff: uuid.UUID,
    at: At,
    queued: Queued,
    heard: Heard,
    chosen: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The list is read again as each email is queued: a Stop pressed after the
    run chose who's due still counts."""
    chosen["remind"] = True
    waits = await _add(db, staff, at)
    asked = await _add(db, staff, at, done_on=at.now.date() - timedelta(days=7))
    at.forward(days=1)
    assert await _run(db) == 1

    async def stopped(db: object, address: str) -> bool:
        return True

    monkeypatch.setattr(service, "is_stopped", stopped)
    at.forward(days=7)
    waits.due_on = at.now.date()
    await db.commit()
    assert await _run(db) == 0
    assert heard.skips == [
        ("review-requests.review_request", waits.email, "stopped"),
        ("review-requests.review_reminder", asked.email, "stopped"),
    ]
    await db.refresh(asked)
    assert (asked.state, asked.remind_on) == ("stopped", None)
    assert await _states(db) == {"stopped": 1}


async def test_ask_now_sends_at_any_hour_and_only_once(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, chosen: dict[str, Any]
) -> None:
    row = await _add(db, staff, at)
    at.now = at.now.replace(hour=3)
    chosen["on"] = False
    with pytest.raises(Problem) as off:
        await sending.ask_now(db, row.id, by=staff)
    assert off.value.code == "review-requests.off"
    chosen.update(on=True, postal_address="")
    with pytest.raises(Problem) as unready:
        await sending.ask_now(db, row.id, by=staff)
    assert unready.value.code == "review-requests.not_ready"
    assert "They need a postal address." in unready.value.detail
    chosen["postal_address"] = "P.O. Box 12"
    assert (await sending.ask_now(db, row.id, by=staff)).state == "asked"
    await db.commit()
    assert len(queued.to(row.email)) == 1
    with pytest.raises(Problem) as twice:
        await sending.ask_now(db, row.id, by=staff)
    assert twice.value.code == "review-requests.already_asked"


async def test_ask_now_refuses_someone_on_the_list(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = await _add(db, staff, at)

    async def stopped(db: object, address: str) -> bool:
        return True

    monkeypatch.setattr(service, "is_stopped", stopped)
    with pytest.raises(Problem) as refused:
        await sending.ask_now(db, row.id, by=staff)
    assert refused.value.code == "review-requests.stopped"
    assert queued.messages == []


async def test_ask_them_all_spreads_the_held_over_days(
    db: AsyncSession, staff: uuid.UUID, at: At, queued: Queued, chosen: dict[str, Any]
) -> None:
    chosen["per_day"] = 2
    for _ in range(5):
        await _add(db, staff, at)
    await service.hold(db, before=at.now.date() + timedelta(days=30))
    await db.commit()
    assert await _states(db) == {"held": 5}
    assert await _run(db) == 0
    assert await sending.ask_held(db, by=staff) == 5
    await db.commit()
    due = [row.due_on - at.now.date() for row in await db.scalars(select(ReviewRequest))]
    assert sorted(each.days for each in due) == [0, 0, 1, 1, 2]
    for expected in (2, 2, 1):
        assert await _run(db) == expected
        at.forward(days=1, minutes=1)
    assert await sending.ask_held(db, by=staff) == 0


async def test_a_test_email_goes_to_the_asker_alone_also_while_it_s_off(
    db: AsyncSession, at: At, queued: Queued, chosen: dict[str, Any], monkeypatch: Any
) -> None:
    chosen["on"] = False
    await sending.test(db, "me@example.org")
    [message] = queued.messages
    assert message["to"] == "me@example.org"
    assert message["subject"] == "[Test] How did it go?"
    assert message["headers"] == {}
    assert "Hi Sam," in message["text"]
    assert "Stop these emails: https://site.test/review-requests/stop\n" in message["text"]
    monkeypatch.setattr(email, "sends", lambda mailer=None: False)
    with pytest.raises(Problem) as refused:
        await sending.test(db, "me@example.org")
    assert refused.value.code == "review-requests.not_ready"
