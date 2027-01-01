"""The contract's acceptance tests (`dev plans/contracts/licensing.md` §7, 1 to 11),
over HTTP. Playwright's walk, the twelfth, comes with the public pages."""

from __future__ import annotations

import asyncio
import io
import json
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import requests
from licensing import sales
from licensing.models import License, Sale, Work
from licensing.proof import PROOF
from pypdf import PdfReader
from sqlalchemy import select

from kernel import Database, clock

from .conftest import ADMIN, API, STORAGE, TIERS, Browser, Started, stored, unique

pytestmark = pytest.mark.asyncio(loop_scope="session")


def code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


async def fetch(url: str) -> bytes:
    got = await asyncio.to_thread(requests.get, url, timeout=10)
    assert got.status_code == 200, got.text
    return got.content


async def pdf_of(browser: Browser, key: str) -> bytes:
    link = await browser.http.post(f"{API}/keys/{key}/files/agreement/link")
    assert link.status_code == 200, link.text
    return await fetch(link.json()["url"])


# --- 1 to 3: the words -------------------------------------------------------------------------


async def test_what_was_sold_keeps_its_words_hash_and_pdf(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.buy(beat["slug"])
    key = await browser.key(sold.email)
    before, pdf = (await browser.licenses(beat["title"]))[0], await pdf_of(browser, key)

    await browser.agreement("lease", "Something else for {{ licensee_name }}.")
    await browser.tier("basic", **{**TIERS["basic"], "price": 1, "files": ["mp3"]})
    changed = await browser.http.patch(
        f"{ADMIN}/works/{beat['id']}",
        json={"version": beat["version"], "splits": [{"name": "Someone Else", "share": 100}]},
    )
    assert changed.status_code == 200, changed.text

    assert (await browser.licenses(beat["title"]))[0] == before
    assert before["hash"] == sold.hash
    assert before["price"] == 4999
    assert await pdf_of(browser, key) == pdf
    words = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)
    assert before["license_id"] in words
    assert "Ada Lovelace" in words
    assert "Bo Drums" in words
    held = (await browser.http.get(f"{API}/keys/{key}")).json()
    assert held["files"] == ["wav", "agreement"]


