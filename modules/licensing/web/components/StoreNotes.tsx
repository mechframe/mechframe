// Why nothing sells (0.1.1), in one note: a line for each thing in the way, and the
// page that fixes it for someone who may open that page. The server only logs these,
// so without them a beat just says it can't be bought. One note, not one each: on a
// phone three of them filled the screen before the first beat.
import { Link } from "react-router";

import { and, Attention, useSession } from "@/kernel";

import { AGREEMENTS_PAGE, MANAGE_TIERS, PAYMENTS_MANAGE, PAYMENTS_PAGE, TIERS_PAGE, agreementName, type Store } from "../admin";

type Reason = { key: string; words: string; action?: { label: string; to: string } };

export function reasonsFor(store: Store, may: { tiers: boolean; payments: boolean }): Reason[] {
  const found: Reason[] = [];
  const toTiers = may.tiers ? { action: { label: "Go to License types", to: TIERS_PAGE } } : {};
  const toAgreements = may.tiers ? { action: { label: "Go to Agreements", to: AGREEMENTS_PAGE } } : {};
  const toPayments = may.payments ? { action: { label: "Go to Payments", to: PAYMENTS_PAGE } } : {};
  if (store.tiers.length === 0) {
    found.push({ key: "tiers", words: "There's no license on offer.", ...toTiers });
  }
  if (store.unfinished.length > 0) {
    const names = and(store.unfinished.map(agreementName));
    const words =
      store.unfinished.length === 1
        ? `The ${names} agreement isn't in use yet: it needs a lawyer's words first.`
        : `The ${names} agreements aren't in use yet: they need a lawyer's words first.`;
    found.push({ key: "agreements", words, ...toAgreements });
  }
  if (store.seller === "") {
    found.push({ key: "seller", words: "The seller has no name, and every agreement prints it.", ...toPayments });
  } else if (store.unprintable !== "") {
    found.push({ key: "seller", words: `Agreements can't print ${store.unprintable}, which is in the seller's name.`, ...toPayments });
  }
  if (!store.connected) {
    found.push({ key: "payments", words: "Stripe isn't connected, so nobody can pay.", ...toPayments });
  } else if (!store.open) {
    found.push({ key: "payments", words: "The Marketplace isn't open.", ...toPayments });
  }
  return found;
}

/** An agreement holds back the licenses that use it; anything else holds back every beat. */
export function titleFor(reasons: readonly Reason[]): string {
  return reasons.every((each) => each.key === "agreements") ? "Some licenses can't be sold yet" : "No beat can be sold yet";
}

export function StoreNotes({ store }: { store: Store | undefined }) {
  const session = useSession();
  if (!store) return null;
  const may = (permission: string) => session.status === "signed-in" && session.can(permission);
  const reasons = reasonsFor(store, { tiers: may(MANAGE_TIERS), payments: may(PAYMENTS_MANAGE) });
  if (reasons.length === 0) return null;
  return (
    <Attention
      tone="warning"
      what={titleFor(reasons)}
      why={
        // The note's words are spans, which hold no `ul`.
        <span role="list" className="mf-licensing-reasons">
          {reasons.map((each) => (
            <span role="listitem" key={each.key}>
              {each.words}
              {each.action ? (
                <>
                  {" "}
                  <Link to={each.action.to}>{each.action.label}</Link>
                </>
              ) : null}
            </span>
          ))}
        </span>
      }
    />
  );
}
