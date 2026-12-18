/**
 * The last checkout's key is kept apart from the cart's storage
 * (`dev plans/contracts/shop-stock-hold.md`; CodeRabbit on #274): a cart the
 * browser's storage refuses moves to the page's memory, and the key the
 * browser kept before still reaches the quote as `replaces`. Its own file: a
 * refused write turns this module's cart to memory for the rest of the file.
 */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "@/kernel/testing";

import { CHECKOUT_KEY } from "../../web/cart";
import { useCart, useQuote } from "../../web/public";

const A = "11111111-1111-4111-8111-111111111111";
const KEPT = "Key1-abcdefghijklmnopqrstuvwxyz1";

function CartAndQuote() {
  const cart = useCart();
  const quote = useQuote(cart.lines);
  return (
    <div>
      <button type="button" onClick={() => { cart.add(A); }}>
        Add
      </button>
      <p>{`${String(cart.count)} in the cart`}</p>
      <p>{quote.data ? "Quoted" : "No quote"}</p>
    </div>
  );
}

describe("the last checkout's key, when the cart can't be stored", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("is still read from storage once the cart has moved to the page's memory", async () => {
    window.localStorage.setItem(CHECKOUT_KEY, KEPT); // kept before the trip to Stripe
    const bodies: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        bodies.push(await request.json());
        return Response.json({ lines: [], currency: "usd", subtotal: 0, ships: false, countries: [], ask_country: false, rates: [], ready: true });
      }),
    );
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("The quota has been exceeded.", "QuotaExceededError");
    });
    const user = userEvent.setup();
    renderWithKernel(<CartAndQuote />);
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByText("1 in the cart")).toBeInTheDocument();
    expect(await screen.findByText("Quoted")).toBeInTheDocument();
    await waitFor(() => {
      expect(bodies).toEqual([{ lines: [{ variant_id: A, quantity: 1 }], country: null, replaces: KEPT }]);
    });
  });
});
