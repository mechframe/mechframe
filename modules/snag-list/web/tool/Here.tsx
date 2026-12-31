// The page's open ones in the panel: each with its number, as its pin has it, and what comes next.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type RefObject } from "react";

import { ApiProblem, Button, Pill, failureWords, useToast } from "@/kernel";

import { change, narrower, readAgain, screenWords, thingWords, type SnagView, type State } from "../api";
import { leftAlone } from "../focus";

const SAID: Record<State, string> = {
  fix: "It's to fix again.",
  check: "Marked fixed. Look at it here, then say if it's good.",
  done: "Done, and off this page.",
};

export function Here({
  items,
  spots,
  shown,
  panel,
  onShow,
  onGone,
}: {
  items: readonly SnagView[];
  spots: ReadonlyMap<string, Element>;
  shown: string | null;
  panel: RefObject<HTMLElement | null>;
  onShow: (id: string) => void;
  /** One went off this page, and the focus with it. */
  onGone: () => void;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);

  const move = async (one: SnagView, state: State) => {
    const mayMove = leftAlone();
    setBusy(one.id);
    try {
      await change(one, { state });
      await readAgain(queryClient);
      toast({ tone: "success", text: SAID[state] });
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
      if (error instanceof ApiProblem) await readAgain(queryClient); // someone else got there first
    } finally {
      setBusy(null);
    }
    if (!mayMove()) return;
    const row = panel.current?.querySelector<HTMLElement>(`[data-snag="${one.id}"]`);
    if (row) row.focus({ preventScroll: true });
    else onGone();
  };
  return (
    <ol className="mf-snag-list" aria-label="On this page">
      {items.map((each, at) => (
        <li key={each.id} className="mf-snag-item" data-shown={shown === each.id || undefined}>
          <button
            type="button"
            data-snag={each.id}
            className="mf-snag-show"
            aria-current={shown === each.id || undefined}
            onClick={() => {
              onShow(each.id);
            }}
          >
            <span className="mf-snag-number" data-state={each.state}>
              {at + 1}
            </span>
            <span className="mf-snag-words">{each.words}</span>
          </button>
          <p className="mf-snag-quiet">
            {thingWords(each)}
            {each.selector !== null && !spots.has(each.id) ? ". The spot isn't here now." : ""}
          </p>
          {narrower(each, window.innerWidth) ? <p className="mf-snag-quiet">{`Seen on a narrower screen: ${screenWords(each)}`}</p> : null}
          <div className="mf-snag-actions">
            {each.state === "fix" ? (
              <Button size="small" disabled={busy !== null} aria-label={`Mark fixed: ${each.words}`} onClick={() => void move(each, "check")}>
                Mark fixed
              </Button>
            ) : (
              <>
                <Pill tone="info">Fixed, to check</Pill>
                <Button size="small" variant="primary" disabled={busy !== null} aria-label={`It's good: ${each.words}`} onClick={() => void move(each, "done")}>
                  It&apos;s good
                </Button>
                <Button size="small" disabled={busy !== null} aria-label={`Still wrong: ${each.words}`} onClick={() => void move(each, "fix")}>
                  Still wrong
                </Button>
              </>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}
