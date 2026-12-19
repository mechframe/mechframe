/**
 * A modal dialog (ported from VybeSite's `pages/admin/sitePages/Dialog.tsx`):
 * a `<dialog>` named by its heading and opened as it's drawn, so the page
 * behind it is inert. Escape closes it; the parent draws it while it's open
 * and takes it away in `onClose`. Focus starts on the heading, so it's read
 * first, unless something inside took it already; on closing it goes back
 * to what had it before, or to `returnTo` when that's gone (a row removed).
 */
import { useEffect, useId, useRef, useSyncExternalStore, type ReactNode, type RefObject } from "react";

// The kit's modal dialogs open now, the last drawn last. A modal dialog sits in the
// browser's top layer, which no z-index reaches, and leaves the rest of the page inert:
// the kit's notes are drawn inside the last one, so they're seen, heard and closed there.
const opened: HTMLDialogElement[] = [];
const told = new Set<() => void>();

function tell(): void {
  for (const each of told) each();
}

function listen(change: () => void): () => void {
  told.add(change);
  return () => {
    told.delete(change);
  };
}

function last(): HTMLDialogElement | null {
  return opened.at(-1) ?? null;
}

/** The kit's modal dialog open now that was drawn last, or null: where the kit's notes go. */
export function useTopDialog(): HTMLDialogElement | null {
  return useSyncExternalStore(listen, last, () => null);
}

export type DialogProps = {
  title: ReactNode;
  onClose: () => void;
  /** Where focus goes on closing when what opened the dialog has gone. */
  returnTo?: RefObject<HTMLElement | null>;
  /** The heading, for a screen that must give it focus again. */
  heading?: RefObject<HTMLHeadingElement | null>;
  /** Room for a list, not a few fields. */
  wide?: boolean;
  /** More classes on the `<dialog>`: a look, for one drawn outside its frame (the step-up). */
  className?: string;
  children: ReactNode;
};

export function Dialog({ title, onClose, returnTo, heading, wide = false, className, children }: DialogProps) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const own = useRef<HTMLHeadingElement>(null);
  const titleRef = heading ?? own;
  const opener = useRef<Element | null>(typeof document === "undefined" ? null : document.activeElement);
  const close = useRef(onClose);
  const fallback = useRef(returnTo);
  useEffect(() => {
    close.current = onClose;
    fallback.current = returnTo;
  });

  useEffect(() => {
    const box = dialog.current;
    // Whether something inside took the focus itself before it opened: a
    // browser's showModal may focus the first action, which isn't a choice
    // (cubic on #82).
    const before = document.activeElement;
    const took = Boolean(box?.contains(before)) && before !== box;
    if (box && !box.open) box.showModal();
    // In the order each went into the top layer, so the last is the one on top.
    if (box) {
      opened.push(box);
      tell();
    }
    if (!took) titleRef.current?.focus();
    const had = opener.current;
    return () => {
      const at = box ? opened.lastIndexOf(box) : -1;
      if (at >= 0) {
        opened.splice(at, 1);
        tell();
      }
      if (had instanceof HTMLElement && had.isConnected) had.focus();
      else fallback.current?.current?.focus();
    };
  }, [titleRef]);

  return (
    <dialog
      ref={dialog}
      className={["mf-dialog", wide ? "mf-dialog--wide" : "", className ?? ""].filter(Boolean).join(" ")}
      aria-labelledby={`${id}-title`}
      // Escape: a browser cancels and closes it; jsdom doesn't, so it's met here too.
      // Each dismissal is this dialog's alone: one inside another closes only
      // itself (CodeRabbit on #82).
      onCancel={(event) => {
        event.preventDefault();
        event.stopPropagation();
        close.current();
      }}
      onKeyDown={(event) => {
        // An Escape a child already took (a picker closing) is the child's (cubic on #82).
        if (event.key === "Escape" && !event.defaultPrevented) {
          event.preventDefault();
          event.stopPropagation();
          close.current();
        }
      }}
    >
      <h2 id={`${id}-title`} ref={titleRef} tabIndex={-1} className="mf-dialog-title">
        {title}
      </h2>
      {children}
    </dialog>
  );
}
