// What Marketplace › Products, its editor and Orders share (`dev plans/contracts/marketplace.md`
// §2 B; VM Website's AdminProducts and AdminOrders boards): the admin's paths and
// types, and how a product's state, its stock and an order's payment and delivery
// read on the boards.
import type { Tone } from "@/kernel";

import { money, type ProductPicture } from "./api";
import type { components } from "./schema";

type Schemas = components["schemas"];
export type AdminProduct = Schemas["AdminProduct"];
export type AdminProductRow = Schemas["AdminProductRow"];
export type AdminVariant = Schemas["AdminVariant"];
export type About = Schemas["About"];
export type ThingIn = Schemas["ThingIn"];
export type VariantIn = Schemas["VariantIn"];
export type NewProduct = Schemas["NewProduct"];
export type ProductChange = Schemas["ProductChange"];
export type ThingType = Schemas["ThingType"];
export type ThingPicked = Schemas["ThingPicked"];
export type AdminOrder = Schemas["AdminOrder"];
export type AdminOrderRow = Schemas["AdminOrderRow"];
export type AdminOrderLine = Schemas["AdminOrderLine"];
export type OrderCounts = Schemas["OrderCounts"];
export type RateIn = Schemas["RateIn"];
export type RateShown = Schemas["RateShown"];
export type Picture = ProductPicture;
export type OrderView = keyof OrderCounts;

export const ADMIN_PRODUCTS = "/api/shop/admin/products";
export const ADMIN_PRODUCT = "/api/shop/admin/products/{product_id}";
export const ADMIN_ORDERS = "/api/shop/admin/orders";
export const ADMIN_ORDER = "/api/shop/admin/orders/{order_id}";
export const ORDERS_EXPORT = "/api/shop/admin/orders/export";
export const ADMIN_RATES = "/api/shop/admin/rates";
export const THING_TYPES = "/api/shop/admin/refs";
export const PICK = "/api/shop/admin/refs/pick";
export const PREVIEW = "/api/shop/admin/preview";
export const TERMS = "/api/kernel/terms";
export const CATEGORY = "shop_category";
export const TAG = "shop_tag";

/** The admin's own pages. */
export const PRODUCTS_PAGE = "/admin/shop/products";
export const ORDERS_PAGE = "/admin/shop/orders";
export const NEW = "new";

/** Payments' page, where the owner connects Stripe and opens the Marketplace. */
export const PAYMENTS_PAGE = "/admin/payments";
export const PAYMENTS_MANAGE = "payments.settings.manage";

export const VIEWS: readonly { view: OrderView | ""; label: string }[] = [
  { view: "", label: "All" },
  { view: "to_ship", label: "To ship" },
  { view: "shipped", label: "Shipped" },
  { view: "digital", label: "Digital" },
  { view: "refunded", label: "Refunded" },
];

export function isView(value: string | null): value is OrderView {
  return value === "to_ship" || value === "shipped" || value === "digital" || value === "refunded";
}

export type Said = { tone: Tone; words: string };

export const STATUS_WORDS: Record<AdminProduct["status"], Said> = {
  draft: { tone: "neutral", words: "Draft" },
  scheduled: { tone: "info", words: "Scheduled" },
  published: { tone: "success", words: "Live" },
};

/** A product's price on its row: one price, or its cheapest "From". */
export function priceOf(row: Pick<AdminProductRow, "price" | "variants">, currency: string): string {
  const price = money(row.price, currency);
  return row.variants > 1 ? `From ${price}` : price;
}

/** A product's stock on its row, as the board says it: "Pre-order", "Unlimited", "1 of 1", "Sold out" or how many are left. */
export function stockOf(row: Pick<AdminProductRow, "preorder" | "stock" | "available" | "variants">): string {
  if (row.preorder) return "Pre-order";
  if (row.stock === null || row.available === null) return "Unlimited";
  if (row.available === 0) return "Sold out";
  if (row.stock === 1 && row.variants === 1) return "1 of 1";
  return String(row.available);
}

type OrderState = Pick<AdminOrderRow, "status" | "fulfilment" | "ships"> & { refund_asked: boolean; held: boolean; lost: boolean };

