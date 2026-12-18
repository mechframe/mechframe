// shop's public reads and checkout as hooks (`dev plans/contracts/marketplace.md`
// §2 B): a site's own shop pages draw from these, as VM Website's Marketplace
// does, and so does a module that lists shop in `requires` (`public.ts`,
// decision 0057).
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useSearchParams } from "react-router";

import type { ApiProblem } from "@/kernel";

import {
  CATEGORIES,
  CHECKOUT,
  CHECKOUT_END,
  MINE,
  ORDER_VIEW,
  PRODUCT,
  PRODUCTS,
  QUOTE,
  STATUS,
  api,
  useApiQuery,
  type CartLine,
  type CheckoutIn,
  type CheckoutStarted,
} from "./api";
import { forgetCheckout, keepCheckout, keepCheckoutIfNone, keptCheckout } from "./cart";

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
 * first. Not asked while the cart is empty. What this browser's last checkout
 * holds counts as the buyer's own; each line's `held` is what other people's
 * open checkouts hold, back within half an hour if they don't pay.
 */
export function useQuote(lines: readonly CartLine[], country: string | null = null) {
  const replaces = keptCheckout();
  const body = { lines: [...lines], country, ...(replaces ? { replaces } : {}) };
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
 * closed. The cart stays until the buyer is back on the thank-you page. This
 * browser's last checkout is ended first (`replaces`), and the new one's key
 * kept in its place before the buyer goes to Stripe.
 */
export function useCheckout() {
  return useMutation<CheckoutStarted, ApiProblem, { body: CheckoutIn }>({
    mutationFn: async ({ body }) => {
      const replaces = body.replaces ?? keptCheckout();
      const { data } = await api.POST(CHECKOUT, { body: { ...body, ...(replaces ? { replaces } : {}) } });
      if (!data) throw new Error("The site answered without Stripe's page.");
      return data;
    },
    onSuccess: ({ url, key }) => {
      keepCheckout(key);
      window.location.assign(url);
    },
  });
}

/**
 * For the cart page. Back from Stripe's page by its Back link (`?back=<key>`):
 * that checkout ended and its stock given back once Stripe has ended the page,
 * `back` taken out of the address and the quote asked again. A checkout Stripe
 * won't end (paid meanwhile, or Stripe or the site unreachable) keeps its hold;
 * its key stays kept, so the quote still counts that hold as the buyer's and
 * their next checkout ends it.
 */
export function useBackFromCheckout(): void {
  const [params, setParams] = useSearchParams();
  const back = params.get("back");
  const queryClient = useQueryClient();
  const ending = useRef<string | null>(null);
  // The address as it is now, for when the end comes back (CodeRabbit on #274).
  const latestRef = useRef({ params, setParams });
  useEffect(() => {
    latestRef.current = { params, setParams };
  });
  // Whether the page is still drawn, kept apart from the address that changes each render.
  const hereRef = useRef(false);
  useEffect(() => {
    hereRef.current = true;
    return () => {
      hereRef.current = false;
    };
  }, []);
  useEffect(() => {
    if (back === null || ending.current === back) return;
    ending.current = back;
    // The page that kept the key in memory (storage full) is gone after Stripe's.
    keepCheckoutIfNone(back);
    void (async () => {
      try {
        await api.POST(CHECKOUT_END, { body: { key: back } });
      } catch {
        // Not a key, or the site couldn't be reached: its key stays, for the next checkout.
      }
      // The key stays kept either way: 204 doesn't say whether Stripe ended the page
      // (cubic on #274). One still open is ended by the next checkout; an ended one's
      // key counts for nothing, and the next checkout or the thank-you page drops it.
      await queryClient.invalidateQueries({ queryKey: ["post", QUOTE] });
      const now = latestRef.current;
      if (!hereRef.current || now.params.get("back") !== back) return; // the buyer has moved on
      const next = new URLSearchParams(now.params);
      next.delete("back");
      now.setParams(next, { replace: true });
    })();
  }, [back, queryClient]);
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
 * again every few seconds; once it isn't, this browser stops keeping its key
 * as the last checkout.
 */
export function useOrderView(key: string) {
  const view = useApiQuery(
    "get",
    ORDER_VIEW,
    { params: { path: { key } } },
    {
      enabled: key !== "",
      refetchInterval: (query: { state: { data?: { status: string } | undefined } }) =>
        query.state.data?.status === "pending" ? PENDING_POLL_MS : false,
    },
  );
  const status = view.data?.status;
  useEffect(() => {
    if (status !== undefined && status !== "pending") forgetCheckout(key);
  }, [key, status]);
  return view;
}
