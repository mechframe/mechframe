// A panel's editor (`dev plans/contracts/nutrition-facts.md` §2): what it's for,
// the serving, where the numbers came from, each nutrient's amount as typed, and
// the panel as visitors would see it beside them. Someone who may only edit saves
// drafts; someone who may put one live does, or says a live one's numbers are
// still right after what it's for has changed. A save someone else got to first
// asks which to keep (the kit's SaveConflict); leaving with changes asks first
// (portfolio's editor is the pattern). History brings an earlier save back, and
// Delete goes to Trash (hook 15).
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";

import { Accordion, ApiProblem, Attention, Button, Card, Dialog, Field, History, Input, Pill, SaveConflict, UnsavedDialog, buttonClass, failureWords, useToast, useTrashNote, useUnsavedGuard, type SettingsConflict } from "@/kernel";

import { GO_LIVE, LIST, ONE, PUBLIC_LIST, STILL_RIGHT, TAKE_DOWN, aboutWords, api, missingWords, type AdminPanel, type Nutrient } from "../api";
import { MAX_SERVING, allEstimated, body, changed, conflictOf, fieldOf, formOf, labelsOf, merged, problems, type Form, type FormField } from "../editing";
import { AmountRows } from "./AmountRows";
import { NutritionPanel } from "./NutritionPanel";
import { Sources } from "./Sources";

export type PanelEditorProps = {
  panel: AdminPanel;
  nutrients: readonly Nutrient[];
  /** Whether this person may edit a draft, and put one on the site. */
  manages: boolean;
  publishes: boolean;
  onDeleted: () => void;
};

type Conflict = { said: SettingsConflict; theirs: AdminPanel; mine: Form; fields: FormField[] };

function answered(data: AdminPanel | undefined): AdminPanel {
  if (!data) throw new Error("The site answered without the panel.");
  return data;
}

/** The panel in a refusal that says someone saved it since. */
function theirsIn(error: unknown): AdminPanel | null {
  return error instanceof ApiProblem && error.code === "nutrition-facts.changed" ? (error.extra.panel as AdminPanel) : null;
}

function refusals(error: unknown): Partial<Record<FormField | "about", string>> {
  if (!(error instanceof ApiProblem)) return {};
  return Object.fromEntries(Object.entries(error.errors).map(([name, words]) => [fieldOf(name), words[0]]));
}

