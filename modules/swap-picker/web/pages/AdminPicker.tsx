// A place's picker, /admin/swap-picker/:place (`dev plans/contracts/
// swap-picker.md` §2): its title and line, its choices, then what it still
// needs and "Put it live". One column on a phone, with Save on the kit's bar
// at the window's foot while there's something to save. A live one is changed
// only by someone who may put one live, and everyone else reads it here and is
// told why. When a dish a choice is has changed since the picker was last
// approved, it says so, with "It's still right". History brings an earlier save
// back, and Delete goes to Trash (hook 15), whose links know the picker by its
// id: that address goes on to its place's. A save someone else got to first asks
// which to keep (the kit's SaveConflict); leaving with changes asks first
// (dishes' editor is the pattern).
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router";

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
  UnsavedDialog,
  and,
  failureWords,
  useSession,
  useToast,
  useTrashNote,
  useUnsavedGuard,
  type SettingsConflict,
} from "@/kernel";

import { ABOUT, ADMIN, GO_LIVE, LIST, MANAGE, ONE, PUBLIC_ONE, PUBLISH, STILL_RIGHT, TAKE_DOWN, api, editorPath, useApiQuery, type AdminPicker, type AdminPickers, type PickerPlace, type SwapThingType } from "../api";
import { Choices } from "../components/Choices";
import { GoLive } from "../components/GoLive";
import {
  LABELS,
  MAX_LEAD,
  MAX_TITLE,
  NO_PROBLEMS,
  anyProblem,
  body,
  changed,
  conflictOf,
  formOf,
  merged,
  problems,
  problemsIn,
  said,
  seenOf,
  settled,
  type Form,
  type FormField,
  type Problems,
} from "../editing";
import "../swap.css";

type Conflict = { said: SettingsConflict; theirs: AdminPicker; mine: Form; fields: FormField[] };

type EditorProps = {
  at: PickerPlace;
  offers: Pick<AdminPickers, "renders" | "colors">;
  types: readonly SwapThingType[];
  manages: boolean;
  publishes: boolean;
};

