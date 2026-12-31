"""Who may be asked, the don't-ask list, and the module's hooks
(`dev plans/contracts/review-requests.md` §3 and §5)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from review_requests import dashboard, emails, mail, privacy, public, render, sending, service
from review_requests.models import ReviewRequest, Stopped
from review_requests.schemas import NewReviewRequest, ReviewRequestChange
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, Problem, clock, email
from kernel import privacy as kernel_privacy

from ..conftest import address
from .conftest import At, Queued

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("nobody")]


def _body(at: At, to: str, **given: Any) -> NewReviewRequest:
    return NewReviewRequest(
        name=given.get("name", "Dana Whitfield"),
        email=to,
        about=given.get("about", "Kitchen repaint"),
        done_on=given.get("done_on", at.now.date()),
    )


async def _asked(db: AsyncSession, staff: uuid.UUID, at: At, to: str) -> ReviewRequest:
    row = await service.add(db, _body(at, to), by=staff)
    await sending.ask_now(db, row.id, by=staff)
    await db.commit()
    return row


async def _refused(db: AsyncSession, staff: uuid.UUID, body: NewReviewRequest) -> dict[str, Any]:
    with pytest.raises(Problem) as refused:
        await service.add(db, body, by=staff)
    assert refused.value.status == 422
    found: dict[str, Any] = dict(refused.value.errors or {})
    return found


# --- who may be asked ------------------------------------------------------------------------


async def test_an_address_is_in_the_list_to_ask_once(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    await service.add(db, _body(at, to), by=staff)
    await db.commit()
    errors = await _refused(db, staff, _body(at, to.upper()))
    assert errors == {"email": ["They're already in the list to ask."]}


async def test_two_adding_the_same_person_at_once_make_one(
    database: Database, db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()

    async def add() -> bool:
        async with database.sessions() as session:
            try:
                await service.add(session, _body(at, to), by=staff)
            except Problem:
                return False
            await session.commit()
            return True

    assert sorted(await asyncio.gather(add(), add())) == [False, True]
    assert await db.scalar(select(func.count()).select_from(ReviewRequest)) == 1


async def test_nobody_is_asked_twice_within_180_days(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    await _asked(db, staff, at, to)
    at.forward(days=179)
    errors = await _refused(db, staff, _body(at, to))
    assert errors == {
        "email": ["They were asked on March 10, 2027. Nobody is asked twice within 180 days."]
    }
    at.forward(days=2)
    await service.add(db, _body(at, to), by=staff)


async def test_the_work_s_day_is_within_a_year_and_not_to_come(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    today = at.now.date()
    # A day ahead of UTC's is today already for somebody.
    await service.add(db, _body(at, address(), done_on=today + timedelta(days=1)), by=staff)
    ahead = await _refused(db, staff, _body(at, address(), done_on=today + timedelta(days=2)))
    assert ahead == {"done_on": ["That day hasn't come yet."]}
    old = await _refused(db, staff, _body(at, address(), done_on=today - timedelta(days=367)))
    assert old == {"done_on": ["That's more than a year ago. They may not remember it."]}


async def test_work_done_weeks_ago_goes_the_day_after_it_s_added(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    today = at.now.date()
    row = await service.add(db, _body(at, address(), done_on=today - timedelta(days=40)), by=staff)
    assert row.due_on == today + timedelta(days=1)


def test_an_address_a_name_and_a_line_are_checked(at: At) -> None:
    for given in (
        {"to": "not an address"},
        {"to": f"{'x' * 60}@{'y' * 63}.{'z' * 63}.{'w' * 63}.example.org"},
        {"to": "a@example.org", "name": "  "},
        {"to": "a@example.org", "name": "Dana\nBcc: x@example.org"},
        {"to": "a@example.org", "about": "One\u2028two"},
    ):
        with pytest.raises(ValidationError):
            _body(at, **given)


def test_a_body_takes_json_s_own_kinds_and_nothing_near_them(at: At) -> None:
    whole = {"name": "Dana", "email": "a@example.org", "done_on": "2027-03-10"}
    assert NewReviewRequest.model_validate(whole).done_on == at.now.date()
    for day in ("20270310", "2027-03-10T00:00:00", "2027-02-30", "", 1_804_636_800, True, None):
        with pytest.raises(ValidationError):
            NewReviewRequest.model_validate({**whole, "done_on": day})
    assert ReviewRequestChange.model_validate({"version": 1, "done_on": None}).done_on is None
    for version in ("1", True, 1.0):
        with pytest.raises(ValidationError):
            ReviewRequestChange.model_validate({"version": version})


# --- changing one ----------------------------------------------------------------------------


async def test_changing_one_counts_versions_and_moves_its_day(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    row = await service.add(db, _body(at, address()), by=staff)
    await db.commit()
    await service.hold(db, before=at.now.date() + timedelta(days=30))
    await db.commit()
    await db.refresh(row)
    assert (row.state, row.version) == ("held", 2)
    with pytest.raises(Problem) as crossed:
        await service.change(db, row.id, ReviewRequestChange(version=1, name="D"), by=staff)
    assert crossed.value.code == "review-requests.changed"
    day = at.now.date() - timedelta(days=1)
    changed = await service.change(
        db,
        row.id,
        ReviewRequestChange(version=2, name="Dana W.", email=address("new"), about="", done_on=day),
        by=staff,
    )
    assert (changed.name, changed.about, changed.version) == ("Dana W.", "", 3)
    assert changed.email_normal == changed.email
    # Another day is another chance to go by itself.
    assert (changed.state, changed.due_on) == ("waiting", day + timedelta(days=3))
    same = await service.change(db, row.id, ReviewRequestChange(version=3, about=""), by=staff)
    assert same.version == 3


async def test_changing_to_someone_already_there_is_refused(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    taken = address()
    await service.add(db, _body(at, taken), by=staff)
    row = await service.add(db, _body(at, address()), by=staff)
    await db.commit()
    with pytest.raises(Problem) as refused:
        await service.change(db, row.id, ReviewRequestChange(version=1, email=taken), by=staff)
    assert refused.value.errors == {"email": ["They're already in the list to ask."]}


async def test_one_that_was_asked_can_t_be_changed_only_marked_or_removed(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    row = await _asked(db, staff, at, to)
    with pytest.raises(Problem) as refused:
        await service.change(db, row.id, ReviewRequestChange(version=2, name="D"), by=staff)
    assert refused.value.code == "review-requests.already_asked"
    assert (await service.reviewed(db, row.id, True, by=staff)).state == "reviewed"
    assert (await service.reviewed(db, row.id, True, by=staff)).state == "reviewed"
    assert (await service.reviewed(db, row.id, False, by=staff)).state == "asked"
    await service.remove(db, row.id, by=staff)
    await db.commit()
    # Forgotten, but not asked again.
    assert await service.is_stopped(db, to)
    with pytest.raises(Problem) as gone:
        await service.get(db, row.id)
    assert gone.value.status == 404


async def test_one_removed_after_it_was_asked_can_still_be_stopped_and_isn_t_asked_soon(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    """The email they have outlives what staff remove, so its Stop link does too."""
    to = address()
    row = await _asked(db, staff, at, to)
    token = render.token(row.id)
    await service.remove(db, row.id, by=staff)
    await db.commit()
    await db.refresh(row)
    assert (row.state, row.name, row.about, row.done_on) == ("removed", "", "", at.now.date())
    assert (await service.listed(db, "asked", cursor=None))["items"] == []

    # Staff can take their own entry off again, and still not ask twice within 180 days.
    listed = await db.scalar(select(Stopped).where(Stopped.email_normal == to))
    assert listed is not None
    assert listed.why == "staff"
    assert (await service.looked_up(db, token))["stopped"] is False
    await service.let_back(db, listed.id, by=staff)
    await db.commit()
    [refusal] = (await _refused(db, staff, _body(at, to)))["email"]
    assert refusal.startswith("They were asked on March 10, 2027.")

    assert (await service.stopped_by_link(db, token))["stopped"] is True
    await db.commit()
    assert (await service.looked_up(db, token))["stopped"] is True
    assert await db.scalar(select(Stopped.why).where(Stopped.email_normal == to)) == "asked"


async def test_one_never_asked_is_dropped_and_can_be_added_again(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    row = await service.add(db, _body(at, to), by=staff)
    with pytest.raises(Problem) as refused:
        await service.reviewed(db, row.id, True, by=staff)
    assert refused.value.code == "review-requests.not_asked"
    await service.remove(db, row.id, by=staff)
    await db.commit()
    assert not await service.is_stopped(db, to)
    await service.add(db, _body(at, to), by=staff)


# --- the lists -------------------------------------------------------------------------------


async def test_the_lists_page_without_a_gap_or_a_double(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    today = at.now.date()
    for number in range(5):
        await service.add(
            db, _body(at, address(), done_on=today - timedelta(days=number // 2)), by=staff
        )
        await _asked(db, staff, at, address("asked"))
        await service.stop(db, address("no"), "staff")
        at.forward(minutes=1)
    await db.commit()

    async def pages(read: Any) -> list[dict[str, Any]]:
        found, cursor = [], None
        while True:
            page = await read(cursor)
            found += page["items"]
            cursor = page["next_cursor"]
            if cursor is None:
                return found

    to_ask = await pages(lambda c: service.listed(db, "to-ask", cursor=c, limit=2))
    assert len({row["id"] for row in to_ask}) == len(to_ask) == 5
    assert [row["due_on"] for row in to_ask] == sorted(row["due_on"] for row in to_ask)
    asked = await pages(lambda c: service.listed(db, "asked", cursor=c, limit=2))
    assert len({row["id"] for row in asked}) == len(asked) == 5
    assert [row["asked_at"] for row in asked] == sorted(
        (row["asked_at"] for row in asked), reverse=True
    )
    stopped = await pages(lambda c: service.stopped_page(db, cursor=c, limit=2))
    assert len({row["id"] for row in stopped}) == len(stopped) == 5


@pytest.mark.parametrize(
    "cursor", ["x", "2027-13-40.00000000000000000000000000000000", f".{'0' * 32}", f"9e99.{'0'*32}"]
)
async def test_a_cursor_that_isn_t_one_is_422(db: AsyncSession, cursor: str) -> None:
    for read in (
        service.listed(db, "to-ask", cursor=cursor),
        service.listed(db, "asked", cursor=cursor),
        service.stopped_page(db, cursor=cursor),
    ):
        with pytest.raises(Problem) as refused:
            await read
        assert refused.value.status == 422


# --- the don't-ask list ----------------------------------------------------------------------


async def test_stopping_ends_everything_and_refuses_everyone(
    db: AsyncSession, staff: uuid.UUID, at: At, chosen: dict[str, Any]
) -> None:
    chosen["remind"] = True
    to = address()
    row = await _asked(db, staff, at, to)
    assert row.remind_on is not None
    await service.stop(db, to.upper(), "asked")
    await db.commit()
    await db.refresh(row)
    assert (row.state, row.remind_on) == ("stopped", None)
    errors = await _refused(db, staff, _body(at, to))
    assert errors == {"email": ["They asked not to get these emails."]}
    assert not await public.ask(
        db, source="booking", key="1", name="Dana", email=to, done_on=at.now.date()
    )


async def test_a_person_s_own_word_replaces_staff_s_and_stays(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    by_staff = await service.stop_by_hand(db, to, by=staff)
    assert by_staff.why == "staff"
    await service.stop(db, to, "asked")
    await service.stop(db, to, "staff")
    await db.commit()
    await db.refresh(by_staff)
    assert by_staff.why == "asked"
    with pytest.raises(Problem) as refused:
        await service.let_back(db, by_staff.id, by=staff)
    assert refused.value.code == "review-requests.not_yours"

    other = await service.stop_by_hand(db, address(), by=staff)
    await service.let_back(db, other.id, by=staff)
    assert not await service.is_stopped(db, other.email_normal)
    with pytest.raises(Problem) as gone:
        await service.let_back(db, uuid.uuid4(), by=staff)
    assert gone.value.status == 404


async def test_each_reason_reads_as_words(db: AsyncSession, staff: uuid.UUID, at: At) -> None:
    for why, words in (
        ("complained", "They marked one of these emails as spam."),
        ("bounced", "Mail to this address bounces."),
        ("staff", "They're on the don't-ask list."),
    ):
        to = address()
        await service.stop(db, to, why)  # type: ignore[arg-type]
        assert await _refused(db, staff, _body(at, to)) == {"email": [words]}


# --- another module's --------------------------------------------------------------------------


async def test_another_module_asks_once_a_key_and_never_fails(
    db: AsyncSession, at: At, queued: Queued
) -> None:
    async def ask(key: str, to: str, **given: Any) -> bool:
        return await public.ask(
            db,
            source="booking",
            key=key,
            name=given.get("name", "Dana"),
            email=to,
            about="Haircut",
            done_on=given.get("done_on", at.now.date()),
        )

    to = address()
    assert await ask("17", to)
    assert not await ask("17", address())
    assert not await ask("18", to)
    assert not await ask("19", "nonsense")
    assert not await ask("20", address(), name="")
    assert not await ask("21", address(), done_on=at.now.date() + timedelta(days=5))
    assert not await ask("22", address(), done_on=at.now.date() - timedelta(days=400))
    [row] = (await service.listed(db, "to-ask", cursor=None))["items"]
    assert (row["from_module"], row["about"]) == ("booking", "Haircut")
    assert queued.messages == []
    for source, key in (
        ("staff", "1"),
        ("Not An Id", "1"),
        ("booking", ""),
        ("booking", "x" * 101),
    ):
        with pytest.raises(ValueError, match="A request's"):
            await public.ask(db, source=source, key=key, name="D", email=to, done_on=at.now.date())


# --- what became of the mail ------------------------------------------------------------------


def _message(to: str, kind: str = "review-requests.review_request") -> email.Message:
    return email.Message(uuid.uuid4(), kind, to, clock.now())


def _ended(state: Any, **given: Any) -> email.Ended:
    return email.Ended(
        state=state,
        at=datetime.now(UTC),
        tries=1,
        reason=given.get("reason"),
        message_id=given.get("message_id"),
    )


async def test_one_that_can_t_arrive_says_why_and_a_dead_address_is_put_aside(
    db: AsyncSession, staff: uuid.UUID, at: At, chosen: dict[str, Any]
) -> None:
    chosen["remind"] = True
    slow, dead = address(), address()
    row, gone = await _asked(db, staff, at, slow), await _asked(db, staff, at, dead)
    await mail.WATCH.ended(db, _message(slow), _ended("failed", reason="address_refused"))
    await mail.WATCH.ended(db, _message(dead), _ended("failed", reason="no_such_address"))
    # Somebody else's mail, and mail to somebody never asked, are none of ours.
    await mail.WATCH.ended(db, _message(slow, "shop.receipt"), _ended("sent"))
    await mail.WATCH.ended(db, _message(address()), _ended("sent"))
    await db.commit()
    await db.refresh(row)
    await db.refresh(gone)
    assert service.item(row)["problem"] == "Their mail server refused the address."
    assert (row.state, row.remind_on) == ("asked", None)
    assert service.item(gone)["problem"] == "That address doesn't exist."
    assert gone.state == "stopped"
    assert await service.is_stopped(db, dead)
    assert not await service.is_stopped(db, slow)


@pytest.mark.parametrize("reminder", [False, True])
async def test_one_queued_as_the_switch_went_off_is_held_again_and_was_never_asked(
    db: AsyncSession, staff: uuid.UUID, at: At, chosen: dict[str, Any], reminder: bool
) -> None:
    """The last look before an email goes (decision 0159). Off means nobody is emailed,
    whatever was on its way."""
    chosen.update(on=True, remind=True, remind_days=5)
    to = address()
    row = await _asked(db, staff, at, to)
    if reminder:
        at.forward(days=5)
        assert await sending.run(db) == 1
    message = _message(to, emails.REMINDER if reminder else emails.ASK)
    look = emails.EMAIL_CHECKS[message.kind]
    assert await look(db, message) is None
    chosen["on"] = False
    assert await look(db, message) == "switched_off"
    before = row.version
    await mail.WATCH.ended(db, message, _ended("skipped", reason="switched_off"))
    await db.commit()
    await db.refresh(row)
    assert row.version == before + 1
    assert (row.remind_on, row.reminded_at) == (None, None)
    if reminder:
        assert (row.state, row.asked_at is None) == ("asked", False)
        return
    assert (row.state, row.asked_at) == ("held", None)
    chosen["on"] = True
    assert await sending.run(db) == 0  # a person decides
    await sending.ask_now(db, row.id, by=staff)
    assert row.state == "asked"  # the 180 days never began


async def test_an_ask_that_never_went_keeps_its_day_once_a_reminder_has(
    db: AsyncSession, staff: uuid.UUID, at: At, chosen: dict[str, Any]
) -> None:
    """The mail queue holds the first ask so long that the reminder goes before it. That
    person has heard from the site, so the 180 days count, whatever became of the ask."""
    chosen.update(on=True, remind=True, remind_days=5)
    to = address()
    row = await _asked(db, staff, at, to)
    ask = _message(to)
    at.forward(days=5)
    assert await sending.run(db) == 1
    await mail.WATCH.ended(db, _message(to, emails.REMINDER), _ended("sent", message_id="again"))
    await mail.WATCH.ended(db, ask, _ended("skipped", reason="switched_off"))
    await db.commit()
    await db.refresh(row)
    assert (row.state, row.asked_at is None, row.reminded_at is None) == ("asked", False, False)
    assert row.reminder_id == "again"
    assert await service.asked_lately(db, to) is not None


async def test_a_later_bounce_and_a_spam_mark_put_the_address_aside(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    for state, problem in (("bounced", "It bounced back."), ("complained", None)):
        to = address()
        row = await _asked(db, staff, at, to)
        await mail.WATCH.ended(db, _message(to), _ended("sent", message_id=f"id-{state}"))
        await mail.WATCH.outcome(db, f"id-{state}", "delivered")
        assert not await service.is_stopped(db, to)
        await mail.WATCH.outcome(db, f"id-{state}", state)  # type: ignore[arg-type]
        await mail.WATCH.outcome(db, "somebody-else's", state)  # type: ignore[arg-type]
        await db.commit()
        await db.refresh(row)
        assert row.state == "stopped"
        assert service.item(row)["problem"] == problem
        listed = await db.scalar(select(Stopped.why).where(Stopped.email_normal == to))
        assert listed == state


@pytest.mark.parametrize("late", ["id-ask", "id-reminder"])
async def test_a_spam_mark_on_either_email_counts_once_a_reminder_went(
    db: AsyncSession, staff: uuid.UUID, at: At, chosen: dict[str, Any], late: str
) -> None:
    chosen.update(on=True, remind=True, remind_days=5)
    to = address()
    row = await _asked(db, staff, at, to)
    await mail.WATCH.ended(db, _message(to), _ended("sent", message_id="id-ask"))
    await db.commit()
    at.forward(days=5)
    assert await sending.run(db) == 1
    await mail.WATCH.ended(
        db,
        _message(to, "review-requests.review_reminder"),
        _ended("sent", message_id="id-reminder"),
    )
    await db.commit()
    await mail.WATCH.outcome(db, late, "complained")
    await db.commit()
    await db.refresh(row)
    assert row.state == "stopped"
    assert await service.is_stopped(db, to)


async def test_an_old_email_tried_again_says_nothing_of_a_newer_request(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    old = await _asked(db, staff, at, to)
    before = _message(to)
    at.forward(days=200)
    new = await _asked(db, staff, at, to)
    await mail.WATCH.ended(db, _message(to), _ended("sent", message_id="id-new"))
    await mail.WATCH.ended(db, before, _ended("sent", message_id="id-old"))
    reminder = _message(to, "review-requests.review_reminder")
    await mail.WATCH.ended(db, reminder, _ended("failed", reason="no_such_address"))
    await db.commit()
    await db.refresh(old)
    await db.refresh(new)
    assert (old.message_id, new.message_id) == ("id-old", "id-new")
    # Nobody here was reminded, so a reminder that failed is none of theirs.
    assert (new.problem, await service.is_stopped(db, to)) == (None, False)


async def test_a_bounce_said_before_the_send_is_written_down_counts_a_minute_later(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    await _asked(db, staff, at, to)
    waiting = text("SELECT count(*) FROM kernel_job WHERE name = 'review-requests.outcome'")
    before = await db.scalar(waiting)
    await mail.WATCH.outcome(db, "id-early", "bounced")
    assert await db.scalar(waiting) == before + 1
    await mail.WATCH.outcome(db, "id-early", "delivered")  # nothing to do, now or later
    assert await db.scalar(waiting) == before + 1
    await mail.WATCH.ended(db, _message(to), _ended("sent", message_id="id-early"))
    assert not await service.is_stopped(db, to)
    assert await mail.said(db, "id-early", "bounced")
    assert await service.is_stopped(db, to)
    assert not await mail.said(db, "somebody-else's", "bounced")
    await db.rollback()


async def test_one_the_provider_gives_up_on_later_only_says_so(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    row = await _asked(db, staff, at, to)
    await mail.WATCH.ended(db, _message(to), _ended("sent", message_id="id-failed"))
    await mail.WATCH.outcome(db, "id-failed", "failed")
    await db.commit()
    await db.refresh(row)
    assert (row.state, service.item(row)["problem"]) == ("asked", "It couldn't be sent.")
    assert not await service.is_stopped(db, to)


# --- the dashboard, export and erase, and the prune --------------------------------------------


async def test_the_dashboard_says_what_stops_it_and_who_waits_only_while_it_s_on(
    db: AsyncSession, staff: uuid.UUID, at: At, chosen: dict[str, Any]
) -> None:
    assert await dashboard.ATTENTION(db, None) == []
    await service.add(db, _body(at, address()), by=staff)
    await service.hold(db, before=at.now.date() + timedelta(days=30))
    chosen["postal_address"] = ""
    stuck, held = await dashboard.ATTENTION(db, None)
    assert (stuck.key, held.key) == ("review-requests.stuck", "review-requests.held")
    assert stuck.why == "They're switched on, and they need a postal address."
    assert held.what == "1 customer is waiting for you to ask"
    assert service.held_words(4).what == "4 customers are waiting for you to ask"
    assert await dashboard.SETUP[0].done(db)
    chosen["on"] = False
    assert await dashboard.ATTENTION(db, None) == []
    assert not await dashboard.SETUP[0].done(db)


async def test_an_account_s_export_and_erase_go_by_its_address(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    await _asked(db, staff, at, to)
    subject = kernel_privacy.Subject(user_id=uuid.uuid4(), email=to.upper())
    exported = await privacy.export_user_data(db, subject)
    [row] = exported["review_requests"]
    assert (row["name"], row["about"], row["state"]) == (
        "Dana Whitfield",
        "Kitchen repaint",
        "asked",
    )
    assert exported["review_requests_dont_ask"] == []
    await privacy.delete_user_data(db, subject)
    await db.commit()
    assert await service.theirs(db, to) == []
    assert await service.is_stopped(db, to)
    again = await privacy.export_user_data(db, subject)
    assert again["review_requests"] == []
    assert again["review_requests_dont_ask"] == [{"email": to.upper()}]


async def test_a_request_is_kept_two_years_and_the_list_for_good(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    to = address()
    await _asked(db, staff, at, to)
    await service.stop(db, to, "asked")
    at.forward(days=729)
    assert await service.prune(db) == 0
    at.forward(days=2)
    assert await service.prune(db) == 1
    assert await service.is_stopped(db, to)


async def test_one_nobody_ever_asked_goes_two_years_after_its_day(
    db: AsyncSession, staff: uuid.UUID, at: At
) -> None:
    """Held ones would have stayed for good, and a privacy page can't promise that."""
    row = await service.add(db, _body(at, address()), by=staff)
    await service.hold(db, before=row.due_on + timedelta(days=1))
    await db.commit()
    at.forward(days=(row.due_on - at.now.date()).days + 730)
    assert await service.prune(db) == 0
    at.forward(days=1)
    assert await service.prune(db) == 1
