// The beat editor's form and what a save sends (`dev plans/contracts/licensing.md`
// §2): the beat as its fields hold it, the changes from what's saved, and the
// three-way merge a save someone else got to first asks for (shop's pattern).
// The makers and the prices are a field each: a save sends either whole.
import type { FieldConflict, SettingsConflict } from "@/kernel";

import { amountFrom, amountText, badPrice, money, type Beat, type BeatChange, type NewBeat, type Picture, type StoreTier } from "./admin";

export const MAX_TITLE = 200;
export const MAX_SLUG = 120;
export const MAX_KEY = 20;
export const MAX_NAME = 200;
export const MAX_MOODS = 10;
/** People a beat names, and characters in a mood: the server's own limits. */
export const MAX_MAKERS = 20;
export const MAX_TERM = 80;
export const MIN_BPM = 20;
export const MAX_BPM = 400;
export const MAX_AMOUNT = 99_999_999;
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
/** The store's own pages stand at these. */
const RESERVED = ["thanks", "files"];

/** A genre or a mood; its slug is "" while its words can't make one, which `problems` says. */
export type Term = { slug: string; label: string };
export type Cover = { id: string; picture: Picture | null };
/** Someone who made it, and their share as typed. */
export type Maker = { key: string; name: string; share: string };

export type Form = {
  title: string;
  slug: string;
  /** As typed: "92". */
  bpm: string;
  key: string;
  /** A genre's slug; "" for none. */
  genre: string;
  moods: Term[];
  cover: Cover | null;
  splits: Maker[];
  /** By the license's key, as typed: "600.00"; blank for the license's own. */
  prices: Record<string, string>;
};

export type FormField = keyof Form;
/** The licenses on sale, as the price fields need them. */
export type Sells = readonly Pick<StoreTier, "key" | "name" | "price" | "per_work">[];

export const LABELS: Record<FormField, string> = {
  title: "Title",
  slug: "Address",
  bpm: "Tempo",
  key: "Key",
  genre: "Genre",
  moods: "Moods",
  cover: "Cover",
  splits: "Who made it",
  prices: "Prices",
};

let made = 0;
/** The next maker's row: the first starts with the whole of it. */
export function newMaker(share = ""): Maker {
  made += 1;
  return { key: `maker-${String(made)}`, name: "", share };
}

export function blank(): Form {
  return { title: "", slug: "", bpm: "", key: "", genre: "", moods: [], cover: null, splits: [], prices: {} };
}

export function formOf(beat: Beat): Form {
  return {
    title: beat.title,
    slug: beat.slug,
    bpm: beat.bpm === null ? "" : String(beat.bpm),
    key: beat.key ?? "",
    genre: beat.genre?.slug ?? "",
    moods: beat.moods.map((each) => ({ slug: each.slug, label: each.label })),
    cover: beat.cover_id ? { id: beat.cover_id, picture: beat.cover } : null,
    splits: beat.splits.map((each, at) => ({ key: `saved-${String(at)}`, name: each.name, share: String(each.share) })),
    prices: Object.fromEntries(Object.entries(beat.prices).map(([key, amount]) => [key, amountText(amount, beat.currency)])),
  };
}

function typed(prices: Form["prices"]): [string, string][] {
  return Object.entries(prices)
    .filter(([, text]) => text.trim() !== "")
    .sort(([a], [b]) => a.localeCompare(b));
}

function keyOf(field: FormField, value: Form[FormField]): string {
  switch (field) {
    case "moods":
      return (value as Term[]).map((each) => each.slug || each.label).join(",");
    case "cover":
      return (value as Cover | null)?.id ?? "";
    case "splits":
      return JSON.stringify((value as Maker[]).map((each) => [each.name.trim(), each.share.trim()]));
    case "prices":
      // Only to tell one price typed two ways ("50" and "50.00") from two: any one currency does.
      return JSON.stringify(typed(value as Form["prices"]).map(([key, text]) => [key, amountFrom(text, "usd") ?? text.trim()]));
    default:
      return (value as string).trim();
  }
}

export function same(field: FormField, a: Form[FormField], b: Form[FormField]): boolean {
  return keyOf(field, a) === keyOf(field, b);
}

/** The fields the person changed from `base`. */
export function changed(form: Form, base: Form): FormField[] {
  return (Object.keys(form) as FormField[]).filter((field) => !same(field, form[field], base[field]));
}

