// A dish's form and what a save sends (`dev plans/contracts/dishes.md` §2): the
// dish as its fields hold it, the changes from what's saved, and the three-way
// merge a save someone else got to first asks for (roster's pattern,
// `modules/roster/web/editing.ts`). A part and a version carry a key of the
// form's own, so moving one keeps what's typed in it; a version also carries its
// id, which every save sends back, since other modules point at it.
import type { FieldConflict, SettingsConflict } from "@/kernel";

import type { AdminDish, Change, DishPicture, Held } from "./api";

/** A picture as the form holds it: what a save sends, and what to draw of it (null once it's gone). */
export type Chosen = { choice: Held; shown: DishPicture | null };
export type PartForm = { key: string; name: string; job: string; picture: Chosen | null };
export type VersionForm = { key: string; id: string | null; name: string; change: string };

export type Form = {
  name: string;
  slug: string;
  tagline: string;
  summary: string;
  picture: Chosen | null;
  parts: PartForm[];
  versions: VersionForm[];
  allergens: string;
  /** A colour's and a home page place's key; "" for none. */
  color: string;
  home: string;
};

export type FormField = keyof Form;

export const LABELS: Record<FormField, string> = {
  name: "Name",
  slug: "Address",
  tagline: "Tagline",
  summary: "Summary",
  picture: "Picture",
  parts: "What's in it",
  versions: "Versions",
  allergens: "Allergens",
  color: "Color",
  home: "On the home page",
};

/** A slug: lowercase letters and digits, single hyphens between (the server's rule). */
export const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
export const MAX_SLUG = 120;
export const MAX_NAME = 80;
export const MAX_TAGLINE = 160;
export const MAX_SUMMARY = 600;
export const MAX_JOB = 160;
export const MAX_CHANGE = 200;
export const MAX_ALLERGENS = 500;
export const MAX_PARTS = 12;
export const MAX_VERSIONS = 12;

let made = 0;
/** A key no other part or version of the form has. */
export function newKey(): string {
  made += 1;
  return `new-${String(made)}`;
}

function chosen(shown: DishPicture | null, choice: Held | null): Chosen | null {
  return choice ? { shown, choice } : null;
}

/** The dish as its fields hold it; the keys of `like`'s parts and versions, in order, where there is one. */
export function formOf(dish: AdminDish, like?: Form): Form {
  return {
    name: dish.name,
    slug: dish.slug,
    tagline: dish.tagline,
    summary: dish.summary,
    picture: chosen(dish.picture, dish.choice),
    parts: dish.parts.map((each, index) => ({
      key: like?.parts[index]?.key ?? newKey(),
      name: each.name,
      job: each.job,
      picture: chosen(each.picture, each.choice),
    })),
    versions: dish.versions.map((each, index) => ({ key: like?.versions[index]?.key ?? newKey(), id: each.id, name: each.name, change: each.change })),
    allergens: dish.allergens,
    color: dish.color ?? "",
    home: dish.home ?? "",
  };
}

/** A picture as a save names it. */
export function sentPicture(picture: Chosen | null): Change["picture"] {
  if (!picture) return null;
  const { render, image_id, blink_image_id } = picture.choice;
  if (render) return { render };
  return { image_id, ...(blink_image_id ? { blink_image_id } : {}) };
}

function sentPart(part: PartForm) {
  return { name: part.name.trim(), job: part.job.trim(), picture: sentPicture(part.picture) };
}

function keyOf(field: FormField, value: Form[FormField]): string {
  if (field === "picture") return JSON.stringify(sentPicture(value as Chosen | null));
  if (field === "parts") return JSON.stringify((value as PartForm[]).map(sentPart));
  if (field === "versions") return JSON.stringify((value as VersionForm[]).map((each) => [each.id, each.name.trim(), each.change.trim()]));
  return (value as string).trim();
}

export function same(field: FormField, a: Form[FormField], b: Form[FormField]): boolean {
  return keyOf(field, a) === keyOf(field, b);
}

/** The fields the person changed from `base`. */
export function changed(form: Form, base: Form): FormField[] {
  return (Object.keys(form) as FormField[]).filter((field) => !same(field, form[field], base[field]));
}

/**
 * What a save sends for `fields` of `form`, onto the dish `onto`: a version goes
 * with its id, or as a new one when someone deleted it meanwhile.
 */
