"""What the log writes down as each email happens (contract §2 and §7): one row for
one email, how it stands in the end, and nothing at all of what it said."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from mail_log.models import Mail
from sqlalchemy import text

from kernel import clock, email

from .conftest import Site, address, make_app, refused

pytestmark = pytest.mark.db


async def test_an_email_is_waiting_and_then_sent_on_one_row(site: Site) -> None:
    to = address("Reader")
    await site.mail(to)
    row = await site.row(to)
    assert (row.kind, row.address, row.address_normal) == ("shop.receipt", to, to.lower())
    assert (row.state, row.tries, row.ended_at, row.message_id) == ("waiting", 0, None, None)
    await site.work()
    row = await site.row(to)
    assert (row.state, row.reason, row.tries) == ("sent", None, 1)
    assert row.message_id is not None
    assert row.ended_at is not None
    assert row.ended_at >= row.asked_at


async def test_nothing_an_email_said_is_anywhere_in_the_log(site: Site) -> None:
    """The subject, the link and the code: every column of every row, read as text."""
    to = address()
    await site.mail(to)
    await site.mail(to, kind="shop.code")
    await site.work()
    site.post.refuses = refused("message_refused")
    await site.mail(to)
    await site.work()
    said = " ".join(words for _, words in site.post.sent)
    assert "s3cret" in said
    assert "481 516" in said
    async with site.database.sessions() as db:
        for whole in ("SELECT t::text FROM mail_log_mail t", "SELECT t::text FROM mail_log_day t"):
            for row in await db.scalars(text(whole)):
                for secret in ("Order 7", "Your order", "s3cret", "orders", "481 516", "said no"):
                    assert secret not in row


async def test_a_change_that_is_undone_takes_its_row_with_it(site: Site) -> None:
    to = address()
    async with site.database.sessions() as db:
        await email.queue(db, "shop.receipt", to, {"number": 1, "link": "https://site.test/o"})
        await db.rollback()
    assert await site.rows(to) == []


async def test_one_that_was_refused_says_why_and_how_often_it_was_tried(site: Site) -> None:
    to = address()
    site.post.refuses = refused("no_such_address")
    await site.mail(to)
    await site.work()
    row = await site.row(to)
    assert (row.state, row.reason, row.tries) == ("failed", "no_such_address", 1)


async def test_a_site_with_no_mail_set_up_says_it_went_nowhere(
    site: Site, migrated_url: str
) -> None:
    to = address()
    app = make_app(migrated_url, email.LogMailer())
    await site.mail(to)
    await app.state.worker.run_due()
    await app.state.database.dispose()
    assert (await site.row(to)).state == "unset"


async def test_one_the_site_chose_not_to_send_is_there_with_its_reason(site: Site) -> None:
    to = address("Fan")
    async with site.database.sessions() as db:
        await email.skipped(db, "shop.receipt", to, "already")
        await db.commit()
    row = await site.row(to)
    assert (row.state, row.reason, row.address, row.tries) == ("skipped", "already", to, 0)
    assert row.ended_at is None


# --- what the provider says later ----------------------------------------------------------


async def _sent(site: Site) -> Mail:
    to = address()
    await site.mail(to)
    await site.work()
    return await site.row(to)


async def _says(site: Site, row: Mail, *states: email.Outcome) -> Mail:
    assert row.message_id is not None
    async with site.database.sessions() as db:
        for state in states:
            await email.outcome(db, row.message_id, state)
        await db.commit()
    assert row.address is not None
    return await site.row(row.address)


@pytest.mark.parametrize(
    ("said", "stands"),
    [
        (["delivered"], "delivered"),
        (["bounced"], "bounced"),
        (["complained"], "complained"),
        (["failed"], "failed"),
        # It can come late, twice or out of order: a surer word is never undone.
        (["delivered", "bounced"], "bounced"),
        (["bounced", "delivered"], "bounced"),
        (["complained", "delivered"], "complained"),
        (["delivered", "failed"], "delivered"),
    ],
)
async def test_the_provider_s_later_word(
    site: Site, said: list[email.Outcome], stands: str
) -> None:
    row = await _says(site, await _sent(site), *said)
    assert row.state == stands
    assert row.reason == ("failed_later" if stands == "failed" else None)
    assert row.outcome_at is not None
    assert row.ended_at is not None  # when the server took it stays


async def test_a_word_on_an_email_nobody_here_sent_changes_nothing(site: Site) -> None:
    row = await _sent(site)
    async with site.database.sessions() as db:
        await email.outcome(db, "<someone.else@elsewhere.test>", "bounced")
        await db.commit()
    assert row.address is not None
    assert (await site.row(row.address)).state == "sent"


async def test_a_word_that_comes_before_the_send_is_written_down_is_kept(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A webhook can be faster than the worker, and the provider says it once."""
    to, send = address(), site.post.send

    async def told_first(*args: Any, **kwargs: Any) -> str:
        message_id = await send(*args, **kwargs)
        async with site.database.sessions() as db:
            await email.outcome(db, message_id, "bounced")
            await db.commit()
        return message_id

    monkeypatch.setattr(site.post, "send", told_first)
    before = clock.now()
    await site.mail(to)
    await site.work()
    assert (await site.row(to)).state == "sent"
    clock.advance(61)
    await site.work()
    row = await site.row(to)
    assert row.state == "bounced"
    assert row.outcome_at is not None
    assert row.outcome_at < before + timedelta(seconds=30)  # when it was said, not looked at


