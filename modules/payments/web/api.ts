// payments' typed client (decision 0042): its paths from modules/payments/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery } = createApiClient<paths>();

export type PaymentsPage = components["schemas"]["PaymentsPage"];
export type Step = components["schemas"]["Step"];
export type StepKey = Step["key"];
export type NoticesChecked = components["schemas"]["NoticesChecked"];

/** Where the page's answer lives, for TanStack Query's key. */
export const PAGE = "/api/payments/admin/payments";
export const MANAGE = "payments.settings.manage";

/** The currencies Stripe settles in that the money settings offer, by code. */
export const CURRENCIES: Record<string, string> = {
  usd: "US dollars (USD)",
  cad: "Canadian dollars (CAD)",
  gbp: "Pounds sterling (GBP)",
  eur: "Euros (EUR)",
  aud: "Australian dollars (AUD)",
};

/** What a restricted key needs, as Stripe's dashboard names each permission. Making a
 * refund is a write to charges in Stripe, so the two are one line here (PY15). */
export const KEY_PERMISSIONS: readonly [string, string][] = [
  ["Checkout Sessions", "Write"],
  ["Charges and refunds", "Write"],
  ["PaymentIntents", "Read"],
  ["Shipping Rates", "Read"],
  ["Webhook Endpoints", "Read"],
];

type Words = { title: string; why: string };

/** Each step's words, from the board. */
const STEP_WORDS: Record<StepKey, Words> = {
  connect: {
    title: "Connect your Stripe account",
    why: "Stripe takes the payments; card details never touch this site.",
  },
  test_order: {
    title: "Check that test payments work",
    why: "Buy something in test mode, end to end, and see the order and the email arrive. Until the Marketplace opens, only you can check out.",
  },
  notices: {
    title: "Confirm the payment notices",
    why: "Stripe tells the site about each payment with a signed message. This checks they arrive and are genuine.",
  },
  details: {
    title: "Add your business details",
    why: "The name, address and policies that show on receipts and at checkout.",
  },
  open: {
    title: "Open the Marketplace",
    why: "Until then, the site says it's opening soon.",
  },
};

/** The order before opening with a live key, which charges a real card (the owner's words, 2026-12-27). */
const REAL_ORDER: Words = {
  title: "Check that real payments work",
  why: "Buy something with a real card, end to end, and see the order and the email arrive. Then refund it: Stripe keeps its processing fee. Until the Marketplace opens, only you can check out.",
};

/** A step's words, for the key in use: with a test key, or none yet, the order is a test. */
export function stepWords(key: StepKey, mode: PaymentsPage["mode"]): Words {
  return key === "test_order" && mode === "live" ? REAL_ORDER : STEP_WORDS[key];
}

/** "3 of 5 done". */
export function doneWords(steps: readonly Step[]): string {
  return `${String(steps.filter((step) => step.done).length)} of ${String(steps.length)} done`;
}
