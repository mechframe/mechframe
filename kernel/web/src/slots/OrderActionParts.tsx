/**
 * `OrderActionParts` (decision 0089): where shop's Orders page offers what other
 * modules do for a paid order, the parts of `shop.order.actions` the person may
 * see, each given the order's id, number, status and the things its lines
 * deliver. downloads fills it with "Resend download links"; neither module
 * imports the other, so a site without downloads draws nothing here, and a part
 * that fails leaves the panel.
 */
import { Suspense, useCallback, useState } from "react";

import { lazyPart } from "../app/lazy";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { useSlot } from "./slots";
import type { OrderActionPartProps } from "./types";

export function OrderActionParts({ orderId, number, status, delivers }: OrderActionPartProps) {
  const entries = useSlot("shop.order.actions");
  // Bumped by Try again, so the parts are made again, as SlotOutlet's are.
  const [, setTries] = useState(0);
  const again = useCallback(() => {
    setTries((tries) => tries + 1);
  }, []);
  if (entries.length === 0) return null;
  return (
    <>
      {entries.map((entry) => {
        const Part = lazyPart(entry.lazy);
        return (
          <ErrorBoundary key={entry.key} where={`${entry.module}'s part of shop.order.actions`} onRetry={again}>
            <Suspense fallback={null}>
              <Part orderId={orderId} number={number} status={status} delivers={delivers} />
            </Suspense>
          </ErrorBoundary>
        );
      })}
    </>
  );
}
