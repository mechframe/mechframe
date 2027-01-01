"""shop 0.1.0 over HTTP (`dev plans/contracts/marketplace.md` §2 B and §7,
decision 0087): products, the cart's quote and checkout through payments and
the fake Stripe, what payments' events do to an order, and the admin's
orders, each route's access too."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import re
from typing import Any

import pytest

from .conftest import ADMIN, API, Browser, unique

pytestmark = pytest.mark.db

US = {"label": "Standard", "amount": 500, "countries": ["US"], "min_days": 3, "max_days": 7}
WORLD = {
    "label": "International",
    "amount": 1800,
    "countries": ["GB", "CA"],
    "min_days": 7,
    "max_days": 21,
}


def _variant(made: dict[str, Any], number: int = 0) -> str:
    found: str = made["variants"][number]["id"]
    return found


# --- access ----------------------------------------------------------------------------------


async def test_the_admin_s_routes_need_a_permission_and_the_public_s_don_t(
    browser: Browser,
) -> None:
    for path in ("/products", "/orders", "/rates", "/orders/export", "/refs?for=delivers"):
        assert (await browser.http.get(f"{ADMIN}{path}")).status_code == 401, path
    await browser.as_new("member")
    for path in ("/products", "/orders", "/rates"):
        assert (await browser.http.get(f"{ADMIN}{path}")).status_code == 403, path
    assert (await browser.http.get(f"{API}/status")).status_code == 200
    assert (await browser.http.get(f"{API}/products")).status_code == 200
    stranger = browser.stranger()
    assert (await stranger.http.get(f"{API}/orders/mine")).status_code == 401


async def test_an_editor_manages_products_but_not_orders_or_rates(browser: Browser) -> None:
    await browser.as_new("editor")
    made = await browser.product()
    assert made["status"] == "published"
    assert (await browser.http.get(f"{ADMIN}/orders")).status_code == 403
    assert (await browser.http.put(f"{ADMIN}/rates", json={"rates": []})).status_code == 403
    admin = browser.stranger()
    await admin.as_new("admin")
    assert (await admin.http.get(f"{ADMIN}/orders")).status_code == 200


# --- products --------------------------------------------------------------------------------


async def test_a_draft_is_the_admin_s_until_it_s_published(browser: Browser) -> None:
    await browser.as_new("editor")
    slug = unique("vinyl")
    made = await browser.product(
        slug=slug,
        line="12-inch, black",
        description="Pressed **once**.",
        category="music",
        tags=["vinyl", "parental-advisory"],
        variants=[{"label": "Black", "price": 3200, "stock": 2}],
        publish=False,
    )
    assert made["status"] == "draft"
    assert made["version"] == 1
    assert made["category"]["slug"] == "music"
    assert {tag["slug"] for tag in made["tags"]} == {"vinyl", "parental-advisory"}
    public = browser.stranger()
    assert (await public.http.get(f"{API}/products/{slug}")).status_code == 404
    published = await browser.http.post(f"{ADMIN}/products/{made['id']}/publish")
    assert published.status_code == 200, published.text
    shown = await public.http.get(f"{API}/products/{slug}")
    assert shown.status_code == 200, shown.text
    live = shown.json()
    assert live["path"] == f"/shop/product/{slug}"
    assert "<strong>once</strong>" in live["description_html"]
    assert live["variants"][0]["available"] == 2
    assert live["price"] == 3200
    listed = await public.http.get(f"{API}/products", params={"category": "music"})
    assert listed.headers["cache-control"] == "public, max-age=60"
    assert slug in [card["slug"] for card in listed.json()["items"]]
    await browser.http.post(f"{ADMIN}/products/{made['id']}/unpublish")
    assert (await public.http.get(f"{API}/products/{slug}")).status_code == 404


async def test_a_stale_version_is_refused_with_the_product_now(browser: Browser) -> None:
    await browser.as_new("editor")
    made = await browser.product()
    first = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}", json={"version": made["version"], "title": "Renamed"}
    )
    assert first.status_code == 200, first.text
    stale = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}", json={"version": made["version"], "line": "Late"}
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "shop.changed"
    assert stale.json()["product"]["title"] == "Renamed"


async def test_a_slug_another_product_has_is_refused(browser: Browser) -> None:
    await browser.as_new("editor")
    slug = unique("taken")
    await browser.product(slug=slug)
    again = await browser.http.post(
        f"{ADMIN}/products",
        json={"title": "Another", "slug": slug, "variants": [{"label": "CD", "price": 100}]},
    )
    assert again.status_code == 409
    assert again.json()["code"] == "shop.slug_taken"


async def test_delivers_offers_only_the_things_of_a_module_that_hears_a_paid_order(
    browser: Browser,
) -> None:
    await browser.as_new("editor")
    offered = await browser.http.get(f"{ADMIN}/refs", params={"for": "delivers"})
    assert offered.status_code == 200, offered.text
    types = [each["type"] for each in offered.json()["items"]]
    assert "probe-delivery.file" in types
    assert "probe.note" not in types
    about = await browser.http.get(f"{ADMIN}/refs", params={"for": "about"})
    assert "probe.note" in [each["type"] for each in about.json()["items"]]
    file_id = await browser.file()
    picked = await browser.http.get(
        f"{ADMIN}/refs/pick", params={"type": "probe-delivery.file", "q": "night"}
    )
    assert file_id in [each["id"] for each in picked.json()["items"]]
    note = await browser.http.post(
        f"{ADMIN}/products",
        json={
            "title": "Wrong",
            "variants": [
                {
                    "label": "Note",
                    "price": 100,
                    "ships": False,
                    "delivers": [{"type": "probe.note", "id": file_id}],
                }
            ],
        },
    )
    assert note.status_code == 422
    assert note.json()["code"] == "shop.cant_deliver"
    gone = await browser.http.post(
        f"{ADMIN}/products",
        json={
            "title": "Gone",
            "variants": [
                {
                    "label": "Video",
                    "price": 100,
                    "ships": False,
                    "delivers": [
                        {
                            "type": "probe-delivery.file",
                            "id": "00000000-0000-4000-8000-000000000001",
                        }
                    ],
                }
            ],
        },
    )
    assert gone.status_code == 422
    assert gone.json()["code"] == "shop.cant_deliver"
    made = await browser.product(
        variants=[
            {
                "label": "Video",
                "price": 900,
                "ships": False,
                "delivers": [{"type": "probe-delivery.file", "id": file_id}],
            }
        ]
    )
    assert made["variants"][0]["delivers"][0]["title"] == "Night Drive (video)"


# --- the cart --------------------------------------------------------------------------------


async def test_a_quote_prices_the_cart_from_the_rows_and_flags_what_can_t_be_bought(
    browser: Browser,
) -> None:
    await browser.as_new("admin")
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "CD", "price": 1500, "stock": 1}])
    hidden = await browser.product(publish=False)
    file_id = await browser.file()
    video = await browser.product(
        variants=[
            {
                "label": "Video",
                "price": 900,
                "ships": False,
                "delivers": [{"type": "probe-delivery.file", "id": file_id}],
            }
        ]
    )
    quote = await browser.stranger().http.post(
        f"{API}/quote",
        json={
            "lines": [
                {"variant_id": _variant(made), "quantity": 2},
                {"variant_id": _variant(hidden), "quantity": 1},
                {"variant_id": _variant(video), "quantity": 3},
            ]
        },
    )
    assert quote.status_code == 200, quote.text
    found = quote.json()
    cd, gone, file = found["lines"]
    assert (cd["unit_price"], cd["available"], cd["short"], cd["gone"]) == (1500, 1, True, False)
    assert gone["gone"] is True
    assert (file["available"], file["short"], file["ships"]) == (1, True, False)
    assert found["ready"] is False
    assert found["ships"] is True
    assert found["countries"] == ["US"]
    assert found["ask_country"] is False


async def test_a_checkout_holds_the_stock_and_starts_payments_with_the_rows_prices(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "CD", "price": 1500, "stock": 5}])
    buyer = browser.stranger()
    started = await buyer.checkout((_variant(made), 2))
    assert await browser.held(made["id"]) == [(5, 2)]
    session = started.session
    assert started.session["metadata"]["purpose"] == f"shop.order:{started.order_id}"
    (line,) = session["lines"]
    assert (line["amount"], line["quantity"]) == (1500, 2)
    assert line["name"].startswith(made["title"])
    assert session["shipping_address_collection"]["allowed_countries"] == ["US"]
    assert session["success_url"].startswith("https://mechframe.test/shop/thanks?order=")
    order = await browser.order(started.order_id)
    assert order["status"] == "pending"
    assert order["number"] >= 1001


async def test_a_checkout_payments_refuses_keeps_no_order_and_holds_nothing(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "Painting", "price": 90000, "stock": 1}])
    await browser.disconnect()
    refused = await browser.stranger().checkout_raw((_variant(made), 1))
    assert refused.status_code == 503
    assert refused.json()["code"] == "payments.not_connected"
    assert await browser.held(made["id"]) == [(1, 0)]
    listed = await browser.orders(q=made["title"])
    assert listed["items"] == []


async def test_the_second_checkout_for_a_painting_s_last_one_is_sold_out(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "Original", "price": 90000, "stock": 1}])
    variant = _variant(made)
    first = await browser.stranger().checkout((variant, 1))
    second = await browser.stranger().checkout_raw((variant, 1))
    assert second.status_code == 409
    assert second.json()["code"] == "shop.sold_out"
    assert second.json()["variants"] == [variant]
    await browser.expire(first)
    assert await browser.held(made["id"]) == [(1, 0)]
    assert (await browser.order(first.order_id))["status"] == "expired"
    again = await browser.stranger().checkout_raw((variant, 1))
    assert again.status_code == 201, again.text


async def test_two_checkouts_at_once_for_the_last_one_sell_it_once(browser: Browser) -> None:
    """Two at once over HTTP: one is sold it. The service's own test
    (`backend/test_orders.py`) races two holds on the row for real."""
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "Original", "price": 90000, "stock": 1}])
    variant = _variant(made)
    one, two = browser.stranger(), browser.stranger()
    answers = await asyncio.gather(one.checkout_raw((variant, 1)), two.checkout_raw((variant, 1)))
    assert sorted(answer.status_code for answer in answers) == [201, 409]
    assert await browser.held(made["id"]) == [(1, 1)]


async def test_two_regions_make_the_cart_ask_where_it_ships(browser: Browser) -> None:
    await browser.ready()
    await browser.rates(US, WORLD)
    made = await browser.product()
    quote = await browser.http.post(
        f"{API}/quote", json={"lines": [{"variant_id": _variant(made), "quantity": 1}]}
    )
    assert quote.json()["ask_country"] is True
    assert quote.json()["countries"] == ["CA", "GB", "US"]
    asked = await browser.stranger().checkout_raw((_variant(made), 1))
    assert asked.status_code == 422
    assert asked.json()["code"] == "shop.country_needed"
    nowhere = await browser.stranger().checkout_raw((_variant(made), 1), country="FR")
    assert nowhere.status_code == 422
    assert nowhere.json()["code"] == "shop.no_shipping"
    started = await browser.stranger().checkout((_variant(made), 1), country="GB")
    assert started.session["shipping_address_collection"]["allowed_countries"] == ["GB"]
    amounts = [option["shipping_amount"] for option in started.session["shipping_options"]]
    assert amounts == [1800]


# --- payments' events ------------------------------------------------------------------------


async def test_a_paid_order_takes_its_stock_mails_its_receipt_and_tells_staff_once(
    browser: Browser,
) -> None:
    owner = await browser.ready()
    await browser.rates(US)
    file_id = await browser.file()
    made = await browser.product(
        variants=[
            {"label": "CD", "price": 1500, "stock": 5},
            {
                "label": "Video",
                "price": 900,
                "ships": False,
                "delivers": [{"type": "probe-delivery.file", "id": file_id}],
            },
        ]
    )
    buyer_email = f"{unique('buyer')}@example.test"
    started = await browser.stranger().checkout((_variant(made, 0), 2), (_variant(made, 1), 1))
    answered = await browser.pay(started, email=buyer_email, name="Ada Buyer")
    order = await browser.order(started.order_id)
    assert order["status"] == "paid"
    assert order["fulfilment"] == "to_ship"
    assert (order["subtotal"], order["shipping"], order["total"]) == (3900, 500, 4400)
    assert (order["email"], order["name"]) == (buyer_email, "Ada Buyer")
    assert order["address"]["city"] == "Boston"
    assert order["card_last4"]
    assert order["rate_label"] == "Standard"
    assert await browser.held(made["id"]) == [(3, 0), (None, 0)]
    # Stripe sends the same notice again: nothing changes twice.
    await browser.send(answered["event"])
    receipts = [m for m in await browser.mail(buyer_email) if "Your order" in m["subject"]]
    assert len(receipts) == 1
    assert f"Order {order['number']}" in receipts[0]["text"]
    told = [m for m in await browser.mail(owner.email) if "was paid" in m["subject"]]
    assert len(told) == 1
    heard = [each for each in await browser.delivered() if each["order_id"] == started.order_id]
    assert len(heard) == 1
    (paid,) = heard
    assert paid["event"] == "shop.order.paid"
    assert paid["email"] == buyer_email
    delivering = [line for line in paid["lines"] if line["delivers"]]
    assert delivering[0]["delivers"] == [{"type": "probe-delivery.file", "id": file_id}]
    assert await browser.held(made["id"]) == [(3, 0), (None, 0)]


async def test_a_refund_before_shipping_gives_the_stock_back_and_says_so(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "CD", "price": 1500, "stock": 4}])
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started)
    assert await browser.held(made["id"]) == [(3, 0)]
    refunded = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/refund")
    assert refunded.status_code == 200, refunded.text
    await browser.run_jobs()
    order = await browser.order(started.order_id)
    assert order["status"] == "refunded"
    assert order["refundable"] is False
    assert await browser.held(made["id"]) == [(4, 0)]
    heard = [
        each["event"] for each in await browser.delivered() if each["order_id"] == started.order_id
    ]
    assert heard == ["shop.order.paid", "shop.order.refunded"]


async def test_shipping_mails_the_buyer_and_then_refund_is_refused(browser: Browser) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product()
    email = f"{unique('buyer')}@example.test"
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started, email=email)
    shipped = await browser.http.post(
        f"{ADMIN}/orders/{started.order_id}/ship", json={"tracking": "1Z999AA10123456784"}
    )
    assert shipped.status_code == 200, shipped.text
    assert shipped.json()["fulfilment"] == "shipped"
    again = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/ship", json={})
    assert again.status_code == 409
    assert again.json()["code"] == "shop.not_to_ship"
    refused = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/refund")
    assert refused.status_code == 409
    assert refused.json()["code"] == "shop.already_shipped"
    told = [m for m in await browser.mail(email) if "on its way" in m["subject"]]
    assert len(told) == 1
    assert "1Z999AA10123456784" in told[0]["text"]


def _order_link(mail: dict[str, Any]) -> str:
    """Where a mail's "See your order" goes."""
    found = re.search(r"See your order: (\S+)", mail["text"])
    assert found, mail["text"]
    return found[1]


