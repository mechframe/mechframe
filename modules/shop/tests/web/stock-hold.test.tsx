/**
 * A buyer who backs out gets their stock back (`dev plans/contracts/shop-stock-hold.md`,
 * VM Website's SP13), the browser's side: checkout keeps the order's key, the
 * next quote and checkout send it as `replaces`, Stripe's Back link
 * (`?back=<key>`) ends that checkout and leaves the address, and the
 * thank-you page forgets the key once its order isn't pending.
 */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { useLocation, useSearchParams } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "@/kernel/testing";

import { CART_KEY, CHECKOUT_KEY } from "../../web/cart";
import { useBackFromCheckout, useCart, useCheckout, useOrderView, useQuote } from "../../web/public";

const A = "11111111-1111-4111-8111-111111111111";
const FIRST = "Key1-abcdefghijklmnopqrstuvwxyz1";
const SECOND = "Key2-abcdefghijklmnopqrstuvwxyz2";

type Asked = { route: string; body: unknown };

/** A site that answers checkout with each key in turn, the quote, the end and the order's view. */
function site(keys: string[], asked: Asked[], status = "paid") {
  return vi.fn(async (request: Request) => {
    const route = `${request.method} ${new URL(request.url).pathname}`;
    const body: unknown = request.method === "POST" ? await request.json() : null;
    asked.push({ route, body });
    if (route === "POST /api/shop/checkout") return Response.json({ url: "#stripe", key: keys.shift() }, { status: 201 });
    if (route === "POST /api/shop/checkout/end") return new Response(null, { status: 204 });
    if (route.startsWith("GET /api/shop/orders/view/")) return Response.json({ status });
    return Response.json({ lines: [], currency: "usd", subtotal: 0, ships: false, countries: [], ask_country: false, rates: [], ready: true });
  });
}

function CheckoutProbe() {
  const checkout = useCheckout();
  const quote = useQuote([{ variant_id: A, quantity: 1 }]);
  return (
    <div>
      <p>{quote.data ? "Quoted" : "Asking"}</p>
      <button type="button" onClick={() => { checkout.mutate({ body: { lines: [{ variant_id: A, quantity: 1 }] } }); }}>
        Check out
      </button>
      <p>{checkout.isSuccess ? "Sent to Stripe" : "Not yet"}</p>
    </div>
  );
}

function CartCount() {
  const cart = useCart();
  return <p>{`${String(cart.count)} in the cart`}</p>;
}

function BackProbe() {
  useBackFromCheckout();
  const { search } = useLocation();
  return <p>{`At ${search || "nothing"}`}</p>;
}

function BackAndMoveProbe() {
  useBackFromCheckout();
  const [, setParams] = useSearchParams();
  const { search } = useLocation();
  return (
    <div>
      <p>{`At ${search || "nothing"}`}</p>
      <button type="button" onClick={() => { setParams({ back: FIRST, from: "cart" }); }}>
        Show the cart's own
      </button>
    </div>
  );
}

/** The cart's Back hook drawn, then gone (the buyer leaves the cart) while its end is out. */
function LeavingProbe() {
  const [cart, setCart] = useState(true);
  const { search } = useLocation();
  return (
    <div>
      <p>{`Now ${search || "nothing"}`}</p>
      {cart ? <BackAndMoveProbe /> : null}
      <button type="button" onClick={() => { setCart(false); }}>
        Leave the cart
      </button>
    </div>
  );
}

function ThanksProbe({ orderKey }: { orderKey: string }) {
  const view = useOrderView(orderKey);
  return <p>{view.data ? `Order ${view.data.status}` : "Reading"}</p>;
}

