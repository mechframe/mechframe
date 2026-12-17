"""shop 0.1.1 over HTTP: what Marketplace's Products, its editor and Orders
read beyond 0.1.0's routes (`dev plans/contracts/marketplace.md` §2 B, VM
Website's AdminProducts and AdminOrders boards): the description's preview,
a product's row as the list draws it, and an order's row and panel."""

from __future__ import annotations

import pytest

from .conftest import ADMIN, Browser, unique

pytestmark = pytest.mark.db

US = {"label": "Standard", "amount": 500, "countries": ["US"], "min_days": 3, "max_days": 7}


async def test_the_description_s_preview_is_the_product_editor_s(browser: Browser) -> None:
    sent = {"description": "**Signed** by the band."}
    assert (await browser.http.post(f"{ADMIN}/preview", json=sent)).status_code == 401
    await browser.as_new("member")
    assert (await browser.http.post(f"{ADMIN}/preview", json=sent)).status_code == 403
    editor = browser.stranger()
    await editor.as_new("editor")
    shown = await editor.http.post(f"{ADMIN}/preview", json=sent)
    assert shown.status_code == 200, shown.text
    assert shown.json() == {"html": "<p><strong>Signed</strong> by the band.</p>"}
    script = await editor.http.post(
        f"{ADMIN}/preview", json={"description": "<script>alert(1)</script>hi"}
    )
    assert "<script" not in script.json()["html"]


async def test_the_list_and_an_order_say_what_the_boards_draw(browser: Browser) -> None:
    await browser.ready()
    await browser.rates(US)
    title = unique("Unified Vibration")
    made = await browser.product(
        title=title,
        variants=[
            {"label": "CD", "price": 1500, "stock": 1},
            {"label": "Vinyl", "price": 3000, "stock": 4, "preorder": True},
        ],
    )
    listed = await browser.http.get(f"{ADMIN}/products", params={"q": title})
    (row,) = listed.json()["items"]
    assert row["handled_by"] == ["shop"]
    assert (row["ships"], row["preorder"], row["stock"], row["available"]) == (True, True, 5, 5)

    buyer = browser.stranger()
    started = await buyer.checkout((made["variants"][1]["id"], 2))
    await browser.pay(started, email=f"{unique('ada')}@example.test")
    order = await browser.order(started.order_id)
    found = await browser.orders(q=str(order["number"]))
    # The search finds a number in an address or a title too, so another order may hold it.
    (shown,) = [each for each in found["items"] if each["id"] == started.order_id]
    assert shown["summary"] == f"2 \N{MULTIPLICATION SIGN} {title}, Vinyl"
    assert shown["member"] is False
    assert found["oldest_to_ship"] is not None
    assert order["picture"] is None  # the product has none


async def test_a_rates_save_from_an_old_read_is_refused_with_the_rates_now(
    browser: Browser,
) -> None:
    # CodeRabbit on #222: two people editing the list mustn't erase each other's save.
    await browser.ready()
    read = await browser.http.get(f"{ADMIN}/rates")
    assert read.status_code == 200, read.text
    opened = read.json()["version"]
    first = await browser.http.put(f"{ADMIN}/rates", json={"version": opened, "rates": [US]})
    assert first.status_code == 200, first.text
    assert first.json()["version"] != opened
    late = {**US, "label": "Late"}
    refused = await browser.http.put(f"{ADMIN}/rates", json={"version": opened, "rates": [late]})
    assert refused.status_code == 409, refused.text
    said = refused.json()
    assert said["code"] == "shop.rates_changed"
    assert said["version"] == first.json()["version"]
    assert [rate["label"] for rate in said["rates"]] == ["Standard"]
    now = await browser.http.get(f"{ADMIN}/rates")
    assert [rate["label"] for rate in now.json()["items"]] == ["Standard"]