async def test_each_mail_to_a_guest_links_to_their_order_and_every_link_goes_on_working(
    browser: Browser,
) -> None:
    """`dev plans/contracts/shop-guest-link.md` (VM Website's SP14, 0.1.9)."""
    await browser.ready()
    await browser.rates(US)
    made = await browser.product()
    email = f"{unique('guest')}@example.test"
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started, email=email, name="Ada Buyer")
    resent = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/receipt")
    assert resent.status_code == 200, resent.text
    shipped = await browser.http.post(
        f"{ADMIN}/orders/{started.order_id}/ship", json={"tracking": "1Z999AA10123456784"}
    )
    assert shipped.status_code == 200, shipped.text
    await browser.run_jobs()

    links = [_order_link(mail) for mail in await browser.mail(email)]
    assert len(links) == 3
    page = "https://mechframe.test/shop/thanks?order="
    assert all(link.startswith(page) for link in links), links
    keys = {link.removeprefix(page) for link in links}
    assert len(keys) == 3  # each mail's own, and none the browser's from checkout
    assert started.key not in keys
    for key in (*keys, started.key):
        read = await browser.stranger().http.get(f"{API}/orders/view/{key}")
        assert read.status_code == 200, read.text
        order = read.json()
        assert (order["number"], order["fulfilment"]) == (shipped.json()["number"], "shipped")
        assert order["tracking"] == "1Z999AA10123456784"
        assert "Ada" not in read.text
        assert email not in read.text
    # A mailed key shows the order and ends nothing (the backend's tests have one on a pending order).
    ended = await browser.stranger().http.post(f"{API}/checkout/end", json={"key": keys.pop()})
    assert ended.status_code == 204, ended.text
    assert (await browser.order(started.order_id))["status"] == "paid"


