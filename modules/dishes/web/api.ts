// dishes' typed client (decision 0042): its paths from modules/dishes/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type DishCard = components["schemas"]["DishCard"];
export type LiveDish = components["schemas"]["LiveDish"];
export type DishPreview = components["schemas"]["DishPreview"];
export type DishPicture = components["schemas"]["DishPicture"];
export type DishPart = components["schemas"]["DishPart"];
export type DishVersion = components["schemas"]["DishVersion"];
export type AdminDish = components["schemas"]["AdminDish"];
export type Choices = components["schemas"]["DishChoices"];
export type RenderChoice = components["schemas"]["DishRenderChoice"];
export type Held = components["schemas"]["DishPictureHeld"];
export type Change = components["schemas"]["DishChange"];

/** The two permissions: every dish's words and order, and marking one perfected. */
export const MANAGE = "dishes.dish.manage";
export const SIGN_OFF = "dishes.dish.sign_off";
/** Either opens the admin's pages, and a draft on the site's own page. */
export const EITHER = { anyOf: [MANAGE, SIGN_OFF] } as const;

/** Where the reads live, for TanStack Query's keys and invalidation. */
export const PUBLIC_LIST = "/api/dishes/dishes";
export const PUBLIC_ONE = "/api/dishes/dishes/{slug}";
export const PREVIEW = "/api/dishes/admin/preview/{slug}";
export const LIST = "/api/dishes/admin/dishes";
export const ONE = "/api/dishes/admin/dishes/{dish_id}";
export const SIGN = "/api/dishes/admin/dishes/{dish_id}/sign-off";
export const TAKE_DOWN = "/api/dishes/admin/dishes/{dish_id}/take-down";
export const ORDER = "/api/dishes/admin/order";
export const CHOICES = "/api/dishes/admin/choices";

/** The list of dishes, and a dish's page on the site. */
export const DISHES = "/dishes";
export function dishPath(slug: string): string {
  return `${DISHES}/${slug}`;
}

/** The admin's list, and a dish's editor. */
export const ADMIN = "/admin/dishes";
export function editorPath(id: string): string {
  return `${ADMIN}/${id}`;
}
