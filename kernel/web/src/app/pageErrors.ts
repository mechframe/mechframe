/**
 * What breaks on a page, told to the site (hook 20, decision 0166; contract
 * `dev plans/contracts/error-desk.md` §2): an error no code caught, a promise nobody
 * handled, a part that failed to draw (`ErrorBoundary`) and a page that did
 * (`RouteError`). The server leaves out what isn't the site's fault, takes out what
 * could say who, and hands the rest to the modules that listen
 * (`kernel.page_errors`).
 *
 * - **Nothing is sent while nothing breaks,** and nothing in development, where the page's
 *   own script isn't a built one.
 * - **Each once, five in one page load at most,** so a part that fails at every draw says
 *   so once.
 * - **Without the visitor's cookies:** the site isn't told whose browser it is.
 * - It never makes another error: one that can't be sent is let go.
 */
import { api } from "../api/client";
import { ApiProblem } from "../api/problem";

/** What the visitor saw: the whole page failed, a part of it was missing, or neither. */
export type Saw = "page" | "part" | "nothing";

/** The most sent in one page load. */
export const MOST = 5;

/** The built scripts are all in here, so an error of the site's names one. */
const BUILT = "/assets/";

const told = new WeakSet<object>();
const sent = new Set<string>();

/** The router's pattern for the page, such as "/blog/:slug", and the path it stands for. */
type Where = { path: string; route: string };
let where = (): Where => ({ path: location.pathname, route: "" });

/** The app says how its router finds the page; until then only its path is known. */
export function pagesAre(found: () => Where): void {
  where = found;
}

/** The page's own script, which needn't be its first: a new build's is another. None in
 * development. */
function build(): string | null {
  for (const { src } of document.querySelectorAll<HTMLScriptElement>('script[type="module"][src]')) {
    const { pathname } = new URL(src, location.href);
    if (pathname.startsWith(BUILT)) return pathname.slice(BUILT.length);
  }
  return null;
}

/** The first `most` of some words. Half of an emoji, which a cut can leave, is no character, and
 * the site can't read it. */
const cut = (words: string, most: number): string => words.slice(0, most).replace(/\p{Surrogate}/gu, "\ufffd");

/** An error's name, words and stack; what was thrown may be anything at all. */
function read(error: unknown): { name: string; message: string; stack: string } {
  if (error instanceof ApiProblem) {
    return { name: error.name, message: `${String(error.status)} ${error.code}: ${error.message}`, stack: error.stack ?? "" };
  }
  if (error instanceof Error) return { name: error.name, message: error.message, stack: error.stack ?? "" };
  return { name: "Error", message: typeof error === "string" ? error : "Something that isn't an error was thrown.", stack: "" };
}

/** Tells the site of an error, and what the visitor saw of it; `part` names the one that failed. */
export function pageErrored(error: unknown, saw: Saw, part = ""): void {
  try {
    const thing = typeof error === "object" ? error : null;
    if (thing !== null && told.has(thing)) return; // the same one, caught further up
    const from = build();
    if (from === null || sent.size >= MOST) return;
    if (error instanceof ApiProblem && error.status === 0) return; // the visitor's connection
    const { name, message, stack } = read(error);
    // One no visitor saw, and that isn't from the site's scripts, is an extension's.
    if (saw === "nothing" && !stack.includes(BUILT)) return;
    if (thing !== null) told.add(thing);
    // The same words from another place are another error.
    const place = stack.split("\n").find((line) => line.includes(BUILT)) ?? "";
    const key = [saw, part, name, message, place].join("\n");
    if (sent.has(key)) return;
    sent.add(key);
    const { path, route } = where();
    const body = {
      saw,
      name: cut(name, 200),
      message: cut(message, 2000),
      stack: cut(stack, 8000),
      part: cut(part, 200),
      path: cut(path, 1000),
      route: cut(route, 300),
      build: cut(from, 200),
    };
    // `keepalive`: it goes out even when the visitor leaves at once.
    void api.POST("/api/kernel/page-errors", { body, credentials: "omit", keepalive: true }).catch(() => undefined);
  } catch {
    // Nothing here is worth another error.
  }
}

let listening = false;

/** Hears what no code of the page caught, from now on. */
export function catchPageErrors(): void {
  if (listening || typeof window === "undefined") return;
  listening = true;
  window.addEventListener("error", (event) => {
    // A browser says nothing of an error in another site's script, and there's none to tell.
    if (event.error !== null && event.error !== undefined) pageErrored(event.error, "nothing");
  });
  window.addEventListener("unhandledrejection", (event) => {
    pageErrored(event.reason, "nothing");
  });
}

/** For tests: nothing told yet. */
export function forgetPageErrors(): void {
  sent.clear();
  where = () => ({ path: location.pathname, route: "" });
}