async def test_a_member_s_mails_still_link_to_their_orders(browser: Browser) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product()
    member = browser.stranger()
    person = await member.as_new("member")
    started = await member.checkout((_variant(made), 1))
    await browser.pay(started, email=person.email)
    shipped = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/ship", json={})
    assert shipped.status_code == 200, shipped.text
    await browser.run_jobs()
    mails = [
        each for each in await browser.mail(person.email) if "order " in each["subject"].lower()
    ]
    links = [_order_link(mail) for mail in mails]
    assert links == ["https://mechframe.test/shop/orders"] * 2


async def test_a_dashboard_refund_after_shipping_keeps_the_stock_out(browser: Browser) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "CD", "price": 1500, "stock": 4}])
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started)
    await browser.http.post(f"{ADMIN}/orders/{started.order_id}/ship", json={})
    await browser.refund_in_dashboard(started)
    order = await browser.order(started.order_id)
    assert order["status"] == "refunded"
    assert order["fulfilment"] == "shipped"
    assert await browser.held(made["id"]) == [(3, 0)]


async def test_shipping_is_refused_while_its_refund_is_underway(browser: Browser) -> None:
    """Codex on #219: refunded, the order stays paid until payments' event is
    heard; a ship in that window would mail the buyer and keep the stock out."""
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "CD", "price": 1500, "stock": 4}])
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started)
    refunded = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/refund")
    assert refunded.status_code == 200, refunded.text
    assert refunded.json()["refundable"] is False
    assert refunded.json()["refund_asked_at"] is not None
    waiting = (await browser.orders(view="to_ship", q=str(refunded.json()["number"])))["items"]
    assert started.order_id not in [each["id"] for each in waiting]
    shipped = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/ship", json={})
    assert shipped.status_code == 409
    assert shipped.json()["code"] == "shop.refund_underway"
    await browser.run_jobs()
    order = await browser.order(started.order_id)
    assert (order["status"], order["fulfilment"]) == ("refunded", "none")
    assert await browser.held(made["id"]) == [(4, 0)]