describe("the last checkout, kept in this browser", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });

  it("is kept on checkout and sent as `replaces` with the next checkout and quote", async () => {
    const asked: Asked[] = [];
    vi.stubGlobal("fetch", site([FIRST, SECOND], asked));
    const user = userEvent.setup();
    renderWithKernel(<CheckoutProbe />);
    expect(await screen.findByText("Quoted")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Check out" }));
    await waitFor(() => {
      expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(FIRST);
    });
    await user.click(screen.getByRole("button", { name: "Check out" }));
    await waitFor(() => {
      expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(SECOND);
    });
    const checkouts = asked.filter((each) => each.route === "POST /api/shop/checkout").map((each) => each.body);
    expect(checkouts).toEqual([
      { lines: [{ variant_id: A, quantity: 1 }] },
      { lines: [{ variant_id: A, quantity: 1 }], replaces: FIRST },
    ]);
    // Drawn again once the checkout's started, the quote asks with the key kept.
    await waitFor(() => {
      const quotes = asked.filter((each) => each.route === "POST /api/shop/quote").map((each) => each.body);
      expect(quotes.at(-1)).toEqual({ lines: [{ variant_id: A, quantity: 1 }], country: null, replaces: SECOND });
    });
  });

  it("is ended by Stripe's Back link, which then leaves the address and keeps the key", async () => {
    // 204 says nothing of whether Stripe ended it (cubic on #274): the key stays, so a
    // checkout still open is ended by the next one; an ended one's key counts for nothing.
    window.localStorage.setItem(CHECKOUT_KEY, FIRST);
    const asked: Asked[] = [];
    vi.stubGlobal("fetch", site([], asked));
    renderWithKernel(<BackProbe />, { path: `/marketplace/cart?back=${FIRST}&from=stripe` });
    expect(await screen.findByText("At ?from=stripe")).toBeInTheDocument();
    expect(asked).toEqual([{ route: "POST /api/shop/checkout/end", body: { key: FIRST } }]);
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(FIRST);
  });

  it("asks nothing on a cart page that wasn't come back to from Stripe", async () => {
    window.localStorage.setItem(CHECKOUT_KEY, FIRST);
    const asked: Asked[] = [];
    vi.stubGlobal("fetch", site([], asked));
    renderWithKernel(<BackProbe />, { path: "/marketplace/cart" });
    expect(await screen.findByText("At nothing")).toBeInTheDocument();
    expect(asked).toEqual([]);
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(FIRST);
  });

  it("is forgotten by the thank-you page once its order isn't pending, and only its own", async () => {
    window.localStorage.setItem(CHECKOUT_KEY, FIRST);
    vi.stubGlobal("fetch", site([], []));
    renderWithKernel(<ThanksProbe orderKey={SECOND} />);
    expect(await screen.findByText("Order paid")).toBeInTheDocument();
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(FIRST);

    window.localStorage.setItem(CHECKOUT_KEY, SECOND);
    renderWithKernel(<ThanksProbe orderKey={SECOND} />);
    await waitFor(() => {
      expect(window.localStorage.getItem(CHECKOUT_KEY)).toBeNull();
    });
  });

  it("is kept when the site can't be reached to end it, so the next checkout ends it (cubic on #274)", async () => {
    window.localStorage.setItem(CHECKOUT_KEY, FIRST);
    const tried: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => {
        tried.push(`${request.method} ${new URL(request.url).pathname}`);
        return Promise.reject(new TypeError("Failed to fetch"));
      }),
    );
    renderWithKernel(<BackProbe />, { path: `/marketplace/cart?back=${FIRST}` });
    expect(await screen.findByText("At nothing")).toBeInTheDocument();
    expect(tried).toEqual(["POST /api/shop/checkout/end"]);
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(FIRST);
  });

  it("keeps the key from Stripe's Back link when this browser kept none, never over a newer one (CodeRabbit on #274)", async () => {
    // The page that kept the key in memory (storage full) is gone after the trip to Stripe.
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    renderWithKernel(<BackProbe />, { path: `/marketplace/cart?back=${FIRST}` });
    expect(await screen.findByText("At nothing")).toBeInTheDocument();
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(FIRST);

    window.localStorage.setItem(CHECKOUT_KEY, SECOND); // a newer checkout, from another tab
    renderWithKernel(<BackProbe />, { path: `/marketplace/cart?back=${FIRST}&again=1` });
    expect(await screen.findByText("At ?again=1")).toBeInTheDocument();
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(SECOND);
  });

  it("leaves the address as it is when the end comes back, not as it was when it was sent (CodeRabbit on #274)", async () => {
    let answer = (): void => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            answer = () => { resolve(new Response(null, { status: 204 })); };
          }),
      ),
    );
    const user = userEvent.setup();
    renderWithKernel(<BackAndMoveProbe />, { path: `/marketplace/cart?back=${FIRST}&from=stripe` });
    expect(await screen.findByText(`At ?back=${FIRST}&from=stripe`)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show the cart's own" }));
    expect(await screen.findByText(`At ?back=${FIRST}&from=cart`)).toBeInTheDocument();
    answer();
    expect(await screen.findByText("At ?from=cart")).toBeInTheDocument();
  });

  it("leaves the address be when the page has gone by the time the end comes back (CodeRabbit on #274)", async () => {
    let answer = (): void => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            answer = () => { resolve(new Response(null, { status: 204 })); };
          }),
      ),
    );
    const user = userEvent.setup();
    renderWithKernel(<LeavingProbe />, { path: `/marketplace/cart?back=${FIRST}&from=stripe` });
    await user.click(screen.getByRole("button", { name: "Show the cart's own" })); // drawn again
    expect(await screen.findByText(`Now ?back=${FIRST}&from=cart`)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Leave the cart" }));
    expect(screen.queryByRole("button", { name: "Show the cart's own" })).not.toBeInTheDocument();
    answer();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.getByText(`Now ?back=${FIRST}&from=cart`)).toBeInTheDocument();
  });

  // Last: a full storage turns this file's shop store to memory for the rest of it.
  it("is kept in memory when the browser's storage is full, the cart there kept too (cubic on #274)", async () => {
    // A cart no part of this page has read yet: a checkout started from a product's page.
    window.localStorage.setItem(CART_KEY, JSON.stringify([{ variant_id: A, quantity: 3 }]));
    const asked: Asked[] = [];
    vi.stubGlobal("fetch", site([SECOND, FIRST], asked));
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("The quota has been exceeded.", "QuotaExceededError");
    });
    const user = userEvent.setup();
    renderWithKernel(<CheckoutProbe />);
    await user.click(screen.getByRole("button", { name: "Check out" }));
    expect(await screen.findByText("Sent to Stripe")).toBeInTheDocument();
    full.mockRestore();
    renderWithKernel(<CartCount />);
    expect(screen.getByText("3 in the cart")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Check out" }));
    await waitFor(() => {
      const checkouts = asked.filter((each) => each.route === "POST /api/shop/checkout").map((each) => each.body);
      expect(checkouts.at(-1)).toEqual({ lines: [{ variant_id: A, quantity: 1 }], replaces: SECOND });
    });
  });
});
