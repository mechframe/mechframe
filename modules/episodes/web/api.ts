// episodes' typed client (decision 0042): its paths from modules/episodes/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type LiveEpisode = components["schemas"]["LiveEpisode"];
export type EpisodeList = components["schemas"]["EpisodeList"];
export type AdminEpisode = components["schemas"]["AdminEpisode"];
export type AdminAbout = components["schemas"]["AdminEpisodeAbout"];
export type AboutThing = components["schemas"]["EpisodeAboutThing"];
export type AboutType = components["schemas"]["EpisodeAboutType"];
export type Picture = components["schemas"]["EpisodePicture"];
export type NewEpisode = components["schemas"]["NewEpisode"];
export type Change = components["schemas"]["EpisodeChange"];
export type Status = AdminEpisode["status"];

export const MANAGE = "episodes.episode.manage";

/** Where the reads live, for TanStack Query's keys and invalidation. */
export const PUBLIC_LIST = "/api/episodes/episodes";
export const PUBLIC_ONE = "/api/episodes/episodes/{slug}";
export const LIST = "/api/episodes/admin/episodes";
export const ONE = "/api/episodes/admin/episodes/{episode_id}";
export const ABOUT = "/api/episodes/admin/about";

/** The list's address, and an episode's page on the site. */
export const EPISODES = "/episodes";
export function episodePath(slug: string): string {
  return `${EPISODES}/${slug}`;
}

/** A day in US order, as the server copy writes it: "December 14, 2026". */
export function dayWords(day: string): string {
  const at = new Date(`${day}T00:00:00Z`);
  return Number.isNaN(at.getTime()) ? day : at.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
}

/** How an episode's state reads in the admin; a live one needs no pill. */
export const STATUS_WORDS: Record<Status, string> = { draft: "Draft", scheduled: "Scheduled", published: "Live" };
