// A dish, /admin/dishes/:id (`dev plans/contracts/dishes.md` §2): its words, its
// picture, what's in it, its versions, its allergen line, its color and its place
// on the home page, then the sign-off. One column on a phone, with Save on the
// kit's bar at the window's foot while there's something to save. What a
// published dish says is changed only by someone who may sign it off, and
// everyone else reads it here and is told why. History brings an earlier save back,
// and Delete goes to Trash (hook 15). A save someone else got to first asks which to
// keep (the kit's SaveConflict); leaving with changes asks first (roster's editor is
// the pattern).
import { useQueryClient } from "@tanstack/react-query";
import { useId, useLayoutEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Attention,
  Button,
  Card,
  Dialog,
  Field,
  History,
  Input,
  LoadError,
  SaveBar,
  SaveConflict,
  Select,
  TextArea,
  UnsavedDialog,
  failureWords,
  useSession,
  useToast,
  useTrashNote,
  useUnsavedGuard,
  type SettingsConflict,
} from "@/kernel";

import { ADMIN, CHOICES, LIST, MANAGE, ONE, PREVIEW, PUBLIC_LIST, PUBLIC_ONE, SIGN, SIGN_OFF, TAKE_DOWN, api, dishPath, useApiQuery, type AdminDish, type Choices } from "../api";
import { PictureField } from "../components/PictureField";
import { Parts, Versions } from "../components/Rows";
import { SignOff } from "../components/SignOff";
import {
  LABELS,
  MAX_ALLERGENS,
  MAX_NAME,
  MAX_SLUG,
  MAX_SUMMARY,
  MAX_TAGLINE,
  body,
  changed,
  conflictOf,
  formOf,
  merged,
  problems,
  said,
  settled,
  type Form,
  type FormField,
} from "../editing";
import "../dishes.css";

type Conflict = { said: SettingsConflict; theirs: AdminDish; mine: Form; fields: FormField[] };

/** Where the server says a field went wrong: a body's field is `body.<name>`, a service's `<name>`. */
function fieldError(problem: unknown, field: FormField): string | undefined {
  if (!(problem instanceof ApiProblem)) return undefined;
  const key = Object.keys(problem.errors).find((each) => each === field || each === `body.${field}` || each.startsWith(`body.${field}.`));
  return key === undefined ? undefined : problem.errors[key]?.[0];
}

