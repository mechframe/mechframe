// The cart, kept in the browser (`dev plans/contracts/marketplace.md` §2 B and §6:
// no cart on the server or across devices). It holds variants and how many of
// each, never a price: the quote reads prices and stock from the site's rows
// each time. Its limits are the server's own: 1 to 10 of a variant, 25 lines.
// Every tab of the site shares it through localStorage; where storage is
// blocked or full, it lives in memory for the page's life.
import { useSyncExternalStore } from "react";

import type { CartLine } from "./api";

export const CART_KEY = "mf-shop-cart";
export const MAX_QUANTITY = 10;
export const MAX_LINES = 25;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EMPTY: readonly CartLine[] = Object.freeze([]);

/** A whole number from 1 to 10: a fraction is cut to its whole part. */
function clamp(quantity: number): number {
  return Math.min(MAX_QUANTITY, Math.max(1, Math.trunc(quantity)));
}

/** Lines read back from storage: anything malformed dropped, each quantity kept to 1 to 10, one line a variant, 25 at most. */
export function parseCart(raw: string | null): CartLine[] {
  if (!raw) return [];
  let found: unknown;
  try {
    found = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(found)) return [];
  const lines: CartLine[] = [];
  for (const each of found) {
    if (typeof each !== "object" || each === null) continue;
    const { variant_id: id, quantity } = each as Record<string, unknown>;
    if (typeof id !== "string" || !UUID.test(id)) continue;
    if (typeof quantity !== "number" || !Number.isInteger(quantity)) continue;
    if (lines.some((line) => line.variant_id === id)) continue;
    lines.push({ variant_id: id, quantity: clamp(quantity) });
    if (lines.length === MAX_LINES) break;
  }
  return lines;
}

/** `quantity` more of a variant: a new line goes last; past 10 it stays 10; a 26th line isn't added; a quantity that isn't a number adds nothing. */
export function added(lines: readonly CartLine[], variantId: string, quantity = 1): CartLine[] {
  if (!Number.isFinite(quantity)) return [...lines];
  const at = lines.findIndex((line) => line.variant_id === variantId);
  if (at === -1) {
    return lines.length >= MAX_LINES ? [...lines] : [...lines, { variant_id: variantId, quantity: clamp(quantity) }];
  }
  return lines.map((line, index) => (index === at ? { ...line, quantity: clamp(line.quantity + quantity) } : line));
}

/** A variant's line set to `quantity`'s whole part, kept to 1 to 10; under 1 takes the line out; not a number changes nothing. */
export function withQuantity(lines: readonly CartLine[], variantId: string, quantity: number): CartLine[] {
  if (!Number.isFinite(quantity)) return [...lines];
  const whole = Math.trunc(quantity);
  if (whole <= 0) return without(lines, variantId);
  return lines.map((line) => (line.variant_id === variantId ? { ...line, quantity: clamp(whole) } : line));
}

/** The cart without a variant's line. */
export function without(lines: readonly CartLine[], variantId: string): CartLine[] {
  return lines.filter((line) => line.variant_id !== variantId);
}

// --- the one store every tab shares -------------------------------------------------------------

const listeners = new Set<() => void>();
let cached: { raw: string | null; lines: readonly CartLine[] } = { raw: null, lines: EMPTY };
let inMemory = false;

function storage(): Storage | null {
  if (inMemory) return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function read(): readonly CartLine[] {
  const store = storage();
  if (!store) return cached.lines;
  const raw = store.getItem(CART_KEY);
  if (raw !== cached.raw) cached = { raw, lines: raw ? parseCart(raw) : EMPTY };
  return cached.lines;
}

function write(lines: readonly CartLine[]): void {
  const raw = lines.length ? JSON.stringify(lines) : null;
  const store = storage();
  try {
    if (raw === null) store?.removeItem(CART_KEY);
    else store?.setItem(CART_KEY, raw);
  } catch {
    inMemory = true; // full or blocked: the page keeps it from now on
  }
  cached = { raw, lines: lines.length ? lines : EMPTY };
  for (const listener of listeners) listener();
}

function changedElsewhere(event: StorageEvent): void {
  if (event.key !== CART_KEY && event.key !== null) return;
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  if (listeners.size === 0 && typeof window !== "undefined") window.addEventListener("storage", changedElsewhere);
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0 && typeof window !== "undefined") window.removeEventListener("storage", changedElsewhere);
  };
}

