"""What the page is told (contract §2 and §7): the search, the counts, sending a
failed one again, the Dashboard's cards and the words for each reason."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from mail_log import service, words
from mail_log.models import Day
from mail_log.schemas import Mails, MailSummary
from sqlalchemy import text

from kernel import Problem, clock, email

from .conftest import Site, address, make_app, refused
from .test_jobs import _put

pytestmark = pytest.mark.db


async def _listed(site: Site, **asked: Any) -> list[dict[str, Any]]:
    wanted = {"q": None, "kind": None, "state": None, "cursor": None} | asked
    async with site.database.sessions() as db:
        page = await service.mails(db, **wanted)
        assert Mails.model_validate(page).model_dump() == page  # as the route answers it
        found: list[dict[str, Any]] = page["items"]
        return found


async def _summary(site: Site) -> dict[str, Any]:
    async with site.database.sessions() as db:
        found = await service.summary(db)
        assert MailSummary.model_validate(found).model_dump() == found
        return found


async def _again(site: Site, ident: uuid.UUID) -> dict[str, Any]:
    async with site.database.sessions() as db:
        found = await service.again(db, ident, uuid.uuid4())
        await db.commit()
        return found


async def _cards(site: Site) -> list[str]:
    async with site.database.sessions() as db:
        return [item.key for item in await service.items(db)]


# --- the words ---------------------------------------------------------------------------------


def test_every_reason_an_email_can_fail_for_has_its_words() -> None:
    assert set(words.FAILED) == set(email.REASONS)
    assert not set(words.OWN) & set(email.REASONS)
    assert set(words.FAILED) > words.SAYS_NOTHING


async def test_the_reason_it_wasn_t_sent_is_the_module_s_own_sentence(site: Site) -> None:
    assert words.why("shop.receipt", "skipped", "already") == SKIPPED
    # The module that gave it may be gone by the time it's read.
    assert words.why("gone.away", "skipped", "already") == words._NO_LONGER_SAID
    assert words.why("shop.receipt", "sent", None) is None


SKIPPED = "It was already on the list."


# --- the list ----------------------------------------------------------------------------------


async def test_a_whole_address_finds_that_one_and_a_part_finds_every_one_it_s_in(
    site: Site,
) -> None:
    await _put(
        site,
        {"to": "tom@example.org"},
        {"to": "bigtom@example.org"},
        {"to": "100%_sure@example.org"},
    )

    async def found(q: str) -> set[str]:
        return {each["address"] for each in await _listed(site, q=q)}

    assert await found(" Tom@Example.org ") == {"tom@example.org"}
    assert await found("tom") == {"tom@example.org", "bigtom@example.org"}
    assert await found("%_") == {"100%_sure@example.org"}
    assert len(await found("")) == 3
    assert await found("nobody@example.org") == set()


async def test_newsletters_are_left_out_until_asked_for(site: Site) -> None:
    await _put(
        site,
        {"kind": "campaigns.newsletter", "to": "a@example.org"},
        {"kind": "campaigns.newsletter_test", "to": "b@example.org"},
        {"to": "c@example.org"},
    )

    async def found(**asked: Any) -> set[str]:
        return {each["address"][0] for each in await _listed(site, **asked)}

    assert await found() == {"b", "c"}
    assert await found(q="a@example.org") == set()
    assert await found(kind="campaigns.newsletter") == {"a"}
    assert await found(kind="all") == {"a", "b", "c"}
    assert await found(kind="shop.receipt") == {"c"}


async def test_it_can_be_only_the_ones_that_stand_a_way(site: Site) -> None:
    await _put(site, {"state": "bounced"}, {"state": "sent"})
    assert [each["state"] for each in await _listed(site, state="bounced")] == ["bounced"]


async def test_fifty_a_page_newest_first_and_none_twice(site: Site) -> None:
    now = clock.now()
    # Two of each instant, so a page's end falls between two asked for at once.
    await _put(site, *({"asked_at": now - timedelta(minutes=n // 2)} for n in range(103)))
    seen: list[str] = []
    cursor, pages = None, 0
    async with site.database.sessions() as db:
        while cursor is not None or pages == 0:
            page = await service.mails(db, q=None, kind=None, state=None, cursor=cursor)
            seen += [each["id"] for each in page["items"]]
            cursor, pages = page["next_cursor"], pages + 1
            assert len(page["items"]) <= 50
        times = [each["asked_at"] for each in page["items"]]
        assert times == sorted(times, reverse=True)
        assert (len(seen), len(set(seen)), pages) == (103, 103, 3)
        for wrong in ("x", "2026-12-30~x", f"2026-12-30T00:00:00~{uuid.uuid4()}"):
            with pytest.raises(Problem) as refusal:
                await service.mails(db, q=None, kind=None, state=None, cursor=wrong)
            assert refusal.value.status == 422


async def test_one_between_two_tries_says_when_the_next_is(site: Site) -> None:
    to = address()
    site.post.refuses = refused("unreachable", retry_after=600)
    await site.mail(to)
    [first] = await _listed(site)
    assert (first["state"], first["next_at"]) == ("waiting", None)  # due at once
    await site.work()
    [waits] = await _listed(site)
    assert (waits["state"], waits["tries"]) == ("waiting", 1)
    assert datetime.fromisoformat(waits["next_at"]) > clock.now() + timedelta(minutes=9)


# --- sending one again -------------------------------------------------------------------------


async def test_a_refused_one_is_sent_again_and_reads_sent_on_the_same_row(site: Site) -> None:
    to = address()
    site.post.refuses = refused("unreachable")
    await site.mail(to)
    await site.work()
    [failed] = await _listed(site)
    assert (failed["state"], failed["again"]) == ("failed", "yes")
    assert failed["why"] == "The site couldn't connect to the mail server."

    site.post.refuses = None
    waits = await _again(site, uuid.UUID(failed["id"]))
    assert (waits["id"], waits["state"], waits["why"]) == (failed["id"], "waiting", None)
    await site.work()
    [sent] = await _listed(site)
    assert (sent["id"], sent["state"], sent["why"], sent["again"]) == (
        failed["id"],
        "sent",
        None,
        None,
    )
    assert [each for each, _ in site.post.sent] == [to]
    with pytest.raises(Problem) as refusal:  # once is enough
        await _again(site, uuid.UUID(failed["id"]))
    assert (refusal.value.status, refusal.value.code) == (409, "mail-log.not_failed")


async def test_a_code_that_has_run_out_isn_t_sent_again(site: Site) -> None:
    to = address()
    site.post.refuses = refused("unreachable")
    await site.mail(to, kind="shop.code")
    await site.work()
    [failed] = await _listed(site)
    assert failed["again"] == "yes"
    clock.advance(10 * 60)
    [failed] = await _listed(site)
    assert failed["again"] == "run_out"
    with pytest.raises(Problem) as refusal:
        await _again(site, uuid.UUID(failed["id"]))
    assert (refusal.value.status, refusal.value.code) == (409, "mail-log.run_out")


async def test_a_code_a_restore_held_has_run_out_and_a_receipt_hasn_t(site: Site) -> None:
    """Every one-time link is over once a site is put back from a copy (hook 13)."""
    for kind in ("shop.code", "shop.receipt"):
        await site.mail(address(), kind=kind)
    async with site.database.sessions() as db:
        await db.execute(
            text(
                "UPDATE kernel_job SET state = 'dead', last_error = 'HeldByRestore', "
                "finished_at = now() WHERE name = 'kernel.send_mail'"
            )
        )
        await db.commit()
    found = {each["kind"]: each for each in await _listed(site)}
    assert {each["state"] for each in found.values()} == {"failed"}
    assert found["shop.code"]["again"] == "run_out"
    assert found["shop.receipt"]["again"] == "yes"
    assert found["shop.receipt"]["why"] == words.FAILED["restored"]


async def test_one_whose_words_are_gone_isn_t_sent_again(site: Site) -> None:
    site.post.refuses = refused("unreachable")
    await site.mail(address())
    await site.work()
    [failed] = await _listed(site)
    ident = uuid.UUID(failed["id"])
    async with site.database.sessions() as db:
        await email.forget(db, [ident])
        await db.commit()
    assert (await _listed(site))[0]["again"] == "gone"
    with pytest.raises(Problem) as refusal:
        await _again(site, ident)
    assert (refusal.value.status, refusal.value.code) == (409, "mail-log.gone")
    with pytest.raises(Problem) as refusal:
        await _again(site, uuid.uuid4())
    assert (refusal.value.status, refusal.value.code) == (404, "mail-log.mail_not_found")


async def test_one_that_system_s_retry_took_reads_waiting(site: Site) -> None:
    site.post.refuses = refused("unreachable")
    await site.mail(address())
    await site.work()
    [failed] = await _listed(site)
    ident = uuid.UUID(failed["id"])
    async with site.database.sessions() as db:
        assert await email.retry(db, ident, by=uuid.uuid4())  # not through this module
        await db.commit()
    [waits] = await _listed(site)
    assert (waits["state"], waits["why"], waits["again"]) == ("waiting", None, None)
    with pytest.raises(Problem) as refusal:
        await _again(site, ident)
    assert refusal.value.code == "mail-log.not_failed"


# --- the counts --------------------------------------------------------------------------------


async def test_the_last_7_days_in_counts(site: Site) -> None:
    now = clock.now()
    await _put(
        site,
        *({"state": state} for state in ("sent", "delivered", "complained")),
        *({"state": state} for state in ("failed", "bounced")),
        {"state": "skipped"},
        {"state": "unset"},
        {"state": "waiting"},
        {"kind": "campaigns.newsletter"},
        {"asked_at": now - timedelta(days=6)},
        {"asked_at": now - timedelta(days=7)},  # the eighth day back
    )
    found = await _summary(site)
    assert found["week"] == {
        "sent": 4,
        "not_delivered": 2,
        "skipped": 1,
        "stopped": 1,
        "newsletters": 1,
    }
    assert (found["waiting"], found["set_up"], found["keep_days"]) == (1, True, 30)
    assert found["kinds"] == [
        {"kind": "campaigns.newsletter", "label": "Newsletter", "newsletter": True},
        {"kind": "shop.receipt", "label": "Order receipt", "newsletter": False},
    ]


async def test_the_months_count_the_rows_and_the_ones_let_go(site: Site) -> None:
    today = clock.now().astimezone(UTC).date()
    long_ago = today - timedelta(days=200)
    async with site.database.sessions() as db:
        for day in (today, long_ago):
            db.add(Day(day=day, kind="shop.receipt", state="sent", count=3))
        await db.commit()
    await _put(site, {})
    found = await _summary(site)
    assert found["week"]["sent"] == 4  # an erased person's emails still count
    assert [(each["month"], each["sent"]) for each in found["months"]] == [
        (f"{today:%Y-%m}", 4),
        (f"{long_ago:%Y-%m}", 3),
    ]
    assert [each["kind"] for each in found["kinds"]] == ["shop.receipt"]


# --- the Dashboard -----------------------------------------------------------------------------


async def test_three_failures_in_a_row_say_mail_isn_t_going_out(site: Site) -> None:
    now = clock.now()

    def at(minutes: int, state: str = "failed", reason: str | None = "unreachable") -> Any:
        return {"state": state, "reason": reason, "ended_at": now + timedelta(minutes=minutes)}

    await _put(site, at(0, "sent", None), at(1), at(2))
    assert await _cards(site) == []
    # Refused for the address alone: the mail server answered, so it says nothing either way.
    await _put(site, at(3, reason="no_such_address"), at(4, reason="restored"))
    assert await _cards(site) == []
    await _put(site, at(5, reason="sign_in_refused"))
    async with site.database.sessions() as db:
        [card] = await service.items(db)
    assert (card.key, card.tone) == ("mail-log.failing", "danger")
    assert "login or key" in card.why
    assert "@" not in f"{card.what}{card.why}"
    await _put(site, at(6, "sent", None))
    assert await _cards(site) == []


async def test_three_bounces_in_a_week_warn(site: Site) -> None:
    now = clock.now()
    bounced = {"state": "bounced", "outcome_at": now, "ended_at": now}
    await _put(site, dict(bounced), dict(bounced), bounced | {"kind": "campaigns.newsletter"})
    await _put(site, bounced | {"outcome_at": now - timedelta(days=8)})
    assert await _cards(site) == []
    await _put(site, dict(bounced))
    async with site.database.sessions() as db:
        [card] = await service.items(db)
    assert (card.key, card.tone, card.what) == (
        "mail-log.bounced",
        "warning",
        "3 emails bounced this week",
    )


async def test_no_mail_set_up_is_said_once_it_stopped_something(
    site: Site, migrated_url: str
) -> None:
    app = make_app(migrated_url, email.LogMailer())
    try:
        assert await _cards(site) == []
        await site.mail(address())
        await app.state.worker.run_due()
        async with site.database.sessions() as db:
            [card] = await service.items(db)
        assert (card.key, card.tone) == ("mail-log.not_set_up", "danger")
        assert card.why.startswith("1 email has gone nowhere")
        found = await _summary(site)
        assert (found["set_up"], found["week"]["stopped"]) == (False, 1)
        assert (await _listed(site))[0]["state"] == "unset"
    finally:
        await app.state.database.dispose()


# --- how long it takes -------------------------------------------------------------------------


async def test_100_000_rows_answer_a_search_in_under_100_ms(site: Site) -> None:
    now, rows = clock.now(), 100_000
    async with site.database.sessions() as db:
        await db.execute(
            text(
                "INSERT INTO mail_log_mail (id, kind, address, address_normal, state, tries, "
                "asked_at, ended_at) SELECT gen_random_uuid(), 'shop.receipt', a, a, 'sent', 1, "
                "t, t FROM (SELECT 'reader-' || n || '@example.org' AS a, "
                "CAST(:now AS timestamptz) - n * interval '25 seconds' AS t "
                "FROM generate_series(1, :rows) n) made"
            ),
            {"now": now, "rows": rows},
        )
        await db.commit()
        await db.execute(text("ANALYZE mail_log_mail"))
        await db.commit()
        for q in ("reader-77777@example.org", "er-77777@"):
            took = []
            for _ in range(3):
                begun = time.perf_counter()
                found = await service.mails(db, q=q, kind=None, state=None, cursor=None)
                took.append((time.perf_counter() - begun) * 1000)
            assert [each["address"] for each in found["items"]] == ["reader-77777@example.org"]
            assert min(took) < 100, f"{q!r} took {took} ms"
