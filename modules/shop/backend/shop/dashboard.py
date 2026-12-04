"""Dashboard cards (hook 8, decision 0052):

- `shop.to_ship`, for those who hold `shop.order.manage`, while paid orders
  wait to ship: "2 orders are waiting to ship";
- the setup steps `shop.product` ("Add a product") and `shop.publish`
  ("Publish a product"), for those who hold `shop.product.manage`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from shop import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    found = await service.to_ship_item(db)
    return [found] if found is not None else []


ATTENTION = _attention
SETUP = (service.ADD_PRODUCT, service.PUBLISH_PRODUCT)
