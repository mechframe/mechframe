"""shop: its public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9, decision 0041).

`/shop` answers the newest live products, each a link with its line and its
price, and a `CollectionPage` JSON-LD; `/shop/product/<slug>` answers a live
product: its title, its line, its words, its pictures, each variant's price,
and a `Product` JSON-LD with an `Offer` for each variant (in stock, sold out
or a pre-order). The words are the API's own (`service`).

A site whose shop is elsewhere (`Options(path="/marketplace")`) draws its own
pages there; shop's at `/shop` move to it, and the site's own server copy
answers a product's page with `page(db, slug)` (`shop.public`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import lifecycle, markdown, server_copy
from shop import service
from shop.models import Product
from shop.options import DEFAULT_PATH, base

#: A description's most characters, as search results show them.
MAX_DESCRIPTION = 160
_SCHEMA = "https://schema.org/"


def _excerpt(words: str) -> str:
    flat = " ".join(words.split())
    if len(flat) <= MAX_DESCRIPTION:
        return flat
    cut = flat[: MAX_DESCRIPTION - 1]
    return f"{cut.rsplit(' ', 1)[0] if ' ' in cut else cut}…"


def _price(amount: int) -> str:
    return f"{amount / 100:.2f}"


def _availability(variant: Mapping[str, Any]) -> str:
    if variant["sold_out"]:
        return f"{_SCHEMA}OutOfStock"
    return f"{_SCHEMA}PreOrder" if variant["preorder"] else f"{_SCHEMA}InStock"


async def page(db: AsyncSession, slug: str) -> server_copy.Page | None:
    """A live product's page, or None: for the site's own server copy too."""
    found = await service.live(db, slug)
    if found is None:
        return None
    site = await server_copy.identity(db)
    product = await service.shown(db, found)
    url = server_copy.absolute(product["path"], site.url)
    money = product["currency"].upper()
    description = (
        _excerpt(markdown.plain(found.description_md))
        if found.description_md.strip()
        else found.line or found.title
    )
    offers = [
        {
            "@type": "Offer",
            "name": variant["label"],
            "price": _price(variant["price"]),
            "priceCurrency": money,
            "availability": _availability(variant),
            "url": url,
        }
        for variant in product["variants"]
    ]
    data: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": found.title,
        "url": url,
        "description": description,
        "offers": offers,
    }
    pictures = product["pictures"]
    if pictures:
        data["image"] = [server_copy.absolute(each["url"], site.url) for each in pictures]
    if product["category"] is not None:
        data["category"] = product["category"]["label"]
    return server_copy.Page(
        f"{found.title} · {site.name}" if site.name else found.title,
        description,
        server_copy.article(
            server_copy.h1(found.title),
            server_copy.p(found.line) if found.line else "",
            server_copy.cleaned(found.description_html) if found.description_html else "",
            server_copy.ul(
                *(
                    f"{variant['label']}: {service.money(variant['price'], product['currency'])}"
                    + (", sold out" if variant["sold_out"] else "")
                    + (", pre-order" if variant["preorder"] and not variant["sold_out"] else "")
                    for variant in product["variants"]
                )
            ),
            server_copy.p(server_copy.link("Everything in the shop", base())),
        ),
        data=(data,),
        image=pictures[0]["url"] if pictures else None,
        kind="website",
        published=found.published_at,
        modified=found.updated_at,
        thing=(service.CONTENT_TYPE, found.id),
    )


async def listing(db: AsyncSession) -> server_copy.Page:
    """The shop's page: its newest live products."""
    site = await server_copy.identity(db)
    rows, _ = await service.newest(db)
    cards = await service.cards(db, rows)
    title = f"Shop · {site.name}" if site.name else "Shop"
    return server_copy.Page(
        title,
        f"Everything {site.name} sells." if site.name else "Everything in the shop.",
        [
            server_copy.h1("Shop"),
            *(
                [
                    server_copy.section(
                        server_copy.h2(server_copy.link(card["title"], card["path"])),
                        server_copy.p(
                            ", ".join(
                                part
                                for part in (
                                    card["line"],
                                    service.money(card["price"], card["currency"]),
                                    "sold out" if card["sold_out"] else "",
                                )
                                if part
                            )
                        ),
                    )
                    for card in cards
                ]
                or [server_copy.p("Nothing here yet.")]
            ),
        ],
        data=(
            {
                "@context": "https://schema.org",
                "@type": "CollectionPage",
                "name": "Shop",
                "url": server_copy.absolute(base(), site.url),
                "mainEntity": {
                    "@type": "ItemList",
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": number,
                            "url": server_copy.absolute(card["path"], site.url),
                            "name": card["title"],
                        }
                        for number, card in enumerate(cards, start=1)
                    ],
                },
            },
        ),
        modified=max((row.updated_at for row in rows), default=None),
    )


class Shop(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        slug = params.get("slug")
        if base() != DEFAULT_PATH:
            # The site draws its shop elsewhere: this address moves there.
            return server_copy.Moved(f"{base()}/product/{slug}" if slug else base())
        if slug is not None:
            return await page(db, slug)
        return await listing(db)

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        if base() != DEFAULT_PATH:
            return []
        found = list(
            await db.scalars(
                select(Product)
                .where(lifecycle.visible(Product))
                .order_by(Product.published_at.desc(), Product.id.desc())
            )
        )
        return [
            server_copy.Entry(
                DEFAULT_PATH,
                modified=max((row.updated_at for row in found), default=None),
                title="Shop",
            ),
            *(
                server_copy.Entry(
                    service.path_of(row.slug), modified=row.updated_at, title=row.title
                )
                for row in found
            ),
        ]


PAGES: server_copy.Pages | None = Shop()
