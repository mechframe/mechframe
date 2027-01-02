"""downloads 0.1.0 over HTTP only (`dev plans/contracts/marketplace.md` §2 C and
§7): who may call each route, and what each answers. A file is uploaded
straight to the fake bucket, sold through shop on the fake Stripe page, and
downloaded by its signed link. Nothing here imports downloads or shop."""

from __future__ import annotations

import asyncio
import uuid

import pytest
import requests

from .conftest import (
    ADMIN,
    API,
    STORAGE,
    VIDEO,
    Browser,
    link_query,
    put,
    stored,
    unique,
)

SOME = "00000000-0000-4000-8000-000000000001"
SOME_KEY = "a" * 32


# --- who may call what -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", f"{ADMIN}/files/uploads"),
        ("DELETE", f"{ADMIN}/files/uploads/{SOME}"),
        ("POST", f"{ADMIN}/files/uploads/{SOME}/parts"),
        ("POST", f"{ADMIN}/files"),
        ("GET", f"{ADMIN}/files"),
        ("PATCH", f"{ADMIN}/files/{SOME}"),
        ("DELETE", f"{ADMIN}/files/{SOME}"),
        ("GET", f"{ADMIN}/grants"),
        ("POST", f"{ADMIN}/grants/{SOME}/more"),
        ("POST", f"{ADMIN}/grants/{SOME}/revoke"),
        ("POST", f"{ADMIN}/grants/{SOME}/resend"),
        ("POST", f"{ADMIN}/orders/{SOME}/resend"),
        ("GET", f"{ADMIN}/rules"),
        ("PUT", f"{ADMIN}/rules"),
    ],
)
async def test_staff_routes_are_401_signed_out_and_403_for_a_member(
    browser: Browser, method: str, path: str
) -> None:
    signed_out = await browser.http.request(method, path)
    assert signed_out.status_code == 401, signed_out.text
    await browser.as_new("member")
    member = await browser.http.request(method, path)
    assert member.status_code == 403, member.text


async def test_an_editor_manages_files_but_not_who_may_download_them(browser: Browser) -> None:
    await browser.as_new("editor")
    assert (await browser.http.get(f"{ADMIN}/files")).status_code == 200
    assert (await browser.http.get(f"{ADMIN}/grants")).status_code == 403
    assert (await browser.http.get(f"{ADMIN}/rules")).status_code == 403


async def test_a_members_list_and_a_link_need_signing_in(browser: Browser) -> None:
    assert (await browser.http.get(f"{API}/mine")).status_code == 401
    assert (await browser.http.post(f"{API}/files/{SOME}/link")).status_code == 401


# --- files -------------------------------------------------------------------------------------


async def test_a_file_goes_straight_to_the_private_bucket_and_never_the_public(
    browser: Browser,
) -> None:
    editor = await browser.as_new("editor")
    made = await browser.upload("Night Drive (video)")
    assert made["title"] == "Night Drive (video)"
    assert (made["filename"], made["content_type"], made["bytes"]) == (
        "Night Drive.mp4",
        "video/mp4",
        len(VIDEO),
    )
    assert (made["version"], made["uses"], made["grants"]) == (1, [], 0)
    kept = [
        key
        for key in stored(STORAGE["STORAGE_BUCKET"])
        if key.startswith(f"downloads/{made['id']}/")
    ]
    assert len(kept) == 1
    assert stored(STORAGE["STORAGE_PUBLIC_BUCKET"]) == []
    listed = await browser.http.get(f"{ADMIN}/files")
    assert made["id"] in [each["id"] for each in listed.json()["items"]]
    # Staff's own link downloads it and spends no one's uses.
    link = await browser.http.post(f"{API}/files/{made['id']}/link")
    assert link.status_code == 200, link.text
    assert link.json()["uses_left"] is None
    query = link_query(link.json()["url"])
    assert query["response-content-disposition"][0].startswith("attachment")
    assert editor.email  # the editor was signed in throughout


