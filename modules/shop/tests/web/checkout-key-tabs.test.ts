/**
 * The last checkout's key and the browser's other tabs (`dev plans/contracts/shop-stock-hold.md`;
 * cubic on #274): a page whose key the storage refused keeps it in memory, and never
 * removes from storage a key another tab put there since. Its own file: a refused write
 * turns this module's key to memory for the rest of it, so each test refuses its own.
 */
import { afterEach, describe, expect, it, vi } from "vitest";

import { CHECKOUT_KEY, forgetCheckout, keepCheckout, keptCheckout } from "../../web/cart";

const FIRST = "Key1-abcdefghijklmnopqrstuvwxyz1";
const SECOND = "Key2-abcdefghijklmnopqrstuvwxyz2";
const THEIRS = "Key3-abcdefghijklmnopqrstuvwxyz3";

describe("the kept key, with other tabs", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("a refused write leaves another tab's key, written that instant, where it is", () => {
    window.localStorage.setItem(CHECKOUT_KEY, FIRST);
    const write = Storage.prototype.setItem.bind(window.localStorage);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      write(CHECKOUT_KEY, THEIRS); // another tab's checkout, just now
      throw new DOMException("The quota has been exceeded.", "QuotaExceededError");
    });
    keepCheckout(SECOND);
    expect(keptCheckout()).toBe(SECOND); // this page's, in its memory
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(THEIRS);
  });

  it("forgetting this page's key leaves another tab's newer one in storage", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("The quota has been exceeded.", "QuotaExceededError");
    });
    keepCheckout(FIRST); // in memory: the storage refused this page's key
    vi.restoreAllMocks();
    window.localStorage.setItem(CHECKOUT_KEY, THEIRS); // another tab's checkout since
    forgetCheckout(FIRST);
    expect(keptCheckout()).toBeNull();
    expect(window.localStorage.getItem(CHECKOUT_KEY)).toBe(THEIRS);
  });
});
