// chargebacks' typed client (decision 0042): its paths from modules/chargebacks/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components. And the pages' words:
// how each one stands, and the proof as text to copy.
import { createApiClient, type Tone } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type DisputeRow = components["schemas"]["DisputeRow"];
export type DisputeOpened = components["schemas"]["DisputeOpened"];
export type Telling = components["schemas"]["Telling"];

/** Runs all of it: the owner's, until they give it to a role. */
export const MANAGE = "chargebacks.dispute.manage";
export const PAGE = "/admin/chargebacks";

export const DISPUTES = "/api/chargebacks/admin/disputes";
export const DISPUTE = "/api/chargebacks/admin/disputes/{dispute_id}";
export const WORDS = "/api/chargebacks/admin/disputes/{dispute_id}/words";
export const STAGE = "/api/chargebacks/admin/disputes/{dispute_id}/stage";
export const REOPEN = "/api/chargebacks/admin/disputes/{dispute_id}/reopen";
export const TELLING = "/api/chargebacks/admin/telling";
export const CHECK = "/api/chargebacks/admin/check";

/** The server's `MAX_WORDS`: what the owner's words may be, the rest of Stripe's field being what happened. */
export const MAX_WORDS = 8_000;
/** Stripe's name for the field the owner's words share with what happened. */
export const STORY = "uncategorized_text";

type Stands = Pick<DisputeRow, "state" | "answerable">;

/** How one stands, as its pill says it. */
export function standing({ state, answerable }: Stands): { tone: Tone; label: string } {
  if (answerable) return state === "inquiry" ? { tone: "warning", label: "The bank is asking" } : { tone: "danger", label: "Waiting for your answer" };
  if (state === "won") return { tone: "success", label: "You won" };
  if (state === "lost") return { tone: "neutral", label: "The buyer got it back" };
  if (state === "over") return { tone: "neutral", label: "Closed, nothing taken" };
  return { tone: "info", label: "The bank is deciding" };
}

/** What it means for the money, under the bank's reason. */
export function moneyWords({ state, answerable }: Stands): string {
  if (state === "won") return "The bank decided for you. The money is yours, and Stripe gives back the fee for answering.";
  if (state === "lost") return "The bank gave the money to the buyer. That's its last word.";
  if (state === "over") return "The bank closed its question. No money was taken.";
  if (!answerable) return "Your answer is in, and the bank is deciding. That often takes two to three months.";
  return state === "inquiry"
    ? "No money has been taken yet. Answer it, or refund the sale, which ends it."
    : "The bank has taken the money back until it decides. Answering costs a fee, which Stripe gives back if you win.";
}

/** The proof as one text, the owner's words where Stripe has them: ahead of what happened. */
export function asText(parts: DisputeOpened["parts"], words: string): string {
  const said = words.trim();
  const story = parts.find((each) => each.key === STORY);
  const rest = parts.filter((each) => each.key !== STORY).map((each) => `${each.label}:\n${each.text}`);
  const last = [said, story?.text].filter(Boolean).join("\n\n");
  return [...rest, ...(last ? [`${story?.label ?? "What happened"}:\n${last}`] : [])].join("\n\n");
}

/** Who couldn't be asked, as a sentence starts: "Stripe" or a module's own name. */
export const failedName = (id: string): string => (id === "stripe" ? "Stripe" : `This site's ${id} module`);
