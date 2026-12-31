// redirects' typed client (decision 0042): its paths from modules/redirects/openapi.json, made
// into schema.ts by `npm run api:types`. No fetch() in components. And the page's words.
import { ApiProblem, createApiClient, failureWords } from "@/kernel";
import type { QueryClient } from "@tanstack/react-query";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type RedirectView = components["schemas"]["RedirectView"];
export type RedirectSave = components["schemas"]["RedirectSave"];
export type PastedLine = components["schemas"]["PastedLine"];
export type PastedList = components["schemas"]["PastedList"];
export type MissedView = components["schemas"]["MissedView"];

export const MANAGE = "redirects.redirect.manage";
export const PAGE = "/admin/redirects";
export const LIST = "/api/redirects/admin/redirects";
export const ONE = "/api/redirects/admin/redirects/{redirect_id}";
export const PASTED = "/api/redirects/admin/list";
export const MISSED = "/api/redirects/admin/missed";

export const count = (n: number): string => n.toLocaleString("en-US");
export const plural = (n: number, one: string, many = `${one}s`): string => `${count(n)} ${n === 1 ? one : many}`;

/** What else an old address takes: "And everything under it". */
export function takesWords({ under, rest }: Pick<RedirectView, "under" | "rest">): string {
  if (!under) return "";
  return rest ? "And everything under it, with the rest of its address" : "And everything under it";
}

/** Who asked, and how often: "12 times by people, once by search engines". */
export function askedWords({ people, searches }: Pick<MissedView, "people" | "searches">): string {
  const times = (n: number): string => (n === 1 ? "once" : `${count(n)} times`);
  const said = [people > 0 ? `${times(people)} by people` : "", searches > 0 ? `${times(searches)} by search engines` : ""].filter(Boolean).join(", ");
  return said.charAt(0).toUpperCase() + said.slice(1);
}

/** What keeping the rest does, said with an address: "/journal/spring goes to /blog/spring". */
export function example(old: string, to: string): string {
  const folder = (typed: string, or: string): string => (/^(?:https?:\/\/|\/)[^?#]*/.exec(typed.trim())?.[0] ?? or).replace(/\/+$/, "");
  const from = folder(old, "/journal").replace(/^https?:\/\/[^/]*/, "") || "/journal";
  return `${from}/spring goes to ${folder(to, "/blog")}/spring.`;
}

/** The lines of a pasted list that can't be used, as they were pasted. */
export function leftOver(text: string, lines: readonly PastedLine[]): string {
  const bad = new Set(lines.filter((line) => line.problem !== null).map((line) => line.number));
  return text
    .split(/\r\n|\r|\n/)
    .filter((_, at) => bad.has(at + 1))
    .join("\n");
}

/** A kept address as it's typed, so the server reads the same one back: only what it would take
    for something else is spelled out (a %, a ?, a # and a space at the end). */
export const typed = (path: string): string => path.replace(/[%?#]|\s+$/g, (each) => encodeURIComponent(each));

/** What's said of a failure, by the field it's about, and of the whole when it's about none. */
export function saidOf(error: unknown): { old: string; to: string; whole: string } {
  const errors = error instanceof ApiProblem && error.code === "redirects.not_usable" ? error.errors : {};
  const [old, to] = [(errors.old ?? []).join(" "), (errors.to ?? []).join(" ")];
  return { old, to, whole: old || to ? "" : failureWords(error) };
}

/** Reads these lists again, and is done once the page shows them: TanStack tells it in a timer
    of its own, after the reads are in. */
export async function readAgain(queries: QueryClient, ...paths: string[]): Promise<void> {
  await Promise.all(paths.map((path) => queries.invalidateQueries({ queryKey: ["get", path] })));
  await new Promise((shown) => setTimeout(shown));
}
