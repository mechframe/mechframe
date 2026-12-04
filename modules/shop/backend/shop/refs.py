"""Where shop places other modules' things (hook 11's `USES`, decision 0081).

shop points at things two ways, neither importing their module: a product is
about one (the release behind "Listen first", the painting in portfolio), and
a variant delivers some (downloads' files). Its one pointer answers both, so
the module that owns a thing can show "Used in" and hold its delete: "Sold
as <product>" for a thing a variant delivers, "<product> in the shop" for one
a product is about, each linked to the product's editor
(`/admin/shop/products/<id>`, the page shop 0.1.1 draws).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import String, cast, column, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import refs
from shop.models import Product, Variant
from shop.service import ADMIN_PRODUCTS


class Products(refs.Pointer):
    async def uses(
        self, db: AsyncSession, type: str, ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[refs.Use]]:
        if not ids:
            return {}
        found: dict[uuid.UUID, list[refs.Use]] = {}
        about = await db.execute(
            select(Product.about_id, Product.id, Product.title)
            .where(Product.about_type == type, Product.about_id.in_(ids))
            .order_by(Product.title, Product.id)
        )
        for thing, product_id, title in about:
            if thing is None:
                continue
            found.setdefault(thing, []).append(
                refs.Use(f"{title} in the shop", f"{ADMIN_PRODUCTS}/{product_id}")
            )
        # Typed JSONB, so each element's ["id"] and ["type"] can be read (#219's e2e).
        item = (
            func.jsonb_array_elements(Variant.delivers)
            .table_valued(column("value", JSONB))
            .alias("item")
        )
        delivered = await db.execute(
            select(item.c.value["id"].astext, Product.id, Product.title)
            .select_from(Variant)
            .join(Product, Product.id == Variant.product_id)
            .join(item, item.c.value["type"].astext == type)
            .where(item.c.value["id"].astext.in_([cast(str(each), String) for each in ids]))
            .order_by(Product.title, Product.id)
            .distinct()
        )
        for ident, product_id, title in delivered:
            use = refs.Use(f"Sold as {title}", f"{ADMIN_PRODUCTS}/{product_id}")
            listed = found.setdefault(uuid.UUID(ident), [])
            if use not in listed:
                listed.append(use)
        return found


USES: tuple[refs.Pointer, ...] = (Products(),)