function Editor({ dish, choices, manages, signs }: { dish: AdminDish; choices: Choices; manages: boolean; signs: boolean }) {
  const id = useId();
  const queryClient = useQueryClient();
  const toast = useToast();
  const trashed = useTrashNote();
  const navigate = useNavigate();
  const [saved, setSaved] = useState<AdminDish>(dish);
  const [form, setForm] = useState<Form>(() => formOf(dish));
  // The fields as they stand now, for an answer that lands after more typing.
  const formNow = useRef(form);
  useLayoutEffect(() => {
    formNow.current = form;
  });
  const [checked, setChecked] = useState<Partial<Record<FormField, string>>>({});
  const [refused, setRefused] = useState<unknown>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [busy, setBusy] = useState(false);
  // While a sign-off or a take-down is on its way the fields hold still: its answer is the dish they
  // show. So do they while SaveConflict asks which of two to keep, as it asks about what they say.
  const [moving, setMoving] = useState(false);
  const held = moving || conflict !== null;
  const [deleting, setDeleting] = useState(false);
  const words = useRef<HTMLDivElement>(null);

  const live = saved.status === "published";
  const edits = manages && (!live || signs);
  const changes = changed(form, formOf(saved));
  const dirty = changes.length > 0;
  const names = new Map<string, string>([
    ...choices.renders.map((each) => [each.key, each.label] as const),
    ...choices.colors.map((each) => [`color:${each.key}`, each.label] as const),
    ...choices.home.map((each) => [`home:${each.key}`, each.label] as const),
  ]);

  function set<K extends FormField>(field: K, value: Form[K]) {
    setForm((now) => ({ ...now, [field]: value }));
  }

  /** The other pages read the dish again, the site's own among them. */
  async function refresh() {
    await Promise.all([LIST, PUBLIC_LIST, PUBLIC_ONE, PREVIEW].map((path) => queryClient.invalidateQueries({ queryKey: ["get", path] })));
  }

  function keep(data: AdminDish) {
    queryClient.setQueryData(["get", ONE, { params: { path: { dish_id: data.id } } }], data);
    setSaved(data);
    void refresh();
  }

  /** A version from the dish's History is back: every field as the server has it now. */
  async function reread() {
    const { data } = await api.GET(ONE, { params: { path: { dish_id: saved.id } } });
    if (!data) throw new Error("The site answered without the dish.");
    keep(data);
    setForm(formOf(data));
    setChecked({});
    setRefused(null);
    setConflict(null);
  }

  /**
   * Saves `next` onto the dish as it is now, `theirs`. Words written on a draft
   * someone perfected meanwhile stop here first: saving them now would put them on the site.
   */
  async function saveOnto(next: Form, theirs: AdminDish, fields: readonly FormField[], onto: AdminDish): Promise<AdminDish> {
    setSaved(theirs);
    setForm(next);
    formNow.current = next;
    if (onto.status !== "published" && theirs.status === "published" && changed(next, formOf(theirs)).some((each) => each !== "home")) {
      setConflict(null);
      throw new Error(
        `${theirs.name} was marked as perfected while you were editing. Your changes are still here, and not on the site: ${
          signs ? "Save and sign off puts them there." : "take it down to save them, or ask someone who may sign it off."
        }`,
      );
    }
    return save(next, theirs, fields);
  }

  async function save(from: Form = form, onto: AdminDish = saved, carried: readonly FormField[] = []): Promise<AdminDish> {
    const sent = changed(from, formOf(onto));
    // A home page place alone isn't held to what a sign-off needs, as the server has it.
    const found = problems(from, onto.status === "published" && sent.some((each) => each !== "home"));
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setRefused(null);
    if (sent.length === 0) {
      setConflict(null); // theirs kept for every field: nothing to send, and the question is answered
      return onto;
    }
    try {
      const { data } = await api.PATCH(ONE, { params: { path: { dish_id: onto.id } }, body: { version: onto.version, ...body(from, sent, onto) } });
      if (!data) throw new Error("The site answered without the dish.");
      keep(data);
      setForm((now) => settled(now, from, data));
      setConflict(null);
      return data;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "dishes.changed") {
        const theirs = error.extra.dish as AdminDish;
        const latest = formNow.current;
        const fields = [...new Set([...carried, ...sent, ...changed(latest, formOf(onto))])];
        const asked = conflictOf(error.detail, formOf(onto), latest, theirs, fields);
        if (asked.conflicts.length === 0) {
          // They changed only what you didn't: theirs, with yours on top, saved again.
          return saveOnto(merged(formOf(onto), latest, theirs, new Set(), fields), theirs, fields, onto);
        }
        setConflict({ said: asked, theirs, mine: latest, fields });
      }
      throw error;
    }
  }

  /** `what`, then its note; none where `what` says what happened itself. */
  async function act<T>(what: () => Promise<T>, done?: string | ((answer: T) => string)) {
    setBusy(true);
    try {
      const answer = await what();
      if (done !== undefined) toast({ tone: "success", text: typeof done === "string" ? done : done(answer) });
    } catch (error) {
      setRefused(error);
      if (!(error instanceof ApiProblem && error.code === "dishes.changed" && error.extra.dish !== undefined && dirty)) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      }
    } finally {
      setBusy(false);
      setMoving(false);
    }
  }

  /** Where a save landed, which someone else may have moved meanwhile. */
  function savedWords(now: AdminDish): string {
    if (now.status === "published") return "Saved: the site shows it now.";
    return live ? "Saved. It's a draft: someone took it down." : "Saved.";
  }

  async function signOff() {
    try {
      const { data } = await api.POST(SIGN, { params: { path: { dish_id: saved.id } }, body: { version: saved.version } });
      if (!data) throw new Error("The site answered without the dish.");
      keep(data);
      setForm((now) => settled(now, form, data));
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "dishes.changed") {
        // It moved since it was read: nothing is published, and the dish as it is now is here to read.
        const theirs = error.extra.dish as AdminDish;
        keep(theirs);
        setForm(formOf(theirs));
      }
      throw error;
    }
  }

  async function takeDown() {
    const { data } = await api.POST(TAKE_DOWN, { params: { path: { dish_id: saved.id } } });
    if (!data) throw new Error("The site answered without the dish.");
    keep(data);
  }

  async function remove() {
    await api.DELETE(ONE, { params: { path: { dish_id: saved.id } } });
    queryClient.removeQueries({ queryKey: ["get", ONE, { params: { path: { dish_id: saved.id } } }] });
    await refresh();
    guard.release();
    setDeleting(false);
    trashed({ type: "dishes.dish", id: saved.id, title: saved.name });
    void navigate(ADMIN);
  }

  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await save();
      return null;
    } catch (error) {
      return error instanceof Error ? failureWords(error) : "";
    }
  });

  const errorOf = (field: FormField) => checked[field] ?? fieldError(refused, field);
  const saveWords = live && changes.some((each) => each !== "home") ? "Save and sign off" : "Save";
  const submit = () => {
    void act(() => save(), savedWords);
  };

  return (
    <AdminPage
      page="Dishes"
      crumb={saved.name}
      title={saved.name}
      lead={live ? `On the site at ${dishPath(saved.slug)}.` : "A draft: nobody sees it until it's marked as perfected."}
      actions={
        manages ? (
          // Under the editor's own class: its buttons, and its dialogs', are a thumb's size on a phone.
          <div className="mf-dishes">
            <History type="dishes.dish" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => act(reread)} />
          </div>
        ) : undefined
      }
    >
      <div className="mf-dishes mf-dishes-editor">
        {!edits ? (
          <Attention
            tone="info"
            what={manages ? "This dish is signed off" : "You can sign this dish off, not edit it"}
            why={
              manages
                ? "Only someone who may sign dishes off changes what it says. You can still move it on the home page, or take it down and edit the draft."
                : "Read it here and on the site. Someone who edits dishes makes any change."
            }
          />
        ) : null}
        {/* Not a <form>: the pictures' pickers open inside it, with forms of their own, and Save is the bar's. */}
        <div ref={words} className="mf-dishes-form" role="group" aria-label={`The dish ${saved.name}`} tabIndex={-1}>
          {conflict ? (
            <SaveConflict
              conflict={conflict.said}
              labels={LABELS}
              saving={busy}
              returnTo={words}
              format={(field, value) => said(field as FormField, value, names)}
              onResolve={(picked) => {
                const theirs = new Set(Object.entries(picked).filter(([, choice]) => choice === "theirs").map(([field]) => field));
                const next = merged(formOf(saved), conflict.mine, conflict.theirs, theirs, conflict.fields);
                const carried = conflict.fields.filter((field) => !theirs.has(field));
                void act(() => saveOnto(next, conflict.theirs, carried, saved), savedWords);
              }}
              onCancel={() => {
                setConflict(null);
              }}
            />
          ) : null}
          <fieldset className="mf-dishes-all" disabled={!edits || held} aria-label="What the dish says">
            <Card title="The dish">
              <div className="mf-dishes-fields">
                <PictureField
                  of="the dish"
                  size="large"
                  picture={form.picture}
                  renders={choices.renders}
                  error={errorOf("picture")}
                  onChange={(picture) => {
                    set("picture", picture);
                  }}
                />
                <Field label={LABELS.name} error={errorOf("name")}>
                  <Input
                    value={form.name}
                    maxLength={MAX_NAME}
                    onChange={(event) => {
                      set("name", event.target.value);
                    }}
                  />
                </Field>
                <Field
                  label={LABELS.slug}
                  hint={saved.slug_fixed ? `${dishPath(form.slug)}. It stays, so links to the dish keep working.` : `${dishPath(form.slug || "…")}. It's fixed once the dish is signed off.`}
                  error={errorOf("slug")}
                >
                  <Input
                    value={form.slug}
                    maxLength={MAX_SLUG}
                    readOnly={saved.slug_fixed}
                    autoCapitalize="none"
                    spellCheck={false}
                    onChange={(event) => {
                      set("slug", event.target.value);
                    }}
                  />
                </Field>
                <Field label={LABELS.tagline} hint="One line under the name." error={errorOf("tagline")}>
                  <Input
                    value={form.tagline}
                    maxLength={MAX_TAGLINE}
                    onChange={(event) => {
                      set("tagline", event.target.value);
                    }}
                  />
                </Field>
                <Field label={LABELS.summary} hint="What it is, in a sentence or two." error={errorOf("summary")}>
                  <TextArea
                    value={form.summary}
                    rows={4}
                    maxLength={MAX_SUMMARY}
                    onChange={(event) => {
                      set("summary", event.target.value);
                    }}
                  />
                </Field>
                {choices.colors.length ? (
                  <fieldset className="mf-dishes-colors">
                    <legend className="mf-field-label">{LABELS.color}</legend>
                    <div className="mf-dishes-swatches">
                      {[{ key: "", label: "None", swatch: "" }, ...choices.colors].map((each) => (
                        <label key={each.key} className="mf-dishes-swatch">
                          <input
                            type="radio"
                            name={`${id}-color`}
                            checked={form.color === each.key}
                            onChange={() => {
                              set("color", each.key);
                            }}
                          />
                          <span className="mf-dishes-swatch-dot" aria-hidden="true" style={each.swatch ? { background: each.swatch } : undefined} />
                          {each.label}
                        </label>
                      ))}
                    </div>
                    {errorOf("color") ? <p className="mf-field-error">{errorOf("color")}</p> : null}
                  </fieldset>
                ) : null}
              </div>
            </Card>
            <Card>
              <Parts
                parts={form.parts}
                renders={choices.renders}
                error={errorOf("parts")}
                onChange={(parts) => {
                  set("parts", parts);
                }}
              />
            </Card>
            <Card>
              <Versions
                versions={form.versions}
                error={errorOf("versions")}
                onChange={(versions) => {
                  set("versions", versions);
                }}
              />
            </Card>
            <Card title={LABELS.allergens}>
              <Field label="Allergen line" hint="What someone with an allergy must know, for every version. People rely on this one." error={errorOf("allergens")}>
                <TextArea
                  value={form.allergens}
                  rows={3}
                  maxLength={MAX_ALLERGENS}
                  onChange={(event) => {
                    set("allergens", event.target.value);
                  }}
                />
              </Field>
            </Card>
          </fieldset>
          {choices.home.length ? (
            <Card title={LABELS.home}>
              <Field label="Its place" error={errorOf("home")}>
                <Select
                  value={form.home}
                  disabled={!manages || held}
                  onChange={(event) => {
                    set("home", event.target.value);
                  }}
                >
                  <option value="">Not on the home page</option>
                  {choices.home.map((each) => (
                    <option key={each.key} value={each.key}>
                      {each.label}
                    </option>
                  ))}
                  {form.home && !names.has(`home:${form.home}`) ? <option value={form.home}>{form.home}</option> : null}
                </Select>
              </Field>
            </Card>
          ) : null}
        </div>
        <SignOff
          dish={saved}
          signs={signs}
          dirty={dirty}
          busy={busy}
          onSign={() => {
            setMoving(true);
            void act(signOff, `${saved.name} is perfected, and on the site.`);
          }}
          onTakeDown={() => {
            setMoving(true);
            void act(takeDown, `${saved.name} is a draft again.`);
          }}
        />
        {manages && !live ? (
          <Button
            className="mf-dishes-delete"
            disabled={busy}
            onClick={() => {
              setDeleting(true);
            }}
          >
            Delete this dish
          </Button>
        ) : null}
        <SaveBar
          changes={changes.length}
          saving={busy}
          saveLabel={saveWords}
          onSave={submit}
          onDiscard={() => {
            setForm(formOf(saved));
            setChecked({});
            setRefused(null);
            setConflict(null);
          }}
        />
        {deleting ? (
          <Dialog
            title={`Delete ${saved.name}?`}
            onClose={() => {
              setDeleting(false);
            }}
          >
            <p className="mf-dialog-lead">The dish goes to Trash for 30 days with its parts and versions, and can be brought back from there.</p>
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
      </div>
      <UnsavedDialog guard={guard} what="This dish" />
    </AdminPage>
  );
}

export default function DishEditor() {
  const session = useSession();
  const can = (key: string) => session.status === "signed-in" && session.can(key);
  const chosen = useParams().id ?? "";
  const one = useApiQuery("get", ONE, { params: { path: { dish_id: chosen } } }, { enabled: chosen !== "" });
  const choices = useApiQuery("get", CHOICES);
  if (one.error || choices.error) {
    return (
      <AdminPage page="Dishes" title="Dish">
        {one.error ? <LoadError what="The dish" error={one.error} onRetry={() => void one.refetch()} /> : null}
        {choices.error ? <LoadError what="What the site offers a dish" error={choices.error} onRetry={() => void choices.refetch()} /> : null}
      </AdminPage>
    );
  }
  if (!one.data || !choices.data) return null;
  return <Editor key={one.data.id} dish={one.data} choices={choices.data} manages={can(MANAGE)} signs={can(SIGN_OFF)} />;
}
