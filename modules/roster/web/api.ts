// roster's typed client (decision 0042): its paths from modules/roster/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type MemberCard = components["schemas"]["MemberCard"];
export type MemberCards = components["schemas"]["MemberCards"];
export type Member = components["schemas"]["Member"];
export type MemberMoved = components["schemas"]["MemberMoved"];
export type MemberLink = components["schemas"]["MemberLink"];
export type Photo = components["schemas"]["MemberPhoto"];
export type Discipline = components["schemas"]["MemberDiscipline"];
export type AdminDiscipline = components["schemas"]["AdminMemberDiscipline"];
export type WorkTab = components["schemas"]["WorkTab"];
export type WorkItem = components["schemas"]["WorkItem"];
export type AdminProfile = components["schemas"]["AdminProfile"];
export type AdminProfileList = components["schemas"]["AdminProfileList"];
export type AdminWork = components["schemas"]["AdminWork"];
export type AccountChoice = components["schemas"]["AccountChoice"];
export type WorkKind = components["schemas"]["WorkKind"];
export type Change = components["schemas"]["ProfileChange"];
export type NewProfile = components["schemas"]["NewProfile"];

/** The two permissions (decision 0076): your own profile, and every profile. */
export const EDIT = "roster.profile.edit";
export const MANAGE = "roster.profile.manage";

/** Where the reads live, for TanStack Query's keys and invalidation. */
export const LIST = "/api/roster/admin/profiles";
export const ONE = "/api/roster/admin/profiles/{profile_id}";
export const ORDER = "/api/roster/admin/order";
export const ACCOUNTS = "/api/roster/admin/accounts";
export const DISCIPLINES = "/api/roster/admin/disciplines";
export const KINDS = "/api/roster/admin/kinds";
export const PICK = "/api/roster/admin/pick";
export const PUBLIC_LIST = "/api/roster/profiles";
export const PUBLIC_ONE = "/api/roster/profiles/{slug}";
export const PUBLIC_DISCIPLINES = "/api/roster/disciplines";
export const PAGE = "/api/roster/page";

/** The Collective page, and a member's page on the site. */
export const COLLECTIVE = "/collective";
export function pathOf(slug: string): string {
  return `${COLLECTIVE}/${slug}`;
}

/** A member's initials, for a card or chip with no photo yet: "J Tone" is JT, "N33kNow" N3. */
export function initialsOf(name: string): string {
  const words = name.replace(/['’]/g, "").split(/\s+/).filter(Boolean);
  const [first, second] = words;
  // By code point, so a name that starts with an emoji keeps it whole (cubic on #177).
  if (first !== undefined && second !== undefined) return `${Array.from(first)[0] ?? ""}${Array.from(second)[0] ?? ""}`.toUpperCase();
  return Array.from(first ?? "").slice(0, 2).join("").toUpperCase();
}

/** Whether a member's answer is the move an old slug left. */
export function isMoved(found: Member | MemberMoved): found is MemberMoved {
  return "moved_to" in found;
}
