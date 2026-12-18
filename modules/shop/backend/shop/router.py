"""shop's routes (`dev plans/contracts/marketplace.md` §2 B), mounted by the
kernel at /api/shop behind require_module("shop"). Live products, the quote,
checkout and an order by its key are the public's; a member's own orders are
theirs; products are for `shop.product.manage`, and orders and shipping
rates for `shop.order.manage`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import (
    Problem,
    answer,
    current_user,
    get_db,
    markdown,
    optional_user,
    public,
    rate_limit,
    require_permission,
)
from shop import service
from shop.schemas import (
    AdminOrder,
    AdminOrderList,
    AdminProduct,
    AdminProductList,
    CategoryList,
    CheckoutIn,
    CheckoutStarted,
    EndIn,
    LiveProduct,
    MyOrders,
    NewProduct,
    OrdersExport,
    OrderShown,
    ProductChange,
    ProductPage,
    ProductPreview,
    ProductPreviewIn,
    PublishProduct,
    Quote,
    QuoteIn,
    Rates,
    RatesIn,
    ShipIn,
    ShopStatus,
    ThingPage,
    ThingTypes,
    View,
)

router = APIRouter()

PRODUCTS = require_permission(service.MANAGE_PRODUCTS)
ORDERS = require_permission(service.MANAGE_ORDERS)
_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"
_TYPE = r"^[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*$"
#: The public's lists may be a minute old.
CACHED = {"Cache-Control": "public, max-age=60"}


# --- the public's ----------------------------------------------------------------------------


@router.get("/status", response_model=ShopStatus, dependencies=[Depends(public)])
async def shop_status(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Whether anyone can check out now, in which currency, and where the shop's pages are."""
    return await service.status(db)


