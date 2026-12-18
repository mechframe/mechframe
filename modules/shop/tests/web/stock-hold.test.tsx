/**
 * A buyer who backs out gets their stock back (`dev plans/contracts/shop-stock-hold.md`,
 * VM Website's SP13), the browser's side: checkout keeps the order's key, the
 * next quote and checkout send it as `replaces`, Stripe's Back link
 * (`?back=<key>`) ends that checkout and leaves the address, and the
 * thank-you page forgets the key once its order isn't pending.
 */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "@/kernel/testing";

import { CHECKOUT_KEY } from "../../web/cart";
import { useBackFromCheckout, useCheckout, useOrderView, useQuote } from "../../web/public";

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

function BackProbe() {
  useBackFromCheckout();
  const { search } = useLocation();
  return <p>{`At ${search || "nothing"}`}</p>;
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

  it("is ended by Stripe's Back link, which then leaves the address", async () => {
    window.localStorage.setItem(CHECKOUT_KEY, FIRST);
    const asked: Asked[] = [];
    vi.stubGlobal("fetch", site([], asked));
    renderWithKernel(<BackProbe />, { path: `/marketplace/cart?back=${FIRST}&from=stripe` });
    expect(await screen.findByText("At ?from=stripe")).toBeInTheDocument();
    expect(asked).toEqual([{ route: "POST /api/shop/checkout/end", body: { key: FIRST } }]);
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBeNull();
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
});
