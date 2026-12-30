// An episode's editor (`dev plans/contracts/episodes.md` §2), one column: the
// YouTube link with what it found under it, Title, Date, Summary, what it's
// about, Picture and Address, then Save, Publish or Unpublish (with Schedule),
// View on the site, History and Delete, which goes to Trash. A save someone else
// got to first asks which to keep (the kit's SaveConflict); leaving with changes
// asks first (portfolio's editor is the pattern).
import { useQueryClient } from "@tanstack/react-query";
import { useId, useLayoutEffect, useRef, useState } from "react";

import { ApiProblem, Button, Dialog, Field, History, Input, SaveConflict, TextArea, UnsavedDialog, buttonClass, failureWords, useToast, useTrashNote, useUnsavedGuard, when, type SettingsConflict } from "@/kernel";
import { ImagePicker, Picture as Shown, type Image } from "@/modules/media/public";

import { ABOUT, LIST, ONE, PUBLIC_LIST, api, episodePath, useApiQuery, type AdminEpisode, type Picture } from "../api";
import { LABELS, MAX_SLUG, MAX_SUMMARY, MAX_TITLE, aboutWords, blank, body, changed, conflictOf, created, formOf, linkWords, merged, problems, said, slugFor, type Form, type FormField } from "../editing";
import { AboutPicker } from "./AboutPicker";

export type EpisodeEditorProps = {
  /** The episode to edit; null for a new one. */
  episode: AdminEpisode | null;
  onSaved: (episode: AdminEpisode) => void;
  onDeleted: () => void;
};

type Conflict = { said: SettingsConflict; theirs: AdminEpisode; mine: Form; fields: FormField[] };

const PUBLISH = "/api/episodes/admin/episodes/{episode_id}/publish";
const UNPUBLISH = "/api/episodes/admin/episodes/{episode_id}/unpublish";

/** media's image as an episode's picture holds it. */
function pictureOf(image: Image): Picture {
  return { id: image.id, url: image.url, srcset: image.srcset, width: image.width, height: image.height, alt: image.alt, decorative: image.decorative };
}

function answered(data: AdminEpisode | undefined): AdminEpisode {
  if (!data) throw new Error("The site answered without the episode.");
  return data;
}

function fieldErrors(problem: unknown, field: FormField): string | undefined {
  if (!(problem instanceof ApiProblem)) return undefined;
  return problem.errors[field === "picture" ? "image_id" : field]?.[0];
}