@router.get("/products", response_model=ProductPage, dependencies=[Depends(public)])
async def list_products(
    category: Annotated[str | None, Query(max_length=80, pattern=_SLUG)] = None,
    about: Annotated[str | None, Query(max_length=130)] = None,
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Live products, newest first, 40 a page: of a category, or about a thing (`<type>:<id>`)."""
    found = await service.page_of(db, category=category, about=about, cursor=cursor)
    return answer(ProductPage, found, headers=CACHED)


@router.get("/categories", response_model=CategoryList, dependencies=[Depends(public)])
async def list_categories(db: AsyncSession = Depends(get_db)) -> Response:
    """The categories with a live product, in the order staff set."""
    return answer(CategoryList, {"items": await service.live_categories(db)}, headers=CACHED)


@router.get("/products/{slug}", response_model=LiveProduct, dependencies=[Depends(public)])
async def read_product(slug: str, db: AsyncSession = Depends(get_db)) -> Response:
    """The live product at <the shop's path>/product/<slug>."""
    found = await service.live(db, slug)
    if found is None:
        raise Problem("shop.product_not_found", 404, "There's no product at that address.")
    return answer(LiveProduct, await service.shown(db, found), headers=CACHED)


@router.post(
    "/quote",
    response_model=Quote,
    dependencies=[Depends(public), Depends(rate_limit("60/1m"))],
)
async def quote(body: QuoteIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The cart at today's prices and stock, gone and short lines flagged, what
    others' checkouts hold, and where it ships; the buyer's own open checkout
    (`replaces`) counts as theirs."""
    return await service.quote(
        db, [line.model_dump() for line in body.lines], body.country, body.replaces
    )


@router.post(
    "/checkout",
    response_model=CheckoutStarted,
    status_code=201,
    dependencies=[Depends(public), Depends(rate_limit("10/10m"))],
)
async def checkout(
    body: CheckoutIn,
    user: Any = Depends(optional_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The order made with its stock held and Stripe's checkout started, in one
    transaction; 409 `shop.sold_out` naming the variants there isn't enough of.
    The buyer's last checkout (`replaces`) is ended first and committed on its
    own, so a refusal here leaves it ended (cubic and Codex on #274)."""
    user_id = user.id if user else None
    user_email = user.email if user else None
    if body.replaces is not None:
        await service.end_checkout(db, body.replaces)
        await db.commit()
    url, key = await service.checkout(
        db,
        [line.model_dump() for line in body.lines],
        body.country,
        user_id=user_id,
        user_email=user_email,
    )
    await db.commit()
    return {"url": url, "key": key}


@router.post(
    "/checkout/end",
    status_code=204,
    dependencies=[Depends(public), Depends(rate_limit("20/10m"))],
)
async def end_checkout(body: EndIn, db: AsyncSession = Depends(get_db)) -> Response:
    """Back from Stripe's page: that order's checkout ended and its stock given
    back, once Stripe has ended the page. Any other key or state: 204 and
    nothing, so the answer tells no one whether a key is an order's."""
    await service.end_checkout(db, body.key)
    await db.commit()
    return Response(status_code=204)


@router.get("/orders/mine", response_model=MyOrders)
async def my_orders(
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    user: Any = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The account's orders, newest first."""
    return await service.mine(db, user.id, cursor)


@router.get(
    "/orders/view/{key}",
    response_model=OrderShown,
    dependencies=[Depends(public), Depends(rate_limit("30/1m"))],
)
async def view_order(key: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The order whose key is in Stripe's return address: the thank-you page's."""
    if not 16 <= len(key) <= 64:
        raise Problem("shop.order_not_found", 404, "There's no such order.")
    return await service.by_key(db, key)


# --- products, the admin's -------------------------------------------------------------------


@router.get("/admin/products", response_model=AdminProductList, dependencies=[Depends(PRODUCTS)])
async def list_admin_products(
    q: Annotated[str | None, Query(max_length=200)] = None,
    category: Annotated[str | None, Query(max_length=80, pattern=_SLUG)] = None,
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = service.ADMIN_PER_PAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Every product, newest edit first."""
    return await service.admin_list(db, q=q, category=category, cursor=cursor, limit=limit)


@router.post("/admin/products", response_model=AdminProduct, status_code=201)
async def new_product(
    body: NewProduct, user: Any = Depends(PRODUCTS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """A draft; 409 `shop.slug_taken`, 422 `shop.cant_deliver` for a thing nothing delivers."""
    product = await service.create(db, body.model_dump(exclude_unset=True), by=user.id)
    shown = await service.admin_view(db, product)
    await db.commit()
    return shown


@router.get("/admin/products/{product_id}", response_model=AdminProduct)
async def read_admin_product(
    product_id: uuid.UUID, _: Any = Depends(PRODUCTS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    return await service.admin_view(db, await service.get(db, product_id))


@router.patch("/admin/products/{product_id}", response_model=AdminProduct)
async def save_product(
    product_id: uuid.UUID,
    body: ProductChange,
    user: Any = Depends(PRODUCTS),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Saves the fields sent; 409 `shop.changed` on a stale `version`, with the product now."""
    fields = body.model_dump(include=body.model_fields_set - {"version"})
    product = await service.change(db, product_id, body.version, fields, by=user.id)
    shown = await service.admin_view(db, product)
    await db.commit()
    return shown


@router.post("/admin/products/{product_id}/publish", response_model=AdminProduct)
async def publish_product(
    product_id: uuid.UUID,
    body: PublishProduct | None = None,
    user: Any = Depends(PRODUCTS),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Live now, or scheduled for `at`."""
    product = await service.publish(db, product_id, body.at if body else None, by=user.id)
    shown = await service.admin_view(db, product)
    await db.commit()
    return shown


@router.post("/admin/products/{product_id}/unpublish", response_model=AdminProduct)
async def unpublish_product(
    product_id: uuid.UUID, user: Any = Depends(PRODUCTS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    product = await service.unpublish(db, product_id, by=user.id)
    shown = await service.admin_view(db, product)
    await db.commit()
    return shown


@router.delete("/admin/products/{product_id}", status_code=204)
async def delete_product(
    product_id: uuid.UUID, user: Any = Depends(PRODUCTS), db: AsyncSession = Depends(get_db)
) -> Response:
    """Gone; 409 `shop.in_use` while an order names it."""
    await service.remove(db, product_id, by=user.id)
    await db.commit()
    return Response(status_code=204)


@router.post("/admin/preview", response_model=ProductPreview, dependencies=[Depends(PRODUCTS)])
async def preview(body: ProductPreviewIn) -> dict[str, str]:
    """The HTML a product's page would draw for `description`, saved or not."""
    return {"html": markdown.render(body.description)}


@router.get("/admin/refs", response_model=ThingTypes, dependencies=[Depends(PRODUCTS)])
async def thing_types(
    for_: Annotated[Literal["about", "delivers"], Query(alias="for")],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The types the editor may pick a thing of: any for About, a deliverer's for Delivers."""
    return {"items": await service.thing_types(db, for_)}


@router.get("/admin/refs/pick", response_model=ThingPage, dependencies=[Depends(PRODUCTS)])
async def pick_thing(
    type: Annotated[str, Query(max_length=80, pattern=_TYPE)],
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """A page of things of `type` to choose from (hook 11's pick)."""
    return await service.pick(db, type, q, cursor, limit)


# --- rates -----------------------------------------------------------------------------------


@router.get("/admin/rates", response_model=Rates, dependencies=[Depends(ORDERS)])
async def read_rates(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await service.rates_read(db)


@router.put("/admin/rates", response_model=Rates)
async def save_rates(
    body: RatesIn, user: Any = Depends(ORDERS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Every rate, in order, replacing those there were; 409 `shop.rates_changed` if
    someone saved them since `version` was read."""
    await service.save_rates(
        db, [rate.model_dump() for rate in body.rates], version=body.version, by=user.id
    )
    shown = await service.rates_read(db)
    await db.commit()
    return shown


# --- orders, the admin's ---------------------------------------------------------------------


@router.get("/admin/orders", response_model=AdminOrderList, dependencies=[Depends(ORDERS)])
async def list_orders(
    view: View | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = service.ADMIN_PER_PAGE,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Orders newest first, by view, and how many each view holds."""
    return await service.orders_page(db, view=view, q=q, cursor=cursor, limit=limit)


@router.get("/admin/orders/export", response_model=OrdersExport, dependencies=[Depends(ORDERS)])
async def export_orders(
    view: View | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The orders a view and a search show, as CSV."""
    return await service.export(db, view=view, q=q)


@router.get("/admin/orders/{order_id}", response_model=AdminOrder, dependencies=[Depends(ORDERS)])
async def read_order(order_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await service.order_view(db, await service.get_order(db, order_id))


@router.post("/admin/orders/{order_id}/ship", response_model=AdminOrder)
async def ship_order(
    order_id: uuid.UUID,
    body: ShipIn | None = None,
    user: Any = Depends(ORDERS),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Marked shipped, with its tracking, and the buyer mailed; 409 `shop.not_to_ship`."""
    order = await service.ship(db, order_id, body.tracking if body else "", by=user.id)
    shown = await service.order_view(db, order)
    await db.commit()
    return shown


@router.post("/admin/orders/{order_id}/refund", response_model=AdminOrder)
async def refund_order(
    order_id: uuid.UUID, user: Any = Depends(ORDERS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The whole order refunded through payments, before it ships: 409
    `shop.already_shipped` after. It turns refunded once Stripe says so."""
    order = await service.refund(db, order_id, by=user.id)
    shown = await service.order_view(db, order)
    await db.commit()
    return shown


@router.post("/admin/orders/{order_id}/receipt", response_model=AdminOrder)
async def resend_receipt(
    order_id: uuid.UUID, user: Any = Depends(ORDERS), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """The receipt mailed to the buyer again."""
    order = await service.resend_receipt(db, order_id, by=user.id)
    shown = await service.order_view(db, order)
    await db.commit()
    return shown
