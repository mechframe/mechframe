"""The email log on a whole site (contract `dev plans/contracts/mail-log.md` §7):
every module on, the newsletter's form answering all alike while the log says why
each was sent nothing, and a receipt that came back read from the bounce mailbox
by campaigns' own job. mail-log requires neither module, so this is here."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Mapping
from typing import Any

import httpx
import pytest
import pytest_asyncio
from campaigns import bounces
from campaigns import service as newsletter
from campaigns.jobs import read_mailbox
from campaigns.models import Subscriber
from fastapi import FastAPI
from mail_log import service
from mail_log.models import Mail
from sqlalchemy import delete, select, update

from kernel import email

pytestmark = pytest.mark.db

SITE = "https://mechframe.test"
FORM = "/api/campaigns/subscribe"
PERSON = {"website": "", "elapsed_ms": 5000}
LOGIN = bounces.Login("mail.site.test", 993, "news@site.test", "pw", "Newsletter bounces")


class Numbered(email.Mailer):
    """Sends nowhere, and answers a Message-ID as the SMTP adapter does."""

    async def send(
        self,
        to: str,
        subject: str,
        text: str,
        html: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> str:
        return f"<{uuid.uuid4().hex}@site.test>"


@pytest_asyncio.fixture(loop_scope="session")
async def site(migrated_url: str) -> AsyncIterator[FastAPI]:
    from harness.testing import build_test_app

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HARNESS_TEST_SUPPORT", "1")
        app = build_test_app(migrated_url)
    app.state.mailer.inner = Numbered()
    async with app.router.lifespan_context(app):
        async with app.state.database.sessions() as db:
            await db.execute(delete(Mail))
            await db.commit()
        yield app


async def _log(site: FastAPI, address: str) -> list[dict[str, Any]]:
    """What the log says of the address, newest first, once every email has gone."""
    await site.state.worker.run_due()
    async with site.state.database.sessions() as db:
        page = await service.mails(db, q=address, kind=None, state=None, cursor=None)
    found: list[dict[str, Any]] = page["items"]
    return found


def _address(name: str) -> str:
    return f"{name}-{uuid.uuid4().hex[:10]}@example.org"


async def test_the_form_answers_all_alike_and_the_log_says_why_each_was_sent_nothing(
    site: FastAPI,
) -> None:
    """The five reasons, the first of which is what nobody could say on 2026-12-27."""
    names = ("on-it", "left", "aside", "again", "bot")
    who = {name: _address(name) for name in names}
    homes = {name: f"203.0.113.{number}" for number, name in enumerate(names, 1)}  # five visitors

    async def ask(name: str, bot: dict[str, Any] = PERSON) -> tuple[int, Any]:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=site, client=(homes[name], 40000)),
            base_url=SITE,
            headers={"Origin": SITE, "Sec-Fetch-Site": "same-origin"},
        ) as visitor:
            answer = await visitor.post(FORM, json={"email": who[name], "bot": bot})
            return answer.status_code, answer.json()

    first = [await ask(name) for name in ("on-it", "left", "again")]
    async with site.state.database.sessions() as db:
        for name, status in (("on-it", "subscribed"), ("left", "unsubscribed")):
            theirs = Subscriber.email_normal == who[name]
            await db.execute(update(Subscriber).where(theirs).values(status=status))
        await newsletter.set_aside(db, who["aside"], "bounced")
        await db.commit()
    spam = {"website": "spam.example", "elapsed_ms": 5000}
    then = [await ask(name) for name in ("on-it", "left", "aside", "again")]
    assert {str(each) for each in [*first, *then, await ask("bot", spam)]} == {
        str((202, {"received": True}))
    }

    newest = {name: (await _log(site, who[name]))[0] for name in names}
    assert {name: row["why"] for name, row in newest.items()} == {
        "on-it": "This address is already on the newsletter's list.",
        "left": "This address unsubscribed from the newsletter, or was taken off its list.",
        "aside": "An earlier email to this address bounced or was marked as spam.",
        "again": "It asked again within 10 minutes of its last confirmation.",
        "bot": "The bot check held this sign-up.",
    }
    assert {row["state"] for row in newest.values()} == {"skipped"}
    assert {row["label"] for row in newest.values()} == {"Newsletter confirmation"}
    # And the one before it, which did go, is there under it.
    assert [row["state"] for row in await _log(site, who["again"])] == ["skipped", "sent"]


def _came_back(to: str, message_id: str) -> bytes:
    """A mail server's report (RFC 3464) that the message with this id didn't arrive."""
    return (
        "From: MAILER-DAEMON@mail.example.net\r\nTo: news@site.test\r\n"
        "Subject: Undelivered Mail Returned to Sender\r\nMIME-Version: 1.0\r\n"
        'Content-Type: multipart/report; report-type=delivery-status; boundary="B"\r\n\r\n'
        "--B\r\nContent-Type: text/plain\r\n\r\nIt could not be delivered.\r\n"
        "--B\r\nContent-Type: message/delivery-status\r\n\r\n"
        "Reporting-MTA: dns; mail.example.net\r\n\r\n"
        f"Final-Recipient: rfc822; {to}\r\nAction: failed\r\nStatus: 5.1.1\r\n"
        f"Diagnostic-Code: smtp; 550 5.1.1 <{to}>: User unknown\r\n"
        "--B\r\nContent-Type: text/rfc822-headers\r\n\r\n"
        f"From: news@site.test\r\nTo: {to}\r\nSubject: Your order\r\nMessage-ID: {message_id}\r\n"
        "--B--\r\n"
    ).encode()


class Mailbox:
    def __init__(self, *reports: bytes) -> None:
        self.waiting = [(str(uid), raw) for uid, raw in enumerate(reports)]

    def reports(self, limit: int = 200) -> list[tuple[str, bytes]]:
        return list(self.waiting)

    def done(self, uid: str) -> None:
        self.waiting = [(each, raw) for each, raw in self.waiting if each != uid]

    def close(self) -> None:
        pass


async def test_a_receipt_that_comes_back_reads_bounced(site: FastAPI) -> None:
    """Not a newsletter: whichever part of the site sent it, its report is read."""
    to, other = _address("buyer"), _address("other")
    async with site.state.database.sessions() as db:
        for each in (to, other):
            await email.queue_message(db, each, "Your order", "Thanks\n", kind="shop.receipt")
        await db.commit()
    assert (await _log(site, to))[0]["state"] == "sent"
    async with site.state.database.sessions() as db:
        message_id = await db.scalar(select(Mail.message_id).where(Mail.address == to))
    assert message_id is not None
    mailbox = Mailbox(_came_back(to, message_id))
    assert await read_mailbox(site.state.database.sessions, LOGIN, lambda login: mailbox) == 1
    [bounced] = await _log(site, to)
    assert (bounced["state"], bounced["outcome_at"] is not None) == ("bounced", True)
    assert (await _log(site, other))[0]["state"] == "sent"