async def test_the_agreement_says_the_price_and_everyones_share(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    drawn = (await browser.read(beat["slug"], "exclusive")).json()
    # The price a page asks for is the agreement's own (CodeRabbit on #350).
    assert (drawn["price"], drawn["currency"]) == (60000, "usd")
    words = drawn["text"]
    assert "$600.00" in words
    assert "WAV, stems and MP3" in words
    assert "Ada Lovelace 50%, Ada Keys 30% and Bo Drums 20%" in words
    assert "Produced by Ada Keys and Bo Drums" in words


async def test_an_agreement_a_lawyer_has_to_finish_is_never_in_use(browser: Browser) -> None:
    await browser.ready()
    made = await browser.draft("lease", "For {{ licensee_name }}. [ lawyer : the term ]")
    assert made["unfinished"]
    assert not made["active"]
    used = await browser.http.post(f"{ADMIN}/templates/lease/{made['version']}/activate")
    assert code(used) == (409, "licensing.unfinished")


async def test_an_agreement_naming_an_unknown_field_isnt_saved(browser: Browser) -> None:
    await browser.ready()
    version = await browser._version("templates", "lease")
    saved = await browser.http.put(
        f"{ADMIN}/templates/lease", json={"version": version, "body": "For {{ buyer }}."}
    )
    assert code(saved) == (422, "licensing.bad_template")


async def test_only_todays_words_can_be_accepted(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    digest = (await browser.read(beat["slug"], "basic")).json()["hash"]
    other = await browser.try_checkout(
        beat["slug"], "basic", digest, "a@example.test", legal_name="Someone Else"
    )
    assert code(other) == (409, "licensing.terms_changed")
    await browser.tier("basic", **{**TIERS["basic"], "price": 5999})
    stale = await browser.try_checkout(beat["slug"], "basic", digest, "a@example.test")
    assert code(stale) == (409, "licensing.terms_changed")


@pytest.mark.parametrize("name", ["Ada\nClause 9", "{{ price }}\u2028x", "\U0001f3b9"])
async def test_a_name_cant_add_a_line_or_print_a_blank(browser: Browser, name: str) -> None:
    await browser.ready()
    beat = await browser.beat()
    assert (await browser.read(beat["slug"], "basic", legal_name=name)).status_code == 422


# --- 4 to 6: who gets it -----------------------------------------------------------------------


async def test_two_exclusive_checkouts_at_once_start_one(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    digest = (await browser.read(beat["slug"], "exclusive")).json()["hash"]
    both = await asyncio.gather(
        *(
            browser.try_checkout(beat["slug"], "exclusive", digest, f"{unique()}@example.test")
            for _ in range(2)
        )
    )
    assert sorted(each.status_code for each in both) == [201, 409], [each.text for each in both]
    # Nothing else of it starts while it's held.
    assert code(await browser.read(beat["slug"], "basic")) == (409, "licensing.unavailable")
    shown = (await browser.http.get(f"{API}/works/{beat['slug']}")).json()
    assert shown["held"]
    assert not any(tier["available"] for tier in shown["tiers"])


async def _let_go(database: Database, work_id: str) -> None:
    """The hold run out."""
    async with database.sessions() as db:
        work = await db.get_one(Work, work_id)
        work.held_until = clock.now() - timedelta(seconds=1)
        await db.commit()


async def test_two_exclusives_paid_make_one_license_and_one_refund(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    first = await browser.start(beat["slug"], "exclusive")
    await _let_go(database, beat["id"])
    second = await browser.start(beat["slug"], "exclusive")
    await browser.pay(first)
    await browser.pay(second)

    sold = await browser.licenses(beat["title"])
    assert [(each["email"], each["status"]) for each in sold] == [(first.email, "active")]
    refunds = (await browser._made())["refunds"]
    assert [each["amount"] for each in refunds] == [60000]
    told = [each["subject"] for each in await browser.mail(second.email)]
    assert f"Your payment for {beat['title']} is being refunded" in told
    assert (await browser.http.get(f"{API}/works/{beat['slug']}")).status_code == 404
    admin = (await browser.http.get(f"{ADMIN}/works/{beat['id']}")).json()
    assert admin["state"] == "sold_exclusive"
    again = await browser.http.post(f"{ADMIN}/works/{beat['id']}/publish")
    assert code(again) == (409, "licensing.sold_exclusive")


async def _lose(browser: Browser, database: Database, trouble: str) -> tuple[str, Started]:
    """An exclusive paid second, its refund met by Stripe's `trouble`: the subject
    its buyer is told with, and the sale."""
    await browser.ready()
    beat = await browser.beat()
    first = await browser.start(beat["slug"], "exclusive")
    await _let_go(database, beat["id"])
    second = await browser.start(beat["slug"], "exclusive")
    await browser.pay(first)
    sent = await browser.http.post("/api/_test/stripe", json={"trouble": [trouble]})
    assert sent.status_code == 204, sent.text
    await browser.pay(second)
    return f"Your payment for {beat['title']} is being refunded", second


async def _status(database: Database, sale: Started) -> str:
    async with database.sessions() as db:
        found = await db.get_one(Sale, uuid.UUID(sale.purpose.partition(":")[2]))
        return found.status


async def test_a_refund_that_fails_is_tried_again_before_the_buyer_is_told(
    browser: Browser, database: Database
) -> None:
    # CodeRabbit on #319: a refund Stripe rejects is answered `failed`, not raised.
    subject, sale = await _lose(browser, database, "failed_refund")
    assert await _status(database, sale) == "lost"
    assert subject not in [each["subject"] for each in await browser.mail(sale.email)]
    await browser.http.post("/api/_test/clock", json={"advance": 301})
    await browser.run_jobs()
    assert (await browser._made())["refunds"][-1]["status"] == "succeeded"
    assert await _status(database, sale) == "refunded"
    told = [each["subject"] for each in await browser.mail(sale.email)]
    assert told.count(subject) == 1


async def test_a_refund_stripe_refuses_waits_for_a_day_or_for_staff(
    browser: Browser, database: Database
) -> None:
    # Stripe answers a key the same for 24 hours, so the early tries are refused too.
    subject, sale = await _lose(browser, database, "refuse")
    await browser.http.post("/api/_test/clock", json={"advance": 301})
    await browser.run_jobs()
    assert await _status(database, sale) == "lost"
    assert subject not in [each["subject"] for each in await browser.mail(sale.email)]
    by_hand = await browser.http.post(f"/api/_test/stripe/sessions/{sale.session['id']}/refund")
    assert by_hand.status_code == 200, by_hand.text
    await browser.run_jobs()
    told = [each["subject"] for each in await browser.mail(sale.email)]
    assert told.count(subject) == 1
    # The next try finds it refunded, and nobody's told twice.
    await browser.http.post("/api/_test/clock", json={"advance": 1201})
    await browser.run_jobs()
    assert len(await browser.mail(sale.email)) == len(told)
    assert await _status(database, sale) == "refunded"


async def test_a_pending_refund_is_told_once_it_succeeds(
    browser: Browser, database: Database
) -> None:
    subject, sale = await _lose(browser, database, "pending_refund")
    assert subject not in [each["subject"] for each in await browser.mail(sale.email)]
    [refund] = (await browser._made())["refunds"]
    settled = await browser.http.post(f"/api/_test/stripe/refunds/{refund['id']}/succeeded")
    assert settled.status_code == 200, settled.text
    await browser.run_jobs()
    told = [each["subject"] for each in await browser.mail(sale.email)]
    assert told.count(subject) == 1
    assert await _status(database, sale) == "refunded"


async def test_a_lease_begun_before_the_exclusive_is_still_issued(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    lease = await browser.start(beat["slug"], "basic")
    exclusive = await browser.start(beat["slug"], "exclusive")
    await browser.pay(exclusive)
    await browser.pay(lease)
    sold = {each["tier"]: each["status"] for each in await browser.licenses(beat["title"])}
    assert sold == {"Basic": "active", "Exclusive": "active"}
    assert (await browser._made())["refunds"] == []


async def test_going_back_from_stripe_frees_the_beat(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"], "exclusive")
    visitor = browser.stranger()
    wrong = await visitor.http.post(f"{API}/checkout/end", json={"key": "x" * 32})
    assert wrong.status_code == 204
    assert (await browser.read(beat["slug"], "basic")).status_code == 409
    ended = await visitor.http.post(f"{API}/checkout/end", json={"key": begun.back})
    assert ended.status_code == 204, ended.text
    assert (await browser.read(beat["slug"], "basic")).status_code == 200


async def test_a_payment_heard_twice_issues_one_license(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.buy(beat["slug"])
    async with database.sessions() as db:
        await sales.paid(db, sold.purpose)
        await db.commit()
    await browser.run_jobs()
    assert len(await browser.licenses(beat["title"])) == 1
    mailed = [each["subject"] for each in await browser.mail(sold.email)]
    assert mailed.count(f"Your license for {beat['title']}") == 1


async def test_a_refund_heard_first_issues_none(browser: Browser, database: Database) -> None:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"], "exclusive")
    async with database.sessions() as db:
        await sales.refunded(db, begun.purpose, full=True)
        await db.commit()
    await browser.pay(begun)
    assert await browser.licenses(beat["title"]) == []
    assert (await browser.read(beat["slug"], "basic")).status_code == 200


# --- 7 and 8: who may open it ------------------------------------------------------------------


async def test_files_open_for_the_buyer_alone_and_never_after_a_refund(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    buyer = browser.stranger()
    person = await buyer.as_new()
    begun = await buyer.start(beat["slug"], "premium", email=person.email)
    assert (await buyer.http.get(f"{API}/mine")).json() == {"items": [], "next_cursor": None}
    await browser.pay(begun)

    mine = (await buyer.http.get(f"{API}/mine")).json()["items"]
    assert [each["files"] for each in mine] == [["wav", "stems", "agreement"]]
    links = f"{API}/licenses/{mine[0]['id']}/files"
    opened = await buyer.http.post(f"{links}/stems/link")
    assert opened.status_code == 200, opened.text
    assert (await fetch(opened.json()["url"])).startswith(b"PK")
    assert code(await buyer.http.post(f"{links}/mp3/link")) == (404, "licensing.file_not_found")

    other = browser.stranger()
    assert (await other.http.post(f"{links}/wav/link")).status_code in (401, 403)
    await other.as_new()
    assert (await other.http.post(f"{links}/wav/link")).status_code in (403, 404)
    assert (await other.http.get(f"{API}/mine")).json() == {"items": [], "next_cursor": None}

    key = await browser.key(person.email)
    back = await browser.http.post(f"{ADMIN}/licenses/{mine[0]['id']}/refund")
    assert back.status_code == 200, back.text
    await browser.run_jobs()
    assert (await buyer.http.post(f"{links}/wav/link")).status_code in (403, 404, 410)
    closed = await other.http.post(f"{API}/keys/{key}/files/wav/link")
    assert code(closed) == (410, "licensing.revoked")
    assert (await buyer.http.get(f"{API}/mine")).json()["items"][0]["status"] == "revoked"


async def test_a_license_the_bank_has_is_on_hold_until_its_won(browser: Browser) -> None:
    """`dev plans/contracts/chargebacks.md` §2: the license stands, its files are
    closed to its buyer, and an exclusive's beat stays off the site."""
    await browser.ready()
    beat = await browser.beat()
    buyer = browser.stranger()
    person = await buyer.as_new()
    begun = await buyer.start(beat["slug"], "exclusive", email=person.email)
    await browser.pay(begun)
    [sold] = await browser.licenses(beat["title"])
    assert sold["held_at"] is None
    key = await browser.key(person.email)
    dispute = await browser.dispute(begun)

    [mine] = (await buyer.http.get(f"{API}/mine")).json()["items"]
    assert (mine["held"], mine["status"], mine["files"]) == (True, "active", [])
    links = f"{API}/licenses/{sold['id']}/files"
    refused = await buyer.http.post(f"{links}/wav/link")
    assert code(refused) == (409, "licensing.held")
    assert refused.json()["detail"].startswith("Your bank is looking into this payment")
    guest = browser.stranger()
    assert (await guest.http.get(f"{API}/keys/{key}")).json()["held"] is True
    assert code(await guest.http.post(f"{API}/keys/{key}/files/wav/link")) == (
        409,
        "licensing.held",
    )
    checked = (await guest.http.get(f"{API}/licenses/{sold['license_id']}")).json()
    assert checked["held"] is True
    assert (await guest.http.get(f"{API}/works/{beat['slug']}")).status_code == 404

    [admin] = await browser.licenses(beat["title"])
    assert admin["held_at"] is not None
    # Staff open its files, the agreement most of all: it's what answers the bank.
    assert (await browser.http.post(f"{links}/agreement/link")).status_code == 200
    assert code(await browser.http.post(f"{ADMIN}/licenses/{sold['id']}/resend")) == (
        409,
        "licensing.held",
    )
    assert code(await browser.http.post(f"{ADMIN}/licenses/{sold['id']}/refund")) == (
        409,
        "payments.disputed",
    )

    await browser.bank_says(dispute, "won")
    [admin] = await browser.licenses(beat["title"])
    assert admin["held_at"] is None
    assert (await buyer.http.post(f"{links}/wav/link")).status_code == 200
    assert (await guest.http.get(f"{API}/licenses/{sold['license_id']}")).json()["held"] is False


async def test_a_license_the_bank_gave_back_says_so_to_its_buyer_and_staff(
    browser: Browser,
) -> None:
    """Decision 0164: closed as before. Whoever checks its number reads what they'd read
    of one refunded: the rest is its buyer's business."""
    await browser.ready()
    beat = await browser.beat()
    buyer, guest = browser.stranger(), browser.stranger()
    person = await buyer.as_new()
    begun = await buyer.start(beat["slug"], email=person.email)
    await browser.pay(begun)
    [sold] = await browser.licenses(beat["title"])
    key = await browser.key(person.email)
    dispute = await browser.dispute(begun)

    async def read() -> list[Any]:
        [mine] = (await buyer.http.get(f"{API}/mine")).json()["items"]
        by_key = (await guest.http.get(f"{API}/keys/{key}")).json()
        [listed] = await browser.licenses(beat["title"])
        one = (await browser.http.get(f"{ADMIN}/licenses/{sold['id']}")).json()
        checked = (await guest.http.get(f"{API}/licenses/{sold['license_id']}")).json()
        assert "lost" not in checked
        return [
            {
                (each["status"], each["held"], each["lost"], *each["files"])
                for each in (mine, by_key)
            },
            {(each["status"], each["held_at"] is not None, each["lost"]) for each in (listed, one)},
            (checked["status"], checked["held"]),
        ]

    async def refusals() -> list[tuple[int, str, bool, str]]:
        found = [
            await buyer.http.post(f"{API}/licenses/{sold['id']}/files/wav/link"),
            await guest.http.post(f"{API}/keys/{key}/files/wav/link"),
            await browser.http.post(f"{ADMIN}/licenses/{sold['id']}/resend"),
        ]
        said = [(each.status_code, each.json()) for each in found]
        return [(status, body["code"], body["lost"], body["detail"][:28]) for status, body in said]

    assert await read() == [
        {("active", True, False)},
        {("active", True, False)},
        ("test", True),
    ]
    assert await refusals() == [
        (409, "licensing.held", False, "Your bank is looking into th"),
        (409, "licensing.held", False, "Your bank is looking into th"),
        (409, "licensing.held", False, "The buyer's bank took this p"),
    ]
    await browser.bank_says(dispute, "lost")
    assert await read() == [{("active", True, True)}, {("active", True, True)}, ("revoked", False)]
    assert await refusals() == [
        (409, "licensing.held", True, "Your bank gave you this paym"),
        (409, "licensing.held", True, "Your bank gave you this paym"),
        (409, "licensing.held", True, "The buyer's bank gave them t"),
    ]
    await browser.bank_says(dispute, "won")
    assert await read() == [
        {("active", False, False, "wav", "agreement")},
        {("active", False, False)},
        ("test", False),
    ]


async def test_a_dispute_heard_first_issues_the_license_on_hold(
    browser: Browser, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"])
    await browser.http.post(f"/api/_test/stripe/sessions/{begun.session['id']}/pay", json={})

    async def held(db: Any, checkout_id: str) -> bool:
        assert checkout_id == begun.checkout_id
        return True

    monkeypatch.setattr(sales.payments, "held", held)
    for _ in range(2):
        async with database.sessions() as db:
            await sales.held(db, begun.purpose)
            await db.commit()
    [found] = await browser.licenses(beat["title"])
    assert (found["status"], found["held_at"] is not None) == ("active", True)
    async with database.sessions() as db:
        for none in ("shop.order:1", "licensing.sale:nonsense", f"licensing.sale:{uuid.uuid4()}"):
            await sales.held(db, none)
            assert await PROOF(db, none) is None


async def test_the_proof_of_a_license_is_what_was_accepted_and_from_where(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"], "premium")
    async with database.sessions() as db:
        assert await PROOF(db, begun.purpose) is None  # nothing was sold yet
    await browser.pay(begun)
    [sold] = await browser.licenses(beat["title"])
    async with database.sessions() as db:
        found = await PROOF(db, begun.purpose)
    assert found is not None
    assert found.sold == (
        f"{beat['title']}, a beat, under the Premium license, with WAV, the stems",
    )
    [accepted] = found.agreed
    assert accepted.words.startswith("Ada Lovelace accepted the license agreement before paying")
    assert begun.hash in accepted.words
    assert accepted.at is not None
    assert found.ip
    assert found.buyer is not None
    assert found.buyer.email == begun.email
    assert sold["license_id"] in found.delivered[0].words
    assert found.link == f"/admin/licensing/licenses/{sold['id']}"


async def test_the_masters_are_only_in_the_private_bucket(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    public = stored(STORAGE["STORAGE_PUBLIC_BUCKET"], f"licensing/{beat['id']}")
    private = stored(STORAGE["STORAGE_BUCKET"], f"licensing/{beat['id']}")
    assert [each.split("/")[2] for each in public] == ["preview"]
    assert sorted(each.split("/")[2] for each in private) == ["mp3", "stems", "wav"]
    shown = (await browser.stranger().http.get(f"{API}/works/{beat['slug']}")).text
    assert not any(each in shown for each in private)


async def test_a_file_that_isnt_what_it_says_is_refused(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat(publish=False)
    refused = await browser.upload(beat["id"], "wav", b"<html>not a song</html>")
    assert refused.status_code == 422, refused.text


async def test_a_replaced_file_leaves_the_bucket(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat(publish=False)
    before = stored(STORAGE["STORAGE_BUCKET"], f"licensing/{beat['id']}/wav")
    assert (await browser.upload(beat["id"], "wav")).status_code == 201
    await browser.run_jobs()
    after = stored(STORAGE["STORAGE_BUCKET"], f"licensing/{beat['id']}/wav")
    assert len(after) == 1
    assert after != before


async def test_the_check_says_nothing_private(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.buy(beat["slug"])
    number = (await browser.licenses(beat["title"]))[0]["license_id"]
    visitor = browser.stranger()
    read = await visitor.http.get(f"{API}/licenses/{number}")
    assert read.status_code == 200, read.text
    found = read.json()
    assert set(found) == {
        "license_id",
        "beat",
        "tier",
        "artist_name",
        "issued_at",
        "status",
        "held",
    }
    assert found["status"] == "test"  # the test key's payment is never shown as a real one
    for private in ("Lovelace", sold.email, "4999", "49.99"):
        assert private not in read.text
    for unknown in ("LIC-AAAA-AAAA-AAAA-AAAA", "nonsense"):
        assert code(await visitor.http.get(f"{API}/licenses/{unknown}")) == (
            404,
            "licensing.license_not_found",
        )


async def test_staff_end_a_license_and_mail_another_its_new_key(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.buy(beat["slug"], "exclusive")
    ident = (await browser.licenses(beat["title"]))[0]["id"]
    old = await browser.key(sold.email)
    assert (await browser.http.post(f"{ADMIN}/licenses/{ident}/resend")).status_code == 200
    await browser.run_jobs()
    new = await browser.key(sold.email)
    assert new != old
    assert (await browser.http.get(f"{API}/keys/{old}")).status_code == 404
    assert (await browser.http.get(f"{API}/keys/{new}")).status_code == 200
    ended = await browser.http.post(f"{ADMIN}/licenses/{ident}/revoke")
    assert ended.json()["status"] == "revoked", ended.text
    assert code(await browser.http.post(f"{ADMIN}/licenses/{ident}/resend")) == (
        409,
        "licensing.revoked",
    )
    admin = (await browser.http.get(f"{ADMIN}/works/{beat['id']}")).json()
    assert admin["state"] == "withdrawn"
    assert (await browser.http.post(f"{ADMIN}/works/{beat['id']}/publish")).status_code == 200


async def test_a_guests_license_joins_the_account_that_confirms_its_address(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.stranger().buy(beat["slug"])
    buyer = browser.stranger()
    person = await buyer.as_new(email=sold.email)
    async with database.sessions() as db:
        await sales.joined(db, uuid.UUID(person.id), None)
        await db.commit()
        kept = await db.scalar(select(License.user_id).where(License.email == sold.email))
    assert str(kept) == person.id
    assert len((await buyer.http.get(f"{API}/mine")).json()["items"]) == 1


# --- 9: whose beat -----------------------------------------------------------------------------


async def test_an_artist_edits_only_their_own_beats(browser: Browser, database: Database) -> None:
    await browser.ready()
    theirs = await browser.beat()
    artist = browser.stranger()
    await artist.as_new(await a_role(browser))
    mine = await artist.http.post(f"{ADMIN}/works", json={"title": f"Mine {unique()}"})
    assert mine.status_code == 201, mine.text
    listed = (await artist.http.get(f"{ADMIN}/works")).json()["items"]
    assert [each["id"] for each in listed] == [mine.json()["id"]]
    where = f"{ADMIN}/works/{theirs['id']}"
    start = {"format": "wav", "filename": "a.wav", "size": 10}
    for refused in (
        await artist.http.get(where),
        await artist.http.patch(where, json={"version": theirs["version"], "bpm": 100}),
        await artist.http.delete(where),
        await artist.http.post(f"{where}/withdraw"),
        await artist.http.post(f"{where}/publish"),
        await artist.http.post(f"{where}/uploads", json=start),
    ):
        assert code(refused) == (403, "kernel.forbidden")
    for closed in ("tiers", "templates", "licenses", "requests"):
        assert (await artist.http.get(f"{ADMIN}/{closed}")).status_code == 403


async def a_role(browser: Browser) -> str:
    """A role that may only add beats."""
    key = unique("artist")
    made = await browser.http.post(
        "/api/auth/admin/roles",
        json={"id": key, "name": "Artist", "permissions": ["licensing.work.add"]},
    )
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


# --- 10 and 11 -----------------------------------------------------------------------------------


def request_for(slug: str, **changes: Any) -> dict[str, Any]:
    return {
        "work": slug,
        "name": "Grace Film",
        "email": f"{unique('film')}@example.test",
        "use": "film",
        "project": "Harbour Lights",
        "message": "A two-minute scene.",
        "bot": {"website": "", "elapsed_ms": 9_000},
        **changes,
    }


async def test_a_request_reaches_the_staff_and_holds_nothing(browser: Browser) -> None:
    owner = await browser.ready()
    beat = await browser.beat()
    visitor = browser.stranger()
    asked = await visitor.http.post(f"{API}/requests", json=request_for(beat["slug"]))
    assert asked.status_code == 202, asked.text
    assert asked.json() == {"received": True}
    await browser.run_jobs()
    listed = (await browser.http.get(f"{ADMIN}/requests", params={"status": "new"})).json()
    found = next(each for each in listed["items"] if each["beat"] == beat["title"])
    assert found["use"] == "film"
    assert found["held"] is None
    told = [each["subject"] for each in await browser.mail(owner.email)]
    assert f"Grace Film asks for a license: {beat['title']}" in told
    assert (await visitor.read(beat["slug"], "exclusive")).status_code == 200
    done = await browser.http.post(
        f"{ADMIN}/requests/{found['id']}/status", json={"status": "answered"}
    )
    assert done.json()["status"] == "answered", done.text


async def test_a_request_that_looks_like_spam_is_kept_and_tells_nobody(browser: Browser) -> None:
    owner = await browser.ready()
    beat = await browser.beat()
    sent = request_for(beat["slug"], bot={"website": "https://bots.example", "elapsed_ms": 9_000})
    asked = await browser.stranger().http.post(f"{API}/requests", json=sent)
    assert asked.status_code == 202, asked.text
    assert asked.json() == {"received": True}
    await browser.run_jobs()
    listed = (await browser.http.get(f"{ADMIN}/requests")).json()["items"]
    assert [each["held"] for each in listed if each["beat"] == beat["title"]] == ["honeypot"]
    told = [each["subject"] for each in await browser.mail(owner.email)]
    assert not [each for each in told if beat["title"] in each]


@pytest.mark.parametrize("field", ["name", "company", "project", "budget", "message"])
async def test_a_request_with_a_nul_is_refused_not_broken(browser: Browser, field: str) -> None:
    """Postgres can't hold one, so past the body it was a 500 (#319 review)."""
    await browser.ready()
    beat = await browser.beat()
    sent = request_for(beat["slug"], **{field: f"Harbour{chr(0)}Lights"})
    asked = await browser.stranger().http.post(f"{API}/requests", json=sent)
    assert asked.status_code == 422, asked.text
    assert f"body.{field}" in asked.json()["errors"]


async def test_a_request_needs_a_beat_for_sale(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat(publish=False)
    asked = await browser.http.post(f"{API}/requests", json=request_for(beat["slug"]))
    assert code(asked) == (404, "licensing.work_not_found")


async def test_no_license_has_a_cap_on_use(browser: Browser) -> None:
    await browser.ready()
    spec = json.loads((Path(__file__).parents[2] / "openapi.json").read_text(encoding="utf-8"))
    names = {
        field
        for each in spec["components"]["schemas"].values()
        for field in each.get("properties", {})
    }
    for word in ("stream", "cop", "video", "show", "limit", "cap"):
        assert not [name for name in names if name.startswith(word)], word
    beat = await browser.beat()
    for tier in TIERS:
        words = (await browser.read(beat["slug"], tier)).json()["text"]
        assert "sets no limit on streams, copies sold, music videos or performances" in words


# --- the beat's own rules ------------------------------------------------------------------------


async def test_a_beat_needs_its_preview_and_shares_before_its_for_sale(browser: Browser) -> None:
    await browser.ready()
    made = (await browser.http.post(f"{ADMIN}/works", json={"title": f"Bare {unique()}"})).json()
    refused = await browser.http.post(f"{ADMIN}/works/{made['id']}/publish")
    assert code(refused) == (409, "licensing.not_ready")
    assert made["missing"] == ["preview", "splits"]


async def test_an_exclusive_waits_for_the_beats_own_price(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat(prices={})
    tiers = {each["key"]: each for each in beat["tiers"]}
    assert (tiers["exclusive"]["price"], tiers["exclusive"]["available"]) == (None, False)
    assert tiers["basic"]["available"]
    low = await browser.http.patch(
        f"{ADMIN}/works/{beat['id']}",
        json={"version": beat["version"], "prices": {"exclusive": 100}},
    )
    assert code(low) == (422, "kernel.invalid_request")


async def test_an_old_version_and_a_taken_address_are_refused(browser: Browser) -> None:
    await browser.ready()
    first, second = await browser.beat(publish=False), await browser.beat(publish=False)
    where = f"{ADMIN}/works/{second['id']}"
    old = await browser.http.patch(where, json={"version": 1, "bpm": 100})
    assert code(old) == (409, "licensing.changed")
    for slug in (first["slug"], "thanks"):
        taken = await browser.http.patch(where, json={"version": second["version"], "slug": slug})
        assert code(taken) == (409, "licensing.slug_taken")
    # The picture is looked up before the address changes (CodeRabbit on #319).
    both = await browser.http.patch(
        where,
        json={"version": second["version"], "slug": first["slug"], "cover": str(uuid.uuid4())},
    )
    assert code(both) == (422, "kernel.invalid_request")


async def test_a_beat_someone_began_buying_stays_and_another_goes(browser: Browser) -> None:
    await browser.ready()
    sold, spare = await browser.beat(), await browser.beat()
    await browser.start(sold["slug"])
    kept = await browser.http.delete(f"{ADMIN}/works/{sold['id']}")
    assert code(kept) == (409, "licensing.in_use")
    assert (await browser.http.delete(f"{ADMIN}/works/{spare['id']}")).status_code == 204
    await browser.run_jobs()
    assert stored(STORAGE["STORAGE_BUCKET"], f"licensing/{spare['id']}") == []
    assert stored(STORAGE["STORAGE_PUBLIC_BUCKET"], f"licensing/{spare['id']}") == []


async def test_the_list_finds_beats_by_tempo_and_key(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat(bpm=173, key="F# minor")
    visitor = browser.stranger()
    read = await visitor.http.get(
        f"{API}/works", params={"bpm_min": 172, "bpm_max": 174, "key": "f# MINOR"}
    )
    assert beat["slug"] in [each["slug"] for each in read.json()["items"]], read.text
    none = await visitor.http.get(f"{API}/works", params={"bpm_min": 399})
    assert none.json() == {"items": [], "next_cursor": None}


async def test_a_retired_license_is_off_every_beat(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    assert (await browser.http.delete(f"{ADMIN}/tiers/premium")).status_code == 204
    shown = (await browser.http.get(f"{API}/works/{beat['slug']}")).json()
    assert [each["key"] for each in shown["tiers"]] == ["basic", "exclusive"]


# --- people --------------------------------------------------------------------------------------


async def test_an_erased_buyers_license_stands_without_their_name(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    # Asked first: an exclusive sold takes the beat, and its request form, away.
    asker = f"{unique('ada')}@example.test"
    asked = await browser.http.post(f"{API}/requests", json=request_for(beat["slug"], email=asker))
    assert asked.status_code == 202, asked.text
    sold = await browser.buy(beat["slug"], "exclusive", email=asker)
    key = await browser.key(sold.email)
    async with database.sessions() as db:
        held = await sales.export(db, uuid.uuid4(), sold.email.upper())
        assert [each["legal_name"] for each in held["licenses"]] == ["Ada Lovelace"]
        assert len(held["license_requests"]) == 1
        await sales.forget(db, uuid.uuid4(), sold.email.upper())
        await db.commit()
        sale = await db.scalar(select(Sale).where(Sale.body_hash == sold.hash))
        assert sale is not None
        assert (sale.email, sale.legal_name, sale.body, sale.accepted_ip) == (None,) * 4
        empty = await sales.export(db, uuid.uuid4(), sold.email)
        assert empty == {"licenses": [], "license_requests": []}
    await browser.run_jobs()
    found = (await browser.licenses(beat["title"]))[0]
    assert (found["status"], found["email"], found["hash"]) == ("active", None, sold.hash)
    assert (await browser.http.get(f"{API}/keys/{key}")).status_code == 404
    assert stored(STORAGE["STORAGE_BUCKET"], f"licensing/agreements/{found['id']}") == []
    assert "Ada" not in (await browser.http.get(f"{API}/licenses/{found['license_id']}")).text