async def test_a_save_read_before_a_sale_can_t_put_the_sold_one_back(browser: Browser) -> None:
    """Codex on #219: a sale changes the stock, so it changes the product's
    version too, and the editor's save from before it is 409 `shop.changed`."""
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "CD", "price": 1500, "stock": 5}])
    read = await browser.admin_product(made["id"])
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started)
    as_read = [
        {"id": each["id"], "label": each["label"], "price": each["price"], "stock": each["stock"]}
        for each in read["variants"]
    ]
    stale = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}", json={"version": read["version"], "variants": as_read}
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["code"] == "shop.changed"
    assert await browser.held(made["id"]) == [(4, 0)]


async def test_a_hold_goes_back_when_its_stock_was_made_unlimited_meanwhile(
    browser: Browser,
) -> None:
    """Codex on #219: a variant made unlimited while a checkout holds it still
    has that hold given back when the checkout ends, so a limit set again later
    starts from what's really held."""
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(variants=[{"label": "Print", "price": 4000, "stock": 2}])
    started = await browser.stranger().checkout((_variant(made), 1))
    assert await browser.held(made["id"]) == [(2, 1)]
    product = await browser.admin_product(made["id"])
    unlimited = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}",
        json={
            "version": product["version"],
            "variants": [{"id": _variant(made), "label": "Print", "price": 4000, "stock": None}],
        },
    )
    assert unlimited.status_code == 200, unlimited.text
    await browser.expire(started)
    assert await browser.held(made["id"]) == [(None, 0)]
    product = await browser.admin_product(made["id"])
    limited = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}",
        json={
            "version": product["version"],
            "variants": [{"id": _variant(made), "label": "Print", "price": 4000, "stock": 0}],
        },
    )
    assert limited.status_code == 200, limited.text
    assert await browser.held(made["id"]) == [(0, 0)]


