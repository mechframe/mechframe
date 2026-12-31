// Whether Stripe tells this site about chargebacks: nothing while it does, and otherwise the
// notices to add in Stripe, in steps. The page asks Stripe itself as it opens, once a day at
// most while all is well.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { Attention, Button, Card, failureWords, useToast } from "@/kernel";

import { CHECK, TELLING, useApiMutation, useApiQuery, type Telling } from "../api";

const DAY_MS = 24 * 60 * 60 * 1000;

/** Whether to ask Stripe again now, with nobody asking for it. */
export function stale({ missing, asked_at: at }: Telling, now: number): boolean {
  return at === null || missing === null || missing.length > 0 || now - new Date(at).getTime() > DAY_MS;
}

export function StripeTells() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const read = useApiQuery("get", TELLING, {});
  const { mutate: ask, isPending: asking } = useApiMutation("post", CHECK, {
    onSuccess: (data) => {
      queryClient.setQueryData(["get", TELLING, {}], data);
    },
  });
  const asked = useRef(false);
  const now = read.data;

  // Once a visit, and quietly: what it answers is kept where `now` is read from.
  useEffect(() => {
    if (!now || asked.current) return;
    asked.current = true;
    if (stale(now, Date.now())) ask({});
  }, [now, ask]);

  function again() {
    ask(
      {},
      {
        onSuccess: ({ missing }) => {
          if (missing?.length === 0) toast({ tone: "success", text: "Stripe tells this site about chargebacks now." });
          else toast({ tone: "danger", text: missing === null ? "Stripe didn't say. Try again in a minute." : "Stripe still doesn't send them all." });
        },
        onError: (error) => {
          toast({ tone: "danger", text: failureWords(error) });
        },
      },
    );
  }

  if (!now || now.asked_at === null || now.missing?.length === 0) return null;
  if (now.missing === null) {
    return (
      <Attention
        tone="warning"
        what="This site can't see whether Stripe tells it about chargebacks"
        why="Stripe isn't connected, didn't answer, or its key can't read its webhook endpoints."
        action={{ label: "Open Payments", to: "/admin/payments" }}
      />
    );
  }
  return (
    <Card
      title="Stripe has to tell this site first"
      description="Until it does, nobody is told here when a bank takes a payment back, and what was bought stays open."
      actions={
        <Button disabled={asking} onClick={again}>
          {asking ? "Asking Stripe…" : "Check again"}
        </Button>
      }
    >
      <ol className="mf-chargebacks-steps">
        <li>In Stripe, open Developers, then Webhooks, and pick this site&rsquo;s endpoint.</li>
        <li>
          Add {now.missing.length === 1 ? "this event" : "these events"} to the ones it sends:
          <ul className="mf-chargebacks-events">
            {now.missing.map((each) => (
              <li key={each}>
                <code>{each}</code>
              </li>
            ))}
          </ul>
        </li>
        <li>Save it there, then check again here.</li>
      </ol>
    </Card>
  );
}
