// The editor's form and what a save sends (`dev plans/contracts/episodes.md` §2):
// the episode as its fields hold it, the changes from what's saved, and the
// three-way merge a save someone else got to first asks for (portfolio's pattern,
// `modules/portfolio/web/editing.ts`).
import type { FieldConflict, SettingsConflict } from "@/kernel";
import { youtubeId } from "@/modules/embeds/public";

import { dayWords, type AdminAbout, type AdminEpisode, type Change, type NewEpisode, type Picture } from "./api";

/** The thing an episode is about, as the field shows it. */
export type AboutValue = Pick<AdminAbout, "type" | "id" | "title" | "state">;

export type Form = {
  /** As pasted. */
  video_url: string;
  title: string;
  /** A day, 2026-12-14. */
  date: string;
  summary: string;
  about: AboutValue | null;
  picture: Picture | null;
  slug: string;
};

export type FormField = keyof Form;

export const LABELS: Record<FormField, string> = {
  video_url: "YouTube link",
  title: "Title",
  date: "Date",
  summary: "Summary",
  about: "About",
  picture: "Picture",
  slug: "Address",
};

/** A slug: lowercase letters and digits, single hyphens between (the server's rule). */
export const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
export const MAX_SLUG = 120;
export const MAX_TITLE = 200;
export const MAX_SUMMARY = 2000;

/** Today where the person is, as a day field holds it. */
export function today(now: Date = new Date()): string {
  const two = (value: number) => String(value).padStart(2, "0");
  return `${String(now.getFullYear())}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

export function blank(now?: Date): Form {
  return { video_url: "", title: "", date: today(now), summary: "", about: null, picture: null, slug: "" };
}

export function formOf(episode: AdminEpisode): Form {
  return {
    video_url: episode.video.url,
    title: episode.title,
    date: episode.date,
    summary: episode.summary,
    about: episode.about,
    picture: episode.picture,
    slug: episode.slug,
  };
}

function keyOf(field: FormField, value: Form[FormField]): string {
  if (field === "picture") return (value as Picture | null)?.id ?? "";
  if (field === "about") {
    const about = value as AboutValue | null;
    return about ? `${about.type}:${about.id}` : "";
  }
  // Two links to one video are the same link.
  if (field === "video_url") return youtubeId((value as string).trim()) ?? (value as string).trim();
  return (value as string).trim();
}

export function same(field: FormField, a: Form[FormField], b: Form[FormField]): boolean {
  return keyOf(field, a) === keyOf(field, b);
}

/** The fields the person changed from `base`. */
export function changed(form: Form, base: Form): FormField[] {
  return (Object.keys(form) as FormField[]).filter((field) => !same(field, form[field], base[field]));
}

/** The link as the server takes it: the video's watch address, from a bare id too. */
function watchLink(typed: string): string {
  const id = youtubeId(typed);
  return id ? `https://www.youtube.com/watch?v=${id}` : typed.trim();
}

/** What a save sends for `fields` of `form`: the thing and the picture by their ids, null for none. */
export function body(form: Form, fields: readonly FormField[]): Omit<Change, "version"> {
  const sent: Omit<Change, "version"> = {};
  for (const field of fields) {
    if (field === "picture") sent.image_id = form.picture?.id ?? null;
    else if (field === "about") sent.about = form.about ? { type: form.about.type, id: form.about.id } : null;
    else if (field === "video_url") sent.video_url = watchLink(form.video_url);
    else sent[field] = form[field].trim();
  }
  return sent;
}

/** What a new episode sends: its address only when the person typed one. */
export function created(form: Form, slugTyped: boolean): NewEpisode {
  const { slug, ...rest } = form;
  const sent = body(form, Object.keys(rest) as FormField[]);
  return { ...sent, title: form.title.trim(), video_url: watchLink(form.video_url), ...(slugTyped && slug ? { slug } : {}) } as NewEpisode;
}

/** The slug a title spells, as the server makes it: "Don't stop" is dont-stop. */
export function slugFor(title: string): string {
  return title
    .replace(/['’]/g, "")
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, MAX_SLUG)
    .replace(/-+$/, "");
}

/** What the link field says under itself: what it found, or what to paste. */
export function linkWords(link: string): string {
  if (!link.trim()) return "Paste the video's link from YouTube.";
  return youtubeId(link.trim()) ? "A video on YouTube." : "That isn't a link to one YouTube video.";
}

/** What the person's own browser checks before a save. */
export function problems(form: Form, isNew: boolean): Partial<Record<FormField, string>> {
  const found: Partial<Record<FormField, string>> = {};
  if (!youtubeId(form.video_url.trim())) found.video_url = form.video_url.trim() ? linkWords(form.video_url) : "An episode needs its video's link.";
  if (!form.title.trim()) found.title = "An episode needs a title.";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.date)) found.date = "An episode needs its date.";
  const fromTitle = isNew && form.slug === "";
  if (!fromTitle && (!SLUG.test(form.slug) || form.slug.length > MAX_SLUG)) {
    found.slug = "An address is lowercase letters, digits and single hyphens, such as banana-bread.";
  }
  return found;
}

/**
 * A save someone else got to first, as the kit's SaveConflict reads it: each
 * field both changed since `base`, to different values. Fields only they
 * changed are theirs, and only you, yours, with nothing to ask.
 */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: AdminEpisode, fields: readonly FormField[] = changed(mine, base)): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields
    .filter((field) => !same(field, now[field], base[field]) && !same(field, now[field], mine[field]))
    .map((field) => ({ field, yours: mine[field], theirs: now[field] }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/** The form to save again: theirs, with each field the person changed kept as theirs only where they chose so. */
export function merged(base: Form, mine: Form, theirs: AdminEpisode, keepTheirs: ReadonlySet<string>, fields: readonly FormField[] = changed(mine, base)): Form {
  const next: Form = { ...formOf(theirs) };
  for (const field of fields) {
    if (!keepTheirs.has(field)) (next as Record<FormField, unknown>)[field] = mine[field];
  }
  return next;
}

/** What an episode is about, in the admin's words: its name, and why the site doesn't show it. */
export function aboutWords(about: Pick<AboutValue, "title" | "state">): string {
  if (about.state === "gone") return "Something that's been deleted";
  if (about.title === null) return "Something from a feature that's off";
  return about.state === "hidden" ? `${about.title} (not on the site yet)` : about.title;
}

/** A value of a field as the conflict panel says it. */
export function said(field: FormField, value: unknown): string {
  if (field === "picture") return value ? ((value as Picture).alt ?? "A picture") : "No picture";
  if (field === "about") return value ? aboutWords(value as AboutValue) : "Nothing";
  const text = typeof value === "string" ? value : "";
  return (field === "date" ? dayWords(text) : text) || "Nothing";
}
