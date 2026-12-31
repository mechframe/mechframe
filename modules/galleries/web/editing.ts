// The editor's words and what a save sends (`dev plans/contracts/galleries.md`
// §2): the album as its fields hold it, the changes from what's saved, and the
// three-way merge a save someone else got to first asks for (episodes' pattern,
// `modules/episodes/web/editing.ts`). Its photos aren't here: they're saved as
// they're changed (`uploads.ts`).
import type { FieldConflict, SettingsConflict } from "@/kernel";

import { dayWords, type AdminAlbum, type AdminPhoto, type Change } from "./api";

export type Form = {
  title: string;
  /** A day, 2026-07-04. */
  date: string;
  place: string;
  credit: string;
  about: string;
  slug: string;
};

export type FormField = keyof Form;

export const LABELS: Record<FormField, string> = {
  title: "Title",
  date: "Date",
  place: "Place",
  credit: "Photos by",
  about: "Words",
  slug: "Address",
};

/** A slug: lowercase letters and digits, single hyphens between (the server's rule). */
export const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
export const MAX_SLUG = 120;
export const MAX_TITLE = 200;
export const MAX_LINE = 120;
export const MAX_ABOUT = 2000;

/** Today where the person is, as a day field holds it. */
export function today(now: Date = new Date()): string {
  const two = (value: number) => String(value).padStart(2, "0");
  return `${String(now.getFullYear())}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

export function formOf({ title, date, place, credit, about, slug }: AdminAlbum): Form {
  return { title, date, place, credit, about, slug };
}

export function same(a: string, b: string): boolean {
  return a.trim() === b.trim();
}

/** The fields the person changed from `base`. */
export function changed(form: Form, base: Form): FormField[] {
  return (Object.keys(form) as FormField[]).filter((field) => !same(form[field], base[field]));
}

/** What a save sends for `fields` of `form`. */
export function body(form: Form, fields: readonly FormField[]): Omit<Change, "version"> {
  return Object.fromEntries(fields.map((field) => [field, form[field].trim()]));
}

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** What the person's own browser checks before a save. */
export function problems(form: Form): Partial<Record<FormField, string>> {
  const found: Partial<Record<FormField, string>> = {};
  if (!form.title.trim()) found.title = "An album needs a title.";
  if (!DAY.test(form.date)) found.date = "An album needs its date.";
  if (!SLUG.test(form.slug.trim()) || form.slug.trim().length > MAX_SLUG) {
    found.slug = "An address is lowercase letters, digits and single hyphens, such as summer-show.";
  }
  return found;
}

/**
 * A save someone else got to first, as the kit's SaveConflict reads it: each
 * field both changed since `base`, to different values. Fields only they
 * changed are theirs, and only you, yours, with nothing to ask.
 */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: AdminAlbum, fields: readonly FormField[] = changed(mine, base)): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields
    .filter((field) => !same(now[field], base[field]) && !same(now[field], mine[field]))
    .map((field) => ({ field, yours: mine[field], theirs: now[field] }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/** The form to save again: theirs, with each field the person changed kept as theirs only where they chose so. */
export function merged(base: Form, mine: Form, theirs: AdminAlbum, keepTheirs: ReadonlySet<string>, fields: readonly FormField[] = changed(mine, base)): Form {
  const next: Form = { ...formOf(theirs) };
  for (const field of fields) {
    if (!keepTheirs.has(field)) next[field] = mine[field];
  }
  return next;
}

/** A value of a field as the conflict panel says it. */
export function said(field: FormField, value: unknown): string {
  const text = typeof value === "string" ? value : "";
  return (field === "date" ? dayWords(text) : text) || "Nothing";
}

/** Files in the order of their names, as a camera numbers them: IMG_9 before IMG_10. */
const byName = new Intl.Collator("en", { numeric: true, sensitivity: "base" });
export function inOrder(files: readonly File[]): File[] {
  return [...files].sort((a, b) => byName.compare(a.name, b.name));
}

/** `photos` with those named moved together before `before`, or to the end, numbered again, as the server does it. */
export function moved(photos: readonly AdminPhoto[], ids: ReadonlySet<string>, before: string | null): AdminPhoto[] {
  const moving = photos.filter((photo) => ids.has(photo.id));
  const staying = photos.filter((photo) => !ids.has(photo.id));
  const at = before === null ? staying.length : staying.findIndex((photo) => photo.id === before);
  if (at < 0) return [...photos];
  return [...staying.slice(0, at), ...moving, ...staying.slice(at)].map((photo, index) => ({ ...photo, number: index + 1 }));
}

/** Whether two lists have the same photos in the same order. */
export function sameOrder(a: readonly AdminPhoto[], b: readonly AdminPhoto[]): boolean {
  return a.length === b.length && a.every((photo, index) => photo.id === b[index]?.id);
}
