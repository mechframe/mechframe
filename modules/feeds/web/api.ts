// feeds' typed client (decision 0042): its paths from modules/feeds/openapi.json, made
// into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type FeedsView = components["schemas"]["FeedsView"];
export type KindView = components["schemas"]["KindView"];
export type FeedsSave = components["schemas"]["FeedsSave"];
/** What staff choose, all of it. */
export type Choices = Omit<FeedsSave, "version">;

export const MANAGE = "feeds.feed.manage";
export const PAGE = "/admin/feeds";
export const FEEDS = "/api/feeds/admin/feeds";
export const KEY = ["get", FEEDS] as const;

/** How many a feed may hold, and what's kept when it's another number. */
export const sizes = (most: number): number[] => [...new Set([10, 20, 30, 50, most])].sort((a, b) => a - b);

/** The choices as they stand. */
export const chosen = ({ kinds, whole, most }: FeedsView): Choices => ({
  kinds: kinds.filter((kind) => kind.on).map((kind) => kind.type),
  whole,
  most,
});

/** The choices with one kind put in or taken out. */
export function turned(feeds: FeedsView, type: string, on: boolean): Choices {
  const now = chosen(feeds);
  const others = now.kinds.filter((each) => each !== type);
  return { ...now, kinds: on ? [...others, type] : others };
}
