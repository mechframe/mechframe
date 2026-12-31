// The product editor's form and what a save sends (`dev plans/contracts/marketplace.md`
// §2 B): the product as its fields hold it, the changes from what's saved, and the
// three-way merge a save someone else got to first asks for (portfolio's and
// blog's pattern). Variants are one field: a save sends them whole.
import type { FieldConflict, SettingsConflict } from "@/kernel";

import { amountFrom, amountText, thingOf, type AdminProduct, type NewProduct, type Picture, type ProductChange, type Thing, type VariantIn } from "./admin";
import type { Term } from "./api";

export const MAX_SLUG = 120;
export const MAX_TITLE = 200;
export const MAX_LINE = 200;
export const MAX_DESCRIPTION = 20_000;
export const MAX_LABEL = 120;
export const MAX_STOCK = 1_000_000;
export const MAX_AMOUNT = 99_999_999;
export const MAX_DELIVERS = 10;
export const MAX_VARIANTS = 50;
export const MAX_PICTURES = 20;
export const MAX_TAGS = 20;
/** A slug: lowercase letters and digits, single hyphens between (the server's rule). */
export const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

export type VariantForm = {
  /** The row's own key in the editor: its id once saved. */
  key: string;
  id: string | null;
  label: string;
  /** As typed: "15.00". */
  price: string;
  /** As typed: "" for no limit. */
  stock: string;
  preorder: boolean;
  ships: boolean;
  delivers: Thing[];
  /** Held by checkouts under way: the stock can't go below it. */
  held: number;
  /** Named by orders kept: it can be set to 0, not taken off. */
  sold: boolean;
};

export type Form = {
  title: string;
  slug: string;
  line: string;
  description: string;
  /** A category's slug; "" for none. */
  category: string;
  tags: Term[];
  pictures: Picture[];
  about: Thing | null;
  variants: VariantForm[];
};

export type FormField = keyof Form;

export const LABELS: Record<FormField, string> = {
  title: "Title",
  slug: "Address",
  line: "One line",
  description: "Description",
  category: "Category",
  tags: "Tags",
  pictures: "Pictures",
  about: "About",
  variants: "Variants",
};

let made = 0;
/** A key for a variant row not saved yet. */
export function newKey(): string {
  made += 1;
  return `new-${String(made)}`;
}

export function blankVariant(): VariantForm {
  return { key: newKey(), id: null, label: "", price: "", stock: "", preorder: false, ships: true, delivers: [], held: 0, sold: false };
}

export function blank(): Form {
  return { title: "", slug: "", line: "", description: "", category: "", tags: [], pictures: [], about: null, variants: [blankVariant()] };
}

export function formOf(product: AdminProduct): Form {
  return {
    title: product.title,
    slug: product.slug,
    line: product.line,
    description: product.description,
    category: product.category?.slug ?? "",
    tags: product.tags.map((tag) => ({ slug: tag.slug, label: tag.label })),
    pictures: [...product.pictures],
    about: product.about ? thingOf(product.about) : null,
    variants: product.variants.map((variant) => ({
      key: variant.id,
      id: variant.id,
      label: variant.label,
      price: amountText(variant.price),
      stock: variant.stock === null ? "" : String(variant.stock),
      preorder: variant.preorder,
      ships: variant.ships,
      delivers: variant.delivers.map(thingOf),
      held: variant.held,
      sold: variant.sold,
    })),
  };
}

/** A variant as a save sends it. */
export function variantIn(variant: VariantForm): VariantIn {
  const stock = variant.stock.trim();
  return {
    ...(variant.id ? { id: variant.id } : {}),
    label: variant.label.trim(),
    price: amountFrom(variant.price) ?? 0,
    stock: stock === "" ? null : Number(stock),
    preorder: variant.preorder,
    ships: variant.ships,
    delivers: variant.delivers.map((thing) => ({ type: thing.type, id: thing.id })),
  };
}

