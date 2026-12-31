// What this browser remembers: whether the flag is put away, and the words not saved yet, so a
// move to another page or a reload never loses them. Each person's words are theirs alone.
import { useCallback, useState, useSyncExternalStore } from "react";

import type { SnagNew } from "./api";

const FLAG = "snag-list.flag";
const heard = new Set<() => void>();

function readFlag(): boolean {
  try {
    return window.localStorage.getItem(FLAG) === "hidden";
  } catch {
    return false;
  }
}

function listen(change: () => void): () => void {
  heard.add(change);
  window.addEventListener("storage", change); // another tab: the admin's, bringing it back
  return () => {
    heard.delete(change);
    window.removeEventListener("storage", change);
  };
}

/** Puts the flag away in this browser, or brings it back. */
export function hideFlag(hidden: boolean): void {
  try {
    if (hidden) window.localStorage.setItem(FLAG, "hidden");
    else window.localStorage.removeItem(FLAG);
  } catch {
    // Nowhere to keep it: the flag stays.
  }
  for (const tell of heard) tell();
}

/** Whether the flag is put away here. */
export const useFlagHidden = (): boolean => useSyncExternalStore(listen, readFlag);

/** One being written: the spot as it was when it was picked, and the words so far. */
export type Draft = SnagNew;

const key = (person: string) => `snag-list.draft.${person}`;

function readDraft(person: string): Draft | null {
  try {
    const kept = JSON.parse(window.sessionStorage.getItem(key(person)) ?? "null") as Draft | null;
    return kept && typeof kept.path === "string" && typeof kept.words === "string" ? kept : null;
  } catch {
    return null;
  }
}

/** The one being written, kept in this tab until it's saved or left. */
export function useDraft(person: string): [Draft | null, (draft: Draft | null) => void] {
  const [draft, setDraft] = useState(() => readDraft(person));
  const keep = useCallback(
    (next: Draft | null) => {
      setDraft(next);
      try {
        if (next === null) window.sessionStorage.removeItem(key(person));
        else window.sessionStorage.setItem(key(person), JSON.stringify(next));
      } catch {
        // Nowhere to keep it: it's still here until the page goes.
      }
    },
    [person],
  );
  return [draft, keep];
}