export function PanelEditor({ panel, nutrients, manages, publishes, onDeleted }: PanelEditorProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const trashed = useTrashNote();
  const [saved, setSaved] = useState(panel);
  const [form, setForm] = useState<Form>(() => formOf(panel));
  // The fields as they stand now, for an answer that lands after more typing.
  const formNow = useRef(form);
  useLayoutEffect(() => {
    formNow.current = form;
  });
  const [checked, setChecked] = useState<Partial<Record<FormField, string>>>({});
  const [refused, setRefused] = useState<unknown>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  // While a move on or off the site is on its way the fields hold still: its answer is the panel
  // they show. So do they while SaveConflict asks about what they say (dishes', #324).
  const [moving, setMoving] = useState(false);
  const held = moving || conflict !== null;
  const saveButton = useRef<HTMLButtonElement>(null);

  const live = saved.status === "published";
  const edits = manages && (!live || publishes);
  const dirty = changed(form, formOf(saved)).length > 0;
  const every = allEstimated(form);
  const usual = nutrients.filter((each) => each.usual);
  const more = nutrients.filter((each) => !each.usual);
  const entered = more.filter((each) => form.values[each.key]?.text.trim()).length;
  const name = aboutWords(saved.about);
  const errors = { ...refusals(refused), ...checked };

  async function refresh() {
    await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", LIST] }), queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_LIST] })]);
  }

  /** Takes in a panel the server answered with: what was typed that `sent` didn't hold stays as typed, still unsaved. */
  function took(data: AdminPanel, sent: Form) {
    queryClient.setQueryData(["get", ONE, { params: { path: { panel_id: data.id } } }], data);
    setSaved(data);
    setForm((now) => merged(now, data, new Set(), changed(now, sent)));
    setConflict(null);
    setRefused(null);
    void refresh();
  }

  /**
   * Saves `next` onto the panel as it is now, `theirs`. Numbers typed on a draft someone put
   * live meanwhile stop here first: saving them now would put them on the site. `seen` stays the
   * thing as it was on the screen they were typed at: `theirs` may tell of a later one.
   */
  async function saveOnto(next: Form, theirs: AdminPanel, fields: readonly FormField[], onto: AdminPanel, seen: string | null): Promise<AdminPanel> {
    setSaved(theirs);
    setForm(next);
    formNow.current = next;
    if (onto.status !== "published" && theirs.status === "published" && changed(next, formOf(theirs)).length > 0) {
      setConflict(null);
      throw new Error(`This panel went on the site while you were editing. Your changes are still here, and not on the site: ${publishes ? "Update puts them there." : "take it down to save them, or ask someone who may put one live."}`);
    }
    return save(next, theirs, fields, seen);
  }

  async function save(from: Form = form, onto: AdminPanel = saved, carried: readonly FormField[] = [], seen: string | null = onto.about.changed): Promise<AdminPanel> {
    const found = problems(from);
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some numbers need fixing first: they're marked.");
    setRefused(null);
    const sent = changed(from, formOf(onto));
    if (sent.length === 0) {
      setConflict(null); // theirs kept for every field: nothing to send, and the question is answered
      return onto;
    }
    try {
      const { data } = await api.PATCH(ONE, {
        params: { path: { panel_id: onto.id } },
        // A live panel's save says its numbers are right for the thing as it's shown here.
        body: { version: onto.version, ...body(from, sent), ...(onto.status === "published" ? { seen } : {}) },
      });
      const now = answered(data);
      took(now, from);
      return now;
    } catch (error) {
      const theirs = theirsIn(error);
      if (theirs && error instanceof ApiProblem) {
        const latest = formNow.current;
        // Yours: what this save sent, even if typed back since, and what's typed now.
        const fields = [...new Set([...carried, ...sent, ...changed(latest, formOf(onto))])];
        const conflicting = conflictOf(error.detail, formOf(onto), latest, theirs, fields, nutrients);
        if (conflicting.conflicts.length === 0) {
          // They changed only what you didn't: theirs, with yours on top, saved again.
          return saveOnto(merged(latest, theirs, new Set(), fields), theirs, fields, onto, seen);
        }
        setConflict({ said: conflicting, theirs, mine: latest, fields });
      }
      throw error;
    }
  }

  async function act<T>(what: () => Promise<T>, done?: string | ((answer: T) => string)) {
    setBusy(true);
    try {
      const answer = await what();
      if (done) toast({ tone: "success", text: typeof done === "string" ? done : done(answer) });
    } catch (error) {
      setRefused(error);
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
    } finally {
      setBusy(false);
      setMoving(false);
    }
  }

  /** Where a save landed, which someone else may have moved meanwhile. */
  function savedWords(now: AdminPanel): string {
    if (now.status === "published") return "The panel is updated on the site.";
    return live ? "Saved. It's a draft: someone took it down." : "Saved.";
  }

  function move(what: () => Promise<unknown>, done: string) {
    setMoving(true);
    void act(what, done);
  }

  /**
   * Says the panel as it reads here is right: puts it on the site, or answers its flag. Right for
   * the thing as it was on the screen when it was pressed, whatever the save before it answers.
   */
  async function vouch(path: typeof GO_LIVE | typeof STILL_RIGHT) {
    const seen = saved.about.changed;
    const current = dirty ? await save() : saved;
    try {
      const { data } = await api.POST(path, { params: { path: { panel_id: current.id } }, body: { version: current.version, seen } });
      took(answered(data), formOf(current));
    } catch (error) {
      const theirs = theirsIn(error);
      if (theirs) took(theirs, formOf(current));
      throw error;
    }
  }

  async function takeDown() {
    const { data } = await api.POST(TAKE_DOWN, { params: { path: { panel_id: saved.id } } });
    took(answered(data), formOf(saved));
  }

  /** A version from the panel's History is back: every field as the server has it now. */
  async function reread() {
    const { data } = await api.GET(ONE, { params: { path: { panel_id: saved.id } } });
    const now = answered(data);
    queryClient.setQueryData(["get", ONE, { params: { path: { panel_id: now.id } } }], now);
    setSaved(now);
    setForm(formOf(now));
    setChecked({});
    setRefused(null);
    setConflict(null);
    await refresh();
  }

  async function remove() {
    await api.DELETE(ONE, { params: { path: { panel_id: saved.id } } });
    guard.release();
    setDeleting(false);
    trashed({ type: "nutrition-facts.panel", id: saved.id, title: name });
    onDeleted();
    queryClient.removeQueries({ queryKey: ["get", ONE, { params: { path: { panel_id: saved.id } } }] });
    await refresh();
  }

  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await save();
      return null;
    } catch (error) {
      return error instanceof Error ? failureWords(error) : "";
    }
  });

  const lacks = missingWords(saved.missing);
  const rows = (list: readonly Nutrient[]) => (
    <AmountRows
      nutrients={list}
      form={form}
      allEstimated={every}
      errorOf={(field) => errors[field]}
      onChange={(key, value) => {
        setForm((now) => ({ ...now, values: { ...now.values, [key]: value } }));
      }}
    />
  );

  return (
    <div className="mf-nutrition-editing">
      <form
        className="mf-nutrition-editor"
        aria-label={`Nutrition facts for ${name}`}
        onSubmit={(event) => {
          event.preventDefault();
          void act(() => save(), savedWords);
        }}
      >
        <p className="mf-nutrition-state">
          <Pill tone={live ? "success" : "neutral"}>{live ? "Live" : "Draft"}</Pill>
          <span className="mf-nutrition-hint">
            {live
              ? saved.about.state === "live"
                ? `On the site.${edits ? " Saving changes it there at once." : ""}`
                : "It shows once what it's for is on the site."
              : lacks
                ? `Nobody sees it yet. It still needs ${lacks}.`
                : "Nobody sees it yet. It's ready to go on the site."}
          </span>
        </p>
        {saved.about.state === "gone" ? <Attention tone="warning" what="What this panel is for has been deleted" why={live ? "Nobody sees it. Take it down, then delete it." : "It can't go on the site. Delete it, or keep it for its numbers."} /> : null}
        {saved.needs_look ? (
          <div className="mf-nutrition-part">
            <Attention tone="warning" what={`${name} has changed since someone last said these numbers are right`} why="Visitors still see the panel. Check each number, then save what's different, or say they're still right." />
            {publishes ? (
              <Button size="small" icon="check" disabled={busy} onClick={() => {
                move(() => vouch(STILL_RIGHT), "Noted: the numbers are right.");
              }}>
                {dirty ? "Save, and the numbers are right" : "The numbers are still right"}
              </Button>
            ) : null}
          </div>
        ) : null}
        {!edits ? <Attention tone="info" what={manages ? "This panel is on the site" : "You can put this panel on the site, not edit it"} why={manages ? "Take it down to change it, or ask someone who may put one live." : "Its numbers are here to check."} /> : null}
        {conflict ? (
          <SaveConflict
            conflict={conflict.said}
            labels={labelsOf(nutrients)}
            saving={busy}
            returnTo={saveButton}
            format={(_field, value) => String(value)}
            onResolve={(picked) => {
              const keep = new Set(Object.entries(picked).filter(([, choice]) => choice === "theirs").map(([field]) => field));
              const next = merged(conflict.mine, conflict.theirs, keep, conflict.fields);
              const carried = conflict.fields.filter((field) => !keep.has(field));
              void act(() => saveOnto(next, conflict.theirs, carried, saved, saved.about.changed), savedWords);
            }}
            onCancel={() => {
              setConflict(null);
            }}
          />
        ) : null}
        <fieldset className="mf-nutrition-fields" disabled={!edits || held}>
          <legend className="mf-visually-hidden">The panel</legend>
          <Field label="Serving size" hint="What the amounts are for, such as 1 slice (55 g)." error={errors.serving}>
            <Input
              value={form.serving}
              maxLength={MAX_SERVING}
              onChange={(event) => {
                setForm((now) => ({ ...now, serving: event.target.value }));
              }}
            />
          </Field>
          <Sources
            sources={form.sources}
            error={errors.sources}
            edits={edits}
            onChange={(sources) => {
              setForm((now) => ({ ...now, sources }));
            }}
          />
          <div className="mf-nutrition-part">
            <h2 className="mf-nutrition-part-title">Amounts in one serving</h2>
            <p className="mf-nutrition-hint">
              Type each number as you have it: visitors see it rounded the way the US label rounds. Leave out what you don&rsquo;t know, and type 0 only for none.{" "}
              {every ? "A food database is a source, so every number is an estimate." : "Clear Estimate only for a number that was measured."}
            </p>
            {rows(usual)}
            <Accordion id="nutrition-facts.more" title="More nutrients" level={3} meta={entered ? `${String(entered)} entered` : undefined} defaultOpen={entered > 0}>
              {rows(more)}
            </Accordion>
          </div>
        </fieldset>
        {errors.about ? <p className="mf-field-error">{errors.about}</p> : null}
        <div className="mf-nutrition-actions">
          {edits ? (
            <Button ref={saveButton} type="submit" variant="primary" disabled={busy || !dirty}>
              {live ? "Update" : "Save"}
            </Button>
          ) : null}
          {live ? (
            <Button disabled={busy} onClick={() => {
                move(takeDown, "It's a draft again: it's gone from the site.");
              }}>
              Take it down
            </Button>
          ) : publishes ? (
            <Button variant={edits ? "secondary" : "primary"} disabled={busy} onClick={() => {
                move(() => vouch(GO_LIVE), "It's on the site.");
              }}>
              Put it on the site
            </Button>
          ) : null}
          {saved.about.path ? (
            <a className={buttonClass({})} href={saved.about.path} target="_blank" rel="noreferrer">
              See the page
            </a>
          ) : null}
          {manages ? <History type="nutrition-facts.panel" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => act(reread)} /> : null}
          {manages && !live ? (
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
      </form>
      <Card title="What visitors see" className="mf-nutrition-preview">
        <p className="mf-nutrition-hint">{dirty ? "As it was last saved. Save to see your changes here." : "The numbers as saved, rounded."}</p>
        {saved.rows.length > 0 ? (
          <NutritionPanel panel={{ serving: saved.serving || "not said yet", sources: saved.sources.filter((each) => each.name), rows: saved.rows, any_estimated: saved.rows.some((row) => row.estimated) }} level={3} />
        ) : (
          <p className="mf-nutrition-hint">Nothing yet: save an amount and the panel shows here.</p>
        )}
      </Card>
      {deleting ? (
        <Dialog
          title="Delete this panel?"
          onClose={() => {
            setDeleting(false);
          }}
        >
          <p className="mf-dialog-lead">The panel goes to Trash for 30 days with its numbers, and can be brought back from there. What it&rsquo;s for stays as it is.</p>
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
      <UnsavedDialog guard={guard} what="This panel" />
    </div>
  );
}