/** What a save sends for `fields` of `form`. A price for a license no longer on sale is left out: the server knows none. */
export function body(form: Form, fields: readonly FormField[], sells: Sells, currency: string): BeatChange {
  const sent: BeatChange = {};
  for (const field of fields) {
    switch (field) {
      case "title":
        sent.title = form.title.trim();
        break;
      case "slug":
        if (form.slug.trim()) sent.slug = form.slug.trim(); // empty, a new beat's comes from its title
        break;
      case "bpm":
        sent.bpm = form.bpm.trim() === "" ? null : Number(form.bpm);
        break;
      case "key":
        sent.key = form.key.trim() || null;
        break;
      case "genre":
        sent.genre = form.genre || null;
        break;
      case "moods":
        sent.moods = form.moods.map((each) => each.slug);
        break;
      case "cover":
        sent.cover = form.cover?.id ?? null;
        break;
      case "splits":
        sent.splits = form.splits.map((each) => ({ name: each.name.trim(), share: Number(each.share) }));
        break;
      case "prices":
        sent.prices = Object.fromEntries(
          typed(form.prices)
            .filter(([key]) => sells.some((each) => each.key === key))
            .map(([key, text]) => [key, amountFrom(text, currency) ?? 0]),
        );
        break;
    }
  }
  return sent;
}

/** What a new beat sends: what's filled in, its address only when typed. */
export function created(form: Form, slugTyped: boolean, sells: Sells, currency: string): NewBeat {
  const fields = changed(form, blank()).filter((field) => field !== "slug" || slugTyped);
  return { ...body(form, fields, sells, currency), title: form.title.trim() };
}

