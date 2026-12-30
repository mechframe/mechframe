/**
 * Light and dark (decision 0148): which shows, who's asked and what's kept,
 * and the server's script in step with it (`kernel.color_scheme`).
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { act, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ColorSchemeButton } from "./ColorSchemeButton";
import { SCHEME_KEY, useColorScheme, useFollowColorScheme } from "./colorScheme";

const html = document.documentElement;

/** The device: whether it asks for dark, and how to change its mind. */
let device: { dark: boolean; listeners: Set<() => void> };

function deviceGoes(dark: boolean) {
  act(() => {
    device.dark = dark;
    for (const listener of device.listeners) listener();
  });
}

function offer(starts = "day") {
  html.dataset.theme = starts;
  html.dataset.themeLight = "day";
  html.dataset.themeDark = "night";
}

/** The page as `KernelProviders` runs it, with the button a header draws. */
function Page() {
  useFollowColorScheme();
  return <ColorSchemeButton />;
}

beforeEach(() => {
  device = { dark: false, listeners: new Set() };
  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() {
      return query === "(prefers-color-scheme: dark)" && device.dark;
    },
    addEventListener: (_: string, listener: () => void) => device.listeners.add(listener),
    removeEventListener: (_: string, listener: () => void) => device.listeners.delete(listener),
  }));
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  for (const name of ["data-theme", "data-theme-light", "data-theme-dark"]) html.removeAttribute(name);
});

describe("a site that names one theme", () => {
  it("draws no button and never touches its theme, whatever the device asks or the browser kept", () => {
    html.dataset.theme = "day";
    device.dark = true;
    window.localStorage.setItem(SCHEME_KEY, "dark");
    const { container } = render(<Page />);
    expect(container).toBeEmptyDOMElement();
    expect(html.dataset.theme).toBe("day");
    expect(device.listeners.size).toBe(0);
    expect(renderHook(() => useColorScheme()).result.current).toBeNull();
  });
});

describe("a site that offers light and dark", () => {
  it("goes by the device until the visitor chooses, and keeps nothing", () => {
    offer();
    device.dark = true;
    render(<Page />);
    expect(html.dataset.theme).toBe("night");
    expect(screen.getByRole("button", { name: "Switch to light" })).toBeVisible();
    deviceGoes(false);
    expect(html.dataset.theme).toBe("day");
    expect(screen.getByRole("button", { name: "Switch to dark" })).toBeVisible();
    expect(window.localStorage.getItem(SCHEME_KEY)).toBeNull();
  });

  it("keeps a choice, over the device's, and the next page starts with it", async () => {
    offer();
    const { unmount } = render(<Page />);
    await userEvent.click(screen.getByRole("button", { name: "Switch to dark" }));
    expect(html.dataset.theme).toBe("night");
    expect(window.localStorage.getItem(SCHEME_KEY)).toBe("dark");
    // The button keeps the focus, and says what the next press does.
    expect(screen.getByRole("button", { name: "Switch to light" })).toHaveFocus();
    deviceGoes(true);
    deviceGoes(false);
    expect(html.dataset.theme).toBe("night");

    unmount();
    offer();
    render(<Page />);
    expect(html.dataset.theme).toBe("night");
  });

  it("goes back to the device's when told to", () => {
    offer();
    window.localStorage.setItem(SCHEME_KEY, "dark");
    const { result } = renderHook(() => {
      useFollowColorScheme();
      return useColorScheme();
    });
    expect(result.current).toMatchObject({ scheme: "dark", chosen: "dark" });
    act(() => {
      result.current?.choose(null);
    });
    expect(result.current).toMatchObject({ scheme: "light", chosen: null });
    expect(html.dataset.theme).toBe("day");
    expect(window.localStorage.getItem(SCHEME_KEY)).toBeNull();
  });

  it("goes with a choice made in another tab, and with one made while the page was away", () => {
    offer();
    render(<Page />);
    act(() => {
      window.localStorage.setItem(SCHEME_KEY, "dark");
      window.dispatchEvent(new StorageEvent("storage", { key: "something-else" }));
    });
    expect(html.dataset.theme).toBe("day");
    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: SCHEME_KEY }));
    });
    expect(html.dataset.theme).toBe("night");
    act(() => {
      window.localStorage.setItem(SCHEME_KEY, "light");
      window.dispatchEvent(new Event("pageshow"));
    });
    expect(html.dataset.theme).toBe("day");
  });

  it("holds the choice for the page when the browser keeps nothing", async () => {
    offer();
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("Storage is off.");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("Storage is off.");
    });
    render(<Page />);
    await userEvent.click(screen.getByRole("button", { name: "Switch to dark" }));
    expect(html.dataset.theme).toBe("night");
    deviceGoes(false);
    expect(html.dataset.theme).toBe("night");
    await userEvent.click(screen.getByRole("button", { name: "Switch to light" }));
    expect(html.dataset.theme).toBe("day");

    // Storage is back, and another tab keeps a choice in it: that one counts.
    vi.restoreAllMocks();
    act(() => {
      window.localStorage.setItem(SCHEME_KEY, "dark");
      window.dispatchEvent(new StorageEvent("storage", { key: SCHEME_KEY }));
    });
    expect(html.dataset.theme).toBe("night");
  });

  it("stops listening once the page is gone", () => {
    offer();
    const { unmount } = render(<Page />);
    expect(device.listeners.size).toBe(1);
    unmount();
    expect(device.listeners.size).toBe(0);
  });
});

/** `kernel.color_scheme`'s SCRIPT, read out of the Python: its string literals, joined. */
function serverScript(): string {
  const source = readFileSync(join(import.meta.dirname, "../../../backend/kernel/color_scheme.py"), "utf-8");
  const key = /^KEY = "([^"]+)"$/m.exec(source)?.[1] ?? "";
  const block = /^SCRIPT = \(\n([\s\S]*?)\n\)$/m.exec(source)?.[1] ?? "";
  return block
    .split("\n")
    .map((line) => {
      const [, f, quote, body] = /^\s*(f?)(["'])(.*)\2$/.exec(line) ?? [];
      if (body === undefined || !quote) throw new Error(`Not a plain string: ${line}`);
      return f ? body.replaceAll("{KEY}", key).replaceAll("{{", "{").replaceAll("}}", "}") : body;
    })
    .join("");
}

describe("the server's script", () => {
  const cases = [null, "light", "dark", "sepia"].flatMap((kept) => [false, true].map((dark) => ({ kept, dark })));

  it.each(cases)("starts on what the app would show: kept $kept, device dark $dark", ({ kept, dark }) => {
    device.dark = dark;
    if (kept) window.localStorage.setItem(SCHEME_KEY, kept);
    offer();
    render(<Page />);
    const app = html.dataset.theme;
    offer(app === "day" ? "night" : "day");
    // eslint-disable-next-line @typescript-eslint/no-implied-eval, @typescript-eslint/no-unsafe-call -- the server's own script, as a browser runs it
    new Function(serverScript())();
    expect(html.dataset.theme).toBe(app);
  });

  it("goes by the device when the browser's storage is off", () => {
    device.dark = true;
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("Storage is off.");
    });
    offer();
    // eslint-disable-next-line @typescript-eslint/no-implied-eval, @typescript-eslint/no-unsafe-call -- as above
    new Function(serverScript())();
    expect(html.dataset.theme).toBe("night");
  });
});
