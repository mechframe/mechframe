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
  // One that began with a file is about files until it's answered, whatever is done meanwhile.
  const [aboutFiles, setAboutFiles] = useState(false);
  const files = guard.asking && (aboutFiles || sending > 0);
  if (files !== aboutFiles) setAboutFiles(files);
  // What was being saved keeps its name until the move goes on.
  const [named, setNamed] = useState({ what, several });
  if (what && what !== named.what) setNamed({ what, several });
  if (!files) return <UnsavedDialog guard={guard} what={named.what} several={named.several} />;
  return <StillGoing sending={sending} changed={what !== ""} act="leave" go="Leave anyway" onStay={guard.stay} onGo={guard.leave} />;
}

/**
 * Words that may change while the question is open, over the most they come to
 * (`room`, or what they began as), unseen. So neither takes more or fewer lines,
 * in any font or width, and the buttons under them stay put.
 */
function Words({ children, room = children }: { children: string; room?: string }) {
  const [most] = useState(room);
  return (
    <span className="mf-media-asking" data-room={most}>
      <span>{children}</span>
    </span>
  );
}

type StillGoingProps = {
  sending: number;
  changed: boolean;
  /** What would stop them, after "If you", and the button that does it. */
  act: string;
  go: string;
  onStay: () => void;
  onGo: () => void;
};

/**
 * The question while files go up. Its two buttons stay where they are until it's
 * answered, and only its words change as the last file is up: a press meant for
 * Stay must never be the other one (VM Website's UP5).
 */
export function StillGoing({ sending, changed, act, go, onStay, onGo }: StillGoingProps) {
  const title = sending === 0 ? "No file is going up" : sending === 1 ? "A file is still going up" : `${String(sending)} files are still going up`;
  const lost = "the changes you haven't saved are lost";
  return (
    <Dialog title={<Words>{title}</Words>} onClose={onStay}>
      <p className="mf-dialog-lead">
        <Words>
          {sending > 0
            ? `If you ${act} now, ${sending === 1 ? "it stops" : "they stop"}${changed ? `, and ${lost}` : ""}.`
            : changed
              ? `If you ${act} now, ${lost}.`
              : "Stay to see how it went."}
        </Words>
      </p>
      <div className="mf-dialog-actions">
        <Button variant="primary" onClick={onStay}>
          Stay
        </Button>
        <Button onClick={onGo}>{go}</Button>
      </div>
    </Dialog>
  );
}