function Editor({ at, offers, types, manages, publishes }: EditorProps) {
  const { place } = at;
  const queryClient = useQueryClient();
  const toast = useToast();
  const trashed = useTrashNote();
  const navigate = useNavigate();
  const [saved, setSaved] = useState<AdminPicker | null>(at.picker);
  const [form, setForm] = useState<Form>(() => formOf(at.picker));
  // The fields as they stand now, for an answer that lands after more typing.
  const formNow = useRef(form);
  useLayoutEffect(() => {
    formNow.current = form;
  });
  const [wrong, setWrong] = useState<Problems>(NO_PROBLEMS);
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [busy, setBusy] = useState(false);
  // While a move on or off the site is on its way the fields hold still: its answer is the picker
  // they show. So do they while SaveConflict asks which of two to keep, as it asks about what they say.
  const [moving, setMoving] = useState(false);
  const held = moving || conflict !== null;
  const [deleting, setDeleting] = useState(false);
  const words = useRef<HTMLDivElement>(null);

  const live = saved?.status === "published";
  const named = at.where !== null;
  const edits = manages && named && (!live || publishes);
  const changes = changed(form, formOf(saved));
  const dirty = changes.length > 0;
  const moved = saved?.choices.filter((each) => each.about?.changed_since) ?? [];

  function set(change: Partial<Form>) {
    setForm((now) => ({ ...now, ...change }));
  }

  /** The picker as it is now, here and where the other pages read it. */
  function keep(data: AdminPicker | null) {
    setSaved(data);
    queryClient.setQueryData<AdminPickers>(["get", LIST], (now) => (now ? { ...now, places: now.places.map((each) => (each.place === place ? { ...each, picker: data } : each)) } : now));
    void queryClient.invalidateQueries({ queryKey: ["get", LIST] });
    void queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_ONE] });
  }

  /** Marks what's wrong, and opens each choice that has something. */
  function mark(found: Problems) {
    setWrong(found);
    const keys = Object.keys(found.each);
    if (keys.length) setOpen((now) => new Set([...now, ...keys]));
  }

  /**
   * Saves `next` onto the picker as it is now, `theirs`. Words written on a draft
   * someone put live meanwhile stop here first: saving them now would put them on the site.
   */
  async function saveOnto(next: Form, theirs: AdminPicker, fields: readonly FormField[], onto: AdminPicker | null): Promise<AdminPicker | null> {
    setSaved(theirs);
    setForm(next);
    formNow.current = next;
    if (onto?.status !== "published" && theirs.status === "published" && changed(next, formOf(theirs)).length > 0) {
      setConflict(null);
      throw new Error(
        `This picker was put live while you were editing. Your changes are still here, and not on the site: ${publishes ? "Update the site puts them there." : "take it down to save them, or ask someone who may put one live."}`,
      );
    }
    return save(next, theirs, fields);
  }

  async function save(from: Form = form, onto: AdminPicker | null = saved, carried: readonly FormField[] = []): Promise<AdminPicker | null> {
    const base = formOf(onto);
    const sent = changed(from, base);
    const found = problems(from, onto?.status === "published");
    mark(found);
    if (anyProblem(found)) throw new Error("Some fields need fixing first: they're marked.");
    if (sent.length === 0) {
      setConflict(null); // theirs kept for every field: nothing to send, and the question is answered
      return onto;
    }
    try {
      const { data } = await api.PUT(ONE, { params: { path: { place } }, body: body(from, onto) });
      if (!data) throw new Error("The site answered without the picker.");
      keep(data);
      setForm((now) => settled(now, from, data));
      setConflict(null);
      return data;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "swap-picker.changed") {
        const theirs = error.extra.picker as AdminPicker | null;
        if (!theirs) {
          // Deleted meanwhile: what's here is a first save again.
          setSaved(null);
          setConflict(null);
          setForm((now) => ({ ...now, choices: now.choices.map((each) => ({ ...each, id: null })) }));
          throw new Error("Someone deleted this picker while you were editing. Your words are still here: Save makes it again, as a draft.", { cause: error });
        }
        const latest = formNow.current;
        const fields = [...new Set([...carried, ...sent, ...changed(latest, base)])];
        const asked = conflictOf(error.detail, base, latest, theirs, fields);
        // They changed only what you didn't: theirs, with yours on top, saved again.
        if (asked.conflicts.length === 0) return saveOnto(merged(latest, theirs, new Set(), fields), theirs, fields, onto);
        setConflict({ said: asked, theirs, mine: latest, fields });
      } else if (error instanceof ApiProblem) {
        mark(problemsIn(error.errors, from));
      }
      throw error;
    }
  }

  async function act<T>(what: () => Promise<T>, done?: string | ((answer: T) => string)) {
    setBusy(true);
    try {
      const answer = await what();
      if (done !== undefined) toast({ tone: "success", text: typeof done === "string" ? done : done(answer) });
    } catch (error) {
      // SaveConflict asks about this one itself.
      if (!(error instanceof ApiProblem && error.code === "swap-picker.changed" && dirty)) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      }
    } finally {
      setBusy(false);
      setMoving(false);
    }
  }

  /** Where a save landed, which someone else may have moved meanwhile. */
  function savedWords(now: AdminPicker | null): string {
    if (now?.status === "published") return "Saved: the site shows it now.";
    return live ? "Saved. It's a draft: someone took it down." : "Saved.";
  }

  /** Approves the picker as it's read here, each dish as it stood on this screen. */
  async function approve(picker: AdminPicker, path: typeof GO_LIVE | typeof STILL_RIGHT) {
    try {
      const { data } = await api.POST(path, { params: { path: { place } }, body: { version: picker.version, seen: seenOf(picker) } });
      if (!data) throw new Error("The site answered without the picker.");
      keep(data);
      setForm((now) => settled(now, form, data));
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "swap-picker.changed") {
        // It moved since it was read: nothing is approved, and the picker as it is now is here to read.
        const theirs = error.extra.picker as AdminPicker | null;
        keep(theirs);
        if (!dirty) setForm(formOf(theirs));
      }
      throw error;
    }
  }

  async function takeDown() {
    const { data } = await api.POST(TAKE_DOWN, { params: { path: { place } } });
    if (!data) throw new Error("The site answered without the picker.");
    keep(data);
  }

  /** A version from the picker's History is back: every field as the server has it now. */
  async function reread() {
    const { data } = await api.GET(LIST);
    const now = data?.places.find((each) => each.place === place)?.picker;
    if (!now) throw new Error("The site answered without the picker.");
    keep(now);
    setForm(formOf(now));
    setWrong(NO_PROBLEMS);
    setConflict(null);
  }

  async function remove(now: AdminPicker) {
    await api.DELETE(ONE, { params: { path: { place } } });
    guard.release();
    setDeleting(false);
    keep(null);
    trashed({ type: "swap-picker.picker", id: now.id, title: at.name });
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

  return (
    <AdminPage
      page="Swap picker"
      crumb={at.name}
      title={at.name}
      lead={at.where === null ? "No page of the site has this place any more." : `On ${at.where}.`}
      actions={
        manages && saved ? (
          // Under the editor's own class: its buttons, and its dialogs', are a thumb's size on a phone.
          <div className="mf-swap-admin">
            <History type="swap-picker.picker" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => act(reread)} />
          </div>
        ) : undefined
      }
    >
      <div className="mf-swap-admin mf-swap-editor">
        {!named ? (
          <Attention tone="warning" what="The site's code no longer has this place" why={live ? "Nobody sees this picker. Take it down, then delete it." : "Nobody can see this picker. Delete it, or have the site's code name its place again."} />
        ) : !edits ? (
          <Attention
            tone="info"
            what={manages ? "This picker is on the site" : "You can put this picker live, not edit it"}
            why={manages ? "Only someone who may put pickers live changes what it says. You can take it down and edit the draft." : "Read it here. Someone who edits pickers makes any change."}
          />
        ) : null}
        {saved && moved.length ? (
          <div className="mf-swap-stack">
            <Attention
              tone="warning"
              what={`${and(moved.map((each) => each.about?.title ?? each.name))} ${moved.length === 1 ? "has" : "have"} changed since this picker was last approved`}
              why="Read each choice's allergen line beside the dish's own as it says now. The picker stays on the site until you take it down."
            />
            <ul className="mf-swap-read" aria-label="What changed">
              {moved.map((each) => (
                <li key={each.id}>
                  <span className="mf-swap-strong">{each.name}</span>
                  <blockquote className="mf-swap-quote">{each.allergens.text}</blockquote>
                  {each.about?.caution ? <p className="mf-swap-hint">{`${each.about.title ?? "Its dish"}'s own line now says: ${each.about.caution}`}</p> : null}
                </li>
              ))}
            </ul>
            {publishes ? (
              <div className="mf-swap-actions">
                <Button
                  disabled={busy || dirty}
                  onClick={() => {
                    setMoving(true);
                    void act(() => approve(saved, STILL_RIGHT), "Noted: it's still right.");
                  }}
                >
                  It&rsquo;s still right
                </Button>
                {dirty ? <span className="mf-swap-hint">Saving your changes says so too.</span> : null}
              </div>
            ) : (
              <p className="mf-swap-hint">Someone who may put pickers live says whether it&rsquo;s still right.</p>
            )}
          </div>
        ) : null}
        {/* Not a <form>: the pickers inside open forms of their own, and Save is the bar's. */}
        <div ref={words} className="mf-swap-form" role="group" aria-label={`The picker ${at.name}`} tabIndex={-1}>
          {conflict ? (
            <SaveConflict
              conflict={conflict.said}
              labels={LABELS}
              saving={busy}
              returnTo={words}
              format={(_field, value) => said(value)}
              onResolve={(picked) => {
                const theirs = new Set(Object.entries(picked).filter(([, choice]) => choice === "theirs").map(([field]) => field));
                const next = merged(conflict.mine, conflict.theirs, theirs, conflict.fields);
                const carried = conflict.fields.filter((field) => !theirs.has(field));
                void act(() => saveOnto(next, conflict.theirs, carried, saved), savedWords);
              }}
              onCancel={() => {
                setConflict(null);
              }}
            />
          ) : null}
          <fieldset className="mf-swap-form" disabled={!edits || held} aria-label="What the picker says">
            <Card title="The section">
              <div className="mf-swap-stack">
                <Field label={LABELS.title} hint="Such as: Pick your base." error={wrong.title}>
                  <Input
                    value={form.title}
                    maxLength={MAX_TITLE}
                    onChange={(event) => {
                      set({ title: event.target.value });
                    }}
                  />
                </Field>
                <Field label={LABELS.lead} hint="You can leave it out." error={wrong.lead}>
                  <Input
                    value={form.lead}
                    maxLength={MAX_LEAD}
                    onChange={(event) => {
                      set({ lead: event.target.value });
                    }}
                  />
                </Field>
              </div>
            </Card>
            <Card>
              <Choices
                choices={form.choices}
                renders={offers.renders}
                colors={offers.colors}
                types={types}
                problems={wrong}
                readOnly={!edits}
                open={open}
                onOpen={setOpen}
                onChange={(choices) => {
                  set({ choices });
                }}
              />
            </Card>
          </fieldset>
        </div>
        {saved ? (
          <GoLive
            picker={saved}
            named={named}
            publishes={publishes}
            dirty={dirty}
            busy={busy}
            onPublish={() => {
              setMoving(true);
              void act(() => approve(saved, GO_LIVE), "It's on the site.");
            }}
            onTakeDown={() => {
              setMoving(true);
              void act(takeDown, "It's a draft again: it's gone from the site.");
            }}
          />
        ) : null}
        {manages && saved && !live ? (
          <Button
            className="mf-swap-delete"
            disabled={busy}
            onClick={() => {
              setDeleting(true);
            }}
          >
            Delete this picker
          </Button>
        ) : null}
        {edits ? (
          <SaveBar
            changes={changes.length}
            saving={busy}
            saveLabel={live ? "Update the site" : "Save"}
            onSave={() => {
              void act(() => save(), savedWords);
            }}
            onDiscard={() => {
              setForm(formOf(saved));
              setWrong(NO_PROBLEMS);
              setConflict(null);
            }}
          />
        ) : null}
        {deleting && saved ? (
          <Dialog
            title={`Delete the picker in ${at.name}?`}
            onClose={() => {
              setDeleting(false);
            }}
            returnTo={words}
          >
            <p className="mf-dialog-lead">The place is empty again. The picker goes to Trash for 30 days with its choices, and can be brought back from there.</p>
            <div className="mf-dialog-actions">
              <Button
                onClick={() => {
                  setDeleting(false);
                }}
              >
                Keep it
              </Button>
              <Button variant="primary" disabled={busy} onClick={() => void act(() => remove(saved))}>
                Delete
              </Button>
            </div>
          </Dialog>
        ) : null}
      </div>
      <UnsavedDialog guard={guard} what="This picker" />
    </AdminPage>
  );
}

export default function AdminPickerPage() {
  const session = useSession();
  const can = (key: string) => session.status === "signed-in" && session.can(key);
  const manages = can(MANAGE);
  const place = useParams().place ?? "";
  const pickers = useApiQuery("get", LIST);
  const things = useApiQuery("get", ABOUT, {}, { enabled: manages });
  const at = pickers.data?.places.find((each) => each.place === place);
  // The trash's Open and a version's own links know a picker by its id.
  const moved = at ? undefined : pickers.data?.places.find((each) => each.picker?.id === place);
  if (pickers.error || (pickers.data && !at && !moved)) {
    return (
      <AdminPage page="Swap picker" title="Swap picker">
        {pickers.error ? <LoadError what="The picker" error={pickers.error} onRetry={() => void pickers.refetch()} /> : <p>The site has no place of that name for a picker.</p>}
      </AdminPage>
    );
  }
  if (!pickers.data) return null;
  if (moved) return <Navigate to={editorPath(moved.place)} replace />;
  if (!at) return null;
  // Without the types a choice links to nothing new; everything else still works.
  return <Editor key={place} at={at} offers={pickers.data} types={things.data?.types ?? []} manages={manages} publishes={can(PUBLISH)} />;
}
