// A site's name, the pages that are opened on it, and whether it's watched at all. Or off the
// list for good, which asks once more. What isn't saved is asked about before it's lost, and
// what somebody else saved meanwhile is put beside it (the kit's SaveConflict).
import { useRef, useState, type SubmitEvent } from "react";
import { flushSync } from "react-dom";

import {
  ApiProblem,
  Button,
  Dialog,
  Field,
  Input,
  SaveConflict,
  Switch,
  TextArea,
  UnsavedDialog,
  failureWords,
  useUnsavedGuard,
  type Choices,
  type FieldConflict,
  type SettingsConflict,
  type UnsavedGuard,
} from "@/kernel";

import { SITE, api, plainPath, type SiteOpened } from "../api";

type Form = { name: string; pages: string; on: boolean };
type FormField = keyof Form;

const LABELS: Readonly<Record<FormField, string>> = { name: "Its name", pages: "The pages to open", on: "Watch it" };
const FIELDS = Object.keys(LABELS) as FormField[];

const linesOf = (pages: string) => pages.split("\n").filter((line) => line.trim());
const formOf = (site: SiteOpened): Form => ({ name: site.name, pages: site.paths.map(plainPath).join("\n"), on: site.on });
const changed = (form: Form, from: Form) => FIELDS.filter((field) => form[field] !== from[field]);
/** The fields of `mine` named, over the rest of `theirs`. */
const over = (theirs: Form, mine: Form, fields: readonly FormField[]): Form => ({ ...theirs, ...Object.fromEntries(fields.map((field) => [field, mine[field]])) });
/** A field as the two sides of a conflict are shown: the pages one a line. */
const side = (form: Form, field: FormField) => (field === "pages" ? linesOf(form.pages) : form[field]);
/** What both changed since `before`, and not to the same. */
const clashing = (mine: Form, before: Form, theirs: Form): FieldConflict[] =>
  changed(mine, before)
    .filter((field) => theirs[field] !== before[field] && theirs[field] !== mine[field])
    .map((field) => ({ field, yours: side(mine, field), theirs: side(theirs, field) }));

type Props = {
  site: SiteOpened;
  /** What was saved is how the site stands now. */
  onKept: (site: SiteOpened) => void;
  /** And this is done with. */
  onSaved: (site: SiteOpened) => void;
  onGone: () => void;
  /** It isn't as it was when this opened: the page reads it again. What's typed here stays. */
  onStale: () => void;
  onClose: () => void;
};

