// A picker's form and what a save sends (`dev plans/contracts/swap-picker.md`
// §2): the picker as its fields hold it, what the person's own client checks,
// and the three-way merge a save someone else got to first asks for (dishes'
// pattern). A choice carries a key of the form's own, so moving one keeps
// what's typed in it, and its id, which every save sends back.
import type { FieldConflict, SettingsConflict } from "@/kernel";

import type { AdminPicker, ChoiceAbout, ChoiceIn, Held, PickerLack, PickerSave, SwapNote, SwapPicture, SwapThing } from "./api";

/** A picture as the form holds it: what a save sends, and what to draw of it (null once it's gone). */
export type Chosen = { held: Held; shown: SwapPicture | null };

export type ChoiceForm = {
  key: string;
  id: string | null;
  name: string;
  picture: Chosen | null;
  /** A colour's key; "" for none. */
  color: string;
  /** Always MAX_NOTES of them; one left blank isn't sent. */
  notes: SwapNote[];
  allergens: SwapNote;
  about: ChoiceAbout | null;
};

export type Form = { title: string; lead: string; choices: ChoiceForm[] };
export type FormField = keyof Form;

export const LABELS: Record<FormField, string> = { title: "Title", lead: "Line under it", choices: "Choices" };

export const MAX_TITLE = 120;
export const MAX_LEAD = 300;
export const MAX_NAME = 60;
export const MAX_HEADING = 40;
export const MAX_NOTE = 160;
export const MAX_NOTES = 2;
export const MAX_ALLERGENS = 500;
export const MIN_CHOICES = 2;
export const MAX_CHOICES = 6;

let made = 0;
function newKey(): string {
  made += 1;
  return `new-${String(made)}`;
}

const NO_NOTE: SwapNote = { heading: "", text: "" };

export function newChoice(): ChoiceForm {
  return { key: newKey(), id: null, name: "", picture: null, color: "", notes: Array.from({ length: MAX_NOTES }, () => NO_NOTE), allergens: { ...NO_NOTE, heading: "Allergens" }, about: null };
}

/** The picker as its fields hold it, or an empty one; the keys of `like`'s choices, in order, where there is one. */
export function formOf(picker: AdminPicker | null, like?: Form): Form {
  if (!picker) return { title: "", lead: "", choices: [] };
  return {
    title: picker.title,
    lead: picker.lead,
    choices: picker.choices.map((each, index) => ({
      key: like?.choices[index]?.key ?? newKey(),
      id: each.id,
      name: each.name,
      picture: each.held ? { held: each.held, shown: each.picture } : null,
      color: each.color ?? "",
      notes: Array.from({ length: MAX_NOTES }, (_, at) => each.notes[at] ?? NO_NOTE),
      allergens: each.allergens,
      about: each.about,
    })),
  };
}

/** Something picked from the site as a choice holds it. */
export function aboutOf(thing: SwapThing): ChoiceAbout {
  const { type, id, title, line, live, caution, changed } = thing;
  return { type, id, title, line, state: live ? "live" : "hidden", path: null, caution, changed, changed_since: false };
}

function sentPicture(picture: Chosen | null): NonNullable<ChoiceIn["picture"]> | null {
  if (!picture) return null;
  const { render, image_id, blink_image_id } = picture.held;
  if (render) return { render };
  return { image_id, ...(blink_image_id ? { blink_image_id } : {}) };
}

function sentNotes(notes: readonly SwapNote[]): SwapNote[] {
  return notes.map((each) => ({ heading: each.heading.trim(), text: each.text.trim() })).filter((each) => each.heading || each.text);
}

/** A choice's words and what it points at, without what was seen of it: a dish that moved on isn't an edit. */
function sentChoice(choice: ChoiceForm): ChoiceIn {
  return {
    name: choice.name.trim(),
    picture: sentPicture(choice.picture),
    color: choice.color || null,
    notes: sentNotes(choice.notes),
    allergens: { heading: choice.allergens.heading.trim(), text: choice.allergens.text.trim() },
    about: choice.about ? { type: choice.about.type, id: choice.about.id } : null,
  };
}

function keyOf(field: FormField, form: Form): string {
  if (field === "choices") return JSON.stringify(form.choices.map((each) => [each.id, sentChoice(each)]));
  return form[field].trim();
}

function same(field: FormField, a: Form, b: Form): boolean {
  return keyOf(field, a) === keyOf(field, b);
}

const FIELDS: readonly FormField[] = ["title", "lead", "choices"];

/** The fields the person changed from `base`. */
export function changed(form: Form, base: Form): FormField[] {
  return FIELDS.filter((field) => !same(field, form, base));
}

/**
 * The whole picker as a save sends it, onto `onto`: a choice goes with its id,
 * or as a new one when someone removed it meanwhile, and with when the dish it
 * is was last put right, as it stood on this person's screen.
 */
export function body(form: Form, onto: AdminPicker | null): PickerSave {
  const has = new Set(onto?.choices.map((each) => each.id));
  return {
    version: onto?.version ?? 0,
    title: form.title.trim(),
    lead: form.lead.trim(),
    choices: form.choices.map((each) => ({
      ...sentChoice(each),
      ...(each.id !== null && has.has(each.id) ? { id: each.id } : {}),
      about: each.about ? { type: each.about.type, id: each.about.id, seen: each.about.changed } : null,
    })),
  };
}

/** What its approver read of each choice's dish, by the choice's id. */
export function seenOf(picker: AdminPicker): Record<string, string | null> {
  return Object.fromEntries(picker.choices.flatMap((each) => (each.about ? [[each.id, each.about.changed]] : [])));
}

