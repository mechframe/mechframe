"""What goes wrong around a sale, and the rest of the admin's routes."""

from __future__ import annotations

import asyncio
import threading
import uuid
from datetime import timedelta
from typing import Any

import httpx
import pytest
from licensing import privacy, sales, terms
from licensing.entitlements import Licenses
from licensing.models import Sale, Work
from sqlalchemy import select, text

from kernel import Database, Problem, clock
from kernel import privacy as kernel_privacy
from kernel.entitlements import Subject

from .conftest import ADMIN, API, TIERS, Browser, unique

pytestmark = pytest.mark.asyncio(loop_scope="session")


def code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


async def _sale(database: Database, purpose: str) -> Sale:
    async with database.sessions() as db:
        found = await db.get(Sale, uuid.UUID(purpose.partition(":")[2]))
        assert found is not None
        return found


async def test_a_checkout_that_runs_out_frees_the_beat(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"], "exclusive")
    expired = await browser.http.post(f"/api/_test/stripe/sessions/{begun.session['id']}/expire")
    assert expired.status_code == 200, expired.text
    await browser.run_jobs()
    assert (await _sale(database, begun.purpose)).status == "expired"
    assert (await browser.read(beat["slug"], "basic")).status_code == 200


async def test_another_modules_payment_and_a_part_refund_change_nothing(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.buy(beat["slug"])
    async with database.sessions() as db:
        for purpose in (
            "shop.order:1",
            "licensing.sale:nonsense",
            f"licensing.sale:{uuid.uuid4()}",
        ):
            await sales.paid(db, purpose)
            await sales.lapsed(db, purpose)
            await sales.refunded(db, purpose, full=True)
        await sales.refunded(db, sold.purpose, full=False)
        await sales.lapsed(db, sold.purpose)
        await db.commit()
    assert [each["status"] for each in await browser.licenses(beat["title"])] == ["active"]
    # And a notice for a checkout nobody paid issues nothing.
    begun = await browser.start(beat["slug"])
    async with database.sessions() as db:
        await sales.paid(db, begun.purpose)
        await db.commit()
    assert (await _sale(database, begun.purpose)).status == "pending"


async def test_a_beat_locked_too_long_says_try_again(
    browser: Browser, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    await browser.ready()
    beat = await browser.beat()
    digest = (await browser.read(beat["slug"], "basic")).json()["hash"]
    monkeypatch.setattr(sales, "LOCK_WAIT", "100ms")
    async with database.sessions() as db:
        await db.scalar(select(Work).where(Work.slug == beat["slug"]).with_for_update())
        refused = await browser.try_checkout(beat["slug"], "basic", digest, "a@example.test")
        await db.rollback()
    assert code(refused) == (503, "licensing.busy")
    again = await browser.try_checkout(beat["slug"], "basic", digest, "a@example.test")
    assert again.status_code == 201, again.text


async def test_a_bad_address_and_an_unknown_license_are_refused(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    digest = (await browser.read(beat["slug"], "basic")).json()["hash"]
    bad = await browser.try_checkout(beat["slug"], "basic", digest, "not an address")
    assert bad.status_code == 422, bad.text
    none = await browser.try_checkout(beat["slug"], "gold", digest, "a@example.test")
    assert code(none) == (409, "licensing.unavailable")
    assert code(await browser.read(beat["slug"], "gold")) == (409, "licensing.unavailable")


async def test_the_sites_credit_line_is_the_one_printed(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    from licensing.schemas import Settings

    async def given(_db: Any) -> Settings:
        return Settings(credit_line="Prod. by Night Shift")

    await browser.ready()
    beat = await browser.beat()
    monkeypatch.setattr("licensing.service.settings", given)
    words = (await browser.read(beat["slug"], "basic")).json()["text"]
    assert '"Prod. by Night Shift"' in words


async def test_hook_9_and_hook_7_answer_for_a_buyer(browser: Browser, database: Database) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.stranger().buy(beat["slug"])
    ident = (await browser.licenses(beat["title"]))[0]["id"]
    source, theirs = Licenses(), Subject(None, sold.email)
    person = kernel_privacy.Subject(user_id=uuid.uuid4(), email=sold.email)
    async with database.sessions() as db:
        assert await source.grant(db, theirs, ident) is not None
        assert await source.grant(db, Subject(None, "b@example.test"), ident) is None
        assert await source.grant(db, Subject(None, None), ident) is None
        assert await source.grant(db, theirs, "nonsense") is None
        assert len((await privacy.export_user_data(db, person))["licenses"]) == 1
        await privacy.delete_user_data(db, person)
        assert await source.grant(db, theirs, ident) is None
        await db.commit()
    resent = await browser.http.post(f"{ADMIN}/licenses/{ident}/resend")
    assert code(resent) == (409, "licensing.no_address")


async def test_a_confirmed_account_takes_its_guest_licenses_by_the_event(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    sold = await browser.stranger().buy(beat["slug"])
    person = await browser.stranger().person(email=sold.email, verified=False)
    async with database.sessions() as db:
        await sales.joined(db, uuid.uuid4(), sold.email)  # an account gone since
        await sales.joined(db, uuid.UUID(person.id), None)  # not confirmed
        await db.commit()
        assert (await db.scalar(select(Sale.user_id).where(Sale.email == sold.email))) is None
        await sales.joined(db, uuid.UUID(person.id), sold.email.upper())
        await db.commit()
        found = await db.scalar(select(Sale.user_id).where(Sale.email == sold.email))
    assert str(found) == person.id


async def test_a_license_that_isnt_there(browser: Browser) -> None:
    await browser.ready()
    for act in ("resend", "revoke", "refund"):
        gone = await browser.http.post(f"{ADMIN}/licenses/{uuid.uuid4()}/{act}")
        assert code(gone) == (404, "licensing.license_not_found")
    marked = await browser.http.post(
        f"{ADMIN}/requests/{uuid.uuid4()}/status", json={"status": "closed"}
    )
    assert code(marked) == (404, "licensing.request_not_found")
    assert code(await browser.http.get(f"{ADMIN}/works/{uuid.uuid4()}")) == (
        404,
        "licensing.work_not_found",
    )


# --- pages of a list -----------------------------------------------------------------------------


async def _walk(browser: Browser, path: str, name: str, **params: Any) -> list[str]:
    """Every item's `name`, page by page."""
    found: list[str] = []
    cursor: str | None = None
    while True:
        query = {**params, **({"cursor": cursor} if cursor else {})}
        read = await browser.http.get(path, params=query)
        assert read.status_code == 200, read.text
        found += [each[name] for each in read.json()["items"]]
        cursor = read.json()["next_cursor"]
        if cursor is None:
            return found


async def test_lists_page_without_losing_or_repeating_one(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    from licensing import service

    await browser.ready()
    monkeypatch.setattr(service, "PER_PAGE", 2)
    monkeypatch.setattr(service, "ADMIN_PER_PAGE", 2)
    beats = [await browser.beat(bpm=301) for _ in range(3)]
    slugs = {each["slug"] for each in beats}
    listed = await _walk(browser, f"{API}/works", "slug", bpm_min=301, bpm_max=301)
    assert len(listed) == len(set(listed))
    assert slugs <= set(listed)
    for beat in beats:
        await browser.buy(beat["slug"])
        asked = {
            "work": beat["slug"],
            "name": "Grace",
            "email": "grace@example.test",
            "use": "game",
            "bot": {"website": "", "elapsed_ms": 9_000},
        }
        assert (await browser.http.post(f"{API}/requests", json=asked)).status_code == 202
    titles = {each["title"] for each in beats}
    for path, name, wanted in (
        (f"{ADMIN}/works", "slug", slugs),
        (f"{ADMIN}/licenses", "beat", titles),
        (f"{ADMIN}/requests", "beat", titles),
    ):
        found = await _walk(browser, path, name)
        assert wanted <= set(found)
        # Other tests' rows are here too, so it's each row's id that shows a repeat.
        ids = await _walk(browser, path, "id")
        assert len(ids) == len(set(ids)) == len(found)
    bad = await browser.http.get(f"{API}/works", params={"cursor": "nonsense"})
    assert bad.status_code == 422


# --- the admin's beats ---------------------------------------------------------------------------


async def test_a_beat_is_scheduled_withdrawn_and_edited(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat(publish=False, slug=unique("beat"))
    where = f"{ADMIN}/works/{beat['id']}"
    at = (clock.now() + timedelta(days=1)).isoformat()
    for wrong in ("tomorrow", "2027-01-01T09:00:00"):
        assert (await browser.http.post(f"{where}/publish", json={"at": wrong})).status_code == 422
    later = await browser.http.post(f"{where}/publish", json={"at": at})
    assert later.json()["state"] == "scheduled", later.text
    bare = await browser.http.patch(where, json={"version": later.json()["version"], "splits": []})
    assert bare.status_code == 422, bare.text
    assert (await browser.http.post(f"{where}/publish")).json()["state"] == "for_sale"
    assert (await browser.http.post(f"{where}/withdraw")).json()["state"] == "withdrawn"
    changed = await browser.http.patch(
        where,
        json={
            "version": later.json()["version"],
            "title": " Harbour ",
            "slug": unique("harbour"),
            "bpm": None,
            "key": "",
            "cover": None,
            "genre": None,
            "moods": [],
        },
    )
    assert changed.status_code == 200, changed.text
    found = changed.json()
    assert (found["title"], found["bpm"], found["key"]) == ("Harbour", None, None)
    assert found["slug"].startswith("harbour-")


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "   "},
        {"title": "Two\nlines"},
        {"splits": [{"name": "Ada", "share": 60}]},
        {"splits": [{"name": "\U0001f3b9", "share": 100}]},
        {"prices": {"gold": 100}},
        {"cover": str(uuid.uuid4())},
        {"cover": "x" * 36},
    ],
)
async def test_a_beat_that_cant_be_is_refused(browser: Browser, fields: dict[str, Any]) -> None:
    await browser.ready()
    sent = {"title": f"Beat {unique()}", **fields}
    assert (await browser.http.post(f"{ADMIN}/works", json=sent)).status_code == 422


async def test_two_beats_of_one_title_get_two_addresses(browser: Browser) -> None:
    await browser.ready()
    title = f"Same {unique()}"
    made = [
        (await browser.http.post(f"{ADMIN}/works", json={"title": title})).json() for _ in range(2)
    ]
    assert made[1]["slug"] == f"{made[0]['slug']}-2"
    for slug in (made[0]["slug"], "files"):
        taken = await browser.http.post(f"{ADMIN}/works", json={"title": title, "slug": slug})
        assert code(taken) == (409, "licensing.slug_taken")


async def test_a_big_file_goes_in_parts_and_an_upload_can_be_given_up(browser: Browser) -> None:
    await browser.ready()
    made = (await browser.http.post(f"{ADMIN}/works", json={"title": f"Big {unique()}"})).json()
    big = {"format": "stems", "filename": "C:\\stems\\night.zip", "size": 40 * 1024**2}
    ticket = await browser.http.post(f"{ADMIN}/works/{made['id']}/uploads", json=big)
    assert ticket.status_code == 201, ticket.text
    assert ticket.json()["parts"]["count"] == 3
    where = f"{ADMIN}/uploads/{ticket.json()['id']}"
    links = await browser.http.post(f"{where}/parts", json={"numbers": [1, 3]})
    assert [each["number"] for each in links.json()["links"]] == [1, 3], links.text
    assert (await browser.http.delete(where)).status_code == 204
    assert (await browser.http.post(f"{where}/parts", json={"numbers": [1]})).status_code == 404
    preview = {"format": "preview", "filename": "a.mp3", "size": 60 * 1024**2}
    over = await browser.http.post(f"{ADMIN}/works/{made['id']}/uploads", json=preview)
    assert over.status_code == 413, over.text


async def test_a_file_sent_for_one_beat_cant_land_on_another(browser: Browser) -> None:
    from .conftest import FILES, STORAGE, put, stored

    await browser.ready()
    first, second = await browser.beat(publish=False), await browser.beat(publish=False)
    start = {"format": "mp3", "filename": "a.mp3", "size": len(FILES["mp3"])}
    for work, name in ((second, "mp3"), (first, "preview")):
        ticket = (
            await browser.http.post(f"{ADMIN}/works/{first['id']}/uploads", json=start)
        ).json()
        await put(ticket, FILES["mp3"])
        before = stored(STORAGE["STORAGE_BUCKET"], f"licensing/{first['id']}/")
        landed = await browser.http.post(
            f"{ADMIN}/works/{work['id']}/files", json={"upload_id": ticket["id"], "format": name}
        )
        assert code(landed) == (422, "kernel.upload_mismatch")
        # Nothing landed that no row names, and the ticket still works where it belongs.
        assert stored(STORAGE["STORAGE_BUCKET"], f"licensing/{first['id']}/") == before
        right = await browser.http.post(
            f"{ADMIN}/works/{first['id']}/files", json={"upload_id": ticket["id"], "format": "mp3"}
        )
        assert right.status_code == 201, right.text


async def test_an_old_or_impossible_license_or_agreement_isnt_saved(browser: Browser) -> None:
    await browser.ready()
    tier = TIERS["basic"]
    old = await browser.http.put(f"{ADMIN}/tiers/basic", json={"version": 0, **tier})
    assert code(old) == (409, "licensing.changed")
    none = await browser.http.put(
        f"{ADMIN}/tiers/{unique('t')}", json={"version": 0, **tier, "template": "nothing"}
    )
    assert none.status_code == 422
    assert (await browser.http.delete(f"{ADMIN}/tiers/nothing")).status_code == 404
    stale = await browser.http.put(
        f"{ADMIN}/templates/lease", json={"version": 0, "body": "For {{ licensee_name }}."}
    )
    assert code(stale) == (409, "licensing.changed")
    blank = await browser.http.put(
        f"{ADMIN}/templates/{unique('t')}", json={"version": 0, "body": "\U0001f3b9"}
    )
    assert code(blank) == (422, "licensing.bad_template")
    assert (await browser.http.post(f"{ADMIN}/templates/lease/9999/activate")).status_code == 404
    listed = (await browser.http.get(f"{ADMIN}/templates")).json()
    assert {"licensor", "splits"} <= {each["name"] for each in listed["fields"]}


async def test_the_stores_path_is_the_sites_own() -> None:
    from licensing.options import Options

    assert Options(path="/music/beats").path == "/music/beats"
    for wrong in ("beats", "/beats/", "//evil.test"):
        with pytest.raises(ValueError, match="path"):
            Options(path=wrong)


async def test_two_refunds_at_once_send_the_money_back_once(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    await browser.buy(beat["slug"])
    ident = (await browser.licenses(beat["title"]))[0]["id"]
    both = await asyncio.gather(
        *(browser.http.post(f"{ADMIN}/licenses/{ident}/refund") for _ in range(2))
    )
    assert all(each.status_code in (200, 409) for each in both), [each.text for each in both]
    await browser.run_jobs()
    assert [each["amount"] for each in (await browser._made())["refunds"]] == [4999]
    assert (await browser.licenses(beat["title"]))[0]["status"] == "revoked"


# --- the review of #319 --------------------------------------------------------------------------


@pytest.mark.parametrize("tier", ["basic", "exclusive"])
async def test_a_beat_renamed_before_the_payment_is_sold_under_the_name_accepted(
    browser: Browser, tier: str
) -> None:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"], tier)
    renamed = await browser.http.patch(
        f"{ADMIN}/works/{beat['id']}",
        json={"version": beat["version"], "title": f"Renamed {unique()}"},
    )
    assert renamed.status_code == 200, renamed.text
    await browser.pay(begun)
    assert [each["beat"] for each in await browser.licenses(beat["title"])] == [beat["title"]]
    subjects = [each["subject"] for each in await browser.mail(begun.email)]
    assert f"Your license for {beat['title']}" in subjects


async def test_a_seller_name_no_agreement_can_print_sells_nothing(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    await browser._money(seller_name="山田 Music")
    shown = (await browser.http.get(f"{API}/works/{beat['slug']}")).json()
    assert not any(each["available"] for each in shown["tiers"])
    assert code(await browser.read(beat["slug"], "basic")) == (409, "licensing.unavailable")
    await browser._money(seller_name="Vibrant Mindz")


async def test_while_payments_are_closed_no_license_is_offered(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    where = f"{API}/works/{beat['slug']}"
    await browser._money(open=False)
    shown = (await browser.http.get(where)).json()
    assert not any(each["available"] for each in shown["tiers"])
    # Staff who may place a test order still can: that's payments' own rule.
    await browser.start(beat["slug"])
    await browser._money(open=True)
    assert all(each["available"] for each in (await browser.http.get(where)).json()["tiers"])


async def test_a_malformed_checkout_key_is_refused_and_an_unknown_one_is_not(
    browser: Browser,
) -> None:
    for key, wanted in (("not a key, but long enough", 422), ("x" * 32, 204)):
        ended = await browser.http.post(f"{API}/checkout/end", json={"key": key})
        assert ended.status_code == wanted, ended.text


async def test_an_agreement_whose_job_failed_leaves_no_second_file(
    browser: Browser, database: Database
) -> None:
    from licensing.models import License

    from .conftest import STORAGE, stored

    await browser.ready()
    beat = await browser.beat()
    sold = await browser.stranger().buy(beat["slug"])
    ident = uuid.UUID((await browser.licenses(beat["title"]))[0]["id"])
    async with database.sessions() as db:
        found = await db.get(License, ident)
        assert found is not None
        found.pdf_key = None
        await db.flush()
        await sales.agreement_key(db, ident)
        await db.rollback()  # the file was put, and the row never kept
    assert len(stored(STORAGE["STORAGE_BUCKET"], f"licensing/agreements/{ident}")) == 1
    # Erased while no row names it: the file goes all the same.
    async with database.sessions() as db:
        found = await db.get(License, ident)
        assert found is not None
        found.pdf_key = None
        await db.flush()
        person = kernel_privacy.Subject(user_id=uuid.uuid4(), email=sold.email)
        await privacy.delete_user_data(db, person)
        await db.commit()
    await browser.run_jobs()
    assert stored(STORAGE["STORAGE_BUCKET"], f"licensing/agreements/{ident}") == []


async def test_a_license_ended_since_it_was_read_gives_no_link(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    await browser.buy(beat["slug"])
    ident = (await browser.licenses(beat["title"]))[0]["id"]
    async with database.sessions() as db:
        held = await sales.get(db, uuid.UUID(ident))
        ended = await browser.http.post(f"{ADMIN}/licenses/{ident}/revoke")
        assert ended.status_code in (200, 204), ended.text
        with pytest.raises(Problem) as refused:
            await sales.link(db, held, "wav")
    assert refused.value.code == "licensing.revoked"


async def test_the_site_can_give_the_stores_path() -> None:
    import licensing
    from licensing.options import Options

    assert licensing.SITE_OPTIONS is Options


async def test_the_agreement_is_drawn_off_the_event_loop(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A long PDF would hold up every other request (CodeRabbit on #319).
    on_the_loop: list[bool] = []
    draw = terms.pdf

    def pdf(*args: Any, **kwargs: Any) -> bytes:
        on_the_loop.append(threading.current_thread() is threading.main_thread())
        return draw(*args, **kwargs)

    monkeypatch.setattr(terms, "pdf", pdf)
    await browser.ready()
    beat = await browser.beat()
    await browser.buy(beat["slug"])
    assert on_the_loop
    assert not any(on_the_loop)


async def test_a_name_never_reads_as_a_heading(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    asked = await browser.read(beat["slug"], "basic", legal_name="## Ada Lovelace")
    assert code(asked) == (422, "kernel.invalid_request")


@pytest.mark.parametrize(("title", "status"), [("##Nights", 201), ("##", 422), ("## Nights", 422)])
async def test_a_title_is_refused_only_when_it_would_read_as_a_heading(
    browser: Browser, title: str, status: int
) -> None:
    # cubic on #319: a heading is `## `, so `##Nights` is a title like any other.
    await browser.ready()
    made = await browser.http.post(f"{ADMIN}/works", json={"title": title, "slug": unique("t")})
    assert made.status_code == status, made.text


async def _queued(database: Database, sale: Sale) -> list[int]:
    async with database.sessions() as db:
        found = await db.scalars(
            text(
                "SELECT (payload::jsonb->>'tried')::int FROM kernel_job WHERE name = 'licensing.refund' "
                "AND state = 'queued' AND payload::jsonb->>'sale_id' = :sale ORDER BY 1"
            ),
            {"sale": str(sale.id)},
        )
        return list(found)


async def _lost(browser: Browser, database: Database) -> Sale:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"], "exclusive")
    async with database.sessions() as db:
        sale = await db.get_one(Sale, uuid.UUID(begun.purpose.partition(":")[2]))
        sale.status = "lost"
        await db.commit()
    return await _sale(database, begun.purpose)


async def test_a_refund_stripe_already_holds_is_still_followed_up(
    browser: Browser, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CodeRabbit on #319: that refund can still fail, and nothing asked for another.
    sale = await _lost(browser, database)

    async def refund(*args: Any, **kwargs: Any) -> None:
        raise Problem("payments.already_refunded", 409, "Stripe says it's already refunded.")

    monkeypatch.setattr(sales.payments, "refund", refund)
    async with database.sessions() as db:
        await sales.give_back_again(db, sale.id, 1)
        await db.commit()
    assert await _queued(database, sale) == [2]


async def test_a_refund_job_run_twice_queues_its_next_try_once(
    browser: Browser, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    # cubic on #319: a job runs at least once, and each run began a chain of its own.
    sale = await _lost(browser, database)

    async def refund(*args: Any, **kwargs: Any) -> None:
        raise Problem("payments.stripe_failed", 502, "Stripe refused.")

    monkeypatch.setattr(sales.payments, "refund", refund)
    for _ in range(2):
        async with database.sessions() as db:
            await sales.give_back_again(db, sale.id, 1)
            await db.commit()
    assert await _queued(database, sale) == [2]


async def test_the_longest_names_still_sell_and_tell_the_staff(browser: Browser) -> None:
    # CodeRabbit on #319: the notice's subject was past the kernel's 255, so the
    # license of someone who had paid was rolled back, on every try.
    owner = await browser.ready()
    title = unique("Long").ljust(199, "n") + "x"
    beat = await browser.beat(title=title)
    await browser.tier("basic", **{**TIERS["basic"], "name": "P" * 60})
    sold = await browser.buy(beat["slug"])
    asked = {
        "work": beat["slug"],
        "name": "G" * 200,
        "email": "grace@example.test",
        "use": "game",
        "bot": {"website": "", "elapsed_ms": 9_000},
    }
    assert (await browser.http.post(f"{API}/requests", json=asked)).status_code == 202
    await browser.run_jobs()
    assert [each["beat"] for each in await browser.licenses(title)] == [title]
    assert f"Your license for {title}" in [
        each["subject"] for each in await browser.mail(sold.email)
    ]
    told = [
        each["subject"] for each in await browser.mail(owner.email) if title[:40] in each["subject"]
    ]
    assert len(told) == 2
    assert all(len(each) <= 255 for each in told)


async def test_a_refund_that_fails_at_once_says_so_and_can_be_asked_again(browser: Browser) -> None:
    # CodeRabbit on #319: staff were told it had started when nothing was on its way.
    await browser.ready()
    beat = await browser.beat()
    await browser.buy(beat["slug"])
    ident = (await browser.licenses(beat["title"]))[0]["id"]
    sent = await browser.http.post("/api/_test/stripe", json={"trouble": ["failed_refund"]})
    assert sent.status_code == 204, sent.text
    refused = await browser.http.post(f"{ADMIN}/licenses/{ident}/refund")
    assert code(refused) == (502, "licensing.refund_failed")
    assert (await browser.licenses(beat["title"]))[0]["status"] == "active"
    again = await browser.http.post(f"{ADMIN}/licenses/{ident}/refund")
    assert (again.status_code, again.json()) == (200, {"started": True})
    await browser.run_jobs()
    # The failed one was kept, so the next went to Stripe under a key of its own.
    assert [each["status"] for each in (await browser._made())["refunds"]] == [
        "failed",
        "succeeded",
    ]
    assert (await browser.licenses(beat["title"]))[0]["status"] == "revoked"


async def test_an_accounts_licenses_come_a_page_at_a_time(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    from licensing import service

    await browser.ready()
    monkeypatch.setattr(service, "PER_PAGE", 2)
    buyer = browser.stranger()
    person = await buyer.as_new()
    titles = []
    for _ in range(3):
        beat = await browser.beat()
        await browser.buy(beat["slug"], email=person.email)
        titles.append(beat["title"])
    assert len((await buyer.http.get(f"{API}/mine")).json()["items"]) == 2
    assert await _walk(buyer, f"{API}/mine", "beat") == titles[::-1]
    bad = await buyer.http.get(f"{API}/mine", params={"cursor": "nonsense"})
    assert bad.status_code == 422