export function ChangeDialog({ site, onKept, onSaved, onGone, onStale, onClose }: Props) {
  // As it stood when this opened: the page behind it reads on, and a save over somebody
  // else's change is refused.
  const [base, setBase] = useState(site);
  const [form, setForm] = useState(() => formOf(site));
  const [conflict, setConflict] = useState<{ said: SettingsConflict; theirs: SiteOpened } | null>(null);
  const [removing, setRemoving] = useState(false);
  const [closing, setClosing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const set = (change: Partial<Form>) => {
    setForm((now) => ({ ...now, ...change }));
  };
  const said = (field: "name" | "paths"): string | undefined => {
    if (!(error instanceof ApiProblem)) return undefined;
    // A page's own fault is under its place in the list: `body.paths.3`.
    const found = Object.entries(error.errors).filter(([key]) => key === `body.${field}` || key.startsWith(`body.${field}.`));
    return found.flatMap(([, words]) => words).join(" ") || undefined;
  };
  const params = { path: { site_id: site.id } };

  /**
   * Saves `from` over the site as it was at `onto`. When somebody else got there first, what
   * only they changed is taken and the rest saved over it; a field both changed is asked about.
   */
  const save = async (from: Form, onto: SiteOpened): Promise<SiteOpened> => {
    try {
      const { data } = await api.PUT(SITE, { params, body: { name: from.name, paths: linesOf(from.pages), on: from.on, version: onto.version } });
      if (!data) throw new Error("The site answered without what was saved.");
      setBase(data);
      setForm(formOf(data));
      setConflict(null);
      onKept(data);
      return data;
    } catch (caught) {
      setConflict(null);
      if (!(caught instanceof ApiProblem && caught.code === "site-watch.changed")) throw caught;
      const { data: theirs } = await api.GET(SITE, { params });
      if (!theirs || theirs.version === onto.version) throw caught;
      const [before, now] = [formOf(onto), formOf(theirs)];
      const conflicts = clashing(from, before, now);
      if (conflicts.length > 0) {
        setConflict({ said: { detail: caught.detail, version: theirs.version, conflicts, at: null }, theirs });
        throw caught;
      }
      const next = over(now, from, changed(from, before));
      setBase(theirs);
      setForm(next);
      return save(next, theirs);
    }
  };
  const run = async (act: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await act();
    } catch (caught) {
      if (caught instanceof ApiProblem && [404, 409].includes(caught.status)) onStale();
      setError(caught);
      setBusy(false);
    }
  };
  const submit = (from = form, onto = base) =>
    run(async () => {
      onSaved(await save(from, onto));
    });
  const resolve = (choices: Choices) => {
    if (!conflict) return;
    const [before, now] = [formOf(base), formOf(conflict.theirs)];
    // Something typed while the save was on its way isn't what was shown: that's asked first.
    const conflicts = clashing(form, before, now);
    if (conflicts.length > 0 && JSON.stringify(conflicts) !== JSON.stringify(conflict.said.conflicts)) {
      setConflict({ ...conflict, said: { ...conflict.said, conflicts } });
      return;
    }
    const next = over(
      now,
      form,
      changed(form, before).filter((field) => choices[field] !== "theirs"),
    );
    setBase(conflict.theirs);
    setForm(next);
    void submit(next, conflict.theirs);
  };

  const dirty = changed(form, formOf(base)).length > 0;
  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await save(form, base);
      return null;
    } catch (caught) {
      return failureWords(caught);
    }
  });
  // Closing it asks as leaving the page does. A save that's refused says why back in the form.
  const shutting: UnsavedGuard = {
    ...guard,
    asking: closing,
    saving: false,
    error: "",
    saveAndLeave: () => {
      setClosing(false);
      setRemoving(false);
      void submit();
    },
    leave: onClose,
    stay: () => {
      setClosing(false);
    },
  };
  // Open until the site answers: closing it wouldn't stop what was asked for.
  const close = () => {
    if (busy) return;
    if (dirty) setClosing(true);
    else onClose();
  };
  const remove = () =>
    run(async () => {
      await api.DELETE(SITE, { params });
      guard.release();
      onGone();
    });
  /** The one dialog, on to its other question: the button pressed goes with the last one. */
  const ask = (gone: boolean) => {
    flushSync(() => {
      setRemoving(gone);
      setError(null);
      setConflict(null);
    });
    heading.current?.focus();
  };
  const refused =
    error && !conflict && !said("name") && !said("paths") ? (
      <p className="mf-dialog-error" role="alert">
        {failureWords(error)}
      </p>
    ) : null;

  return (
    <>
      <Dialog title={removing ? "Take it off the list?" : "Change what's watched"} heading={heading} onClose={close}>
        {removing ? (
          <>
            <p className="mf-site-watch-strong">{site.name}</p>
            <p className="mf-dialog-lead">Nobody is told when it breaks, and what&rsquo;s known of it here goes for good. To stop for a while, switch it off instead. Nothing changes on the site itself.</p>
            {refused}
            <div className="mf-dialog-actions">
              <Button
                onClick={() => {
                  ask(false);
                }}
              >
                Keep it
              </Button>
              <Button variant="strong" disabled={busy} onClick={() => void remove()}>
                Take it off
              </Button>
            </div>
          </>
        ) : (
          <form
            className="mf-site-watch-stack"
            noValidate
            onSubmit={(event: SubmitEvent<HTMLFormElement>) => {
              event.preventDefault();
              void submit();
            }}
          >
            {conflict ? (
              <SaveConflict
                conflict={conflict.said}
                labels={LABELS}
                saving={busy}
                onResolve={resolve}
                onCancel={() => {
                  setConflict(null);
                  setError(null);
                }}
              />
            ) : null}
            {/* Held still while it saves, since it closes then and what's typed meanwhile would go with it,
                and while it asks: what's typed then would be saved with nobody asked about it. */}
            <fieldset className="mf-site-watch-stack" disabled={busy || conflict !== null}>
              <Field label={LABELS.name} hint="What the emails call it." error={said("name")}>
                <Input
                  value={form.name}
                  maxLength={80}
                  onChange={(event) => {
                    set({ name: event.target.value });
                  }}
                />
              </Field>
              <Field label={LABELS.pages} hint={`One a line, like /shop. The home page is always opened, and up to ${String(site.most_paths)} more.`} error={said("paths")}>
                <TextArea
                  rows={6}
                  value={form.pages}
                  spellCheck={false}
                  autoCapitalize="none"
                  onChange={(event) => {
                    set({ pages: event.target.value });
                  }}
                />
              </Field>
              <Switch
                label={LABELS.on}
                hint="Switch it off while you're working on the site, and nobody is emailed about it."
                checked={form.on}
                onChange={(on) => {
                  set({ on });
                }}
              />
            </fieldset>
            {refused}
            <div className="mf-dialog-actions">
              <Button
                onClick={() => {
                  ask(true);
                }}
              >
                Take it off the list
              </Button>
              <Button onClick={close}>Cancel</Button>
              <Button type="submit" variant="primary" disabled={busy}>
                Save
              </Button>
            </div>
          </form>
        )}
      </Dialog>
      <UnsavedDialog guard={guard.asking ? guard : shutting} what="What's watched" />
    </>
  );
}
