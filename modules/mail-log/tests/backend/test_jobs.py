"""The clean-up and the second look (contract §2 and §3): a row goes after its keep
and its count stays, and an email whose worker died doesn't wait for ever."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from mail_log import service, words
from mail_log.jobs import prune, settle
from mail_log.models import Day, Mail
from mail_log.privacy import delete_user_data, export_user_data
from sqlalchemy import select, text, update

from kernel import clock, email, jobs, privacy
from kernel.models import Job as JobRow
from kernel.models import Setting

from .conftest import Site, address, refused

pytestmark = pytest.mark.db


def _ctx(site: Site) -> Any:
    """The part of a job's context these two read."""
    return SimpleNamespace(sessions=site.database.sessions)


async def _put(site: Site, *rows: dict[str, Any]) -> None:
    async with site.database.sessions() as db:
        for row in rows:
            to = row.pop("to", None)
            values: dict[str, Any] = {
                "id": uuid.uuid4(),
                "kind": "shop.receipt",
                "state": "sent",
                "tries": 1,
                "asked_at": clock.now(),
                "address": to,
                "address_normal": to,
            }
            db.add(Mail(**(values | row)))
        await db.commit()


async def _days(site: Site) -> dict[tuple[date, str, str], int]:
    async with site.database.sessions() as db:
        return {(d.day, d.kind, d.state): d.count for d in await db.scalars(select(Day))}


# --- mail-log.prune --------------------------------------------------------------------------


async def test_a_row_goes_after_its_keep_and_the_day_s_count_stays(site: Site) -> None:
    old = clock.now() - timedelta(days=30, hours=1)
    await _put(
        site,
        {"asked_at": old, "to": "a@example.org"},
        {"asked_at": old, "to": "b@example.org"},
        {"asked_at": old, "state": "failed", "reason": "unreachable"},
        {"asked_at": clock.now() - timedelta(days=29), "to": "kept@example.org"},
    )
    await prune.run(_ctx(site), {})
    assert [row.address for row in await site.rows()] == ["kept@example.org"]
    day = old.astimezone(UTC).date()
    counted = {(day, "shop.receipt", "sent"): 2, (day, "shop.receipt", "failed"): 1}
    assert await _days(site) == counted
    # Another of the same day, let go later, adds to its count.
    await _put(site, {"asked_at": old})
    await prune.run(_ctx(site), {})
    assert (await _days(site))[(day, "shop.receipt", "sent")] == 3
    # And running it again counts nothing twice.
    await prune.run(_ctx(site), {})
    assert (await _days(site))[(day, "shop.receipt", "sent")] == 3


async def test_the_keep_is_the_site_s_to_set(site: Site) -> None:
    async with site.database.sessions() as db:
        db.add(Setting(module_id="mail-log", values={"keep_days": 7}))
        await db.commit()
    await _put(
        site,
        {"asked_at": clock.now() - timedelta(days=8)},
        {"asked_at": clock.now() - timedelta(days=6), "to": "kept@example.org"},
    )
    await prune.run(_ctx(site), {})
    assert [row.address for row in await site.rows()] == ["kept@example.org"]


async def test_more_than_one_transaction_s_worth_all_go(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "BATCH", 2)
    old = clock.now() - timedelta(days=40)
    await _put(site, *({"asked_at": old} for _ in range(5)))
    await prune.run(_ctx(site), {})
    assert await site.rows() == []
    assert sum((await _days(site)).values()) == 5


async def test_a_count_goes_after_13_months(site: Site) -> None:
    today = clock.now().astimezone(UTC).date()
    async with site.database.sessions() as db:
        for back in (395, 397):
            day = today - timedelta(days=back)
            db.add(Day(day=day, kind="shop.receipt", state="sent", count=1))
        await db.commit()
    await prune.run(_ctx(site), {})
    assert [day for day, _, _ in await _days(site)] == [today - timedelta(days=395)]


