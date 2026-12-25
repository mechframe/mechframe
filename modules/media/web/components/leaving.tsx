// The question Media asks before a file on its way is lost with the page (the
// owner, 2026-12-24), in featured's words for its Players page. The router asks
// one blocker, the last one drawn, so the page asks for every panel: each tells
// it what it holds (`useHold`), and one guard answers for them all.
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { Button, Dialog, UnsavedDialog, type UnsavedGuard } from "@/kernel";

/** What a panel would lose if it went: what's typed, with its save, and a file still going up. */
export type Held = { changed: boolean; sending: boolean; save: () => Promise<string | null> };

/** Tells the page what this panel holds while it holds anything; `onHold` is a state's setter, the same on every draw. */
export function useHold(onHold: (held: Held | null) => void, changed: boolean, sending: boolean, save: () => Promise<string | null>) {
  const saveNow = useRef(save);
  useLayoutEffect(() => {
    saveNow.current = save;
  });
  useEffect(() => {
    if (!changed && !sending) return;
    onHold({ changed, sending, save: () => saveNow.current() });
    return () => {
      onHold(null);
    };
  }, [onHold, changed, sending]);
}

type LeaveQuestionProps = {
  guard: UnsavedGuard;
  /** The files that leaving would stop. */
  sending: number;
  /** What has changes that aren't saved; blank for nothing. */
  what: string;
  several?: boolean;
};

/** The question a move away waits on: the files still going up first, as leaving stops them, then what isn't saved. */
export function LeaveQuestion({ guard, sending, what, several = false }: LeaveQuestionProps) {
  // Whether this question began with a file: one that's done meanwhile leaves nothing unsaved to ask about.
  const [aboutFiles, setAboutFiles] = useState(false);
  const files = guard.asking && (aboutFiles || sending > 0);
  if (files !== aboutFiles) setAboutFiles(files);
  // What was being saved keeps its name until the move goes on.
  const [named, setNamed] = useState({ what, several });
  if (what && what !== named.what) setNamed({ what, several });
  if (!files || (sending === 0 && what)) return <UnsavedDialog guard={guard} what={named.what} several={named.several} />;
  const one = sending === 1;
  return (
    <Dialog title={sending === 0 ? "Nothing is going up any more" : one ? "A file is still going up" : `${String(sending)} files are still going up`} onClose={guard.stay}>
      <p className="mf-dialog-lead">
        {sending === 0
          ? "Stay to see how it went, or leave now."
          : `If you leave now, ${one ? "it stops" : "they stop"}${what ? ", and the changes you haven't saved are lost" : ""}.`}
      </p>
      <div className="mf-dialog-actions">
        <Button variant="primary" onClick={guard.stay}>
          Stay
        </Button>
        <Button onClick={guard.leave}>{sending === 0 ? "Leave now" : "Leave anyway"}</Button>
      </div>
    </Dialog>
  );
}