/**
 * The form once the server answered `picker` to a save of `sent`: its answer,
 * with whatever was typed since kept as typed. A choice made by that save takes
 * the id it was given, so the next save changes it and doesn't make another.
 */
export function settled(now: Form, sent: Form, picker: AdminPicker): Form {
  const answer = formOf(picker, sent);
  const ids = new Map(answer.choices.map((each) => [each.key, each.id]));
  const kept: Form = { ...now, choices: now.choices.map((each) => ({ ...each, id: ids.get(each.key) ?? each.id })) };
  const mine = changed(now, sent);
  return {
    title: mine.includes("title") ? kept.title : answer.title,
    lead: mine.includes("lead") ? kept.lead : answer.lead,
    choices: mine.includes("choices") ? kept.choices : answer.choices,
  };
}

/** A part of a choice something can be wrong with. */
export type ChoicePart = "name" | "picture" | "color" | "notes" | "allergens" | "about";
export type Problems = {
  title?: string | undefined;
  lead?: string | undefined;
  /** What's wrong with the list itself. */
  choices?: string | undefined;
  /** What's wrong with one of them, by its key. */
  each: Partial<Record<string, Partial<Record<ChoicePart, string>>>>;
};
export const NO_PROBLEMS: Problems = { each: {} };

export function anyProblem(found: Problems): boolean {
  return Boolean(found.title ?? found.lead ?? found.choices) || Object.keys(found.each).length > 0;
}

/** What the person's own client checks before a save; one on the site keeps what a picker there needs. */
export function problems(form: Form, live: boolean): Problems {
  const found: Problems = { each: {} };
  if (live && !form.title.trim()) found.title = "A picker on the site needs a title.";
  if (live && form.choices.length < MIN_CHOICES) found.choices = `A picker on the site needs at least ${String(MIN_CHOICES)} choices.`;
  for (const choice of form.choices) {
    const wrong: Partial<Record<ChoicePart, string>> = {};
    if (!choice.name.trim()) wrong.name = "A choice needs a name.";
    if (sentNotes(choice.notes).some((each) => !each.text)) wrong.notes = "Give the note its words, or clear its heading.";
    if (live && !choice.picture) wrong.picture = "A picker on the site needs a picture for each choice.";
    if (live && !choice.allergens.text.trim()) wrong.allergens = "A picker on the site needs an allergen line for each choice.";
    if (Object.keys(wrong).length > 0) found.each[choice.key] = wrong;
  }
  return found;
}

/** The server's own refusal, put beside what it's about: `choices.1.picture`, or `body.choices.1.name` for a body's field. */
export function problemsIn(errors: Readonly<Record<string, readonly string[]>>, form: Form): Problems {
  const found: Problems = { each: {} };
  const parts: readonly string[] = ["name", "picture", "color", "notes", "allergens", "about"];
  for (const [path, said] of Object.entries(errors)) {
    const [field, index, part] = path.replace(/^body\./, "").split(".");
    const words = said[0] ?? "That isn't right.";
    const choice = field === "choices" && index !== undefined ? form.choices[Number(index)] : undefined;
    if (choice && part !== undefined && parts.includes(part)) found.each[choice.key] = { ...found.each[choice.key], [part]: words };
    else if (field === "title" || field === "lead" || field === "choices") found[field] = words;
  }
  return found;
}

const LACKS: Record<PickerLack["what"], string> = { title: "a title", choices: `at least ${String(MIN_CHOICES)} choices`, picture: "a picture", allergens: "an allergen line" };

/** What's still missing, one line each: "Oat base needs an allergen line." */
export function lackWords(picker: AdminPicker): string[] {
  const names = new Map(picker.choices.map((each) => [each.id, each.name]));
  return picker.missing.map((each) => `${each.choice === null ? "The picker" : (names.get(each.choice) ?? "A choice")} needs ${LACKS[each.what]}.`);
}

/**
 * A save someone else got to first, as the kit's SaveConflict reads it: each
 * field both changed since `base`, to different values. Fields only they
 * changed are theirs, and only you, yours, with nothing to ask.
 */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: AdminPicker, fields: readonly FormField[]): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields.filter((field) => !same(field, now, base) && !same(field, now, mine)).map((field) => ({ field, yours: mine[field], theirs: now[field] }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/** The form to save again: theirs, with each field the person changed, but where they chose to keep theirs. */
export function merged(mine: Form, theirs: AdminPicker | null, keepTheirs: ReadonlySet<string>, fields: readonly FormField[]): Form {
  const now = formOf(theirs);
  // Their choice of a dish that moved on since goes as not seen, so the save doesn't answer its flag for someone who never read it.
  now.choices = now.choices.map((each) => (each.about?.changed_since ? { ...each, about: { ...each.about, changed: null } } : each));
  const own = (field: FormField) => fields.includes(field) && !keepTheirs.has(field);
  return { title: own("title") ? mine.title : now.title, lead: own("lead") ? mine.lead : now.lead, choices: own("choices") ? mine.choices : now.choices };
}

/** A field's value as the conflict panel says it: for the choices, each one's name, allergen line and notes. */
export function said(value: unknown): string {
  if (typeof value === "string") return value || "None";
  const choices = value as ChoiceForm[];
  const one = (each: ChoiceForm) => `${each.name.trim() || "Unnamed"}: ${[each.allergens.text.trim() || "no allergen line", ...sentNotes(each.notes).map((note) => note.text)].join(" ")}`;
  return choices.map(one).join(" · ") || "None";
}

/** `items` with the one at `from` moved to `to`. */
export function moved<T>(items: readonly T[], from: number, to: number): T[] {
  const next = [...items];
  if (to < 0 || to >= next.length) return next;
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}
