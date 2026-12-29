// Why nothing sells (0.1.1): each thing in the way, what it means and the page
// that fixes it, for someone who may open that page. The server only logs these,
// so without them a beat just says it can't be bought.
import { and, Attention, useSession, type AttentionProps } from "@/kernel";

import { AGREEMENTS_PAGE, MANAGE_TIERS, PAYMENTS_MANAGE, PAYMENTS_PAGE, TIERS_PAGE, agreementName, type Store } from "../admin";

type Note = Pick<AttentionProps, "what" | "why" | "action"> & { key: string };

export function notesFor(store: Store, may: { tiers: boolean; payments: boolean }): Note[] {
  const found: Note[] = [];
  const toTiers = may.tiers ? { action: { label: "Go to License types", to: TIERS_PAGE } } : {};
  const toAgreements = may.tiers ? { action: { label: "Go to Agreements", to: AGREEMENTS_PAGE } } : {};
  const toPayments = may.payments ? { action: { label: "Go to Payments", to: PAYMENTS_PAGE } } : {};
  if (store.tiers.length === 0) {
    found.push({ key: "tiers", what: "There's no license on offer", why: "A beat sells under a license: its price, its files and its agreement.", ...toTiers });
  }
  if (store.unfinished.length > 0) {
    const one = store.unfinished.length === 1;
    const names = and(store.unfinished.map(agreementName));
    found.push({
      key: "agreements",
      what: one ? `The ${names} agreement isn't in use yet` : `The ${names} agreements aren't in use yet`,
      why: `No license that uses ${one ? "it" : "them"} can be sold until a lawyer's words are in and ${one ? "it's" : "they're"} put in use.`,
      ...toAgreements,
    });
  }
  if (store.seller === "") {
    found.push({ key: "seller", what: "The seller has no name", why: "Every agreement names who's selling, so no beat can be sold until it's written on Payments.", ...toPayments });
  } else if (store.unprintable !== "") {
    found.push({
      key: "seller",
      what: `Agreements can't print ${store.unprintable}`,
      why: "It's in the seller's name on Payments. No beat can be sold until the name is written without it.",
      ...toPayments,
    });
  }
  if (!store.connected) {
    found.push({ key: "payments", what: "Stripe isn't connected", why: "Beats are paid for on Stripe's page. Connect it on Payments.", ...toPayments });
  } else if (!store.open) {
    found.push({ key: "payments", what: "The Marketplace isn't open", why: "Nobody can buy a beat until it's opened on Payments.", ...toPayments });
  }
  return found;
}

export function StoreNotes({ store }: { store: Store | undefined }) {
  const session = useSession();
  if (!store) return null;
  const may = (permission: string) => session.status === "signed-in" && session.can(permission);
  const notes = notesFor(store, { tiers: may(MANAGE_TIERS), payments: may(PAYMENTS_MANAGE) });
  if (notes.length === 0) return null;
  return (
    <div className="mf-licensing-notes">
      {notes.map(({ key, ...note }) => (
        <Attention key={key} tone="warning" {...note} />
      ))}
    </div>
  );
}