/** The slug words spell, as the server makes it: "Don't stop" is dont-stop. */
export function slugFor(words: string): string {
  return words
    .replace(/['’]/g, "")
    .normalize("NFKD")
    .replace(/\p{M}/gu, "") // every combining mark, as the server drops them
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, MAX_SLUG)
    .replace(/-+$/, "");
}

/** The makers' shares as they stand, for the line under them. */
export function total(splits: readonly Maker[]): number {
  return splits.reduce((sum, each) => sum + (/^\d{1,3}$/.test(each.share.trim()) ? Number(each.share) : 0), 0);
}

export type Problems = Partial<Record<FormField, string>> & {
  maker?: Record<string, Partial<Record<"name" | "share", string>>>;
  price?: Record<string, string>;
};

export const TOO_MANY_MAKERS = `A beat names ${String(MAX_MAKERS)} people at most.`;

/** What the person's own client checks before a save; `saved` is the beat as it stands, null for a new one. */
export function problems(form: Form, saved: Beat | null, sells: Sells, currency: string): Problems {
  const found: Problems = {};
  if (!form.title.trim()) found.title = "A beat needs a title.";
  const slug = form.slug.trim();
  if (!(saved === null && slug === "")) {
    if (!SLUG.test(slug) || slug.length > MAX_SLUG) found.slug = "An address is lowercase letters, digits and single hyphens, such as night-drive.";
    else if (RESERVED.includes(slug)) found.slug = "The store uses that address itself. Pick another.";
  }
  const bpm = form.bpm.trim();
  if (bpm !== "" && !(/^\d{1,3}$/.test(bpm) && Number(bpm) >= MIN_BPM && Number(bpm) <= MAX_BPM)) {
    found.bpm = `A whole number from ${String(MIN_BPM)} to ${String(MAX_BPM)}.`;
  }
  const maker: NonNullable<Problems["maker"]> = {};
  for (const each of form.splits) {
    const said: Partial<Record<"name" | "share", string>> = {};
    if (!each.name.trim()) said.name = "Whose share is it?";
    if (!/^\d{1,3}$/.test(each.share.trim()) || Number(each.share) < 1 || Number(each.share) > 100) said.share = "A whole number from 1 to 100.";
    if (Object.keys(said).length > 0) maker[each.key] = said;
  }
  if (Object.keys(maker).length > 0) {
    found.maker = maker;
    found.splits = "Some shares need fixing: they're marked.";
  } else if (form.splits.length > MAX_MAKERS) {
    found.splits = TOO_MANY_MAKERS;
  } else if (form.splits.length > 0 && total(form.splits) !== 100) {
    found.splits = `The shares add up to ${String(total(form.splits))}%. They have to make 100%.`;
  } else if (form.splits.length === 0 && saved !== null && (saved.state === "for_sale" || saved.state === "scheduled")) {
    found.splits = "A beat on sale names who made it.";
  }
  if (form.moods.some((each) => each.slug === "")) found.moods = "A mood needs a letter from A to Z, or a digit.";
  else if (form.moods.length > MAX_MOODS) found.moods = `A beat has ${String(MAX_MOODS)} moods at most.`;
  else if (form.moods.some((each) => each.label.length > MAX_TERM || each.slug.length > MAX_TERM)) found.moods = `A mood is ${String(MAX_TERM)} characters at most.`;
  // Prices no save sends aren't in its way: a license's lowest may have gone up since they were set.
  const sends = saved === null || !same("prices", form.prices, formOf(saved).prices);
  const price: NonNullable<Problems["price"]> = {};
  for (const tier of sends ? sells : []) {
    const text = (form.prices[tier.key] ?? "").trim();
    if (text === "") continue;
    const amount = amountFrom(text, currency);
    if (amount === null || amount < 1 || amount > MAX_AMOUNT) price[tier.key] = badPrice(currency);
    else if (tier.per_work && amount < tier.price) price[tier.key] = `${tier.name} starts at ${money(tier.price, currency)}.`;
  }
  if (Object.keys(price).length > 0) {
    found.price = price;
    found.prices = "Some prices need fixing: they're marked.";
  }
  return found;
}

/** A save someone else got to first, as the kit's SaveConflict reads it: each field both changed since `base`, to different values. */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: Beat, fields: readonly FormField[]): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields
    .filter((field) => !same(field, now[field], base[field]) && !same(field, now[field], mine[field]))
    .map((field) => ({ field, yours: mine[field], theirs: now[field] }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/**
 * `now`, a later read of `base`, taken in under what's been typed since `before`: the
 * beat and the form to go on from, and the fields typed. A field both changed to
 * different values keeps the beat at `base`'s version, so the save asks which to keep.
 */
export function absorbed(now: Beat, base: Beat, typed: Form, before: Form = formOf(base)): { beat: Beat; form: Form; mine: readonly FormField[] } {
  const theirs = formOf(now);
  const mine = changed(typed, before);
  const both = changed(theirs, formOf(base)).some((field) => mine.includes(field) && !same(field, typed[field], theirs[field]));
  const beat = both ? { ...base, files: now.files, preview: now.preview, missing: now.missing, state: now.state, publish_at: now.publish_at, sold: now.sold } : now;
  return { beat, form: merged(typed, beat, new Set(), mine), mine };
}

/** The form to save again: theirs, with each of `fields` kept as yours unless it's in `keepTheirs`. */
export function merged(mine: Form, theirs: Beat, keepTheirs: ReadonlySet<string>, fields: readonly FormField[]): Form {
  const next: Form = { ...formOf(theirs) };
  for (const field of fields) {
    if (!keepTheirs.has(field)) (next as Record<FormField, unknown>)[field] = mine[field];
  }
  return next;
}

/** A value of a field as the conflict panel says it. */
export function said(field: FormField, value: unknown, genres: ReadonlyMap<string, string>, sells: Sells): string {
  switch (field) {
    case "moods":
      return (value as Term[]).map((each) => each.label).join(", ") || "None";
    case "cover":
      return value === null ? "No cover" : (value as Cover).picture?.alt?.trim() || "A cover";
    case "splits":
      return (value as Maker[]).map((each) => `${each.name.trim() || "Someone"} ${each.share.trim() || "0"}%`).join(", ") || "Nobody";
    case "prices":
      return (
        typed(value as Form["prices"])
          .map(([key, text]) => `${sells.find((each) => each.key === key)?.name ?? key} at ${text.trim()}`)
          .join(", ") || "The licenses' own"
      );
    case "genre": {
      const slug = typeof value === "string" ? value : "";
      return genres.get(slug) ?? (slug || "None");
    }
    default:
      return (typeof value === "string" ? value.trim() : "") || "None";
  }
}

/** Mood words as typed, "Dark, Late night", as terms: each one's slug, the first of each kept. Too many, or one no slug can be made from, are left for `problems` to say. */
export function moodsFrom(words: string, known: readonly Term[]): Term[] {
  const found: Term[] = [];
  for (const piece of words.split(",")) {
    const label = piece.trim();
    const slug = slugFor(label);
    if (!label || found.some((each) => (slug ? each.slug === slug : each.label === label))) continue;
    found.push((slug ? known.find((each) => each.slug === slug) : undefined) ?? { slug, label });
  }
  return found;
}
