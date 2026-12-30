// Marketplace › Products › a product, /admin/shop/products/<id> (`/new` for a new
// one; `dev plans/contracts/marketplace.md` §2 B and §8, 9: no board draws it, so
// it's drawn on the kit as blog's post editor is): the title, one line and the
// description; the variants with their prices, stock and what they deliver; then
// Publish, the address, category and tags, the pictures and what it's about. A
// save someone else got to first asks which to keep (the kit's SaveConflict);
// leaving with changes asks first. History holds the versions before this one, and
// a deleted product goes to Trash (hook 15). A product orders name can't be
// deleted: unpublish it instead.
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Button,
  Card,
  Dialog,
  Field,
  History,
  Input,
  LinkButton,
  LoadError,
  MarkdownEditor,
  Pill,
  SaveConflict,
  Select,
  UnsavedDialog,
  api as kernel,
  buttonClass,
  failureWords,
  useApiQuery as useKernelQuery,
  useSession,
  useToast,
  useTrashNote,
  useUnsavedGuard,
  when,
  type SettingsConflict,
} from "@/kernel";

import {
  ADMIN_PRODUCT,
  ADMIN_PRODUCTS,
  CATEGORY,
  NEW,
  PREVIEW,
  PRODUCTS_PAGE,
  STATUS_WORDS,
  TAG,
  TERMS,
  THING_TYPES,
  type AdminProduct,
  type Thing,
} from "../admin";
import { PRODUCTS, STATUS as SHOP_STATUS, api, useApiQuery, type Term } from "../api";
import { PicturesField } from "../components/PicturesField";
import { ThingPicker } from "../components/ThingPicker";
import { VariantsField } from "../components/VariantsField";
import {
  LABELS,
  MAX_LINE,
  MAX_SLUG,
  MAX_TITLE,
  MAX_DESCRIPTION,
  blank,
  body,
  changed,
  conflictOf,
  created,
  formOf,
  merged,
  problems,
  said,
  slugFor,
  tagsFrom,
  type Form,
  type FormField,
  type Problems,
} from "../editing";
import "../shop.css";

const TAXONOMY = "kernel.taxonomy.manage";
const NEW_CATEGORY = "+new";

type Conflict = { said: SettingsConflict; theirs: AdminProduct; mine: Form; fields: FormField[] };

/** Where the server's refusal names a field, the editor's name for it. */
const SENT_AS: Partial<Record<FormField, string>> = { pictures: "images" };

function serverError(problem: unknown, field: FormField): string | undefined {
  if (!(problem instanceof ApiProblem)) return undefined;
  const found = problem.errors[SENT_AS[field] ?? field];
  return found?.[0];
}

export default function ProductEditor() {
  const id = useParams().id ?? NEW;
  // A product made here keeps its editor as the address moves to it, so what was typed
  // while it was being made stays (CodeRabbit on #222); each visit to "new" starts afresh.
  const [fresh, setFresh] = useState(0);
  const [made, setMade] = useState<string | null>(null);
  const [was, setWas] = useState(id);
  if (was !== id) {
    setWas(id);
    if (id === NEW) {
      setFresh((now) => now + 1);
      setMade(null);
    }
  }
  const one = useApiQuery("get", ADMIN_PRODUCT, { params: { path: { product_id: id } } }, { enabled: id !== NEW });
  const newOne = `${NEW}-${String(fresh)}`;
  if (id === NEW) return <Editor key={newOne} product={null} onMade={setMade} />;
  if (one.error) {
    return (
      <AdminPage page="Product" title="Edit product">
        <LoadError what="The product" error={one.error} onRetry={() => void one.refetch()} />
      </AdminPage>
    );
  }
  if (!one.data) {
    return (
      <AdminPage page="Product" title="Edit product">
        <p className="mf-shop-hint" role="status">
          Loading the product…
        </p>
      </AdminPage>
    );
  }
  return <Editor key={one.data.id === made ? newOne : one.data.id} product={one.data} />;
}