export interface Cart {
  /** The lines, in the order they were added. */
  lines: readonly CartLine[];
  /** How many things, every line's quantity added. */
  count: number;
  add: (variantId: string, quantity?: number) => void;
  setQuantity: (variantId: string, quantity: number) => void;
  remove: (variantId: string) => void;
  clear: () => void;
}

const actions = {
  add: (variantId: string, quantity = 1) => {
    write(added(read(), variantId, quantity));
  },
  setQuantity: (variantId: string, quantity: number) => {
    write(withQuantity(read(), variantId, quantity));
  },
  remove: (variantId: string) => {
    write(without(read(), variantId));
  },
  clear: () => {
    write(EMPTY);
  },
};

// --- this browser's last checkout (`dev plans/contracts/shop-stock-hold.md`) ---------------------

/** The key of this browser's last checkout, kept until the buyer is back: the quote counts
 * what it holds as theirs, and the next checkout ends it first (`replaces`). */
export const CHECKOUT_KEY = "mf-shop-checkout";
const ORDER_KEY = /^[A-Za-z0-9_-]{16,64}$/;
let keptInMemory: string | null = null;
// The key's own fallback, apart from the cart's: a cart the storage refuses
// doesn't hide a key kept there, nor a refused key the cart (CodeRabbit and cubic on #274).
let keyInMemory = false;

function keyStorage(): Storage | null {
  if (keyInMemory) return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** The kept key, or null for none (or one that isn't a key). */
export function keptCheckout(): string | null {
  const store = keyStorage();
  let found = keptInMemory;
  if (store) {
    try {
      found = store.getItem(CHECKOUT_KEY);
    } catch {
      found = keptInMemory;
    }
  }
  return found !== null && ORDER_KEY.test(found) ? found : null;
}

/** The checkout just started, kept in place of the last. */
export function keepCheckout(key: string): void {
  const before = keptCheckout();
  keptInMemory = key;
  try {
    keyStorage()?.setItem(CHECKOUT_KEY, key);
  } catch {
    keyInMemory = true; // full or blocked: the page keeps it from now on
    removeIfStill(before); // not the one before it, next visit
  }
}

/** The stored key removed while it's still `key`: another tab's since stays (cubic on #274).
 * Best effort, as `keepCheckoutIfNone`: storage has no lock across tabs, so a key another
 * tab writes between the read and the removal can go. Its hold then lapses on its own,
 * within half an hour, and the next checkout from that tab is refused only until then. */
function removeIfStill(key: string | null): void {
  if (key === null) return;
  try {
    if (window.localStorage.getItem(CHECKOUT_KEY) === key) window.localStorage.removeItem(CHECKOUT_KEY);
  } catch {
    // blocked: nothing kept there
  }
}

/** `key` kept when this browser keeps none (the page that kept it is gone). Best effort across
 * tabs: storage has no lock, so another tab's key written this instant can be replaced. */
export function keepCheckoutIfNone(key: string): void {
  if (keptCheckout() === null && ORDER_KEY.test(key)) keepCheckout(key);
}

/** The kept key forgotten; given `key`, only while it's that one. */
export function forgetCheckout(key?: string): void {
  const kept = keptCheckout();
  if (key !== undefined && kept !== key) return;
  keptInMemory = null;
  removeIfStill(kept);
}

/** The cart in this browser, the same in every tab, with what changes it. */
export function useCart(): Cart {
  const lines = useSyncExternalStore(subscribe, read, () => EMPTY);
  return { lines, count: lines.reduce((sum, line) => sum + line.quantity, 0), ...actions };
}