async def test_a_product_an_order_names_can_t_be_deleted_or_lose_its_variant(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(
        variants=[{"label": "CD", "price": 1500}, {"label": "Vinyl", "price": 3000}]
    )
    started = await browser.stranger().checkout((_variant(made), 1))
    assert started.order_id
    deleted = await browser.http.delete(f"{ADMIN}/products/{made['id']}")
    assert deleted.status_code == 409
    assert deleted.json()["code"] == "shop.in_use"
    product = await browser.admin_product(made["id"])
    assert product["sold"] is True
    assert product["variants"][0]["sold"] is True
    dropped = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}",
        json={
            "version": product["version"],
            "variants": [{"id": _variant(made, 1), "label": "Vinyl", "price": 3000}],
        },
    )
    assert dropped.status_code == 409
    assert dropped.json()["code"] == "shop.variant_sold"
    unsold = await browser.product()
    assert (await browser.http.delete(f"{ADMIN}/products/{unsold['id']}")).status_code == 204


# --- the buyer's orders ----------------------------------------------------------------------


async def test_the_buyer_sees_their_order_by_its_key_and_in_their_account(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product()
    member = browser.stranger()
    await member.as_new("member")
    started = await member.checkout((_variant(made), 1))
    viewed = await browser.stranger().http.get(f"{API}/orders/view/{started.key}")
    assert viewed.status_code == 200, viewed.text
    assert viewed.json()["status"] == "pending"
    await browser.pay(started)
    viewed = await browser.stranger().http.get(f"{API}/orders/view/{started.key}")
    assert viewed.json()["status"] == "paid"
    assert viewed.json()["total"] == 2000
    wrong = await browser.stranger().http.get(f"{API}/orders/view/{'x' * 32}")
    assert wrong.status_code == 404
    mine = await member.http.get(f"{API}/orders/mine")
    assert mine.status_code == 200, mine.text
    assert [each["id"] for each in mine.json()["items"]] == [started.order_id]
    assert (await browser.stranger().http.get(f"{API}/orders/mine")).status_code == 401


# --- a buyer's bank (`dev plans/contracts/chargebacks.md` §2, decision 0153) -------------------


async def _paid_order(browser: Browser, **body: Any) -> Any:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product(**body)
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started, email=f"{unique('buyer')}@example.test")
    return started


