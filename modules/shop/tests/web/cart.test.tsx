/**
 * shop's cart (`dev plans/contracts/marketplace.md` §2 B and §7: "Vitest for
 * the cart"): kept in the browser, the same in every tab, never a price; its
 * limits are the server's (1 to 10 of a variant, 25 lines). And the quote it
 * asks for: today's prices from the site, not asked for an empty cart.
 */
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "@/kernel/testing";

import { money, productPath } from "../../web/api";
import { CART_KEY, MAX_LINES, added, parseCart, useCart, withQuantity, without } from "../../web/cart";
import { useQuote } from "../../web/reads";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";

function variant(n: number): string {
  return `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
}

describe("the cart's lines", () => {
  it("reads back only well-formed lines, one a variant, each 1 to 10", () => {
    const raw = JSON.stringify([
      { variant_id: A, quantity: 3 },
      { variant_id: A, quantity: 5 },
      { variant_id: B, quantity: 40 },
      { variant_id: "not-a-variant", quantity: 1 },
      { variant_id: variant(3), quantity: 1.5 },
      { variant_id: variant(4), quantity: -2 },
      null,
      "x",
    ]);
    expect(parseCart(raw)).toEqual([
      { variant_id: A, quantity: 3 },
      { variant_id: B, quantity: 10 },
      { variant_id: variant(4), quantity: 1 },
    ]);
    expect(parseCart("{not json")).toEqual([]);
    expect(parseCart(JSON.stringify({ variant_id: A, quantity: 1 }))).toEqual([]);
    expect(parseCart(null)).toEqual([]);
  });

  it("keeps 25 lines at most, from storage and when adding", () => {
    const many = Array.from({ length: 30 }, (_, n) => ({ variant_id: variant(n + 1), quantity: 1 }));
    expect(parseCart(JSON.stringify(many))).toHaveLength(MAX_LINES);
    const full = many.slice(0, MAX_LINES);
    expect(added(full, A)).toEqual(full);
    expect(added(full, variant(1))[0]).toEqual({ variant_id: variant(1), quantity: 2 });
  });

  it("adds a new variant last and more of one where it is, never past 10", () => {
    const one = added([], A);
    expect(one).toEqual([{ variant_id: A, quantity: 1 }]);
    const two = added(one, B, 2);
    expect(two).toEqual([
      { variant_id: A, quantity: 1 },
      { variant_id: B, quantity: 2 },
    ]);
    expect(added(two, A, 4)).toEqual([
      { variant_id: A, quantity: 5 },
      { variant_id: B, quantity: 2 },
    ]);
    expect(added(two, B, 30)[1]).toEqual({ variant_id: B, quantity: 10 });
  });

  it("sets a quantity, kept to 1 to 10, and 0 takes the line out", () => {
    const lines = [
      { variant_id: A, quantity: 1 },
      { variant_id: B, quantity: 2 },
    ];
    expect(withQuantity(lines, A, 7)[0]?.quantity).toBe(7);
    expect(withQuantity(lines, A, 12)[0]?.quantity).toBe(10);
    expect(withQuantity(lines, A, 0)).toEqual([{ variant_id: B, quantity: 2 }]);
    expect(without(lines, B)).toEqual([{ variant_id: A, quantity: 1 }]);
  });
});

describe("a quantity that isn't a whole number", () => {
  it("is cut to a whole one, and one that isn't a number changes nothing (CodeRabbit on #219)", () => {
    const lines = [{ variant_id: A, quantity: 2 }];
    expect(added([], A, 1.5)).toEqual([{ variant_id: A, quantity: 1 }]);
    expect(added(lines, A, 2.9)).toEqual([{ variant_id: A, quantity: 4 }]);
    expect(added(lines, A, Number.NaN)).toEqual(lines);
    expect(added([], B, Number.POSITIVE_INFINITY)).toEqual([]);
    expect(withQuantity(lines, A, 3.7)).toEqual([{ variant_id: A, quantity: 3 }]);
    expect(withQuantity(lines, A, Number.NaN)).toEqual(lines);
    expect(withQuantity(lines, A, 0.4)).toEqual([]);
  });
});

describe("money and addresses", () => {
  it("shows minor units in the order's currency, and a product's page under the shop's path", () => {
    expect(money(2500, "usd", "en-US")).toBe("$25.00");
    expect(money(90500, "gbp", "en-GB")).toBe("£905.00");
    expect(productPath("first-pressing")).toBe("/shop/product/first-pressing");
    expect(productPath("first-pressing", "/marketplace")).toBe("/marketplace/product/first-pressing");
  });

  it("writes a price in US format whatever the reader's browser writes numbers in (the owner, 2026-12-19)", () => {
    // A British browser: a formatter given no locale writes "US$25.00" there.
    const Real = Intl.NumberFormat;
    const british = vi.spyOn(Intl, "NumberFormat").mockImplementation(function (locale?: Intl.LocalesArgument, options?: Intl.NumberFormatOptions) {
      return new Real(locale ?? "en-GB", options);
    });
    try {
      expect(new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" }).format(25)).toBe("US$25.00");
      expect(money(2500, "usd")).toBe("$25.00");
      expect(money(123456, "usd")).toBe("$1,234.56");
      expect(money(90500, "gbp")).toBe("£905.00");
    } finally {
      british.mockRestore();
    }
  });
});

function CartProbe() {
  const cart = useCart();
  return (
    <div>
      <p>{`${String(cart.count)} in the cart`}</p>
      <button type="button" onClick={() => { cart.add(A); }}>
        Add A
      </button>
      <button type="button" onClick={() => { cart.setQuantity(A, 4); }}>
        Four of A
      </button>
      <button type="button" onClick={() => { cart.remove(A); }}>
        Remove A
      </button>
      <button type="button" onClick={() => { cart.clear(); }}>
        Empty it
      </button>
    </div>
  );
}

describe("useCart", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });
  afterEach(() => {
    window.localStorage.clear();
  });

  it("keeps its lines in this browser's storage, and empties it", async () => {
    const user = userEvent.setup();
    renderWithKernel(<CartProbe />);
    expect(screen.getByText("0 in the cart")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add A" }));
    await user.click(screen.getByRole("button", { name: "Add A" }));
    expect(screen.getByText("2 in the cart")).toBeInTheDocument();
    expect(JSON.parse(window.localStorage.getItem(CART_KEY) ?? "[]")).toEqual([{ variant_id: A, quantity: 2 }]);
    await user.click(screen.getByRole("button", { name: "Four of A" }));
    expect(screen.getByText("4 in the cart")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove A" }));
    expect(screen.getByText("0 in the cart")).toBeInTheDocument();
    expect(window.localStorage.getItem(CART_KEY)).toBeNull();
  });

  it("reads what's already there, and follows another tab's change", () => {
    window.localStorage.setItem(CART_KEY, JSON.stringify([{ variant_id: B, quantity: 3 }]));
    renderWithKernel(<CartProbe />);
    expect(screen.getByText("3 in the cart")).toBeInTheDocument();
    act(() => {
      window.localStorage.setItem(CART_KEY, JSON.stringify([{ variant_id: B, quantity: 5 }]));
      window.dispatchEvent(new StorageEvent("storage", { key: CART_KEY }));
    });
    expect(screen.getByText("5 in the cart")).toBeInTheDocument();
  });

  it("two parts of one page see the same cart", async () => {
    const user = userEvent.setup();
    renderWithKernel(
      <>
        <CartProbe />
        <CartProbe />
      </>,
    );
    await user.click(screen.getAllByRole("button", { name: "Add A" })[0] as HTMLElement);
    expect(screen.getAllByText("1 in the cart")).toHaveLength(2);
  });
});

function QuoteProbe() {
  const [lines, setLines] = useState<{ variant_id: string; quantity: number }[]>([]);
  const quote = useQuote(lines, "US");
  const said = !lines.length ? "Nothing to quote" : quote.data ? `Subtotal ${money(quote.data.subtotal, quote.data.currency, "en-US")}` : "Asking";
  return (
    <div>
      <p>{said}</p>
      <button type="button" onClick={() => { setLines([{ variant_id: A, quantity: 2 }]); }}>
        Two of A
      </button>
    </div>
  );
}

describe("useQuote", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("asks the site for today's prices with the cart's lines, and not for an empty cart", async () => {
    const sent: unknown[] = [];
    const fetch = vi.fn(async (request: Request) => {
      sent.push(await request.json());
      expect(`${request.method} ${new URL(request.url).pathname}`).toBe("POST /api/shop/quote");
      return Response.json({
        lines: [],
        currency: "usd",
        subtotal: 5000,
        ships: true,
        countries: ["US"],
        ask_country: false,
        rates: [],
        ready: true,
      });
    });
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    renderWithKernel(<QuoteProbe />);
    expect(screen.getByText("Nothing to quote")).toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Two of A" }));
    expect(await screen.findByText("Subtotal $50.00")).toBeInTheDocument();
    await waitFor(() => {
      expect(sent).toEqual([{ lines: [{ variant_id: A, quantity: 2 }], country: "US" }]);
    });
  });
});
