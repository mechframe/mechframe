/**
 * Short notes after an action ("Role saved"), in the top corner of the
 * window. Two live regions are on the page from the start, so a screen reader
 * hears each note as it arrives: a polite one, and an assertive one for a
 * failure (`aria-live` alone, so a page's own status lines keep their role).
 * A note goes after `TOAST_MS`, but stays while the pointer is over it or the
 * keyboard is in it (WCAG 2.2.1); a failure stays until it's closed. Each has
 * its own Close, named by its words, which gives focus to `returnTo` when the
 * note has one (the control the note's action began from). Without one, in a
 * dialog, it gives focus to the control the focus came into the note from, if
 * that's still in the dialog, else to the dialog's heading.
 *
 * `useToast()` gives `toast({tone, text})`; the provider is in every page's
 * tree (`KernelProviders`), and draws the notes at the end of the body. A note is for news only: anything the person must
 * act on belongs on the page. What they may want to take back can sit in the note itself, as
 * its `action` ("Undo", decision 0134): a button before its Close, which closes the note and
 * gives the focus back the same way. A note with one stays `ACTION_TOAST_MS`, a little longer.
 *
 * While one of the kit's modal dialogs is open, the notes are drawn inside the one drawn
 * last, in two regions of its own: a modal dialog sits in the browser's top layer, which
 * no z-index reaches, and leaves the rest of the page inert, so a note at the end of the
 * body was neither seen, heard nor closed. The page's two regions stay all the while, so
 * a note sent as a dialog closes is said in a region that was already there. Each note
 * has a place of its own, moved from one pair of regions to the other as a dialog opens
 * and closes, so it's the same note throughout: it keeps its time and its hold, and is
 * never out of the document (cubic on #283).
 */