async def _heard_of(browser: Browser, order_id: str) -> list[tuple[str, Any, Any]]:
    return [
        (each["event"], each.get("held"), each.get("lost"))
        for each in await browser.delivered()
        if each["order_id"] == order_id
    ]


async def test_an_order_the_bank_has_doesn_t_ship_until_it_s_won(browser: Browser) -> None:
    started = await _paid_order(browser)
    dispute = await browser.dispute(started)
    order = await browser.order(started.order_id)
    assert order["held_at"] is not None
    assert order["refundable"] is False
    assert (order["status"], order["fulfilment"]) == ("paid", "to_ship")

    async def listed(**params: Any) -> list[dict[str, Any]]:
        # The search finds a number in an address or a title too, so another order may hold it.
        found = await browser.orders(q=str(order["number"]), **params)
        return [each for each in found["items"] if each["id"] == started.order_id]

    assert await listed(view="to_ship") == []
    [shown] = await listed()
    assert (shown["held"], shown["lost"], order["lost"]) == (True, False, False)
    refused = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/ship", json={})
    assert (refused.status_code, refused.json()["code"]) == (409, "shop.held")
    refused = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/refund")
    assert (refused.status_code, refused.json()["code"]) == (409, "payments.disputed")
    viewed = await browser.stranger().http.get(f"{API}/orders/view/{started.key}")
    assert viewed.json()["held"] is True
    await browser.bank_says(dispute, "won")
    order = await browser.order(started.order_id)
    assert order["held_at"] is None
    assert order["refundable"] is True
    assert len(await listed(view="to_ship")) == 1
    viewed = await browser.stranger().http.get(f"{API}/orders/view/{started.key}")
    assert viewed.json()["held"] is False
    shipped = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/ship", json={})
    assert shipped.status_code == 200, shipped.text
    assert await _heard_of(browser, started.order_id) == [
        ("shop.order.paid", None, None),
        ("shop.order.held", True, False),
        ("shop.order.held", False, False),
    ]


