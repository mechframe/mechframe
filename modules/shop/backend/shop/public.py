"""What other modules and the site's code may use (SPEC 7), when they list
`shop` in `requires` (`dev plans/contracts/marketplace.md` §2 B, decision 0087).

A module that delivers what shop sells doesn't import shop: it hears
`shop.order.paid` and `shop.order.refunded` (`shop.events`), and staff pick
its things in a variant's Delivers because it hears them. The site's code
gives `Options` (hook 12) in its `app/site/options.py`:

    from shop.public import Options
    OPTIONS = {"shop": Options(path="/marketplace")}

and a site whose shop isn't at `/shop` answers its own pages' server copy
there, with `page(db, slug)` for a product's, `products(db)` for its listing
and sitemap, and `categories(db)` for the categories with something in them
(`dev plans/contracts/shop-public-reads.md`).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from shop import service
from shop.options import Options, base
from shop.server_copy import page

__all__ = ["Options", "base", "categories", "page", "products"]


async def products(db: AsyncSession, *, category: str | None = None) -> list[dict[str, Any]]:
    """Every live product, newest published first, each the card `GET
    /api/shop/products` gives it, with `updated_at` a `datetime`: of the
    category with this slug only, when given."""
    return await service.live_products(db, category=category)


async def categories(db: AsyncSession) -> list[dict[str, str]]:
    """`{slug, label}` for each category with a live product, in the order staff set."""
    return await service.live_categories(db)
