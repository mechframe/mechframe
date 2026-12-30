"""What the staff pages read (0.1.1): why nothing sells, one license and one
request at its own address, and the Dashboard's cards."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from licensing import terms
from licensing.models import Sale

from kernel import Database, clock

from .conftest import ADMIN, API, Browser, unique
from .test_licensing_contract import a_role, code, request_for

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def store(browser: Browser) -> dict[str, Any]:
    read = await browser.http.get(f"{ADMIN}/store")
    assert read.status_code == 200, read.text
    found: dict[str, Any] = read.json()
    return found


# --- why nothing sells -------------------------------------------------------------------------


async def test_a_store_ready_to_sell_has_nothing_in_its_way(browser: Browser) -> None:
    await browser.ready()
    found = await store(browser)
    assert (found["connected"], found["open"], found["currency"]) == (True, True, "usd")
    assert (found["seller"], found["unprintable"]) == ("Vibrant Mindz", "")
    assert found["unfinished"] == []
    assert found["path"] == "/beats"
    tiers = {each["key"]: each for each in found["tiers"]}
    assert (tiers["basic"]["price"], tiers["basic"]["per_work"]) == (4999, False)
    assert (tiers["exclusive"]["price"], tiers["exclusive"]["per_work"]) == (49900, True)
    assert tiers["premium"]["files"] == ["wav", "stems"]


async def test_staff_are_told_which_agreement_a_lawyer_has_to_finish(browser: Browser) -> None:
    await browser.ready()
    key = unique("film")
    await browser.draft(key, terms.SKELETON)
    await browser.tier(key, name="Film", price=5000, files=["wav"], template=key, position=9)
    try:
        assert (await store(browser))["unfinished"] == [key]
        # A finished version not made active sells nothing yet either.
        await browser.draft(key, "Something for {{ licensee_name }}.")
        assert (await store(browser))["unfinished"] == [key]
        await browser.agreement(key, "Something for {{ licensee_name }}.")
        assert (await store(browser))["unfinished"] == []
    finally:
        await browser.http.delete(f"{ADMIN}/tiers/{key}")


async def test_staff_are_told_when_the_seller_has_no_name_an_agreement_can_print(
    browser: Browser,
) -> None:
    await browser.ready()
    beat = await browser.beat()
    await browser._money(seller_name="Vibrant 夢")
    try:
        found = await store(browser)
        assert (found["seller"], found["unprintable"]) == ("Vibrant 夢", "夢")
        assert code(await browser.read(beat["slug"], "basic")) == (409, "licensing.unavailable")
        await browser._money(seller_name="")
        found = await store(browser)
        assert (found["seller"], found["unprintable"]) == ("", "")
    finally:
        await browser._money(seller_name="Vibrant Mindz")


async def test_an_artist_reads_the_store_and_a_member_doesnt(browser: Browser) -> None:
    await browser.ready()
    artist = browser.stranger()
    await artist.as_new(await a_role(browser))
    assert (await store(artist))["currency"] == "usd"
    member = browser.stranger()
    await member.as_new()
    assert code(await member.http.get(f"{ADMIN}/store")) == (403, "kernel.forbidden")
    assert (await browser.stranger().http.get(f"{ADMIN}/store")).status_code == 401


async def test_someone_who_only_sets_the_licenses_reads_the_store(browser: Browser) -> None:
    await browser.ready()
    key = unique("pricer")
    made = await browser.http.post(
        "/api/auth/admin/roles",
        json={"id": key, "name": "Pricer", "permissions": ["licensing.tier.manage"]},
    )
    assert made.status_code == 201, made.text
    pricer = browser.stranger()
    await pricer.as_new(key)
    assert (await store(pricer))["currency"] == "usd"
    assert code(await pricer.http.get(f"{ADMIN}/works")) == (403, "kernel.forbidden")


# --- one license, one request ------------------------------------------------------------------


async def test_staff_open_one_license_with_the_files_it_holds(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    await browser.buy(beat["slug"], "premium")
    listed = (await browser.licenses(beat["title"]))[0]
    one = await browser.http.get(f"{ADMIN}/licenses/{listed['id']}")
    assert one.json() == listed, one.text
    assert set(one.json()["files"]) == {"wav", "stems", "agreement"}
    ended = await browser.http.post(f"{ADMIN}/licenses/{listed['id']}/revoke")
    assert ended.json()["files"] == [], ended.text
    assert code(await browser.http.get(f"{ADMIN}/licenses/{uuid.uuid4()}")) == (
        404,
        "licensing.license_not_found",
    )


async def test_staff_open_one_request_and_see_how_many_wait(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()

    async def waiting() -> int:
        read = await browser.http.get(f"{ADMIN}/requests", params={"status": "closed"})
        found: int = read.json()["waiting"]
        return found

    before = await waiting()
    visitor = browser.stranger()
    asked = await visitor.http.post(f"{API}/requests", json=request_for(beat["slug"]))
    assert asked.status_code == 202, asked.text
    spam = request_for(beat["slug"], bot={"website": "https://bots.example", "elapsed_ms": 9_000})
    assert (await visitor.http.post(f"{API}/requests", json=spam)).status_code == 202
    # One held as spam waits for nobody.
    assert await waiting() == before + 1
    listed = (await browser.http.get(f"{ADMIN}/requests")).json()["items"]
    found = next(each for each in listed if each["beat"] == beat["title"] and not each["held"])
    one = await browser.http.get(f"{ADMIN}/requests/{found['id']}")
    assert one.json() == found, one.text
    assert code(await browser.http.get(f"{ADMIN}/requests/{uuid.uuid4()}")) == (
        404,
        "licensing.request_not_found",
    )
    artist = browser.stranger()
    await artist.as_new(await a_role(browser))
    assert (await artist.http.get(f"{ADMIN}/requests/{found['id']}")).status_code == 403
    assert (await artist.http.get(f"{ADMIN}/licenses/{uuid.uuid4()}")).status_code == 403


# --- the Dashboard -----------------------------------------------------------------------------


async def test_the_dashboard_says_what_waits_and_what_to_set_up(browser: Browser) -> None:
    await browser.ready()
    beat = await browser.beat()
    asked = await browser.stranger().http.post(f"{API}/requests", json=request_for(beat["slug"]))
    assert asked.status_code == 202, asked.text
    attention = (await browser.http.get("/api/kernel/admin/attention")).json()["items"]
    waits = next(each for each in attention if each["key"] == "licensing.requests")
    assert waits["action"]["to"] == "/admin/licensing/requests?status=new"
    steps = (await browser.http.get("/api/kernel/admin/setup")).json()["items"]
    done = {each["key"]: each["done"] for each in steps if each["key"].startswith("licensing.")}
    assert done == {"licensing.agreements": True, "licensing.beat": True}

    key = unique("film")
    await browser.draft(key, terms.SKELETON)
    await browser.tier(key, name="Film", price=5000, files=["wav"], template=key, position=9)
    try:
        steps = (await browser.http.get("/api/kernel/admin/setup")).json()["items"]
        assert {each["key"]: each["done"] for each in steps}["licensing.agreements"] is False
    finally:
        await browser.http.delete(f"{ADMIN}/tiers/{key}")


async def test_the_dashboard_says_when_a_buyer_is_still_owed_a_refund(
    browser: Browser, database: Database
) -> None:
    await browser.ready()
    beat = await browser.beat()
    begun = await browser.start(beat["slug"], "exclusive")

    async def owed(since: timedelta) -> dict[str, Any] | None:
        async with database.sessions() as db:
            sale = await db.get_one(Sale, uuid.UUID(begun.purpose.partition(":")[2]))
            sale.status, sale.accepted_at = "lost", clock.now() - since
            await db.commit()
        listed = (await browser.http.get("/api/kernel/admin/attention")).json()["items"]
        return next((each for each in listed if each["key"] == "licensing.owed"), None)

    # A refund has a day to go through by itself.
    assert await owed(timedelta(hours=1)) is None
    found = await owed(timedelta(hours=25))
    assert found is not None
    assert (found["what"], found["tone"]) == ("A buyer is still owed a refund", "danger")
    assert found["action"]["to"] == "/admin/payments"
    async with database.sessions() as db:
        sale = await db.get_one(Sale, uuid.UUID(begun.purpose.partition(":")[2]))
        sale.status = "refunded"
        await db.commit()