export function EpisodeEditor({ episode, onSaved, onDeleted }: EpisodeEditorProps) {
  const id = useId();
  const queryClient = useQueryClient();
  const toast = useToast();
  const trashed = useTrashNote();
  const choices = useApiQuery("get", ABOUT);
  const [saved, setSaved] = useState<AdminEpisode | null>(episode);
  // A new episode's empty form, today's date in it: leaving it untouched asks nothing.
  const [start] = useState<Form>(() => (episode ? formOf(episode) : blank()));
  const [form, setForm] = useState<Form>(start);
  // The fields as they stand now, for an answer that lands after more typing.
  const formNow = useRef(form);
  useLayoutEffect(() => {
    formNow.current = form;
  });
  const [slugTyped, setSlugTyped] = useState(false);
  const [checked, setChecked] = useState<Partial<Record<FormField, string>>>({});
  const [refused, setRefused] = useState<unknown>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [busy, setBusy] = useState(false);
  // While a new episode is being made the fields hold still: its page is drawn afresh from the
  // answer, which wouldn't have what was typed meanwhile. So do they while SaveConflict asks
  // about what they say.
  const [making, setMaking] = useState(false);
  const held = making || conflict !== null;
  const [open, setOpen] = useState<"picture" | "about" | "delete" | null>(null);
  const [scheduling, setScheduling] = useState(false);
  const [at, setAt] = useState("");
  const saveButton = useRef<HTMLButtonElement>(null);

  const dirty = changed(form, saved ? formOf(saved) : start).length > 0;
  const live = saved?.status === "published";
  const types = choices.data?.types ?? [];

  function close() {
    setOpen(null);
  }

  function set<K extends FormField>(field: K, value: Form[K]) {
    setForm((now) => {
      const next = { ...now, [field]: value };
      if (field === "title" && saved === null && !slugTyped) next.slug = slugFor(value as string);
      return next;
    });
  }

  async function refresh() {
    await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", LIST] }), queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_LIST] })]);
  }

  /**
   * Takes in an episode the server answered with: what was typed that `sent`
   * didn't hold stays as typed, still unsaved. `announce` false keeps the page
   * from moving on yet, for a save a Publish goes on from.
   */
  function took(data: AdminEpisode, sent: Form, announce = true) {
    queryClient.setQueryData(["get", ONE, { params: { path: { episode_id: data.id } } }], data);
    setSaved(data);
    setForm((now) => {
      const answer = formOf(data);
      for (const field of changed(now, sent)) (answer as Record<FormField, unknown>)[field] = now[field];
      return answer;
    });
    setConflict(null);
    if (announce) onSaved(data);
    void refresh();
  }

  async function save(from: Form = form, onto: AdminEpisode | null = saved, carried: readonly FormField[] = [], announce = true): Promise<AdminEpisode> {
    const found = problems(from, onto === null);
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setRefused(null);
    if (onto === null) {
      const { data } = await api.POST(LIST, { body: created(from, slugTyped) });
      const made = answered(data);
      guard.release();
      took(made, from, announce);
      return made;
    }
    const sent = changed(from, formOf(onto));
    if (sent.length === 0) {
      setConflict(null); // theirs kept for every field: nothing to send, and the question is answered
      return onto;
    }
    try {
      const { data } = await api.PATCH(ONE, { params: { path: { episode_id: onto.id } }, body: { version: onto.version, ...body(from, sent) } });
      const now = answered(data);
      took(now, from, announce);
      return now;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "episodes.changed") {
        const theirs = error.extra.episode as AdminEpisode;
        const latest = formNow.current;
        // Yours: what this save sent, even if typed back since, and what's typed now.
        const fields = [...new Set([...carried, ...sent, ...changed(latest, formOf(onto))])];
        const conflicting = conflictOf(error.detail, formOf(onto), latest, theirs, fields);
        if (conflicting.conflicts.length === 0) {
          // They changed only what you didn't: theirs, with yours on top, saved again.
          const next = merged(formOf(onto), latest, theirs, new Set(), fields);
          setSaved(theirs);
          setForm(next);
          formNow.current = next;
          return save(next, theirs, fields, announce);
        }
        setConflict({ said: conflicting, theirs, mine: latest, fields });
      }
      throw error;
    }
  }

  async function act(what: () => Promise<unknown>, done?: string) {
    setBusy(true);
    setMaking(saved === null);
    try {
      await what();
      if (done) toast({ tone: "success", text: done });
    } catch (error) {
      setRefused(error);
      if (!(error instanceof ApiProblem && error.code === "episodes.changed")) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      }
    } finally {
      setBusy(false);
      setMaking(false);
    }
  }

  async function publish(schedule: boolean) {
    // A new episode is saved first, and the page moves on to it only once it's
    // published, so the editor that shows it is the one with the answer.
    const fresh = saved === null;
    const current = fresh || dirty ? await save(form, saved, [], false) : saved;
    try {
      const { data } = await api.POST(PUBLISH, { params: { path: { episode_id: current.id } }, body: schedule ? { at: new Date(at).toISOString() } : {} });
      took(answered(data), formOf(current));
    } catch (error) {
      if (fresh) onSaved(current);
      throw error;
    }
    setScheduling(false);
  }

  async function unpublish(now: AdminEpisode) {
    const { data } = await api.POST(UNPUBLISH, { params: { path: { episode_id: now.id } } });
    took(answered(data), formOf(now));
  }

  /** A version from the episode's History is back: every field as the server has it now. */
  async function reread(now: AdminEpisode) {
    const { data } = await api.GET(ONE, { params: { path: { episode_id: now.id } } });
    const back = answered(data);
    queryClient.setQueryData(["get", ONE, { params: { path: { episode_id: back.id } } }], back);
    setSaved(back);
    setForm(formOf(back));
    setChecked({});
    setRefused(null);
    setConflict(null);
    void refresh();
  }

  async function remove(now: AdminEpisode) {
    await api.DELETE(ONE, { params: { path: { episode_id: now.id } } });
    guard.release();
    close();
    trashed({ type: "episodes.episode", id: now.id, title: now.title });
    onDeleted();
    queryClient.removeQueries({ queryKey: ["get", ONE, { params: { path: { episode_id: now.id } } }] });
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

  const errorOf = (field: FormField) => checked[field] ?? fieldErrors(refused, field);
  const state =
    saved === null
      ? "Nothing shows on the site until you publish it."
      : saved.status === "scheduled"
        ? `Scheduled for ${when(saved.publish_at)}. Saving changes what goes live then.`
        : live
          ? "Live on the site. Saving changes it there at once."
          : "A draft. Nothing shows on the site until you publish it.";

  return (
    <>
      <form
        className="mf-episodes-editor"
        aria-label={saved?.title ?? "New episode"}
        onSubmit={(event) => {
          event.preventDefault();
          void act(() => save(), live ? "The episode is updated on the site." : "Saved.");
        }}
      >
        <p className="mf-episodes-hint">{state}</p>
        {conflict ? (
          <SaveConflict
            conflict={conflict.said}
            labels={LABELS}
            saving={busy}
            returnTo={saveButton}
            format={(field, value) => said(field as FormField, value)}
            onResolve={(picked) => {
              const keep = new Set(Object.entries(picked).filter(([, choice]) => choice === "theirs").map(([field]) => field));
              const next = merged(formOf(saved ?? conflict.theirs), conflict.mine, conflict.theirs, keep, conflict.fields);
              const carried = conflict.fields.filter((field) => !keep.has(field));
              setSaved(conflict.theirs);
              setForm(next);
              formNow.current = next;
              void act(() => save(next, conflict.theirs, carried), "Saved.");
            }}
            onCancel={() => {
              setConflict(null);
            }}
          />
        ) : null}
        <fieldset className="mf-episodes-fields" disabled={held}>
          <legend className="mf-visually-hidden">The episode</legend>
          <Field label={LABELS.video_url} hint={linkWords(form.video_url)} error={errorOf("video_url")}>
            <Input
              type="url"
              inputMode="url"
              value={form.video_url}
              maxLength={500}
              onChange={(event) => {
                set("video_url", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.title} error={errorOf("title")}>
            <Input
              value={form.title}
              maxLength={MAX_TITLE}
              onChange={(event) => {
                set("title", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.date} hint="The day it came out. The list runs newest first." error={errorOf("date")}>
            <Input
              type="date"
              value={form.date}
              onChange={(event) => {
                set("date", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.summary} hint="A few words under the player, and what a search engine shows." error={errorOf("summary")}>
            <TextArea
              value={form.summary}
              rows={5}
              maxLength={MAX_SUMMARY}
              onChange={(event) => {
                set("summary", event.target.value);
              }}
            />
          </Field>
          {types.length > 0 || form.about ? (
            <div className="mf-episodes-part" role="group" aria-labelledby={`${id}-about`}>
              <p id={`${id}-about`} className="mf-episodes-part-label">
                {LABELS.about}
              </p>
              <p>{form.about ? aboutWords(form.about) : "Nothing yet. Pick what the video is about, and each page links to the other."}</p>
              {form.about && form.about.state !== "live" ? <p className="mf-episodes-hint">The episode&rsquo;s page doesn&rsquo;t show the link{form.about.state === "gone" ? "." : " until it's live."}</p> : null}
              <div className="mf-episodes-actions">
                {types.length > 0 ? (
                  <Button
                    size="small"
                    onClick={() => {
                      setOpen("about");
                    }}
                  >
                    {form.about ? "Change what it's about" : "Choose what it's about"}
                  </Button>
                ) : null}
                {form.about ? (
                  <Button
                    size="small"
                    aria-label="Clear what it's about"
                    onClick={() => {
                      set("about", null);
                    }}
                  >
                    Clear
                  </Button>
                ) : null}
              </div>
              {errorOf("about") ? <p className="mf-field-error">{errorOf("about")}</p> : null}
            </div>
          ) : null}
          <div className="mf-episodes-part" role="group" aria-labelledby={`${id}-picture`}>
            <p id={`${id}-picture`} className="mf-episodes-part-label">
              {LABELS.picture}
            </p>
            {form.picture ? <Shown image={form.picture} sizes="320px" className="mf-episodes-picture" /> : null}
            <p className="mf-episodes-hint">{form.picture ? "Shown behind Play and in the list." : "Optional. With none, the player is a plain tile until someone presses Play."}</p>
            <div className="mf-episodes-actions">
              <Button
                size="small"
                icon="upload"
                onClick={() => {
                  setOpen("picture");
                }}
              >
                {form.picture ? "Change picture" : "Add a picture"}
              </Button>
              {form.picture ? (
                <Button
                  size="small"
                  aria-label="Remove the picture"
                  onClick={() => {
                    set("picture", null);
                  }}
                >
                  Remove
                </Button>
              ) : null}
            </div>
            {errorOf("picture") ? <p className="mf-field-error">{errorOf("picture")}</p> : null}
          </div>
          <Field label={LABELS.slug} hint={form.slug ? episodePath(form.slug) : "Made from the title."} error={errorOf("slug")}>
            <Input
              value={form.slug}
              maxLength={MAX_SLUG}
              onChange={(event) => {
                setSlugTyped(true);
                set("slug", event.target.value);
              }}
            />
          </Field>
        </fieldset>
        <div className="mf-episodes-actions">
          <Button ref={saveButton} type="submit" variant="primary" disabled={busy || !dirty}>
            {live ? "Update" : "Save"}
          </Button>
          {saved && live ? (
            <Button disabled={busy} onClick={() => void act(() => unpublish(saved), "It's a draft again: it's gone from the site.")}>
              Unpublish
            </Button>
          ) : (
            <>
              <Button disabled={busy} onClick={() => void act(() => publish(false), "It's live on the site.")}>
                Publish
              </Button>
              {saved?.status === "scheduled" ? (
                <Button disabled={busy} onClick={() => void act(() => unpublish(saved), "It's a draft again: it won't go live.")}>
                  Cancel the schedule
                </Button>
              ) : null}
              <Button
                disabled={busy}
                aria-expanded={scheduling}
                onClick={() => {
                  setScheduling((now) => !now);
                }}
              >
                Schedule
              </Button>
            </>
          )}
          {saved?.path ? (
            <a className={buttonClass({})} href={saved.path} target="_blank" rel="noreferrer">
              View on the site
            </a>
          ) : null}
          {saved ? <History type="episodes.episode" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => act(() => reread(saved))} /> : null}
          {saved ? (
            <Button
              disabled={busy}
              onClick={() => {
                setOpen("delete");
              }}
            >
              Delete
            </Button>
          ) : null}
        </div>
        {scheduling && !live ? (
          <div className="mf-episodes-actions">
            <Field label="Goes live at">
              <Input
                type="datetime-local"
                value={at}
                onChange={(event) => {
                  setAt(event.target.value);
                }}
              />
            </Field>
            <Button disabled={busy || !at} onClick={() => void act(() => publish(true), "It's scheduled.")}>
              Schedule it
            </Button>
          </div>
        ) : null}
      </form>
      {/* Outside the form: a picker has a search form of its own, and a form in a form submits both. */}
      {open === "picture" ? (
        <ImagePicker
          title="Choose the episode's picture"
          onPick={(image) => {
            set("picture", pictureOf(image));
            close();
          }}
          onClose={close}
        />
      ) : null}
      {open === "about" ? (
        <AboutPicker
          types={types}
          onPick={(thing) => {
            set("about", { type: thing.type, id: thing.id, title: thing.title, state: thing.live ? "live" : "hidden" });
            close();
          }}
          onClose={close}
        />
      ) : null}
      {open === "delete" && saved ? (
        <Dialog title={`Delete ${saved.title}?`} onClose={close}>
          <p className="mf-dialog-lead">
            {live ? "Its page goes from the site at once. " : ""}
            The episode goes to Trash for 30 days, and can be brought back from there. The video stays on YouTube.
          </p>
          <div className="mf-dialog-actions">
            <Button onClick={close}>Keep it</Button>
            <Button variant="primary" disabled={busy} onClick={() => void act(() => remove(saved))}>
              Delete
            </Button>
          </div>
        </Dialog>
      ) : null}
      <UnsavedDialog guard={guard} what="This episode" />
    </>
  );
}