async def test_a_lost_order_stays_held_and_keeps_its_stock(browser: Browser) -> None:
    started = await _paid_order(browser, variants=[{"label": "CD", "price": 1500, "stock": 4}])
    dispute = await browser.dispute(started)
    await browser.bank_says(dispute, "lost")
    order = await browser.order(started.order_id)
    assert order["held_at"] is not None
    # Told from one the bank is still deciding, in the panel and in the list.
    # By its id: the search reads names and emails too, and another's may hold this number.
    found = (await browser.orders(q=str(order["number"])))["items"]
    [listed] = [each for each in found if each["id"] == started.order_id]
    assert (listed["held"], listed["lost"], order["lost"]) == (True, True, True)
    refused = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/ship", json={})
    assert (refused.status_code, refused.json()["code"]) == (409, "shop.held")
    assert await browser.held(order["lines"][0]["product_id"]) == [(3, 0)]
    # Said again once it's lost, so what delivers it can tell its buyer (decision 0164).
    assert await _heard_of(browser, started.order_id) == [
        ("shop.order.paid", None, None),
        ("shop.order.held", True, False),
        ("shop.order.held", True, True),
    ]


async def test_the_buyer_reads_that_the_bank_gave_the_money_back(browser: Browser) -> None:
    """By the order's key and in their account (decision 0164). A bank that changes its
    mind, Stripe's late win, opens it again."""
    await browser.ready()
    await browser.rates(US)
    made = await browser.product()
    member = browser.stranger()
    await member.as_new("member")
    started = await member.checkout((_variant(made), 1))
    await browser.pay(started)
    dispute = await browser.dispute(started)

    async def read() -> set[tuple[bool, bool]]:
        by_key = await browser.stranger().http.get(f"{API}/orders/view/{started.key}")
        [mine] = (await member.http.get(f"{API}/orders/mine")).json()["items"]
        return {(each["held"], each["lost"]) for each in (by_key.json(), mine)}

    assert await read() == {(True, False)}
    await browser.bank_says(dispute, "lost")
    assert await read() == {(True, True)}
    await browser.bank_says(dispute, "won")
    assert await read() == {(False, False)}
    assert (await _heard_of(browser, started.order_id))[-1] == ("shop.order.held", False, False)


async def test_an_inquiry_holds_no_order(browser: Browser) -> None:
    started = await _paid_order(browser)
    dispute = await browser.dispute(started, status="warning_needs_response")
    assert (await browser.order(started.order_id))["held_at"] is None
    await browser.bank_says(dispute, "warning_closed")
    assert await _heard_of(browser, started.order_id) == [("shop.order.paid", None, None)]


# --- the admin's orders ----------------------------------------------------------------------


async def test_orders_are_listed_by_view_counted_exported_and_on_the_dashboard(
    browser: Browser,
) -> None:
    await browser.ready()
    await browser.rates(US)
    made = await browser.product()
    email = f"{unique('listed')}@example.test"
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started, email=email)
    order = await browser.order(started.order_id)
    # One with no digit in its title or its buyer's address: no other order's number finds it.
    plain = await browser.product(title="A Record With No Digits")
    other = await browser.stranger().checkout((_variant(plain), 1))
    await browser.pay(other, email="no.digits@example.test")
    to_ship = await browser.orders(view="to_ship", q=str(order["number"]))
    # The search finds a number in an address or a title too, so a third order may hold it.
    listed = [each["id"] for each in to_ship["items"]]
    assert started.order_id in listed
    assert other.order_id not in listed
    assert to_ship["counts"]["to_ship"] >= 1
    shipped = await browser.orders(view="shipped", q=str(order["number"]))
    assert started.order_id not in [each["id"] for each in shipped["items"]]
    exported = await browser.http.get(f"{ADMIN}/orders/export", params={"view": "to_ship"})
    assert exported.status_code == 200, exported.text
    assert exported.json()["filename"].endswith(".csv")
    assert f"\n{order['number']}," in exported.json()["csv"]
    attention = await browser.http.get("/api/kernel/admin/attention")
    assert "shop.to_ship" in [each["key"] for each in attention.json()["items"]]
    receipts = [m for m in await browser.mail(email) if "Your order" in m["subject"]]
    receipt = await browser.http.post(f"{ADMIN}/orders/{started.order_id}/receipt")
    assert receipt.status_code == 200, receipt.text
    assert receipt.json()["receipt_at"] is not None
    await browser.run_jobs()
    again = [m for m in await browser.mail(email) if "Your order" in m["subject"]]
    assert len(again) == len(receipts) + 1


