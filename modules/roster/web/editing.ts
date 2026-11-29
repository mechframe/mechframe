// A profile's form and what a save sends (`dev plans/contracts/roster.md` §2): the
// profile as its fields hold it, the changes from what's saved, and the three-way
// merge a save someone else got to first asks for (portfolio's pattern,
// `modules/portfolio/web/editing.ts`).
import type { FieldConflict, SettingsConflict } from "@/kernel";

import type { AdminProfile, AdminWork, Change, Photo } from "./api";

export type Form = {
  name: string;
  slug: string;
  line: string;
  /** Disciplines' slugs, in the order chosen. */
  disciplines: string[];
  bio: string;
  badge: string;
  photo: Photo | null;
  /** As typed, in order; an empty one is left out. */
  links: string[];
  work: AdminWork[];
  /** The account's id; "" for none. */
  user_id: string;
  shown: boolean;
  on_ring: boolean;
};

export type FormField = keyof Form;

export const LABELS: Record<FormField, string> = {
  name: "Name",
  slug: "Address",
  line: "What they do",
  disciplines: "Disciplines",
  bio: "Bio",
  badge: "Badge",
  photo: "Photo",
  links: "Links",
  work: "On this page",
  user_id: "Account",
  shown: "Show on the Collective page",
  on_ring: "Show on the homepage ring",
};

/** What only staff holding `roster.profile.manage` change (decision 0076). */
export const STAFF_FIELDS: ReadonlySet<FormField> = new Set<FormField>(["name", "slug", "badge", "user_id", "shown", "on_ring"]);

/** A slug: lowercase letters and digits, single hyphens between (the server's rule). */
export const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
export const MAX_SLUG = 120;
export const MAX_NAME = 120;
export const MAX_LINE = 80;
export const MAX_BIO = 2000;
export const MAX_BADGE = 30;
export const MAX_LINKS = 8;
export const MAX_WORK = 48;
export const MIN_PHOTO = 600;

export function formOf(profile: AdminProfile): Form {
  return {
    name: profile.name,
    slug: profile.slug,
    line: profile.line,
    disciplines: profile.disciplines.map((each) => each.slug),
    bio: profile.bio,
    badge: profile.badge,
    photo: profile.picture ?? null,
    links: profile.links.map((each) => each.url),
    work: profile.work,
    user_id: profile.account?.id ?? "",
    shown: profile.shown,
    on_ring: profile.on_ring,
  };
}

function keyOf(field: FormField, value: Form[FormField]): string {
  if (field === "photo") return (value as Photo | null)?.id ?? "";
  if (field === "disciplines") return [...(value as string[])].sort().join(" ");
  if (field === "links") return (value as string[]).map((each) => each.trim()).filter(Boolean).join(" ");
  if (field === "work") return (value as AdminWork[]).map((each) => `${each.type}:${each.id}`).join(" ");
  if (typeof value === "boolean") return value ? "1" : "0";
  return (value as string).trim();
}

export function same(field: FormField, a: Form[FormField], b: Form[FormField]): boolean {
  return keyOf(field, a) === keyOf(field, b);
}

/** The fields the person changed from `base`. */
export function changed(form: Form, base: Form): FormField[] {
  return (Object.keys(form) as FormField[]).filter((field) => !same(field, form[field], base[field]));
}

/** What a save sends for `fields` of `form`: the photo by its id, the work as references. */
export function body(form: Form, fields: readonly FormField[]): Omit<Change, "version"> {
  const sent: Record<string, unknown> = {};
  for (const field of fields) {
    if (field === "photo") sent.photo_id = form.photo?.id ?? null;
    else if (field === "user_id") sent.user_id = form.user_id || null;
    else if (field === "links") sent.links = form.links.map((each) => each.trim()).filter(Boolean);
    else if (field === "work") sent.work = form.work.map((each) => ({ type: each.type, id: each.id }));
    else if (field === "disciplines") sent.disciplines = form.disciplines;
    else if (field === "shown" || field === "on_ring") sent[field] = form[field];
    else sent[field] = form[field].trim();
  }
  return sent;
}

/** What the person's own client checks before a save. */
export function problems(form: Form): Partial<Record<FormField, string>> {
  const found: Partial<Record<FormField, string>> = {};
  if (!form.name.trim()) found.name = "A member needs a name.";
  const slug = form.slug.trim();
  if (!SLUG.test(slug) || slug.length > MAX_SLUG) {
    found.slug = "An address is lowercase letters, digits and single hyphens, such as j-tone.";
  }
  const links = form.links.map((each) => each.trim()).filter(Boolean);
  if (links.length > MAX_LINKS) found.links = `A member has ${String(MAX_LINKS)} links at most.`;
  // Anchored, with no address before the host, as the server has it (cubic on #177).
  else if (links.some((each) => each.length > 500 || !/^https:\/\/[^\s/\\@?#]+\.[^\s/\\@?#]+(?:[/?#]\S*)?$/i.test(each))) found.links = "Each link is an address starting https://.";
  if (form.work.length > MAX_WORK) found.work = `A member's page lists ${String(MAX_WORK)} at most.`;
  return found;
}

/**
 * A save someone else got to first, as the kit's SaveConflict reads it: each
 * field both changed since `base`, to different values. Fields only they
 * changed are theirs, and only you, yours, with nothing to ask.
 */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: AdminProfile, fields: readonly FormField[] = changed(mine, base)): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields
    .filter((field) => !same(field, now[field], base[field]) && !same(field, now[field], mine[field]))
    .map((field) => ({ field, yours: mine[field], theirs: now[field] }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/** The form to save again: theirs, with each field the person changed kept as theirs only where they chose so. */
export function merged(base: Form, mine: Form, theirs: AdminProfile, keepTheirs: ReadonlySet<string>, fields: readonly FormField[] = changed(mine, base)): Form {
  const next: Form = { ...formOf(theirs) };
  for (const field of fields) {
    if (!keepTheirs.has(field)) (next as Record<FormField, unknown>)[field] = mine[field];
  }
  return next;
}

/** A value of a field as the conflict panel says it. */
export function said(field: FormField, value: unknown, names: ReadonlyMap<string, string>): string {
  if (field === "photo") return value ? "A photo" : "No photo";
  if (field === "shown" || field === "on_ring") return value ? "Yes" : "No";
  if (field === "disciplines") return (value as string[]).map((each) => names.get(each) ?? each).join(", ") || "None";
  if (field === "links") return (value as string[]).filter(Boolean).join(", ") || "None";
  if (field === "work") return (value as AdminWork[]).map((each) => each.title || "Gone from the site").join(", ") || "Nothing";
  const text = typeof value === "string" ? value : "";
  if (field === "user_id") return names.get(text) ?? (text ? "An account" : "No account");
  return text || "None";
}

/** The slug a name spells, as the server makes it: "Lil' Ma" is lil-ma. */
export function slugFor(name: string): string {
  return name
    .replace(/['’]/g, "")
    .normalize("NFKD")
    .replace(/\p{M}/gu, "") // every combining mark, as the server drops them (cubic on #177)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, MAX_SLUG)
    .replace(/-+$/, "");
}
