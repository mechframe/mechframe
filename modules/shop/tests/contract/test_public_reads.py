"""shop 0.1.6's public reads over HTTP (`dev plans/contracts/shop-public-reads.md`,
VM Website's SP11 and SP12): the categories with something live in them, and
the card's `price_varies` and `updated_at`."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import pytest

from .conftest import ADMIN, API, Browser, unique

pytestmark = pytest.mark.db


async def _category(browser: Browser, label: str, position: int) -> str:
    """A category of the test's own, through the kernel's term routes (the owner's)."""
    slug = f"c-{uuid.uuid4().hex[:10]}"
    made = await browser.http.post(
        "/api/kernel/admin/terms",
        json={"vocabulary": "shop_category", "slug": slug, "label": label, "position": position},
    )
    assert made.status_code == 201, made.text
    return slug


async def _mine(browser: Browser, slugs: set[str]) -> list[dict[str, Any]]:
    """The categories the public sees, only this test's, in the order they come."""
    response = await browser.stranger().http.get(f"{API}/categories")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "public, max-age=60"
    return [each for each in response.json()["items"] if each["slug"] in slugs]


async def test_the_categories_are_those_with_a_live_product_in_staff_s_order(
    browser: Browser,
) -> None:
    await browser.as_new("owner")
    prints = await _category(browser, "Prints", 2)
    records = await _category(browser, "Records", 1)
    drafts = await _category(browser, "Coming soon", 0)
    empty = await _category(browser, "Nothing yet", 3)
    mine = {prints, records, drafts, empty}
    await browser.product(category=prints)
    record = await browser.product(category=records)
    await browser.product(category=drafts, publish=False)

    assert await _mine(browser, mine) == [
        {"slug": records, "label": "Records"},
        {"slug": prints, "label": "Prints"},
    ]

    unpublished = await browser.http.post(f"{ADMIN}/products/{record['id']}/unpublish")
    assert unpublished.status_code == 200, unpublished.text
    assert await _mine(browser, mine) == [{"slug": prints, "label": "Prints"}]


async def test_a_product_scheduled_for_later_doesn_t_show_its_category(browser: Browser) -> None:
    await browser.as_new("owner")
    later = await _category(browser, "Next month", 0)
    made = await browser.product(category=later, publish=False)
    scheduled = await browser.http.post(
        f"{ADMIN}/products/{made['id']}/publish", json={"at": "2099-01-01T12:00:00+00:00"}
    )
    assert scheduled.status_code == 200, scheduled.text
    assert await _mine(browser, {later}) == []


async def _card(browser: Browser, slug: str) -> dict[str, Any]:
    """The product's card in the public list, checked against its own page."""
    listed = await browser.stranger().http.get(f"{API}/products")
    assert listed.status_code == 200, listed.text
    (card,) = [each for each in listed.json()["items"] if each["slug"] == slug]
    page = await browser.stranger().http.get(f"{API}/products/{slug}")
    assert page.status_code == 200, page.text
    for field in ("price", "price_varies", "updated_at"):
        assert page.json()[field] == card[field], field
    return card


async def test_a_card_says_when_another_variant_costs_more(browser: Browser) -> None:
    await browser.as_new("editor")
    varies, one, same = unique("print"), unique("print"), unique("print")
    await browser.product(
        slug=varies,
        variants=[
            {"label": "Large", "price": 4000, "stock": 3},
            {"label": "Small", "price": 2000, "stock": 0},
        ],
    )
    await browser.product(slug=one, variants=[{"label": "A4", "price": 2000, "stock": 3}])
    await browser.product(
        slug=same,
        variants=[
            {"label": "Matte", "price": 2000, "stock": 3},
            {"label": "Gloss", "price": 2000, "stock": 3},
        ],
    )

    card = await _card(browser, varies)
    assert (card["price"], card["price_varies"]) == (2000, True)
    assert (await _card(browser, one))["price_varies"] is False
    assert (await _card(browser, same))["price_varies"] is False


async def test_a_card_says_when_its_product_last_changed(browser: Browser) -> None:
    await browser.as_new("editor")
    slug = unique("tee")
    made = await browser.product(slug=slug)
    before = datetime.fromisoformat((await _card(browser, slug))["updated_at"])
    changed = await browser.http.patch(
        f"{ADMIN}/products/{made['id']}", json={"version": made["version"], "line": "Heavy cotton"}
    )
    assert changed.status_code == 200, changed.text
    after = datetime.fromisoformat((await _card(browser, slug))["updated_at"])
    assert after > before
    assert after == datetime.fromisoformat(changed.json()["updated_at"])