async def test_the_export_keeps_a_carriage_return_inside_its_cell(browser: Browser) -> None:
    """CodeRabbit on #219: a record ends with CRLF, so a CR inside a cell is
    quoted and the order stays one record."""
    await browser.ready()
    await browser.rates(US)
    made = await browser.product()
    started = await browser.stranger().checkout((_variant(made), 1))
    await browser.pay(started)
    shipped = await browser.http.post(
        f"{ADMIN}/orders/{started.order_id}/ship", json={"tracking": "AB\rCD"}
    )
    assert shipped.status_code == 200, shipped.text
    number = str(shipped.json()["number"])
    exported = await browser.http.get(
        f"{ADMIN}/orders/export", params={"view": "shipped", "q": number}
    )
    rows = list(csv.reader(io.StringIO(exported.json()["csv"], newline="")))
    header, *records = rows
    mine = [row for row in records if row[header.index("number")] == number]
    assert len(mine) == 1
    assert mine[0][header.index("tracking")] == "AB\rCD"


async def test_null_clears_about_and_category_and_is_refused_elsewhere(browser: Browser) -> None:
    """CodeRabbit on #219: a field left out is kept; `null` would keep it too,
    silently, so it's refused for every field but the two it clears."""
    await browser.as_new("editor")
    made = await browser.product(publish=False)
    for field in ("title", "variants", "slug"):
        refused = await browser.http.patch(
            f"{ADMIN}/products/{made['id']}", json={"version": made["version"], field: None}
        )
        assert refused.status_code == 422, (field, refused.text)
    cleared = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}",
        json={"version": made["version"], "about": None, "category": None},
    )
    assert cleared.status_code == 200, cleared.text


async def test_rates_are_saved_whole_and_a_country_takes_at_most_five(browser: Browser) -> None:
    await browser.as_new("admin")
    await browser.rates(US, WORLD)
    listed = await browser.http.get(f"{ADMIN}/rates")
    assert [each["label"] for each in listed.json()["items"]] == ["Standard", "International"]
    six = [dict(US, label=f"Rate {number}") for number in range(6)]
    refused = await browser.http.put(f"{ADMIN}/rates", json={"rates": six})
    assert refused.status_code == 422
    lower = await browser.http.put(f"{ADMIN}/rates", json={"rates": [dict(US, countries=["us"])]})
    assert lower.status_code == 422
    await browser.rates()
    assert (await browser.http.get(f"{ADMIN}/rates")).json()["items"] == []


# --- the public pages ------------------------------------------------------------------------


async def test_a_product_s_page_is_readable_without_javascript(browser: Browser) -> None:
    await browser.as_new("editor")
    slug = unique("tee")
    await browser.product(
        slug=slug,
        title="Unified Vibration Tee",
        description="Heavy cotton.",
        variants=[{"label": "M", "price": 2500, "stock": 0}],
    )
    page = await browser.stranger().http.get(f"/shop/product/{slug}")
    assert page.status_code == 200
    assert "Unified Vibration Tee" in page.text
    found = [
        json.loads(block.split(">", 1)[1])
        for block in page.text.split('<script type="application/ld+json"')[1:]
        for block in [block.split("</script>", 1)[0]]
    ]
    product = next(each for each in found if each.get("@type") == "Product")
    assert product["offers"][0]["price"] == "25.00"
    assert product["offers"][0]["availability"] == "https://schema.org/OutOfStock"
    assert (await browser.stranger().http.get("/shop/product/no-such-thing")).status_code == 404
    shop = await browser.stranger().http.get("/shop")
    assert shop.status_code == 200
    assert f"/shop/product/{slug}" in shop.text
