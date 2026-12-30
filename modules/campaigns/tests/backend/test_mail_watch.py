"""What campaigns tells whoever watches the site's mail (the kernel's hook 14,
decision 0128, `dev plans/contracts/mail-log.md` §2): why a sign-up was sent
nothing, each newsletter's kind, and every bounce, delivery and complaint the
bounce mailbox and Resend's webhook bring, whichever part of the site sent it."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
import pytest_asyncio
from campaigns import bounces, service, webhooks
from campaigns.emails import EMAIL_SKIPS, EMAILS
from campaigns.jobs import read_mailbox
from campaigns.models import Subscriber
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, clock, email

from .conftest import Heard
from .test_bounces import LOGIN, PLAIN, FakeMailbox, _sessions, arf, dsn

pytestmark = pytest.mark.db


@pytest_asyncio.fixture(loop_scope="session", autouse=True)
async def nobody(db: AsyncSession) -> None:
    await db.execute(delete(Subscriber))
    await db.commit()


def _address(name: str = "fan") -> str:
    return f"{name}-{uuid.uuid4().hex[:10]}@example.org"


async def _ask(db: AsyncSession, address: str, **given: Any) -> None:
    await service.request_news(db, address=address, name=None, source="form", **given)
    await db.commit()


async def _stands(db: AsyncSession, address: str, status: str) -> None:
    await db.execute(
        update(Subscriber).where(Subscriber.email_normal == address).values(status=status)
    )
    await db.commit()


# --- why nothing was sent ----------------------------------------------------------------


async def test_a_first_sign_up_is_sent_its_confirmation_and_skips_nothing(
    db: AsyncSession, heard: Heard
) -> None:
    await _ask(db, _address())
    assert heard.skips == []


async def test_an_address_already_on_the_list_says_so(db: AsyncSession, heard: Heard) -> None:
    address = _address()
    await _ask(db, address)
    await _stands(db, address, "subscribed")
    await _ask(db, address.upper())
    assert heard.skips == [("campaigns.confirm", address.upper(), "already_on_list")]


@pytest.mark.parametrize("aside", [True, False])
async def test_an_address_that_unsubscribed_says_so(
    db: AsyncSession, heard: Heard, aside: bool
) -> None:
    """By its link, which sets it aside too, or in a list brought from elsewhere."""
    address = _address()
    await _ask(db, address)
    await _stands(db, address, "unsubscribed")
    if aside:
        await service.set_aside(db, address, "unsubscribed", "The unsubscribe link")
    await _ask(db, address)
    assert heard.skips == [("campaigns.confirm", address, "unsubscribed")]


@pytest.mark.parametrize("why", ["bounced", "complained"])
async def test_an_address_set_aside_says_so(db: AsyncSession, heard: Heard, why: Any) -> None:
    address = _address()
    await service.set_aside(db, address, why)
    await _ask(db, address)
    assert heard.skips == [("campaigns.confirm", address, "set_aside")]


async def test_one_asking_again_too_soon_says_so_and_then_is_sent_another(
    db: AsyncSession, heard: Heard
) -> None:
    address = _address()
    await _ask(db, address)
    await _ask(db, address)
    assert heard.skips == [("campaigns.confirm", address, "asked_again")]
    await db.execute(
        update(Subscriber)
        .where(Subscriber.email_normal == address)
        .values(confirm_sent_at=clock.now() - service.RESEND_AFTER - timedelta(seconds=1))
    )
    await _ask(db, address)
    assert len(heard.skips) == 1


async def test_one_the_bot_check_holds_says_so(db: AsyncSession, heard: Heard) -> None:
    address = _address()
    await _ask(db, address, confirm=False)
    assert heard.skips == [("campaigns.confirm", address, "bot_check")]


async def test_an_address_set_aside_while_it_asks_says_so_once(
    db: AsyncSession, database: Database, heard: Heard, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = _address()
    look, looks = service.is_set_aside, 0

    async def meanwhile(session: AsyncSession, key: str) -> bool:
        nonlocal looks
        looks += 1
        found: bool = await look(session, key)
        if looks == 1:
            async with database.sessions() as other:
                await service.set_aside(other, key, "bounced", "address: 5.1.1")
                await other.commit()
        return found

    monkeypatch.setattr(service, "is_set_aside", meanwhile)
    await _ask(db, address)
    assert heard.skips == [("campaigns.confirm", address, "set_aside")]


def test_every_reason_has_words_and_the_confirmation_lasts_as_long_as_its_row() -> None:
    assert set(EMAIL_SKIPS) == {
        "already_on_list",
        "unsubscribed",
        "set_aside",
        "asked_again",
        "bot_check",
    }
    confirm = EMAILS["campaigns.confirm"]
    assert confirm.label == "Newsletter confirmation"
    assert confirm.lasts == service.KEEP_PENDING


# --- what comes back ---------------------------------------------------------------------


def _with_id(report: bytes, message_id: str) -> bytes:
    """The report, the message it returns carrying `message_id`, and the report itself
    another."""
    own = b"Message-ID: <the.report@mail.example.net>\r\n" + report
    returned = b"Subject: Winter shows"
    assert own.count(returned) == 1
    return own.replace(returned, f"Message-ID: {message_id}\r\n".encode() + returned)


async def test_every_report_in_the_mailbox_says_what_became_of_its_message(
    db: AsyncSession, database: Database, heard: Heard
) -> None:
    """A receipt's bounce too, though it sets nobody aside: it isn't the newsletter's."""
    receipt, fan, full = _address("receipt"), _address("fan"), _address("full")
    box = FakeMailbox(
        [
            ("1", PLAIN),
            ("2", _with_id(dsn(receipt), "<receipt.1@site.test>")),
            ("3", _with_id(arf(fan), "<news.2@site.test>")),
            (
                "4",
                _with_id(
                    dsn(full, action="delayed", status="4.2.2", diagnostic="smtp; 452 full"),
                    "<slow.3@site.test>",
                ),
            ),
            ("5", dsn(receipt)),  # returns no Message-ID: nothing to say of which it was
        ]
    )
    handled = await read_mailbox(_sessions(database), LOGIN, lambda login: box)
    assert handled == 4
    assert heard.outcomes == [
        ("<receipt.1@site.test>", "bounced"),
        ("<news.2@site.test>", "complained"),
    ]


