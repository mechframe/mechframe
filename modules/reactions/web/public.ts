// What other modules' web may import from reactions (SPEC.md section 8, decision 0057),
// for those that list it in `requires.modules`: comments reads a page of comments'
// hearts at once (decision 0069), rather than a read for each comment's row.
import type { QueryClient } from "@tanstack/react-query";

import { SESSION_KEY, type SessionUser } from "@/kernel";

import { READ, api, readOf, type Reactions } from "./api";

/** The most things one read asks about, as the API takes. */
const AT_ONCE = 50;

/**
 * Reads the rows of `ids`, 50 at a time, and keeps each where its own row
 * (`ReactionParts`) looks for it, so the rows draw without reading again. A thing
 * the site doesn't show now is left for its row to read, and draw nothing. An answer
 * that lands once someone else is signed in, or no one, is dropped: its `mine` is the
 * last reader's (cubic on #175).
 */
export async function primeReactions(queryClient: QueryClient, type: string, ids: string[]): Promise<void> {
  const asked = [...new Set(ids)];
  const reader = () => queryClient.getQueryData<SessionUser | null>(SESSION_KEY)?.id ?? null;
  const by = reader();
  for (let start = 0; start < asked.length; start += AT_ONCE) {
    const chunk = asked.slice(start, start + AT_ONCE);
    const { data } = await api.GET(READ, { params: { query: { type, id: chunk } } });
    if (!data || reader() !== by) continue;
    for (const item of data.items) {
      queryClient.setQueryData<Reactions>(["get", READ, readOf(type, item.id)], { palette: data.palette, items: [item] });
    }
  }
}
