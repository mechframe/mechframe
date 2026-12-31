// galleries' typed client (decision 0042): its paths from modules/galleries/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type LiveAlbum = components["schemas"]["LiveAlbum"];
export type LiveAlbumPage = components["schemas"]["LiveAlbumPage"];
export type GalleryPhoto = components["schemas"]["GalleryPhoto"];
export type Picture = components["schemas"]["GalleryPicture"];
export type AdminAlbum = components["schemas"]["AdminAlbum"];
export type AdminAlbumPage = components["schemas"]["AdminAlbumPage"];
export type AdminPhotos = components["schemas"]["AdminAlbumPhotos"];
export type AdminPhoto = components["schemas"]["AdminPhoto"];
export type NewAlbum = components["schemas"]["NewAlbum"];
export type Change = components["schemas"]["AlbumChange"];
export type Status = AdminAlbum["status"];

export const MANAGE = "galleries.album.manage";
/** media's keys, for what the editor asks of the library. */
export const UPLOAD = "media.image.upload";
export const DESCRIBE = "media.image.manage";

/** Where the reads live, for TanStack Query's keys and invalidation. */
export const PUBLIC_LIST = "/api/galleries/albums";
export const PUBLIC_ONE = "/api/galleries/albums/{slug}";
export const PUBLIC_PHOTOS = "/api/galleries/albums/{slug}/photos";
export const LIST = "/api/galleries/admin/albums";
export const ONE = "/api/galleries/admin/albums/{album_id}";

export function oneKey(id: string) {
  return ["get", ONE, { params: { path: { album_id: id } } }] as const;
}

/** The list's address, an album's page on the site, and its editor. */
export const PHOTOS = "/photos";
export function albumPath(slug: string): string {
  return `${PHOTOS}/${slug}`;
}
export function editorPath(id: string): string {
  return `/admin/galleries/${id}`;
}

/** The most photos an album holds, and the most one request adds (the server's). */
export const MAX_PHOTOS = 500;
export const MAX_ADDED = 100;
export const MAX_CAPTION = 300;
/** The most alt text media keeps. */
export const MAX_ALT = 250;

/** A day in US order, as the server copy writes it: "July 4, 2026". */
export function dayWords(day: string): string {
  const at = new Date(`${day}T00:00:00Z`);
  return Number.isNaN(at.getTime()) ? day : at.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
}

export function countWords(count: number): string {
  return count === 1 ? "1 photo" : `${String(count)} photos`;
}

type Said = { caption: string; picture: { alt: string | null; decorative: boolean } | null };

/** What a photo is in words: its alt text, or its caption; empty for one with neither. */
export function saidOf({ caption, picture }: Said): string {
  return (picture && !picture.decorative ? picture.alt?.trim() : "") || caption;
}

/** A photo's name for a screen reader: its words, or its place in the album, never a file's name. */
export function photoName(photo: Said & { number: number }, count: number): string {
  return saidOf(photo) || `Photo ${String(photo.number)} of ${String(count)}`;
}

/** How an album's state reads in the admin. */
export const STATUS_WORDS: Record<Status, string> = { draft: "Draft", scheduled: "Scheduled", published: "Live" };