def test_a_blocked_message_bounced_all_the_same() -> None:
    """Blocked for its sender, it says nothing of the address and sets nobody
    aside, but the email didn't arrive."""
    blocked = dsn(_address(), status="5.7.1", diagnostic="smtp; 550 5.7.1 blocked")
    assert bounces.outcome(_with_id(blocked, "<1@site.test>")) == ("<1@site.test>", "bounced")


def test_a_message_that_is_no_report_says_nothing() -> None:
    assert bounces.outcome(PLAIN) is None
    assert bounces.outcome(b"") is None


@pytest.mark.parametrize(
    ("kind", "state"),
    [
        ("email.delivered", "delivered"),
        ("email.bounced", "bounced"),
        ("email.suppressed", "bounced"),
        ("email.complained", "complained"),
        ("email.failed", "failed"),
    ],
)
def test_resend_s_events_say_what_became_of_a_message(kind: str, state: email.Outcome) -> None:
    event = {"type": kind, "data": {"email_id": "56761188-7520-42d8-8898-ff6fc54ce618"}}
    assert webhooks.outcome(event) == ("56761188-7520-42d8-8898-ff6fc54ce618", state)


@pytest.mark.parametrize(
    "event",
    [
        {},
        {"type": "email.opened", "data": {"email_id": "1"}},
        {"type": "email.delivered", "data": {}},
        {"type": "email.delivered", "data": {"email_id": 7}},
        {"type": "email.delivered", "data": "1"},
        {"type": ["email.delivered"], "data": {"email_id": "1"}},
    ],
)
def test_any_other_event_says_nothing(event: dict[str, Any]) -> None:
    assert webhooks.outcome(event) is None