function Editor({ product, onMade }: { product: AdminProduct | null; onMade?: (id: string) => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const trashed = useTrashNote();
  const session = useSession();
  const mayTerms = session.status === "signed-in" && session.can(TAXONOMY);
  const categories = useKernelQuery("get", TERMS, { params: { query: { vocabulary: CATEGORY } } });
  const knownTags = useKernelQuery("get", TERMS, { params: { query: { vocabulary: TAG } } });
  const aboutTypes = useApiQuery("get", THING_TYPES, { params: { query: { for: "about" } } });
  const deliverTypes = useApiQuery("get", THING_TYPES, { params: { query: { for: "delivers" } } });
  const [saved, setSaved] = useState<AdminProduct | null>(product);
  const [form, setForm] = useState<Form>(() => (product ? formOf(product) : blank()));
  const [newCategory, setNewCategory] = useState<string | null>(null);
  // Both as they stand now, for a save's answer that comes after this was drawn.
  const formNow = useRef(form);
  const newCategoryNow = useRef(newCategory);
  useLayoutEffect(() => {
    formNow.current = form;
    newCategoryNow.current = newCategory;
  });
  const [slugTyped, setSlugTyped] = useState(false);
  const [tagWords, setTagWords] = useState(() => form.tags.map((tag) => tag.label).join(", "));
  const [seenTags, setSeenTags] = useState(form.tags);
  const [checked, setChecked] = useState<Problems>({});
  const [refused, setRefused] = useState<unknown>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [busy, setBusy] = useState(false);
  const [picking, setPicking] = useState<{ for: "about" } | { for: "delivers"; key: string } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const saveButton = useRef<HTMLButtonElement>(null);

  const categoryTerms: Term[] = (categories.data?.items ?? []).map((each) => ({ slug: each.slug, label: each.label }));
  const tagTerms: Term[] = (knownTags.data?.items ?? []).map((each) => ({ slug: each.slug, label: each.label }));
  // Tags changed by something other than the box (a merge, the other person's, a save's
  // answer) are written back into it; words typed that still read as the same tags stay
  // as typed (Codex on #222).
  if (seenTags !== form.tags) {
    setSeenTags(form.tags);
    const typed = tagsFrom(tagWords, tagTerms).map((tag) => tag.slug);
    if (typed.join(",") !== form.tags.map((tag) => tag.slug).join(",")) setTagWords(form.tags.map((tag) => tag.label).join(", "));
  }
  const names = new Map(categoryTerms.map((each) => [each.slug, each.label] as const));
  // A new category named in letters no slug can be made from is something typed, though the form has no category for it.
  const unusable = form.category === "" && newCategory !== null && newCategory.trim() !== "";
  const dirty = saved === null || changed(form, formOf(saved)).length > 0 || unusable;
  const live = saved?.status === "published";
  const delivering = (deliverTypes.data?.items.length ?? 0) > 0;

  function set<K extends FormField>(field: K, value: Form[K]) {
    setForm((now) => {
      const next = { ...now, [field]: value };
      if (field === "title" && saved === null && !slugTyped) next.slug = slugFor(value as string);
      return next;
    });
  }

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["get", ADMIN_PRODUCTS] }),
      queryClient.invalidateQueries({ queryKey: ["get", PRODUCTS] }),
      queryClient.invalidateQueries({ queryKey: ["get", SHOP_STATUS] }),
      queryClient.invalidateQueries({ queryKey: ["get", TERMS] }),
    ]);
  }

  /** New categories and tags made first with the words as typed, for someone who may: else the server makes them from their slugs. */
  async function termsFirst(from: Form) {
    if (!mayTerms) return;
    const naming = newCategoryNow.current;
    const wanted: { vocabulary: string; term: Term }[] = [
      ...(from.category && naming !== null && !categoryTerms.some((each) => each.slug === from.category)
        ? [{ vocabulary: CATEGORY, term: { slug: from.category, label: naming.trim() } }]
        : []),
      ...from.tags.filter((tag) => !tagTerms.some((each) => each.slug === tag.slug)).map((term) => ({ vocabulary: TAG, term })),
    ];
    for (const { vocabulary, term } of wanted) {
      try {
        await kernel.POST("/api/kernel/admin/terms", { body: { vocabulary, slug: term.slug, label: term.label, position: 0 } });
      } catch (error) {
        if (!(error instanceof ApiProblem && error.code === "kernel.term_exists")) throw error;
      }
    }
  }

  /** `naming` is the new category's box as it was sent, null where none was: one opened or typed in since is still yours. */
  function took(data: AdminProduct, sent: Form, naming: string | null) {
    queryClient.setQueryData(["get", ADMIN_PRODUCT, { params: { path: { product_id: data.id } } }], data);
    setSaved(data);
    setForm((now) => {
      const answer = formOf(data);
      for (const field of changed(now, sent)) (answer as Record<FormField, unknown>)[field] = now[field];
      return answer;
    });
    if (newCategoryNow.current === naming) setNewCategory(null);
    setConflict(null);
    void refresh();
  }

  async function save(from: Form = form, onto: AdminProduct | null = saved, carried: readonly FormField[] = []): Promise<AdminProduct> {
    const found = problems(from, onto === null);
    // Else "A new category…" with no name it can use would clear the one the product has.
    const naming = newCategoryNow.current;
    if (naming !== null && from.category === "") found.category = naming.trim() ? "Its name needs a letter from A to Z, or a digit." : "Name the new category, or pick None.";
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setRefused(null);
    await termsFirst(from);
    if (onto === null) {
      const { data } = await api.POST(ADMIN_PRODUCTS, { body: created(from, slugTyped) });
      if (!data) throw new Error("The site answered without the product.");
      guard.release();
      took(data, from, naming);
      onMade?.(data.id);
      void navigate(`${PRODUCTS_PAGE}/${data.id}`, { replace: true });
      return data;
    }
    const sent = changed(from, formOf(onto));
    if (sent.length === 0) {
      // Theirs kept for every field: nothing to send, and no question left.
      setConflict(null);
      return onto;
    }
    try {
      const { data } = await api.PATCH(ADMIN_PRODUCT, { params: { path: { product_id: onto.id } }, body: { version: onto.version, ...body(from, sent) } });
      if (!data) throw new Error("The site answered without the product.");
      took(data, from, naming);
      return data;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "shop.changed") {
        const theirs = error.extra.product as AdminProduct;
        const latest = formNow.current;
        const fields = [...new Set([...carried, ...sent, ...changed(latest, formOf(onto))])];
        const conflicting = conflictOf(error.detail, formOf(onto), latest, theirs, fields);
        if (conflicting.conflicts.length === 0) {
          // They changed only what you didn't: theirs, with yours on top, saved again.
          const next = merged(formOf(onto), latest, theirs, new Set(), fields);
          setSaved(theirs);
          setForm(next);
          formNow.current = next;
          return save(next, theirs, fields);
        }
        setConflict({ said: conflicting, theirs, mine: latest, fields });
      }
      throw error;
    }
  }

  async function act(what: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await what();
      if (done) toast({ tone: "success", text: done });
    } catch (error) {
      setRefused(error);
      if (!(error instanceof ApiProblem && error.code === "shop.changed")) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      }
    } finally {
      setBusy(false);
    }
  }

  async function publish() {
    const current = dirty ? await save() : saved;
    const { data } = await api.POST("/api/shop/admin/products/{product_id}/publish", { params: { path: { product_id: current.id } }, body: {} });
    if (!data) throw new Error("The site answered without the product.");
    took(data, formOf(current), null);
  }

  async function unpublish() {
    if (!saved) return;
    const before = formOf(saved);
    const { data } = await api.POST("/api/shop/admin/products/{product_id}/unpublish", { params: { path: { product_id: saved.id } } });
    if (!data) throw new Error("The site answered without the product.");
    took(data, before, null);
  }

  /** A version from the product's History is back: every field as the server has it now. */
  async function reread() {
    if (!saved) return;
    const { data } = await api.GET(ADMIN_PRODUCT, { params: { path: { product_id: saved.id } } });
    if (!data) throw new Error("The site answered without the product.");
    queryClient.setQueryData(["get", ADMIN_PRODUCT, { params: { path: { product_id: data.id } } }], data);
    const now = formOf(data);
    setSaved(data);
    setForm(now);
    setTagWords(now.tags.map((tag) => tag.label).join(", "));
    setNewCategory(null);
    setChecked({});
    setRefused(null);
    setConflict(null);
    void refresh();
  }

  async function remove() {
    if (!saved) return;
    try {
      await api.DELETE(ADMIN_PRODUCT, { params: { path: { product_id: saved.id } } });
    } finally {
      setDeleting(false);
    }
    queryClient.removeQueries({ queryKey: ["get", ADMIN_PRODUCT, { params: { path: { product_id: saved.id } } }] });
    await refresh();
    guard.release();
    trashed({ type: "shop.product", id: saved.id, title: saved.title });
    void navigate(PRODUCTS_PAGE);
  }

  const guard = useUnsavedGuard(dirty && !(saved === null && form.title.trim() === ""), async () => {
    try {
      await save();
      return null;
    } catch (error) {
      return error instanceof Error ? failureWords(error) : "";
    }
  });

  const errorOf = (field: FormField) => checked[field] ?? serverError(refused, field);
  const status = saved ? STATUS_WORDS[saved.status] : null;
  const state =
    saved === null
      ? "A new product. Nothing shows in the shop until you publish it."
      : saved.status === "scheduled"
        ? `Scheduled for ${when(saved.publish_at)}. Saving changes what goes live then.`
        : live
          ? "Live in the shop. Saving changes it there at once."
          : "A draft. Nothing shows in the shop until you publish it.";
  const taken = new Set([
    ...(form.about ? [`${form.about.type}:${form.about.id}`] : []),
    ...(picking?.for === "delivers" ? (form.variants.find((each) => each.key === picking.key)?.delivers ?? []).map((thing) => `${thing.type}:${thing.id}`) : []),
  ]);
  const categoryChoice = newCategory !== null ? NEW_CATEGORY : form.category;

  return (
    <AdminPage
      page={saved?.title ?? "New product"}
      crumb={saved?.title ?? "New product"}
      title={saved === null ? "New product" : "Edit product"}
      lead={state}
      actions={
        <>
          {saved ? <History type="shop.product" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => void act(reread)} /> : null}
          <LinkButton to={PRODUCTS_PAGE}>All products</LinkButton>
          {saved?.status === "published" ? (
            <a className={buttonClass({})} href={saved.path} target="_blank" rel="noreferrer">
              View in the shop
            </a>
          ) : null}
          <Button ref={saveButton} variant="primary" disabled={busy || !dirty} onClick={() => void act(() => save(), live ? "The product is updated in the shop." : "Saved.")}>
            {live ? "Update" : "Save"}
          </Button>
        </>
      }
    >
      {conflict ? (
        <SaveConflict
          conflict={conflict.said}
          labels={LABELS}
          saving={busy}
          returnTo={saveButton}
          format={(field, value) => said(field as FormField, value, names)}
          onResolve={(choices) => {
            const keep = new Set(Object.entries(choices).filter(([, choice]) => choice === "theirs").map(([field]) => field));
            // What was typed while the question was open is yours too (CodeRabbit on #222).
            const mine = formNow.current;
            const fields = [...new Set([...conflict.fields, ...changed(mine, conflict.mine)])];
            const next = merged(formOf(saved ?? conflict.theirs), mine, conflict.theirs, keep, fields);
            const carried = fields.filter((field) => !keep.has(field));
            setSaved(conflict.theirs);
            setForm(next);
            formNow.current = next;
            if (keep.has("category")) {
              // The name goes with the choice, and now: the save below reads it before the page is drawn again.
              setNewCategory(null);
              newCategoryNow.current = null;
            }
            void act(() => save(next, conflict.theirs, carried), "Saved.");
          }}
          onCancel={() => {
            setConflict(null);
          }}
        />
      ) : null}
      <div className="mf-shop-editor">
        <div className="mf-shop-main">
          <Field label="Title" error={errorOf("title")}>
            <Input
              value={form.title}
              maxLength={MAX_TITLE}
              onChange={(event) => {
                set("title", event.target.value);
              }}
            />
          </Field>
          <Field label="One line" hint="Under the title on its card: “Signed, 300 pressed”." error={errorOf("line")}>
            <Input
              value={form.line}
              maxLength={MAX_LINE}
              onChange={(event) => {
                set("line", event.target.value);
              }}
            />
          </Field>
          <MarkdownEditor
            label="Description"
            value={form.description}
            onChange={(text) => {
              set("description", text);
            }}
            preview={async (text) => {
              const { data } = await api.POST(PREVIEW, { body: { description: text } });
              return data?.html ?? "";
            }}
            previewTitle={form.title || "Untitled product"}
            previewNote="This is how the description reads on the product's page."
            hint="Markdown works here: **bold**, *italic*, - for a list and [words](address) for a link."
            maxLength={MAX_DESCRIPTION}
            error={errorOf("description")}
          />
          <VariantsField
            variants={form.variants}
            onChange={(variants) => {
              set("variants", variants);
            }}
            onPickDelivers={(key) => {
              setPicking({ for: "delivers", key });
            }}
            delivering={delivering}
            checked={checked}
            error={checked.variants ?? serverError(refused, "variants")}
          />
        </div>
        <div className="mf-shop-side">
          <Card title="Publish" level={2}>
            <div className="mf-shop-panel">
              {status ? (
                <p className="mf-shop-state">
                  <Pill tone={status.tone}>{status.words}</Pill>
                </p>
              ) : null}
              <div className="mf-shop-actions">
                {live ? (
                  <Button disabled={busy} onClick={() => void act(unpublish, "It's a draft again: it's gone from the shop.")}>
                    Unpublish
                  </Button>
                ) : (
                  <Button disabled={busy} onClick={() => void act(publish, "It's live in the shop.")}>
                    Publish
                  </Button>
                )}
                {saved?.status === "scheduled" ? (
                  <Button disabled={busy} onClick={() => void act(unpublish, "It's a draft again: it won't go live.")}>
                    Back to a draft
                  </Button>
                ) : null}
                {saved ? (
                  <Button
                    disabled={busy}
                    onClick={() => {
                      setDeleting(true);
                    }}
                  >
                    Delete
                  </Button>
                ) : null}
              </div>
              {saved?.sold ? <p className="mf-shop-hint">Orders name it, so it can&rsquo;t be deleted: unpublish it to take it out of the shop.</p> : null}
            </div>
          </Card>
          <Card title="Details" level={2}>
            <div className="mf-shop-panel">
              <Field label="Address" hint={form.slug ? `…/product/${form.slug}` : "Made from the title."} error={errorOf("slug")}>
                <Input
                  value={form.slug}
                  maxLength={MAX_SLUG}
                  onChange={(event) => {
                    setSlugTyped(true);
                    set("slug", event.target.value);
                  }}
                />
              </Field>
              <Field label="Category" error={newCategory === null ? errorOf("category") : undefined}>
                <Select
                  value={categoryChoice}
                  onChange={(event) => {
                    if (event.target.value === NEW_CATEGORY) {
                      setNewCategory("");
                      set("category", "");
                    } else {
                      setNewCategory(null);
                      set("category", event.target.value);
                    }
                  }}
                >
                  <option value="">None</option>
                  {categoryTerms.map((each) => (
                    <option key={each.slug} value={each.slug}>
                      {each.label}
                    </option>
                  ))}
                  {form.category && newCategory === null && !categoryTerms.some((each) => each.slug === form.category) ? (
                    <option value={form.category}>{saved?.category?.label ?? form.category}</option>
                  ) : null}
                  <option value={NEW_CATEGORY}>A new category…</option>
                </Select>
              </Field>
              {newCategory !== null ? (
                <Field label="The new category's name" hint="Such as Poetry books." error={errorOf("category")}>
                  <Input
                    value={newCategory}
                    maxLength={80}
                    onChange={(event) => {
                      setNewCategory(event.target.value);
                      set("category", slugFor(event.target.value));
                    }}
                  />
                </Field>
              ) : null}
              <Field label="Tags" hint="Separated by commas: CD, Parental Advisory." error={errorOf("tags")}>
                <Input
                  value={tagWords}
                  maxLength={600}
                  onChange={(event) => {
                    setTagWords(event.target.value);
                    set("tags", tagsFrom(event.target.value, tagTerms));
                  }}
                />
              </Field>
            </div>
          </Card>
          <Card title="Pictures" level={2}>
            <PicturesField
              pictures={form.pictures}
              onChange={(pictures) => {
                set("pictures", pictures);
              }}
              error={errorOf("pictures")}
            />
          </Card>
          <Card title="About" level={2} description="The release, video or piece it's of: its page links to it.">
            <div className="mf-shop-panel">
              {form.about ? (
                <div className="mf-shop-thing">
                  <span className="mf-shop-words">
                    <span>{form.about.title}</span>
                    {form.about.line ? <span className="mf-shop-quiet">{form.about.line}</span> : null}
                  </span>
                </div>
              ) : (
                <p className="mf-shop-quiet">Nothing chosen.</p>
              )}
              {errorOf("about") ? <p className="mf-field-error">{errorOf("about")}</p> : null}
              <div className="mf-shop-actions">
                <Button
                  size="small"
                  onClick={() => {
                    setPicking({ for: "about" });
                  }}
                >
                  {form.about ? "Change" : "Choose"}
                </Button>
                {form.about ? (
                  <Button
                    size="small"
                    onClick={() => {
                      set("about", null);
                    }}
                  >
                    Clear
                  </Button>
                ) : null}
              </div>
            </div>
          </Card>
        </div>
      </div>
      {picking ? (
        <ThingPicker
          title={picking.for === "about" ? "Choose what it's about" : "Choose what it delivers"}
          types={(picking.for === "about" ? aboutTypes.data?.items : deliverTypes.data?.items) ?? []}
          taken={taken}
          onPick={(thing: Thing) => {
            if (picking.for === "about") {
              set("about", thing);
              setPicking(null);
            } else {
              const key = picking.key;
              set(
                "variants",
                form.variants.map((each) => (each.key === key ? { ...each, delivers: [...each.delivers, thing] } : each)),
              );
            }
          }}
          onClose={() => {
            setPicking(null);
          }}
        />
      ) : null}
      {deleting && saved ? (
        <Dialog
          title={`Delete ${saved.title}?`}
          onClose={() => {
            setDeleting(false);
          }}
        >
          <p className="mf-dialog-lead">
            {live ? "It goes from the shop at once. " : ""}
            The product goes to Trash for 30 days, and can be brought back from there.
          </p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setDeleting(false);
              }}
            >
              Keep it
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void act(remove)}>
              Delete
            </Button>
          </div>
        </Dialog>
      ) : null}
      <UnsavedDialog guard={guard} what="This product" />
    </AdminPage>
  );
}