async def test_a_failed_one_let_go_can_t_be_sent_any_more(site: Site) -> None:
    to = address()
    site.post.refuses = refused("unreachable")
    await site.mail(to)
    await site.work()
    row = await site.row(to)
    async with site.database.sessions() as db:
        assert (await email.standing(db, [row.id]))[row.id].held
        await db.execute(update(Mail).values(asked_at=clock.now() - timedelta(days=31)))
        await db.commit()
    await prune.run(_ctx(site), {})
    async with site.database.sessions() as db:
        assert not (await email.standing(db, [row.id]))[row.id].held


# --- mail-log.settle -------------------------------------------------------------------------


async def _forget_to_say(site: Site, to: str, **job: Any) -> uuid.UUID:
    """An email whose job ended with nobody told, and which has waited a while."""
    await site.mail(to)
    row = await site.row(to)
    async with site.database.sessions() as db:
        if job:
            await db.execute(update(JobRow).where(JobRow.key == str(row.id)).values(**job))
        await db.execute(
            update(Mail)
            .where(Mail.id == row.id)
            .values(asked_at=clock.now() - timedelta(minutes=11))
        )
        await db.commit()
    return row.id


async def test_one_whose_worker_died_is_asked_about_again(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "ASK", 1)  # each on a page of its own
    done = datetime(2026, 12, 30, 8, tzinfo=UTC)
    sent, lost, held, gone, waits = (address(each) for each in "abcde")
    await _forget_to_say(site, sent, state="done", tries=2, finished_at=done, payload=None)
    await _forget_to_say(
        site, lost, state="dead", tries=5, finished_at=done, last_error="WorkerLost"
    )
    await _forget_to_say(
        site, held, state="dead", tries=0, finished_at=done, last_error="HeldByRestore"
    )
    ident = await _forget_to_say(site, gone)
    async with site.database.sessions() as db:
        await db.execute(text("DELETE FROM kernel_job WHERE key = :key"), {"key": str(ident)})
        await db.commit()
    await _forget_to_say(site, waits)
    await settle.run(_ctx(site), {})

    async def stands(to: str) -> tuple[str, str | None, int]:
        row = await site.row(to)
        assert row.state == "waiting" or row.ended_at is not None
        return row.state, row.reason, row.tries

    assert await stands(sent) == ("sent", None, 2)
    assert await stands(lost) == ("failed", "lost", 5)
    assert await stands(held) == ("failed", "restored", 0)
    assert await stands(gone) == ("failed", "lost", 0)
    assert await stands(waits) == ("waiting", None, 0)
    assert (await site.row(sent)).ended_at == done


async def test_a_failed_one_system_sent_again_reads_sent_when_its_worker_died(site: Site) -> None:
    """System's Retry knows nothing of the log, so a worker that dies after the send leaves
    the row at Failed. One the provider itself gave up on later stays failed."""
    done = datetime(2026, 12, 30, 8, tzinfo=UTC)
    went, refused_later, still = (address(each) for each in "abc")
    for to, reason in ((went, "unreachable"), (refused_later, words.FAILED_LATER)):
        ident = await _forget_to_say(site, to, state="done", tries=1, finished_at=done)
        async with site.database.sessions() as db:
            failed = {"state": "failed", "reason": reason, "tries": 8, "ended_at": clock.now()}
            await db.execute(update(Mail).where(Mail.id == ident).values(**failed))
            await db.commit()
    site.post.refuses = refused("unreachable")
    await site.mail(still)
    await site.work()

    async with site.database.sessions() as db:
        page = await service.mails(db, q=went, kind=None, state=None, cursor=None)
    assert [(row["state"], row["why"]) for row in page["items"]] == [("sent", None)]

    await settle.run(_ctx(site), {})
    row = await site.row(went)
    assert (row.state, row.reason, row.tries, row.ended_at) == ("sent", None, 1, done)
    assert (await site.row(refused_later)).reason == words.FAILED_LATER
    assert (await site.row(still)).reason == "unreachable"


