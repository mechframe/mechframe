// shop's typed client (decision 0042): its paths from modules/shop/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

type Schemas = components["schemas"];
export type ShopStatus = Schemas["ShopStatus"];
export type ProductCard = Schemas["ProductCard"];
export type ProductPage = Schemas["ProductPage"];
export type LiveProduct = Schemas["LiveProduct"];
export type VariantShown = Schemas["VariantShown"];
export type ProductPicture = Schemas["ProductPicture"];
export type Term = Schemas["Term"];
/** A category with a live product: its slug and label. */
export type Category = Term;
export type Quote = Schemas["Quote"];
export type QuoteLine = Schemas["QuoteLine"];
export type RateShown = Schemas["RateShown"];
export type OrderShown = Schemas["OrderShown"];
export type OrderLineShown = Schemas["OrderLineShown"];
export type MyOrders = Schemas["MyOrders"];
/** One line of the cart: a variant and how many, 1 to 10. */
export type CartLine = Schemas["LineIn"];
/** What checkout is sent: the lines, where it ships, and the last checkout it replaces. */
export type CheckoutIn = Schemas["CheckoutIn"];
/** Stripe's page's address, and the order's key the browser keeps. */
export type CheckoutStarted = Schemas["CheckoutStarted"];

export const STATUS = "/api/shop/status";
export const PRODUCTS = "/api/shop/products";
export const PRODUCT = "/api/shop/products/{slug}";
export const CATEGORIES = "/api/shop/categories";
export const QUOTE = "/api/shop/quote";
export const CHECKOUT = "/api/shop/checkout";
export const CHECKOUT_END = "/api/shop/checkout/end";
export const MINE = "/api/shop/orders/mine";
export const ORDER_VIEW = "/api/shop/orders/view/{key}";

export const MANAGE_PRODUCTS = "shop.product.manage";
export const MANAGE_ORDERS = "shop.order.manage";

/** Where the shop's pages are unless the site's options move them (`status.path`). */
export const SHOP = "/shop";

/** A product's page: `<the shop's path>/product/<slug>`. */
export function productPath(slug: string, base: string = SHOP): string {
  return `${base}/product/${slug}`;
}

/**
 * A price in minor units as the buyer reads it, "$25.00", in the order's
 * currency. Every currency payments offers has two decimals. In US format
 * whatever the reader's browser writes numbers in (the owner, 2026-12-19),
 * to match the dates' US order (decision 0107), unless a site names another
 * `locale`.
 */
export function money(amount: number, currency: string, locale = "en-US"): string {
  return new Intl.NumberFormat(locale, { style: "currency", currency: currency.toUpperCase() }).format(amount / 100);
}
