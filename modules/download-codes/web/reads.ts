// What a code opens, as a hook: the page at /code draws from it, and so can a site's own
// (`public.ts`). A code is sent in a body and never in an address, so it's in nobody's log.
import { useCallback, useState } from "react";

import { follow } from "@/modules/downloads/public";

import { LINK, OPEN, api, type Opened } from "./api";

/** What this browser was given for each shared code it opened, so coming back takes no second place. */
const KEYS = "mf-download-codes";
/** The code open in this tab: there again after a reload, or after signing in. */
const LAST = "mf-download-code";
/** Kept here while the browser's own storage is off or full: until the page is left. */
let memory: Record<string, string> = {};

function keys(): Record<string, string> {
  try {
    const found: unknown = JSON.parse(window.localStorage.getItem(KEYS) ?? "{}");
    return typeof found === "object" && found !== null ? { ...(found as Record<string, string>), ...memory } : memory;
  } catch {
    return memory;
  }
}

function keep(code: string, key: string): void {
  memory = { ...memory, [code]: key };
  try {
    window.localStorage.setItem(KEYS, JSON.stringify(keys()));
  } catch {
    // It's in memory until the page is left.
  }
}

/** The code as it's printed, however it was typed: what its key is kept under. */
const asPrinted = (typed: string): string =>
  typed
    .toUpperCase()
    .replace(/[^0-9A-Z]/g, "")
    .replace(/(.{4})(?=.)/g, "$1-");

/** The code open in this tab, or "". */
export function lastOpened(): string {
  try {
    return window.sessionStorage.getItem(LAST) ?? "";
  } catch {
    return "";
  }
}

function remember(code: string): void {
  try {
    if (code) window.sessionStorage.setItem(LAST, code);
    else window.sessionStorage.removeItem(LAST);
  } catch {
    // Typed again, then.
  }
}

export type Code = {
  /** What it opened, once it has. */
  opened: Opened | null;
  opening: boolean;
  /** Why it didn't open: an ApiProblem whose `detail` is for whoever typed it. */
  error: unknown;
  /** Opens it, or opens it again: nothing is spent. Whether it did. */
  open: (code: string) => Promise<boolean>;
  /** Downloads one of its files, one use spent. Rejects with why it didn't. */
  download: (fileId: string) => Promise<void>;
  /** Back to an empty box, for another code. */
  close: () => void;
};

export function useCode(): Code {
  const [opened, setOpened] = useState<Opened | null>(null);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const open = useCallback(async (typed: string) => {
    setOpening(true);
    setError(null);
    try {
      const { data } = await api.POST(OPEN, { body: { code: typed, key: keys()[asPrinted(typed)] ?? null } });
      if (!data) throw new Error("The site answered without the files.");
      if (data.key) keep(data.code, data.key);
      remember(data.code);
      setOpened(data);
      return true;
    } catch (caught) {
      setError(caught);
      return false;
    } finally {
      setOpening(false);
    }
  }, []);

  const code = opened?.code;
  const download = useCallback(
    async (fileId: string) => {
      if (!code) return;
      const { data } = await api.POST(LINK, { body: { code, key: keys()[code] ?? null, file_id: fileId } });
      if (!data) throw new Error("The site answered without the link.");
      follow(data.url);
      setOpened(
        (now) => now && { ...now, files: now.files.map((each) => (each.file_id === fileId ? { ...each, uses: each.uses + 1, uses_left: data.uses_left } : each)) },
      );
    },
    [code],
  );

  const close = useCallback(() => {
    remember("");
    setOpened(null);
    setError(null);
  }, []);

  return { opened, opening, error, open, download, close };
}
