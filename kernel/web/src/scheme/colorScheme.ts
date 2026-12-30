/**
 * Light and dark, for a site that offers both (SPEC.md section 8, decision
 * 0148; `kernel.color_scheme` on the server).
 *
 * A site offers the choice by naming two themes beside its own:
 *
 *     <html lang="en" data-theme="machined-light"
 *           data-theme-light="machined-light" data-theme-dark="machined-dark">
 *
 * What shows is what the visitor chose here, else what their device asks for,
 * and it goes on following the device until they choose. The choice stays in
 * their browser (localStorage, never sent anywhere), and every tab of the site
 * goes with it. The server's script in the page's head puts the right theme on
 * before anything is painted; this keeps it from there, by the same rule.
 *
 * A site that names one theme offers nothing: `useColorScheme()` is null, the
 * button draws nothing, and `data-theme` is never touched.
 */
import { useCallback, useEffect, useMemo, useSyncExternalStore } from "react";

export type ColorScheme = "light" | "dark";

/** Where the browser keeps the choice; `kernel/backend/kernel/color_scheme.py` has it too. */
export const SCHEME_KEY = "mf-color-scheme";

const DARK = "(prefers-color-scheme: dark)";

const listeners = new Set<() => void>();

/** The choice where the browser won't keep one (its storage is off or full): until the page goes. */
let unkept: ColorScheme | null = null;

function themes(): Record<ColorScheme, string> | null {
  const { themeLight, themeDark } = document.documentElement.dataset;
  return themeLight && themeDark ? { light: themeLight, dark: themeDark } : null;
}

function isScheme(value: string | null): value is ColorScheme {
  return value === "light" || value === "dark";
}

function chosen(): ColorScheme | null {
  try {
    const kept = window.localStorage.getItem(SCHEME_KEY);
    return unkept ?? (isScheme(kept) ? kept : null);
  } catch {
    return unkept;
  }
}

function showing(): ColorScheme {
  return chosen() ?? (window.matchMedia(DARK).matches ? "dark" : "light");
}

/** Puts the theme that should show on `<html>`, and tells whoever draws the choice. */
export function applyColorScheme(): void {
  const both = themes();
  if (!both) return;
  const theme = both[showing()];
  if (document.documentElement.dataset.theme !== theme) document.documentElement.dataset.theme = theme;
  for (const listener of listeners) listener();
}

function choose(next: ColorScheme | null): void {
  unkept = null;
  try {
    if (next) window.localStorage.setItem(SCHEME_KEY, next);
    else window.localStorage.removeItem(SCHEME_KEY);
  } catch {
    unkept = next; // storage is off or full: the choice holds while the page is open
  }
  applyColorScheme();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** What a part draws from, compared by value: "" for a site that offers one theme. */
function snapshot(): string {
  return themes() ? `${showing()} ${chosen() ?? ""}` : "";
}

/**
 * Keeps the page in step with the device, with a choice made in another tab,
 * and with one made since, on a page the browser brings back whole (Back).
 * `KernelProviders` calls it once.
 */
export function useFollowColorScheme(): void {
  useEffect(() => {
    if (!themes()) return;
    const device = window.matchMedia(DARK);
    const elsewhere = (event: StorageEvent) => {
      if (event.key === SCHEME_KEY || event.key === null) {
        unkept = null; // the browser keeps the choice after all
        applyColorScheme();
      }
    };
    device.addEventListener("change", applyColorScheme);
    window.addEventListener("storage", elsewhere);
    window.addEventListener("pageshow", applyColorScheme);
    applyColorScheme();
    return () => {
      device.removeEventListener("change", applyColorScheme);
      window.removeEventListener("storage", elsewhere);
      window.removeEventListener("pageshow", applyColorScheme);
    };
  }, []);
}

export type ColorSchemeChoice = {
  /** What's showing now. */
  scheme: ColorScheme;
  /** What the visitor chose; null while the site goes by their device. */
  chosen: ColorScheme | null;
  /** Shows one from now on, in this browser; null goes back to the device's. */
  choose: (next: ColorScheme | null) => void;
};

/** The visitor's light or dark, and the means to change it; null on a site that offers one theme. */
export function useColorScheme(): ColorSchemeChoice | null {
  const now = useSyncExternalStore(subscribe, snapshot, () => "");
  const pick = useCallback((next: ColorScheme | null) => {
    choose(next);
  }, []);
  return useMemo(() => {
    const [scheme = "", kept = ""] = now.split(" ");
    return isScheme(scheme) ? { scheme, chosen: isScheme(kept) ? kept : null, choose: pick } : null;
  }, [now, pick]);
}
