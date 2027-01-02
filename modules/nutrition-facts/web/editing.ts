// The editor's form and what a save sends (`dev plans/contracts/nutrition-facts.md`
// §2): the panel as its fields hold it, the changes from what's saved, and the
// three-way merge a save someone else got to first asks for (portfolio's pattern).
// Each nutrient is a field of its own here, so two people's numbers merge row by
// row; a save sends the whole map, as the server takes it.
import type { FieldConflict, SettingsConflict } from "@/kernel";

import type { AdminPanel, Change, DraftSource, Nutrient, PanelSource, SourceKind } from "./api";

/** A source as its fields hold it: a kind of "" is one nobody has picked yet. */
export type SourceForm = { kind: SourceKind | ""; name: string; url: string; date: string };
/** An amount as typed: blank for one that isn't on the panel. */
export type ValueForm = { text: string; estimated: boolean };
export type Form = { serving: string; sources: SourceForm[]; values: Record<string, ValueForm> };
/** `serving`, `sources`, or a nutrient's as `value.total_fat`. */
export type FormField = "serving" | "sources" | `value.${string}`;

export const MAX_SERVING = 80;
export const MAX_SOURCES = 2;
export const MAX_SOURCE_NAME = 200;
export const MAX_AMOUNT = 100_000;
export const BLANK: ValueForm = { text: "", estimated: true };

export const KINDS: Record<SourceKind, string> = { lab: "A lab's analysis", label: "The product's label", database: "A food database" };

/** Whether a source says what it is and its name, as one on the site does. */
export function complete(source: DraftSource): source is PanelSource {
  return source.kind !== null && source.words !== null && source.name !== "";
}

export function formOf(panel: AdminPanel): Form {
  return {
    serving: panel.serving,
    sources: panel.sources.map((each) => ({ kind: each.kind ?? "", name: each.name, url: each.url ?? "", date: each.date ?? "" })),
    values: Object.fromEntries(Object.entries(panel.values).map(([key, held]) => [key, { text: String(held.amount), estimated: held.estimated }])),
  };
}

/** The number typed, "1,300" too; null when it isn't one a panel takes. */
export function amountOf(text: string): number | null {
  const typed = text.trim();
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+)?(?:\.\d{1,3})?$/.test(typed) || typed === "") return null;
  const amount = Number(typed.replaceAll(",", ""));
  return amount <= MAX_AMOUNT ? amount : null;
}

/** With a food database among the sources every number is an estimate, as the server holds. */
export function allEstimated(form: Pick<Form, "sources">): boolean {
  return form.sources.some((each) => each.kind === "database");
}

const nutrientOf = (field: FormField): string => field.slice("value.".length);
export const valueOf = (form: Form, key: string): ValueForm => form.values[key] ?? BLANK;

function keyOf(field: FormField, form: Form): string {
  if (field === "serving") return form.serving.trim();
  if (field === "sources") return JSON.stringify(form.sources.map((each) => [each.kind, each.name.trim(), each.url.trim(), each.date]));
  const held = valueOf(form, nutrientOf(field));
  if (!held.text.trim()) return "";
  return `${String(amountOf(held.text) ?? held.text.trim())}|${String(held.estimated)}`;
}

/** The fields the person changed from `base`. */
export function changed(form: Form, base: Form): FormField[] {
  const keys = new Set([...Object.keys(form.values), ...Object.keys(base.values)]);
  const fields: FormField[] = ["serving", "sources", ...[...keys].map((key): FormField => `value.${key}`)];
  return fields.filter((field) => keyOf(field, form) !== keyOf(field, base));
}

/** What a save sends for `fields` of `form`: the sources whole, and every number when one changed. */
export function body(form: Form, fields: readonly FormField[]): Omit<Change, "version"> {
  const sent: Omit<Change, "version"> = {};
  if (fields.includes("serving")) sent.serving = form.serving.trim();
  if (fields.includes("sources")) sent.sources = form.sources.map((each) => ({ kind: each.kind || null, name: each.name.trim(), url: each.url.trim() || null, date: each.date || null }));
  if (fields.some((field) => field.startsWith("value."))) {
    sent.values = Object.fromEntries(Object.entries(form.values).flatMap(([key, held]) => {
      const amount = amountOf(held.text);
      return amount === null ? [] : [[key, { amount, estimated: held.estimated }]];
    }));
  }
  return sent;
}

/** What the person's own browser checks before a save: each number typed is one. */
export function problems(form: Form): Partial<Record<FormField, string>> {
  const found: Partial<Record<FormField, string>> = {};
  for (const [key, held] of Object.entries(form.values)) {
    if (held.text.trim() && amountOf(held.text) === null) found[`value.${key}`] = "A number, with up to 3 decimals.";
  }
  return found;
}

/** The field a refusal's error is about: `values.total_fat.amount` and `total_fat` are Total Fat's. */
export function fieldOf(name: string): FormField | "about" {
  if (name === "serving" || name === "about") return name;
  if (name === "source" || name.startsWith("sources")) return "sources";
  return `value.${name.startsWith("values.") ? (name.split(".")[1] ?? "") : name}`;
}

export function labelsOf(nutrients: readonly Nutrient[]): Record<string, string> {
  return { serving: "Serving size", sources: "Sources", ...Object.fromEntries(nutrients.map((each) => [`value.${each.key}`, each.name])) };
}

/** A field of a form as the conflict panel says it. */
export function said(field: FormField, form: Form, nutrients: readonly Nutrient[]): string {
  if (field === "serving") return form.serving.trim() || "Nothing";
  if (field === "sources") return form.sources.map((each) => `${each.kind ? KINDS[each.kind] : "No kind picked"}: ${each.name.trim() || "not named"}`).join("; ") || "None";
  const held = valueOf(form, nutrientOf(field));
  if (!held.text.trim()) return "Not on the panel";
  const unit = nutrients.find((each) => each.key === nutrientOf(field))?.unit ?? "";
  return `${held.text.trim()} ${unit}`.trim() + (held.estimated || allEstimated(form) ? ", an estimate" : "");
}

/**
 * A save someone else got to first, as the kit's SaveConflict reads it: each
 * field both changed since `base`, to different values. Fields only they
 * changed are theirs, and only you, yours, with nothing to ask.
 */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: AdminPanel, fields: readonly FormField[], nutrients: readonly Nutrient[]): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields
    .filter((field) => keyOf(field, now) !== keyOf(field, base) && keyOf(field, now) !== keyOf(field, mine))
    .map((field) => ({ field, yours: said(field, mine, nutrients), theirs: said(field, now, nutrients) }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/** Theirs, with each of `fields` kept as the person has it, except where they chose theirs. */
export function merged(mine: Form, theirs: AdminPanel, keepTheirs: ReadonlySet<string>, fields: readonly FormField[]): Form {
  const now = formOf(theirs);
  const next: Form = { ...now, values: { ...now.values } };
  for (const field of fields) {
    if (keepTheirs.has(field)) continue;
    if (field === "serving") next.serving = mine.serving;
    else if (field === "sources") next.sources = mine.sources;
    else next.values[nutrientOf(field)] = valueOf(mine, nutrientOf(field));
  }
  return next;
}
