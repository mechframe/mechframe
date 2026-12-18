// shop's public reads and checkout as hooks (`dev plans/contracts/marketplace.md`
// §2 B): a site's own shop pages draw from these, as VM Website's Marketplace
// does, and so does a module that lists shop in `requires` (`public.ts`,
// decision 0057).
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { CATEGORIES, CHECKOUT, MINE, ORDER_VIEW, PRODUCT, PRODUCTS, QUOTE, STATUS, api, useApiMutation, useApiQuery, type CartLine } from "./api";

/** How often the thank-you page asks again while Stripe's notice is on its way. */
export const PENDING_POLL_MS = 3000;

/** Whether anyone can check out now, in which currency, and where the shop's pages are. */
export function useShopStatus() {
  return useApiQuery("get", STATUS);
}

/** Live products, newest first, 40 a page: of a category's slug, or about a thing (`<type>:<id>`). */
export function useProducts({ category = "", about = "" }: { category?: string; about?: string } = {}) {
  const query = { ...(category ? { category } : {}), ...(about ? { about } : {}) };
  return useInfiniteQuery({
    queryKey: ["get", PRODUCTS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(PRODUCTS, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the products.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
}

/** The categories with a live product, in the order staff set. */
export function useCategories() {
  return useApiQuery("get", CATEGORIES);
}

/** The live product at `slug`; any other slug is an ApiProblem, 404 `shop.product_not_found`. */
export function useProduct(slug: string) {
  return useApiQuery("get", PRODUCT, { params: { path: { slug } } }, { enabled: slug !== "" });
}

/**
 * The cart at today's prices and stock (`useCart().lines`): gone and short
 * lines flagged, the subtotal, where it ships and whether to ask "Ships to"
 * first. Not asked while the cart is empty.
 */
export function useQuote(lines: readonly CartLine[], country: string | null = null) {
  const body = { lines: [...lines], country };
  return useQuery({
    queryKey: ["post", QUOTE, { body }],
    enabled: lines.length > 0,
    queryFn: async () => {
      const { data } = await api.POST(QUOTE, { body });
      if (!data) throw new Error("The site answered without the quote.");
      return data;
    },
  });
}

/**
 * Starts the checkout: `mutate({ body: { lines, country } })` makes the order
 * with its stock held and sends the buyer to Stripe's page. A refusal is an
 * ApiProblem: 409 `shop.sold_out` naming the variants in `extra.variants`,
 * 422 `shop.country_needed`, 503 `payments.closed` while the Marketplace is
 * closed. The cart stays until the buyer is back on the thank-you page.
 */
export function useCheckout() {
  return useApiMutation("post", CHECKOUT, {
    onSuccess: ({ url }: { url: string }) => {
      window.location.assign(url);
    },
  });
}

/** The signed-in account's orders, newest first, a page at a time. */
export function useMyOrders() {
  return useInfiniteQuery({
    queryKey: ["get", MINE, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(MINE, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw new Error("The site answered without the orders.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
}

/**
 * The thank-you page's order, by the key in Stripe's return address
 * (`?order=`). While it's pending (Stripe's notice not here yet) it asks
 * again every few seconds.
 */
export function useOrderView(key: string) {
  return useApiQuery(
    "get",
    ORDER_VIEW,
    { params: { path: { key } } },
    {
      enabled: key !== "",
      refetchInterval: (query: { state: { data?: { status: string } | undefined } }) =>
        query.state.data?.status === "pending" ? PENDING_POLL_MS : false,
    },
  );
}
