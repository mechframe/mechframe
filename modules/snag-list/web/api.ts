// snag-list's typed client (decision 0042): its paths from modules/snag-list/openapi.json, made
// into schema.ts by `npm run api:types`. No fetch() in components. And its words.
import { createApiClient } from "@/kernel";
import type { QueryClient } from "@tanstack/react-query";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type SnagView = components["schemas"]["SnagView"];
export type SnagNew = components["schemas"]["SnagNew"];
export type Snags = components["schemas"]["Snags"];
export type State = SnagView["state"];
export type Thing = SnagView["thing"];

export const MANAGE = "snag-list.snag.manage";
export const PAGE = "/admin/snags";
export const LIST = "/api/snag-list/admin/snags";
export const ONE = "/api/snag-list/admin/snags/{snag_id}";
export const HERE = "/api/snag-list/admin/here";
export const TEXT = "/api/snag-list/admin/text";

/** The most of one page's that's shown on it. */
export const HERE_SHOWN = 100;

/** The most that's kept of what somebody says. */
export const MAX_WORDS = 2000;

export const count = (n: number): string => n.toLocaleString("en-US");
export const plural = (n: number, one: string, many = `${one}s`): string => `${count(n)} ${n === 1 ? one : many}`;

/** What each kind of thing is called. */
export const THINGS: Record<Thing, string> = {
  page: "The whole page",
  heading: "Heading",
  text: "Text",
  link: "Link",
  button: "Button",
  picture: "Picture",
  video: "Video",
  player: "Player",
  field: "Field",
  list: "List",
  table: "Table",
  menu: "Menu",
  header: "Header",
  footer: "Footer",
  part: "Part of the page",
};

/** Where the admin's list keeps each. */
export const STATE_WORDS: Record<State, string> = { fix: "To fix", check: "To check", done: "Done" };

/** A thing and its own words: "Picture “Catalyst”". */
export const thingWords = ({ thing, says }: Pick<SnagView, "thing" | "says">): string => (says ? `${THINGS[thing]} “${says}”` : THINGS[thing]);

/** The screen it was seen on: "390 by 844, Safari on iPhone". */
export const screenWords = ({ width, height, device }: Pick<SnagView, "width" | "height" | "device">): string =>
  [`${String(width)} by ${String(height)}`, device].filter(Boolean).join(", ");

/** The theme that showed: "Machined light". */
export const themeWords = (theme: string): string => theme.charAt(0).toUpperCase() + theme.slice(1).replaceAll("-", " ");

/** It was seen in a window this much narrower than one `now` wide, so it may look right in this one. */
export const narrower = ({ width }: Pick<SnagView, "width">, now: number): boolean => width < now - 100;

/** Where a snag's page opens with that one shown. */
export const seenAt = ({ id, path, query }: Pick<SnagView, "id" | "path" | "query">): string => `${path}${query}#snag=${id}`;

/** The snag an address asks to see: the other end of `seenAt`. */
export const askedFor = (hash: string): string | null => /^#snag=([\da-f-]{36})$/.exec(hash)?.[1] ?? null;

/** Reads the lists again, and is done once the page shows them: TanStack tells it in a timer of
    its own, after the reads are in. */
export async function readAgain(queries: QueryClient): Promise<void> {
  await Promise.all([LIST, HERE].map((path) => queries.invalidateQueries({ queryKey: ["get", path] })));
  await new Promise((shown) => setTimeout(shown));
}

/** One as it stands now; it throws what the server refused. */
export async function read(id: string): Promise<SnagView> {
  const { data } = await api.GET(ONE, { params: { path: { snag_id: id } } });
  if (!data) throw new Error("The site answered without it.");
  return data;
}

/** One moved on, or its words changed; it throws what the server refused. */
export async function change(one: SnagView, to: { state?: State; words?: string }): Promise<void> {
  await api.PUT(ONE, {
    params: { path: { snag_id: one.id } },
    body: { words: to.words ?? one.words, state: to.state ?? one.state, version: one.version },
  });
}
