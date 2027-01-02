// nutrition-facts' typed client (decision 0042): its paths from
// modules/nutrition-facts/openapi.json, made into schema.ts by `npm run
// api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type LivePanel = components["schemas"]["LivePanel"];
export type PanelRow = components["schemas"]["PanelRow"];
export type PanelSource = components["schemas"]["PanelSource"];
export type SourceKind = PanelSource["kind"];
/** A source as the editor has it: its kind may not be picked yet. */
export type DraftSource = components["schemas"]["PanelSourceDraft"];
export type AdminPanel = components["schemas"]["AdminPanel"];
export type PanelSummary = components["schemas"]["PanelSummary"];
export type PanelAbout = components["schemas"]["PanelAbout"];
export type Nutrient = components["schemas"]["Nutrient"];
export type PanelChoice = components["schemas"]["PanelChoice"];
export type PanelType = components["schemas"]["PanelType"];
export type Change = components["schemas"]["PanelChange"];
export type Missing = AdminPanel["missing"][number];

/** The two permissions: every draft, and what's on the site. */
export const MANAGE = "nutrition-facts.panel.manage";
export const PUBLISH = "nutrition-facts.panel.publish";
/** Either opens the admin's pages. */
export const EITHER = { anyOf: [MANAGE, PUBLISH] } as const;

/** Where the reads live, for TanStack Query's keys and invalidation. */
export const PUBLIC_LIST = "/api/nutrition-facts/panels";
export const NUTRIENTS = "/api/nutrition-facts/admin/nutrients";
export const LIST = "/api/nutrition-facts/admin/panels";
export const ONE = "/api/nutrition-facts/admin/panels/{panel_id}";
export const GO_LIVE = "/api/nutrition-facts/admin/panels/{panel_id}/publish";
export const STILL_RIGHT = "/api/nutrition-facts/admin/panels/{panel_id}/still-right";
export const TAKE_DOWN = "/api/nutrition-facts/admin/panels/{panel_id}/unpublish";
export const ABOUT = "/api/nutrition-facts/admin/about";

/** The admin's list, and a panel's editor. */
export const ADMIN = "/admin/nutrition-facts";
export function editorPath(id: string): string {
  return `${ADMIN}/${id}`;
}

/** What a panel is for, in the admin's words: its name, or why it has none. */
export function aboutWords(about: Pick<PanelAbout, "title" | "state">): string {
  if (about.state === "gone") return "Something that's been deleted";
  return about.title ?? "Something from a feature that's off";
}

const LACKS: Record<Missing, string> = {
  about: "something to be for",
  serving: "a serving size",
  source: "a complete source",
  calories: "its calories",
};

/** What a panel still needs, as a phrase: "a serving size and its calories"; empty for none. */
export function missingWords(missing: readonly Missing[]): string {
  const words = missing.map((each) => LACKS[each]);
  const last = words.pop();
  if (last === undefined) return "";
  return words.length > 0 ? `${words.join(", ")} and ${last}` : last;
}