import {
  createContext,
  use,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import { createPortal } from "react-dom";

import { watchTopDialog } from "./Dialog";
import { Icon } from "./Icon";

export type ToastTone = "success" | "danger" | "neutral";
/** What a note offers to do about its own news: "Undo". Never the only way there. */
export type ToastAction = { label: string; run: () => void };
export type ToastNote = {
  tone?: ToastTone;
  text: string;
  /** Where focus goes when its Close is pressed, rather than nowhere once the note has gone. */
  returnTo?: RefObject<HTMLElement | null>;
  action?: ToastAction;
};
type Shown = ToastNote & { id: number };

/** How long a note shows, unless it's held. */
export const TOAST_MS = 8000;
/** How long one with an action does: long enough to read it and reach the button. */
export const ACTION_TOAST_MS = 10_000;

const ToastContext = createContext<((note: ToastNote) => void) | null>(null);

/** `toast({tone, text})`; outside a provider (a module's test without the kernel's) it does nothing. */
export function useToast(): (note: ToastNote) => void {
  return use(ToastContext) ?? noToast;
}

const noToast = (): void => undefined;

/** A `.mf-toasts` with its two regions: the page's, or the ones drawn in an open dialog. */
type Regions = { all: HTMLElement; polite: HTMLElement; assertive: HTMLElement };

function region(live: "polite" | "assertive"): HTMLElement {
  const element = document.createElement("div");
  element.className = "mf-toast-region";
  element.setAttribute("aria-live", live);
  return element;
}

function makeRegions(): Regions {
  const all = document.createElement("div");
  all.className = "mf-toasts";
  const polite = region("polite");
  const assertive = region("assertive");
  all.append(polite, assertive);
  return { all, polite, assertive };
}

/**
 * Puts a note's own place in the regions it belongs in now, and tells it through `lost` when
 * a move took the keyboard out of it; gives back what takes it away.
 */
type Home = (id: number, place: HTMLElement, urgent: boolean, lost: () => void) => () => void;
type Placed = { place: HTMLElement; urgent: boolean; lost: () => void };

function Note({ note, onClose, home }: { note: Shown; onClose: (id: number) => void; home: Home }) {
  // The pointer and the keyboard each hold it, apart: one leaving never lets
  // it go while the other is still in it (Codex on #82).
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  // A failure stays until it's closed, so it's never gone mid-read, even by
  // a screen reader's browse cursor, which no focus event follows (cubic on #82).
  const held = hovered || focused || note.tone === "danger";
  // Its own place, drawn into once and moved, never drawn again (`display: contents`, so
  // the note is the region's own item).
  const [place] = useState(() => {
    const element = document.createElement("div");
    element.className = "mf-toast-place";
    return element;
  });
  const urgent = note.tone === "danger";
  // Where the focus came into the note from, for its Close to give it back to in a dialog.
  const cameFrom = useRef<HTMLElement | null>(null);
  const stays = note.action ? ACTION_TOAST_MS : TOAST_MS;
  useLayoutEffect(
    () =>
      home(note.id, place, urgent, () => {
        setFocused(false);
      }),
    [home, note.id, place, urgent],
  );
  useEffect(() => {
    if (held) return;
    const timer = setTimeout(() => {
      onClose(note.id);
    }, stays);
    return () => {
      clearTimeout(timer);
    };
  }, [held, note.id, onClose, stays]);
  const leave = () => {
    onClose(note.id);
    const back = note.returnTo?.current;
    if (back) {
      back.focus();
      return;
    }
    // In a dialog the focus would go with the note, to the page's body, which the dialog
    // leaves inert (VM Website's KS13): back to where it came from in the dialog, else
    // to its heading, which it focuses as it opens.
    const dialog = place.closest("dialog");
    if (!dialog) return;
    const from = cameFrom.current;
    if (from?.isConnected && dialog.contains(from)) from.focus();
    else dialog.querySelector<HTMLElement>(".mf-dialog-title")?.focus();
  };
  return createPortal(
    <div
      className={`mf-toast mf-toast--${note.tone ?? "neutral"}`}
      onPointerEnter={() => {
        setHovered(true);
      }}
      onPointerLeave={() => {
        setHovered(false);
      }}
      onFocus={(event) => {
        setFocused(true);
        const from = event.relatedTarget;
        if (from instanceof HTMLElement && !event.currentTarget.contains(from)) cameFrom.current = from;
        else if (!from) cameFrom.current = null;
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false);
      }}
    >
      <span className="mf-toast-text">{note.text}</span>
      {note.action ? (
        <button
          type="button"
          className="mf-toast-action"
          onClick={() => {
            leave();
            note.action?.run();
          }}
        >
          {note.action.label}
        </button>
      ) : null}
      <button
        type="button"
        className="mf-toast-close"
        aria-label={`Close: ${note.text}`}
        onClick={leave}
      >
        <Icon name="close" />
      </button>
    </div>,
    place,
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [notes, setNotes] = useState<Shown[]>([]);
  const next = useRef(0);
  const toast = useCallback((note: ToastNote) => {
    next.current += 1;
    const id = next.current;
    setNotes((now) => [...now, { ...note, id }]);
  }, []);
  const close = useCallback((id: number) => {
    setNotes((now) => now.filter((note) => note.id !== id));
  }, []);
  // The page's regions, at the end of the body from the start, and the ones drawn in the
  // dialog on top while one is open. Each note's place goes in one or the other.
  const [page] = useState(makeRegions);
  const [over] = useState(makeRegions);
  const places = useRef(new Map<number, Placed>());
  const top = useRef<HTMLDialogElement | null>(null);
  const settle = useCallback(() => {
    const dialog = top.current;
    const before = document.activeElement;
    // The dialog's regions go in before the notes, and out after them.
    if (dialog && over.all.parentNode !== dialog) dialog.append(over.all);
    const into = dialog ? over : page;
    for (const { place, urgent } of places.current.values()) {
      const region = urgent ? into.assertive : into.polite;
      if (place.parentNode !== region) region.append(place);
    }
    if (!dialog) over.all.remove();
    // A note moved with the keyboard in it loses the focus, and not every browser says so with
    // a blur: its hold goes all the same (CodeRabbit on #283).
    for (const { place, lost } of places.current.values()) {
      if (place.contains(before) && !place.contains(document.activeElement)) lost();
    }
  }, [page, over]);
  const home = useCallback<Home>(
    (id, place, urgent, lost) => {
      places.current.set(id, { place, urgent, lost });
      settle();
      return () => {
        places.current.delete(id);
        place.remove();
      };
    },
    [settle],
  );
  useLayoutEffect(() => {
    document.body.append(page.all);
    const stop = watchTopDialog((dialog) => {
      top.current = dialog;
      settle();
    });
    return () => {
      stop();
      page.all.remove();
      over.all.remove();
    };
  }, [page, over, settle]);
  return (
    <ToastContext value={toast}>
      {children}
      {notes.map((note) => (
        <Note key={note.id} note={note} onClose={close} home={home} />
      ))}
    </ToastContext>
  );
}