async def test_one_sent_again_and_no_longer_wanted_says_so_when_its_worker_died(site: Site) -> None:
    """The last look before an email goes (decision 0159) ended it unsent, with nobody told."""
    done = datetime(2026, 12, 30, 8, tzinfo=UTC)
    left = address()
    ident = await _forget_to_say(
        site, left, state="done", tries=1, finished_at=done, last_error=f"{jobs.SKIPPED}already"
    )
    async with site.database.sessions() as db:
        failed = {"state": "failed", "reason": "unreachable", "tries": 5, "ended_at": clock.now()}
        await db.execute(update(Mail).where(Mail.id == ident).values(**failed))
        await db.commit()
        page = await service.mails(db, q=left, kind=None, state=None, cursor=None)
    assert [row["state"] for row in page["items"]] == ["skipped"]

    await settle.run(_ctx(site), {})
    row = await site.row(left)
    assert (row.state, row.reason, row.tries, row.ended_at) == ("skipped", "already", 0, done)


async def test_a_closing_email_s_words_aren_t_held_when_its_worker_died(site: Site) -> None:
    """The one email whose row has no address: what's held for it would name whose it was."""
    async with site.database.sessions() as db:
        await email.queue_message(db, address(), "Gone", "Gone\n", kind="kernel.account_deleted")
        await db.commit()
    [row] = await site.rows()
    async with site.database.sessions() as db:
        await db.execute(
            update(JobRow)
            .where(JobRow.key == str(row.id))
            .values(state="dead", tries=5, last_error="WorkerLost")
        )
        await db.execute(update(Mail).values(asked_at=clock.now() - timedelta(minutes=11)))
        await db.commit()
        assert (await email.standing(db, [row.id]))[row.id].held
    await settle.run(_ctx(site), {})
    assert (await site.rows())[0].state == "failed"
    async with site.database.sessions() as db:
        assert not (await email.standing(db, [row.id]))[row.id].held


async def test_a_new_one_is_left_to_its_worker(site: Site) -> None:
    to = address()
    await site.mail(to)
    async with site.database.sessions() as db:
        await db.execute(text("DELETE FROM kernel_job WHERE name = 'kernel.send_mail'"))
        await db.commit()
    await settle.run(_ctx(site), {})
    assert (await site.row(to)).state == "waiting"


# --- one person's ----------------------------------------------------------------------------


async def test_a_person_is_given_their_rows_and_erasing_takes_them_at_once(site: Site) -> None:
    mine, theirs = address("Me"), address("them")
    subject = privacy.Subject(uuid.uuid4(), mine.upper())
    await site.mail(mine)
    await site.mail(theirs)
    await site.work()
    async with site.database.sessions() as db:
        await email.skipped(db, "shop.receipt", mine, "already")
        await db.commit()
    site.post.refuses = refused("unreachable")
    await site.mail(mine, kind="shop.code")
    await site.work()
    async with site.database.sessions() as db:
        given = await export_user_data(db, subject)
        assert [(each["email"], each["to"], each["standing"]) for each in given["emails"]] == [
            ("Order receipt", mine, "sent"),
            ("Order receipt", mine, "skipped"),
            ("Code", mine, "failed"),
        ]
        assert given["emails"][1]["why"] == "It was already on the list."
        failed = (await site.rows(mine))[-1].id
        await delete_user_data(db, subject)
        await db.commit()
    assert [row.address for row in await site.rows()] == [theirs]
    assert sum((await _days(site)).values()) == 3  # counted, and naming nobody
    async with site.database.sessions() as db:
        assert not (await email.standing(db, [failed]))[failed].held


async def test_erasing_wipes_the_words_of_one_whose_worker_died_before_it_said(site: Site) -> None:
    """Its row still says Waiting, and System's Retry could have sent it for a month."""
    to = address()
    lost = await _forget_to_say(site, to, state="dead", tries=5, last_error="WorkerLost")
    async with site.database.sessions() as db:
        assert (await email.standing(db, [lost]))[lost].held
        await delete_user_data(db, privacy.Subject(uuid.uuid4(), to))
        await db.commit()
        assert not (await email.standing(db, [lost]))[lost].held
    assert await site.rows(to) == []


async def test_an_unconfirmed_account_s_address_may_be_someone_else_s(site: Site) -> None:
    to = address()
    await site.mail(to)
    async with site.database.sessions() as db:
        await service.forget(db, privacy.by_account(uuid.uuid4()).email)
        await db.commit()
    assert len(await site.rows(to)) == 1
