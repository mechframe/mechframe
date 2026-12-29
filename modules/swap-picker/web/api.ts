// swap-picker's typed client (decision 0042): its paths from
// modules/swap-picker/openapi.json, made into schema.ts by `npm run api:types`.
// No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

type Schemas = components["schemas"];
export type LivePicker = Schemas["LivePicker"];
export type NoPicker = Schemas["NoPicker"];
export type LiveChoice = Schemas["LiveChoice"];
export type SwapNote = Schemas["SwapNote"];
export type SwapPicture = Schemas["SwapPicture"];
export type Held = Schemas["SwapPictureHeld"];
export type AdminPickers = Schemas["AdminPickers"];
export type AdminPicker = Schemas["AdminPicker"];
export type AdminChoice = Schemas["AdminChoice"];
export type ChoiceAbout = Schemas["ChoiceAbout"];
export type PickerPlace = Schemas["PickerPlace"];
export type PickerLack = Schemas["PickerLack"];
export type RenderChoice = Schemas["SwapRenderChoice"];
export type ColorChoice = Schemas["SwapColorChoice"];
export type SwapThing = Schemas["SwapThing"];
export type SwapThingType = Schemas["SwapThingType"];
export type PickerSave = Schemas["PickerSave"];
export type ChoiceIn = Schemas["ChoiceIn"];

/** Whether a place's answer is that it has no picker on the site. */
export function isEmpty(found: LivePicker | NoPicker): found is NoPicker {
  return "empty" in found;
}

/** The two permissions: a draft's words, and what's on the site. */
export const MANAGE = "swap-picker.picker.manage";
export const PUBLISH = "swap-picker.picker.publish";
/** Either opens the admin's pages. */
export const EITHER = { anyOf: [MANAGE, PUBLISH] } as const;

/** Where the reads live, for TanStack Query's keys and invalidation. */
export const PUBLIC_ONE = "/api/swap-picker/pickers/{place}";
export const LIST = "/api/swap-picker/admin/pickers";
export const ONE = "/api/swap-picker/admin/pickers/{place}";
export const GO_LIVE = "/api/swap-picker/admin/pickers/{place}/publish";
export const STILL_RIGHT = "/api/swap-picker/admin/pickers/{place}/still-right";
export const TAKE_DOWN = "/api/swap-picker/admin/pickers/{place}/unpublish";
export const ABOUT = "/api/swap-picker/admin/about";

/** The admin's list, and a place's editor. */
export const ADMIN = "/admin/swap-picker";
export function editorPath(place: string): string {
  return `${ADMIN}/${place}`;
}