async def test_a_file_too_big_is_413_and_a_type_that_cant_be_read_422(browser: Browser) -> None:
    await browser.as_new("editor")
    big = await browser.http.post(
        f"{ADMIN}/files/uploads",
        json={"filename": "huge.mov", "content_type": "video/quicktime", "size": 2 * 1024**3 + 1},
    )
    assert (big.status_code, big.json()["code"]) == (413, "downloads.too_large")
    odd = await browser.http.post(
        f"{ADMIN}/files/uploads",
        json={"filename": "odd", "content_type": "not a type", "size": 10},
    )
    assert (odd.status_code, odd.json()["code"]) == (422, "downloads.bad_type")


async def test_a_file_kept_before_it_arrives_is_409_and_a_cancel_removes_the_ticket(
    browser: Browser,
) -> None:
    await browser.as_new("editor")
    given = (await browser.ticket()).json()
    early = await browser.http.post(
        f"{ADMIN}/files", json={"upload_id": given["id"], "title": "Early"}
    )
    assert (early.status_code, early.json()["code"]) == (409, "kernel.upload_missing")
    await put(given)
    cancelled = await browser.http.delete(f"{ADMIN}/files/uploads/{given['id']}")
    assert cancelled.status_code == 204
    late = await browser.http.post(
        f"{ADMIN}/files", json={"upload_id": given["id"], "title": "Late"}
    )
    assert late.status_code == 404