/** How an order's money stands: Paid, Refunding, Refunded, with the buyer's bank, lost to it, or not paid yet. */
export function paymentOf(order: OrderState): Said {
  if (order.status === "pending") return { tone: "info", words: "Awaiting payment" };
  if (order.status === "expired") return { tone: "neutral", words: "Lapsed" };
  if (order.status === "refunded") return { tone: "neutral", words: "Refunded" };
  if (order.held) return order.lost ? { tone: "neutral", words: "Chargeback lost" } : { tone: "danger", words: "With their bank" };
  if (order.refund_asked) return { tone: "info", words: "Refunding" };
  return { tone: "success", words: "Paid" };
}

/** How an order's delivery stands: To ship, Shipped, Delivered (nothing to ship), On hold, or why not. Null before it's paid. */
export function deliveryOf(order: OrderState): Said | null {
  if (order.status === "pending" || order.status === "expired") return null;
  if (order.fulfilment === "shipped") return { tone: "success", words: "Shipped" };
  // Lost: nothing is waited for. It won't ship, or what it delivered stays closed, as after a refund.
  if (order.held && order.lost && order.status === "paid") return { tone: "neutral", words: order.fulfilment === "to_ship" ? "Not shipped" : "Withdrawn" };
  if (order.held && order.status === "paid") return { tone: "warning", words: "On hold" };
  if (order.fulfilment === "to_ship") {
    return order.status === "refunded" || order.refund_asked ? { tone: "neutral", words: "Not shipped" } : { tone: "warning", words: "To ship" };
  }
  // A refund leaves nothing to ship: one that would have shipped never did.
  if (order.status === "refunded") return order.ships ? { tone: "neutral", words: "Not shipped" } : { tone: "neutral", words: "Withdrawn" };
  return { tone: "success", words: "Delivered" };
}

/** An order's number as the board writes it. */
export function numberOf(order: { number: number }): string {
  return `#${String(order.number)}`;
}

/** An order's lines in words, as its row says them: "Unified Vibration, CD; 2 × Badge tee, M". */
export function itemsOf(lines: readonly Pick<AdminOrderLine, "title" | "variant_label" | "quantity">[]): string {
  return lines.map((line) => `${line.quantity === 1 ? "" : `${String(line.quantity)} × `}${line.title}, ${line.variant_label}`).join("; ");
}

/** An address as one line: "1 Harbour Street, Boston, MA 02110, US", leaving out what's blank. */
export function addressOf(address: AdminOrder["address"]): string {
  if (!address) return "";
  const { line1, line2, city, state, postal_code: postal, country } = address;
  const place = [state, postal].filter(Boolean).join(" ");
  return [line1, line2, city, place, country].filter((part) => part !== undefined && part !== null && part !== "").join(", ");
}

/** Whole days since `iso`, for "The oldest was paid 3 days ago". */
export function daysSince(iso: string | null | undefined, now: Date = new Date()): number {
  if (!iso) return 0;
  return Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / 86_400_000));
}

export function ago(days: number): string {
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  return `${String(days)} days ago`;
}

/** Minor units as the price field shows them: 1500 is "15.00". */
export function amountText(amount: number): string {
  return (amount / 100).toFixed(2);
}

/** A price field's words as minor units: "15", "15.5" and "$15.00" are 1500 and 1550; anything else null. */
export function amountFrom(text: string): number | null {
  const cleaned = text.trim().replace(/^\$/, "").replace(/,/g, "");
  if (!/^\d{1,7}(\.\d{1,2})?$/.test(cleaned)) return null;
  const [whole = "0", cents = ""] = cleaned.split(".");
  return Number(whole) * 100 + Number(cents.padEnd(2, "0"));
}

/** A thing chosen for About or Delivers, as the editor holds it until it's saved. */
export type Thing = { type: string; id: string; title: string; line: string; image: string | null };

export function thingOf(found: About | ThingPicked): Thing {
  return { type: found.type, id: found.id, title: found.title, line: found.line, image: found.image };
}