function keyOf(field: FormField, value: Form[FormField]): string {
  switch (field) {
    case "tags":
      return (value as Term[]).map((tag) => tag.slug || tag.label).join(",");
    case "pictures":
      return (value as Picture[]).map((picture) => picture.id).join(",");
    case "about": {
      const thing = value as Thing | null;
      return thing ? `${thing.type}:${thing.id}` : "";
    }
    case "variants":
      return JSON.stringify((value as VariantForm[]).map(variantIn));
    case "description":
      return value as string;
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

/** What a save sends for `fields` of `form`. */
export function body(form: Form, fields: readonly FormField[]): Omit<ProductChange, "version"> {
  const sent: Record<string, unknown> = {};
  for (const field of fields) {
    if (field === "category") sent.category = form.category || null;
    else if (field === "tags") sent.tags = form.tags.map((tag) => tag.slug);
    else if (field === "pictures") sent.images = form.pictures.map((picture) => picture.id);
    else if (field === "about") sent.about = form.about ? { type: form.about.type, id: form.about.id } : null;
    else if (field === "variants") sent.variants = form.variants.map(variantIn);
    else if (field === "slug") {
      if (form.slug) sent.slug = form.slug; // empty, a new product's comes from its title
    } else if (field === "description") sent.description = form.description;
    else sent[field] = form[field].trim();
  }
  return sent;
}

/** What a new product sends: every field it has, its address only when typed. */
export function created(form: Form, slugTyped: boolean): NewProduct {
  const fields = (Object.keys(form) as FormField[]).filter(
    (field) => (field !== "slug" || slugTyped) && (field !== "category" || form.category !== "") && (field !== "about" || form.about !== null),
  );
  return body(form, fields) as NewProduct;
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

export type Problems = Partial<Record<FormField, string>> & { variant?: Record<string, Partial<Record<"label" | "price" | "stock", string>>> };

/** What the person's own client checks before a save: each variant's by its key. */
export function problems(form: Form, isNew: boolean): Problems {
  const found: Problems = {};
  if (!form.title.trim()) found.title = "A product needs a title.";
  const blankAllowed = isNew && form.slug === "";
  if (!blankAllowed && (!SLUG.test(form.slug) || form.slug.length > MAX_SLUG)) {
    found.slug = "An address is lowercase letters, digits and single hyphens, such as night-drive-cd.";
  }
  if (form.tags.some((tag) => tag.slug === "")) found.tags = "A tag needs a letter from A to Z, or a digit.";
  else if (form.tags.length > MAX_TAGS) {
    found.tags = `A product has ${String(MAX_TAGS)} tags at most: take ${String(form.tags.length - MAX_TAGS)} off.`;
  }
  if (form.variants.length === 0) found.variants = "A product needs a variant: what's sold, at what price.";
  const variant: NonNullable<Problems["variant"]> = {};
  for (const each of form.variants) {
    const said: Partial<Record<"label" | "price" | "stock", string>> = {};
    if (!each.label.trim()) said.label = "Name it: CD, Vinyl, Medium.";
    const price = amountFrom(each.price);
    if (price === null || price < 1 || price > MAX_AMOUNT) said.price = "A price such as 15 or 15.50.";
    const stock = each.stock.trim();
    if (stock !== "") {
      const count = /^\d{1,7}$/.test(stock) ? Number(stock) : -1;
      if (count < 0 || count > MAX_STOCK) said.stock = "A whole number, or blank for no limit.";
      else if (count < each.held) said.stock = `Checkouts under way hold ${String(each.held)}: it can't be less.`;
    }
    if (Object.keys(said).length > 0) variant[each.key] = said;
  }
  if (Object.keys(variant).length > 0) {
    found.variant = variant;
    found.variants ??= "Some variants need fixing: they're marked.";
  }
  return found;
}

/**
 * A save someone else got to first, as the kit's SaveConflict reads it: each
 * field both changed since `base`, to different values.
 */
export function conflictOf(detail: string, base: Form, mine: Form, theirs: AdminProduct, fields: readonly FormField[] = changed(mine, base)): SettingsConflict {
  const now = formOf(theirs);
  const conflicts: FieldConflict[] = fields
    .filter((field) => !same(field, now[field], base[field]) && !same(field, now[field], mine[field]))
    .map((field) => ({ field, yours: mine[field], theirs: now[field] }));
  return { detail, version: theirs.version, conflicts, at: theirs.updated_at };
}

/** The form to save again: theirs, with each field the person changed kept as theirs only where they chose so. */
export function merged(base: Form, mine: Form, theirs: AdminProduct, keepTheirs: ReadonlySet<string>, fields: readonly FormField[] = changed(mine, base)): Form {
  const next: Form = { ...formOf(theirs) };
  for (const field of fields) {
    if (!keepTheirs.has(field)) (next as Record<FormField, unknown>)[field] = mine[field];
  }
  return next;
}

/** A value of a field as the conflict panel says it. */
export function said(field: FormField, value: unknown, categories: ReadonlyMap<string, string>): string {
  switch (field) {
    case "tags":
      return (value as Term[]).map((tag) => tag.label).join(", ") || "None";
    case "pictures": {
      const count = (value as Picture[]).length;
      return count === 0 ? "No pictures" : count === 1 ? "1 picture" : `${String(count)} pictures`;
    }
    case "about":
      return (value as Thing | null)?.title ?? "Nothing";
    case "variants":
      return (value as VariantForm[]).map((variant) => `${variant.label || "Unnamed"} at ${variant.price || "no price"}`).join("; ");
    case "category": {
      const slug = typeof value === "string" ? value : "";
      return categories.get(slug) ?? (slug || "None");
    }
    default: {
      const text = typeof value === "string" ? value.trim() : "";
      return text || "None";
    }
  }
}

/** Tag labels as typed, "CD, Parental Advisory", as terms: each label's slug, the first of each kept. Too many are `problems`' to say. */
export function tagsFrom(words: string, known: readonly Term[]): Term[] {
  const found: Term[] = [];
  for (const piece of words.split(",")) {
    const label = piece.trim();
    const slug = slugFor(label);
    // One no slug can be made from is kept with none, for `problems` to say.
    if (!label || found.some((tag) => (slug ? tag.slug === slug : tag.label === label))) continue;
    found.push((slug ? known.find((tag) => tag.slug === slug) : undefined) ?? { slug, label });
  }
  return found;
}