async def test_a_big_file_goes_in_parts_and_is_kept_whole(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Decision 0115: 5 MiB is the least a store joins, so a big file here is a small one.
    from kernel import uploads

    part = 5 * 1024 * 1024
    monkeypatch.setattr(uploads, "PART_BYTES", part)
    await browser.as_new("editor")
    assert (await browser.ticket()).json()["parts"] is None

    data = VIDEO + b"\x01" * part
    given = (await browser.ticket(data)).json()
    assert (given["url"], given["headers"]) == (None, {})
    assert given["parts"] == {"size": part, "count": 2}
    where = f"{ADMIN}/files/uploads/{given['id']}/parts"
    for numbers in ([], [3], [1, 1], list(range(1, 10))):
        refused = await browser.http.post(where, json={"numbers": numbers})
        assert refused.status_code == 422, (numbers, refused.text)
    asked = await browser.http.post(where, json={"numbers": [1, 2]})
    assert asked.status_code == 200, asked.text
    pieces = {1: data[:part], 2: data[part:]}
    keep = {"upload_id": given["id"], "title": "Big"}
    for link in asked.json()["links"]:
        early = await browser.http.post(f"{ADMIN}/files", json=keep)
        assert (early.status_code, early.json()["code"]) == (409, "kernel.upload_missing")
        assert link["number"] in early.json()["missing"]
        sent = await asyncio.to_thread(
            requests.put, link["url"], data=pieces[link["number"]], timeout=20
        )
        assert sent.status_code == 200, sent.text
    kept = await browser.http.post(f"{ADMIN}/files", json=keep)
    assert kept.status_code == 201, kept.text
    assert kept.json()["bytes"] == len(data)
    link = await browser.http.post(f"{API}/files/{kept.json()['id']}/link")
    assert link.status_code == 200, link.text
    fetched = await asyncio.to_thread(requests.get, link.json()["url"], timeout=20)
    assert fetched.status_code == 200
    assert fetched.content == data, "the parts were joined out of order, or changed"


async def test_a_title_change_needs_the_version_read(browser: Browser) -> None:
    await browser.as_new("editor")
    made = await browser.upload()
    changed = await browser.http.patch(
        f"{ADMIN}/files/{made['id']}", json={"version": 1, "title": "Night Drive (4K)"}
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()["title"], changed.json()["version"]) == ("Night Drive (4K)", 2)
    stale = await browser.http.patch(
        f"{ADMIN}/files/{made['id']}", json={"version": 1, "title": "Night Drive (old)"}
    )
    assert (stale.status_code, stale.json()["code"]) == (409, "downloads.changed")
    assert stale.json()["file"] == {"version": 2, "title": "Night Drive (4K)"}


async def test_a_file_a_product_sells_is_held_and_one_unused_goes_from_the_bucket(
    browser: Browser,
) -> None:
    await browser.ready()
    sold = await browser.upload("Sold one")
    spare = await browser.upload("Spare one")
    product = await browser.product(sold["id"])
    listed = {
        each["id"]: each for each in (await browser.http.get(f"{ADMIN}/files")).json()["items"]
    }
    assert listed[sold["id"]]["uses"][0]["label"] == f"Sold as {product['title']}"
    held = await browser.http.delete(f"{ADMIN}/files/{sold['id']}")
    assert (held.status_code, held.json()["code"]) == (409, "downloads.in_use")
    assert held.json()["uses"][0]["label"] == f"Sold as {product['title']}"
    gone = await browser.http.delete(f"{ADMIN}/files/{spare['id']}")
    assert gone.status_code == 204
    await browser.run_jobs()
    assert not [
        k for k in stored(STORAGE["STORAGE_BUCKET"]) if k.startswith(f"downloads/{spare['id']}/")
    ]
    # shop's Delivers offers downloads' files, since downloads hears shop.order.paid.
    offered = await browser.http.get("/api/shop/admin/refs", params={"for": "delivers"})
    assert "downloads.file" in [each["type"] for each in offered.json()["items"]]


# --- a purchase ------------------------------------------------------------------------------


async def test_a_guest_buys_a_video_and_downloads_it_by_the_emailed_key(browser: Browser) -> None:
    await browser.ready()
    await browser.rules(per_purchase=2)
    payload = VIDEO + uuid.uuid4().bytes  # this file's own bytes
    file = await browser.upload("Night Drive (video)", data=payload)
    product = await browser.product(file["id"])
    buyer = f"{unique('guest')}@example.test"
    bought = await browser.stranger().buy(product, email=buyer)
    (key,) = await browser.keys(buyer)
    guest = browser.stranger()
    seen = await guest.http.get(f"{API}/keys/{key}")
    assert seen.status_code == 200, seen.text
    assert (seen.json()["title"], seen.json()["kind"], seen.json()["uses_left"]) == (
        "Night Drive (video)",
        "video",
        2,
    )
    assert seen.json()["revoked"] is False
    first = await guest.http.post(f"{API}/keys/{key}/link")
    assert first.status_code == 200, first.text
    assert first.json()["uses_left"] == 1
    query = link_query(first.json()["url"])
    assert query["response-content-disposition"][0].startswith("attachment")
    assert "X-Amz-Expires" in query or "Expires" in query
    # The link is the private file's own (CodeRabbit on #221).
    fetched = await asyncio.to_thread(requests.get, first.json()["url"], timeout=10)
    assert (fetched.status_code, fetched.content) == (200, payload)
    second = await guest.http.post(f"{API}/keys/{key}/link")
    assert second.json()["uses_left"] == 0
    third = await guest.http.post(f"{API}/keys/{key}/link")
    assert (third.status_code, third.json()["code"]) == (409, "downloads.used_up")
    # Staff see it: a guest's, both downloads used.
    grants = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()
    (row,) = grants["items"]
    assert (row["member"], row["email"], row["uses"], row["uses_left"]) == (False, buyer, 2, 0)
    assert row["customer"] == "Ada Buyer"
    assert row["order_number"] is not None
    assert bought.order_id


async def test_a_delivery_makes_one_grant_a_file_even_when_heard_again(browser: Browser) -> None:
    await browser.ready()
    file = await browser.upload()
    product = await browser.product(file["id"], file["id"])
    buyer = f"{unique('twice')}@example.test"
    await browser.stranger().buy(product, email=buyer)
    await browser.run_jobs()
    grants = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()
    assert len(grants["items"]) == 1
    assert len(await browser.keys(buyer)) == 1


async def test_a_members_link_spends_a_use_and_the_last_one_is_409(browser: Browser) -> None:
    owner = await browser.ready()
    await browser.rules(per_purchase=1)
    file = await browser.upload("Rap battle")
    product = await browser.product(file["id"])
    member_browser = browser.stranger()
    member = await member_browser.as_new("member")
    await member_browser.buy(product)
    mine = (await member_browser.http.get(f"{API}/mine")).json()
    assert mine["in_account"] is True
    (mailed,) = await browser.ready_mail(member.email)
    assert "under Downloads too" in mailed["text"]
    (row,) = mine["items"]
    assert (row["file_id"], row["title"], row["uses"], row["uses_left"]) == (
        file["id"],
        "Rap battle",
        0,
        1,
    )
    link = await member_browser.http.post(f"{API}/files/{file['id']}/link")
    assert link.status_code == 200, link.text
    assert link.json()["uses_left"] == 0
    last = await member_browser.http.post(f"{API}/files/{file['id']}/link")
    assert (last.status_code, last.json()["code"]) == (409, "downloads.used_up")
    # A member gets the email too.
    assert len(await browser.keys(member.email)) == 1
    # The owner's preview spends none of it.
    owners = await browser.http.post(f"{API}/files/{file['id']}/link")
    assert owners.status_code == 200
    assert owners.json()["uses_left"] is None
    assert owner.email


async def test_a_file_bought_twice_is_one_item_with_its_grants_added_up(browser: Browser) -> None:
    # CodeRabbit on #231: `GET /mine` is one item a file, not a purchase each, as MODULE.md says.
    await browser.ready()
    await browser.rules(per_purchase=2)
    file = await browser.upload("Rap battle")
    product = await browser.product(file["id"])
    member_browser = browser.stranger()
    await member_browser.as_new("member")
    await member_browser.buy(product)
    await member_browser.buy(product)
    grants = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()
    newest, older = grants["items"]
    assert newest["order_number"] != older["order_number"]
    (row,) = (await member_browser.http.get(f"{API}/mine")).json()["items"]
    assert (row["file_id"], row["uses"], row["uses_left"]) == (file["id"], 0, 4)
    assert (row["order_number"], row["bought_at"]) == (newest["order_number"], newest["bought_at"])


async def test_a_member_without_a_purchase_is_403(browser: Browser) -> None:
    await browser.ready()
    file = await browser.upload()
    stranger = browser.stranger()
    await stranger.as_new("member")
    refused = await stranger.http.post(f"{API}/files/{file['id']}/link")
    assert (refused.status_code, refused.json()["code"]) == (403, "kernel.no_access")
    assert (await stranger.http.get(f"{API}/mine")).json()["items"] == []


async def test_a_guests_purchase_opens_for_an_account_only_at_its_confirmed_address(
    browser: Browser,
) -> None:
    await browser.ready()
    file = await browser.upload("For later")
    product = await browser.product(file["id"])
    confirmed_at = f"{unique('later')}@example.test"
    unconfirmed_at = f"{unique('unsure')}@example.test"
    await browser.stranger().buy(product, email=confirmed_at)
    await browser.stranger().buy(product, email=unconfirmed_at)
    unconfirmed = browser.stranger()
    await unconfirmed.as_new("member", email=unconfirmed_at, verified=False)
    assert (await unconfirmed.http.get(f"{API}/mine")).json()["items"] == []
    refused = await unconfirmed.http.post(f"{API}/files/{file['id']}/link")
    assert refused.status_code == 403
    confirmed = browser.stranger()
    await confirmed.as_new("member", email=confirmed_at.upper())
    (row,) = (await confirmed.http.get(f"{API}/mine")).json()["items"]
    assert row["title"] == "For later"
    link = await confirmed.http.post(f"{API}/files/{file['id']}/link")
    assert link.status_code == 200, link.text
    assert link.json()["uses_left"] == 4
    # The confirmed buyer's grant spent it, not the other's (CodeRabbit on #221).
    rows = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()
    left = {row["email"]: row["uses_left"] for row in rows["items"]}
    assert left == {confirmed_at: 4, unconfirmed_at: 5}


async def test_a_refund_revokes_the_key_and_the_account_list(browser: Browser) -> None:
    await browser.ready()
    file = await browser.upload("Refunded video")
    product = await browser.product(file["id"])
    member_browser = browser.stranger()
    member = await member_browser.as_new("member")
    bought = await member_browser.buy(product)
    (key,) = await browser.keys(member.email)
    await browser.refund(bought)
    assert (await member_browser.http.get(f"{API}/mine")).json()["items"] == []
    refused = await member_browser.http.post(f"{API}/files/{file['id']}/link")
    assert refused.status_code == 403
    guest = browser.stranger()
    seen = await guest.http.get(f"{API}/keys/{key}")
    assert seen.json()["revoked"] is True
    gone = await guest.http.post(f"{API}/keys/{key}/link")
    assert (gone.status_code, gone.json()["code"]) == (410, "downloads.revoked")
    # The file is still bought once (its grant kept, revoked), so it isn't deleted.
    held = await browser.http.delete(f"{ADMIN}/files/{file['id']}")
    assert held.status_code == 409


async def test_a_purchase_the_bank_has_waits_and_opens_again_when_it_s_won(
    browser: Browser,
) -> None:
    """`dev plans/contracts/chargebacks.md` §2: closed in the account and by the
    emailed key, with no use spent, and nothing sent again meanwhile."""
    await browser.ready()
    file = await browser.upload("Disputed video")
    product = await browser.product(file["id"])
    member_browser = browser.stranger()
    member = await member_browser.as_new("member")
    bought = await member_browser.buy(product)
    (key,) = await browser.keys(member.email)
    guest = browser.stranger()
    assert (await guest.http.get(f"{API}/keys/{key}")).json()["held"] is False
    dispute = await browser.dispute(bought)

    [mine] = (await member_browser.http.get(f"{API}/mine")).json()["items"]
    assert (mine["held"], mine["uses_left"]) == (True, 5)
    refused = await member_browser.http.post(f"{API}/files/{file['id']}/link")
    assert (refused.status_code, refused.json()["code"]) == (409, "downloads.held")
    assert refused.json()["detail"].startswith("Your bank is looking into this payment")
    assert (await guest.http.get(f"{API}/keys/{key}")).json()["held"] is True
    refused = await guest.http.post(f"{API}/keys/{key}/link")
    assert (refused.status_code, refused.json()["code"]) == (409, "downloads.held")
    listed = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()
    [grant] = [each for each in listed["items"] if each["file"]["id"] == file["id"]]
    assert (grant["held"], grant["revoked"], grant["uses"]) == (True, False, 0)
    for route in (f"grants/{grant['id']}/resend", f"orders/{bought.order_id}/resend"):
        unsent = await browser.http.post(f"{ADMIN}/{route}")
        assert (unsent.status_code, unsent.json()["code"]) == (409, "downloads.held"), route
    assert await browser.keys(member.email) == [key]

    await browser.bank_says(dispute, "won")
    assert (await guest.http.get(f"{API}/keys/{key}")).json()["held"] is False
    opened = await guest.http.post(f"{API}/keys/{key}/link")
    assert (opened.status_code, opened.json()["uses_left"]) == (200, 4)


async def test_a_purchase_the_bank_gave_back_says_so_to_its_buyer_and_staff(
    browser: Browser,
) -> None:
    """Decision 0164: closed as before, and nobody is told the bank is still looking."""
    await browser.ready()
    file = await browser.upload("Lost video")
    product = await browser.product(file["id"])
    member_browser = browser.stranger()
    member = await member_browser.as_new("member")
    bought = await member_browser.buy(product)
    (key,) = await browser.keys(member.email)
    guest = browser.stranger()
    dispute = await browser.dispute(bought)

    async def read() -> set[tuple[bool, bool]]:
        [mine] = (await member_browser.http.get(f"{API}/mine")).json()["items"]
        by_key = (await guest.http.get(f"{API}/keys/{key}")).json()
        listed = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()
        [grant] = [each for each in listed["items"] if each["file"]["id"] == file["id"]]
        return {(each["held"], each["lost"]) for each in (mine, by_key, grant)}

    async def refusals() -> list[tuple[int, str, bool, str]]:
        [grant] = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()[
            "items"
        ]
        found = [
            await member_browser.http.post(f"{API}/files/{file['id']}/link"),
            await guest.http.post(f"{API}/keys/{key}/link"),
            await browser.http.post(f"{ADMIN}/grants/{grant['id']}/resend"),
            await browser.http.post(f"{ADMIN}/orders/{bought.order_id}/resend"),
        ]
        said = [(each.status_code, each.json()) for each in found]
        return [(status, body["code"], body["lost"], body["detail"][:28]) for status, body in said]

    assert await read() == {(True, False)}
    assert await refusals() == [
        (409, "downloads.held", False, "Your bank is looking into th"),
        (409, "downloads.held", False, "Your bank is looking into th"),
        (409, "downloads.held", False, "The buyer's bank took this p"),
        (409, "downloads.held", False, "The buyer's bank took this p"),
    ]
    await browser.bank_says(dispute, "lost")
    assert await read() == {(True, True)}
    assert await refusals() == [
        (409, "downloads.held", True, "Your bank gave you this paym"),
        (409, "downloads.held", True, "Your bank gave you this paym"),
        (409, "downloads.held", True, "The buyer's bank gave them t"),
        (409, "downloads.held", True, "The buyer's bank gave them t"),
    ]
    await browser.bank_says(dispute, "won")
    assert await read() == {(False, False)}
    opened = await guest.http.post(f"{API}/keys/{key}/link")
    assert (opened.status_code, opened.json()["uses_left"]) == (200, 4)


async def test_a_file_bought_again_downloads_while_the_first_purchase_waits(
    browser: Browser,
) -> None:
    await browser.ready()
    file = await browser.upload("Bought again")
    product = await browser.product(file["id"])
    member_browser = browser.stranger()
    await member_browser.as_new("member")
    await browser.dispute(await member_browser.buy(product))
    again = await member_browser.buy(product)
    [mine] = (await member_browser.http.get(f"{API}/mine")).json()["items"]
    assert (mine["held"], mine["uses_left"]) == (False, 5)
    for left in (4, 3, 2, 1, 0):
        made = await member_browser.http.post(f"{API}/files/{file['id']}/link")
        assert (made.status_code, made.json()["uses_left"]) == (200, left)
    refused = await member_browser.http.post(f"{API}/files/{file['id']}/link")
    assert (refused.status_code, refused.json()["code"]) == (409, "downloads.held")
    await browser.dispute(again)
    [mine] = (await member_browser.http.get(f"{API}/mine")).json()["items"]
    assert mine["held"] is True


async def test_guests_get_no_mail_while_the_rule_is_off(browser: Browser) -> None:
    await browser.ready()
    await browser.rules(email_guests=False)
    file = await browser.upload()
    product = await browser.product(file["id"])
    buyer = f"{unique('quiet')}@example.test"
    await browser.stranger().buy(product, email=buyer)
    assert await browser.keys(buyer) == []
    grants = (await browser.http.get(f"{ADMIN}/grants", params={"file": file["id"]})).json()
    assert len(grants["items"]) == 1


async def test_with_downloads_out_of_accounts_a_member_uses_the_emailed_key(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rules(in_account=False)
    file = await browser.upload()
    product = await browser.product(file["id"])
    member_browser = browser.stranger()
    member = await member_browser.as_new("member")
    await member_browser.buy(product)
    mine = (await member_browser.http.get(f"{API}/mine")).json()
    assert mine == {"in_account": False, "items": []}
    refused = await member_browser.http.post(f"{API}/files/{file['id']}/link")
    assert (refused.status_code, refused.json()["code"]) == (403, "downloads.not_in_account")
    (key,) = await browser.keys(member.email)
    assert (await member_browser.http.post(f"{API}/keys/{key}/link")).status_code == 200
    # CodeRabbit on #221: the email promises no account's Downloads while there are none.
    (mailed,) = await browser.ready_mail(member.email)
    assert "Downloads too" not in mailed["text"]
    assert "Downloads too" not in (mailed["html"] or "")
    assert key in mailed["text"]


# --- staff ---------------------------------------------------------------------------------------


async def test_staff_allow_more_resend_with_a_new_key_and_revoke(browser: Browser) -> None:
    await browser.ready()
    await browser.rules(per_purchase=1)
    file = await browser.upload()
    product = await browser.product(file["id"])
    buyer = f"{unique('staff')}@example.test"
    bought = await browser.stranger().buy(product, email=buyer)
    (old_key,) = await browser.keys(buyer)
    guest = browser.stranger()
    assert (await guest.http.post(f"{API}/keys/{old_key}/link")).status_code == 200
    (row,) = (await browser.http.get(f"{ADMIN}/grants", params={"q": buyer})).json()["items"]
    more = await browser.http.post(f"{ADMIN}/grants/{row['id']}/more", json={"uses": 3})
    assert more.status_code == 200, more.text
    assert more.json()["uses_left"] == 3
    resent = await browser.http.post(f"{ADMIN}/grants/{row['id']}/resend")
    assert resent.json() == {"sent": 1}
    keys = await browser.keys(buyer)
    assert len(keys) == 2
    assert keys[0] == old_key
    assert (await guest.http.get(f"{API}/keys/{old_key}")).status_code == 404
    assert (await guest.http.post(f"{API}/keys/{keys[1]}/link")).json()["uses_left"] == 2
    order_resent = await browser.http.post(f"{ADMIN}/orders/{bought.order_id}/resend")
    assert order_resent.json() == {"sent": 1}
    # An order's resend makes a new key too (CodeRabbit on #221).
    keys = await browser.keys(buyer)
    assert len(keys) == 3
    assert len(set(keys)) == 3
    assert (await guest.http.get(f"{API}/keys/{keys[1]}")).status_code == 404
    assert (await guest.http.get(f"{API}/keys/{keys[2]}")).status_code == 200
    nothing = await browser.http.post(f"{ADMIN}/orders/{uuid.uuid4()}/resend")
    assert (nothing.status_code, nothing.json()["code"]) == (404, "downloads.nothing_to_send")
    revoked = await browser.http.post(f"{ADMIN}/grants/{row['id']}/revoke")
    assert revoked.json()["revoked"] is True
    latest = (await browser.keys(buyer))[-1]
    assert (await guest.http.post(f"{API}/keys/{latest}/link")).status_code == 410
    refused = await browser.http.post(f"{ADMIN}/grants/{row['id']}/more", json={"uses": 1})
    assert (refused.status_code, refused.json()["code"]) == (409, "downloads.revoked")


async def test_the_rules_save_from_the_version_read(browser: Browser) -> None:
    await browser.ready()
    read = (await browser.http.get(f"{ADMIN}/rules")).json()
    too_long = await browser.http.put(
        f"{ADMIN}/rules", json={"version": read["version"], "changes": {"link_minutes": 361}}
    )
    assert too_long.status_code == 422
    saved = await browser.rules(link_minutes=30)
    assert saved["link_minutes"] == 30
    assert saved["version"] > read["version"]


async def test_an_unknown_key_is_404_and_a_malformed_one_422(browser: Browser) -> None:
    assert (await browser.http.get(f"{API}/keys/{SOME_KEY}")).status_code == 404
    assert (await browser.http.get(f"{API}/keys/short")).status_code == 422