export function body(form: Form, fields: readonly FormField[], onto: AdminDish): Omit<Change, "version"> {
  const has = new Set(onto.versions.map((each) => each.id));
  const sent: Record<string, unknown> = {};
  for (const field of fields) {
    if (field === "picture") sent.picture = sentPicture(form.picture);
    else if (field === "parts") sent.parts = form.parts.map(sentPart);
    else if (field === "versions") {
      sent.versions = form.versions.map((each) => ({
        ...(each.id !== null && has.has(each.id) ? { id: each.id } : {}),
        name: each.name.trim(),
        change: each.change.trim(),
      }));
    } else if (field === "color" || field === "home") sent[field] = form[field] || null;
    else sent[field] = form[field].trim();
  }
  return sent;
}

/**
 * The form once the server answered `dish` to a save of `sent`: its answer, with
 * whatever was typed since kept as typed. A version made by that save takes the
 * id it was given, so the next save changes it and doesn't make another.
 */
export function settled(now: Form, sent: Form, dish: AdminDish): Form {
  const answer = formOf(dish, sent);
  const ids = new Map(answer.versions.map((each) => [each.key, each.id]));
  const kept: Form = { ...now, versions: now.versions.map((each) => ({ ...each, id: ids.get(each.key) ?? each.id })) };
  const next: Form = { ...answer };
  for (const field of changed(now, sent)) (next as Record<FormField, unknown>)[field] = kept[field];
  return next;
}

const NEEDS = {
  summary: "A dish on the site needs a summary.",
  picture: "A dish on the site needs a picture.",
  allergens: "A dish on the site needs its allergen line.",
} as const;

/** What the person's own client checks before a save; a dish on the site keeps the three things it needs. */
export function problems(form: Form, published: boolean): Partial<Record<FormField, string>> {
  const found: Partial<Record<FormField, string>> = {};
  if (!form.name.trim()) found.name = "A dish needs a name.";
  const slug = form.slug.trim();
  if (!SLUG.test(slug) || slug.length > MAX_SLUG) found.slug = "An address is lowercase letters, digits and single hyphens, such as tomato-tart.";
  if (form.parts.some((each) => !each.name.trim())) found.parts = "Each part needs a name.";
  if (form.versions.some((each) => !each.name.trim())) found.versions = "Each version needs a name.";
  if (published) {
    if (!form.summary.trim()) found.summary = NEEDS.summary;
    // One the site has dropped since is still its picture: it doesn't hold up another field's save.
    if (!form.picture) found.picture = NEEDS.picture;
    if (!form.allergens.trim()) found.allergens = NEEDS.allergens;
  }
  return found;
}

/** What a sign-off still needs, in words: the server's `missing`. */
export function missingWords(missing: readonly string[]): string[] {
  const words: Record<string, string> = { summary: "a summary", picture: "a picture", allergens: "the allergen line" };
  return missing.map((each) => words[each] ?? each);
}

/**
 * A save someone else got to first, as the kit's SaveConflict reads it: each
 * field both changed since `base`, to different values. Fields only they
 * changed are theirs, and only you, yours, with nothing to ask.
 */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: AdminDish, fields: readonly FormField[] = changed(mine, base)): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields
    .filter((field) => !same(field, now[field], base[field]) && !same(field, now[field], mine[field]))
    .map((field) => ({ field, yours: mine[field], theirs: now[field] }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/** The form to save again: theirs, with each field the person changed, but where they chose to keep theirs. */
export function merged(base: Form, mine: Form, theirs: AdminDish, keepTheirs: ReadonlySet<string>, fields: readonly FormField[] = changed(mine, base)): Form {
  const next: Form = { ...formOf(theirs) };
  for (const field of fields) {
    if (!keepTheirs.has(field)) (next as Record<FormField, unknown>)[field] = mine[field];
  }
  return next;
}

/** A value of a field as the conflict panel says it. */
export function said(field: FormField, value: unknown, names: ReadonlyMap<string, string>): string {
  if (field === "picture") {
    const picture = value as Chosen | null;
    if (!picture) return "No picture";
    return picture.choice.render ? (names.get(picture.choice.render) ?? "A picture from the site") : "A photo";
  }
  if (field === "parts" || field === "versions") return (value as { name: string }[]).map((each) => each.name.trim() || "Unnamed").join(", ") || "None";
  const text = typeof value === "string" ? value : "";
  if (field === "color" || field === "home") return names.get(`${field}:${text}`) ?? (text || "None");
  return text || "None";
}

/** `items` with the one at `from` moved to `to`. */
export function moved<T>(items: readonly T[], from: number, to: number): T[] {
  const next = [...items];
  if (to < 0 || to >= next.length) return next;
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}
