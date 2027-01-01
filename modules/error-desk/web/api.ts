// error-desk's typed client (decision 0042): its paths from modules/error-desk/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components. And its words.
import { createApiClient, type Tone } from "@/kernel";
import type { QueryClient } from "@tanstack/react-query";

import type { components, paths } from "./schema";

export const { api, useApiQuery } = createApiClient<paths>();

export type FaultView = components["schemas"]["FaultView"];
export type FaultOpened = components["schemas"]["FaultOpened"];
export type Faults = components["schemas"]["Faults"];
export type State = FaultView["state"];

export const MANAGE = "error-desk.error.manage";
export const PAGE = "/admin/errors";
export const LIST = "/api/error-desk/admin/errors";
export const ONE = "/api/error-desk/admin/errors/{error_id}";
export const TEXT = "/api/error-desk/admin/text";

export const count = (n: number): string => n.toLocaleString("en-US");
export const plural = (n: number, one: string, many = `${one}s`): string => `${count(n)} ${n === 1 ? one : many}`;

/** What a visitor saw of it, at its worst. */
export const SAW: Record<FaultView["saw"], { tone: Tone; label: string; says: string }> = {
  page: { tone: "danger", label: "The whole page failed", says: "The whole page failed to show. They were told so, with a button to reload it." },
  part: { tone: "warning", label: "A part was missing", says: "A part of the page was missing. The rest of it was there." },
  nothing: { tone: "neutral", label: "Maybe nothing", says: "Maybe nothing, or a button that did nothing." },
};

/** "TypeError: Cannot read properties of undefined". */
export const errorWords = ({ name, message }: Pick<FaultView, "name" | "message">): string => (message ? `${name}: ${message}` : name);

/** A page's address as it's kept: "/cart", or what stands for one that isn't known. */
export const pageWords = (page: string): string => (page === "" ? "A page that isn't known" : page === "*" ? "An address with no page" : page);

/** "Cart.tsx, line 88": its place, short enough for a list. */
export function shortPlace({ file, line }: Pick<FaultView, "file" | "line">): string {
  const name = file.slice(file.lastIndexOf("/") + 1);
  return name && line !== null ? `${name}, line ${String(line)}` : name;
}

const MODULE = /^(?:src\/)?modules\/([a-z][a-z0-9-]*)\//;

/** Whose code it's in: "In the module Audio player". Nothing for a built file, which is everyone's. */
export function whoseWords({ file, mapped }: Pick<FaultView, "file" | "mapped">): string {
  if (!mapped) return "";
  const module = MODULE.exec(file)?.[1]?.replaceAll("-", " ");
  if (module) return `In the module ${module.charAt(0).toUpperCase()}${module.slice(1)}`;
  if (/^(?:src\/)?kernel\//.test(file)) return "In MechFrame's core";
  return file.startsWith("node_modules/") ? "In a library" : "In the site's own pages";
}

/** "And 3 more pages"; nothing when there are none. */
export const moreWords = (n: number, what: string): string => (n > 0 ? `And ${count(n)} more ${n === 1 ? what : `${what}s`}` : "");

/** Reads the lists again, and the Dashboard's word on them. */
export async function readAgain(queryClient: QueryClient): Promise<void> {
  await queryClient.invalidateQueries({ queryKey: ["get", LIST] });
  void queryClient.invalidateQueries({ queryKey: ["get", TEXT] });
}

/** Says how one stands now. */
export async function move(id: string, state: State): Promise<void> {
  await api.PUT(ONE, { params: { path: { error_id: id } }, body: { state } });
}

/** How one stands, as its pill says it. */
export const STANDS: Record<State, { tone: Tone; label: string }> = {
  open: { tone: "warning", label: "Open" },
  fixed: { tone: "success", label: "Fixed" },
  ignored: { tone: "neutral", label: "Ignored" },
};

/** What can be said of one: the state it goes to, the button, and what's said after. */
export const MOVES: Record<State, readonly { to: State; press: string; said: string }[]> = {
  open: [
    { to: "fixed", press: "Mark fixed", said: "It's with the fixed ones. It comes back if it happens again after an update." },
    { to: "ignored", press: "Ignore", said: "It's ignored. It's still counted." },
  ],
  fixed: [{ to: "open", press: "Open again", said: "It's open again." }],
  ignored: [{ to: "open", press: "Open again", said: "It's open again." }],
};