async def test_a_word_on_an_email_nobody_here_sent_is_looked_at_once_more_and_dropped(
    site: Site,
) -> None:
    async def looks() -> int:
        async with site.database.sessions() as db:
            waiting = "SELECT count(*) FROM kernel_job WHERE name = 'mail-log.outcome' AND state"
            return await db.scalar(text(waiting + " IN ('queued', 'running', 'dead')")) or 0

    async with site.database.sessions() as db:
        await email.outcome(db, "<someone.else@elsewhere.test>", "bounced")
        await db.commit()
    assert await looks() == 1
    clock.advance(61)
    await site.work()
    assert await looks() == 0
    # One the log knows, whose surer word stands, isn't looked at again.
    await _says(site, await _sent(site), "bounced", "delivered")
    assert await looks() == 0


# --- the last mail about an account -----------------------------------------------------------


async def test_the_mail_that_says_an_account_is_gone_names_nobody(site: Site) -> None:
    """It's asked for as the account's rows go, and would put the address back."""
    to = address()
    assert "kernel.account_deleted" in email._current().templates
    async with site.database.sessions() as db:
        await email.queue_message(db, to, "Gone", "It's gone\n", kind="kernel.account_deleted")
        await db.commit()
    [row] = await site.rows()
    assert (row.kind, row.address, row.address_normal) == ("kernel.account_deleted", None, None)
    await site.work()
    assert (await site.rows())[0].state == "sent"


async def test_and_its_words_are_not_held_when_it_fails(site: Site) -> None:
    site.post.refuses = refused()
    async with site.database.sessions() as db:
        await email.queue_message(
            db, address(), "Gone", "It's gone\n", kind="kernel.account_deleted"
        )
        await db.commit()
    await site.work()
    [row] = await site.rows()
    assert row.state == "failed"
    async with site.database.sessions() as db:
        assert not (await email.standing(db, [row.id]))[row.id].held


async def test_an_email_whose_row_is_gone_doesn_t_come_back(site: Site) -> None:
    """Asked for, erased, then refused: no row, and no words kept for one."""
    to = address()
    await site.mail(to)
    row = await site.row(to)
    async with site.database.sessions() as db:
        await db.delete(await db.get_one(Mail, row.id))
        await db.commit()
    site.post.refuses = refused()
    await site.work()
    assert await site.rows(to) == []
    async with site.database.sessions() as db:
        assert not (await email.standing(db, [row.id]))[row.id].held


async def test_an_email_sent_there_and_then_is_there_too(site: Site) -> None:
    to = address()
    email.use_sessions(site.database.sessions)
    await email.send("shop.receipt", to, {"number": 1, "link": "https://site.test/o"})
    row = await site.row(to)
    assert (row.state, row.tries) == ("sent", 1)
    assert row.asked_at > clock.now() - timedelta(minutes=1)
    assert isinstance(row.id, uuid.UUID)
