// An album's words in its editor (`dev plans/contracts/galleries.md` §2): Title,
// Date, Place, Photos by, Words and Address, then Save, Publish or Unpublish (with
// Schedule), View on the site, History and Delete, which goes to Trash. A save
// someone else got to first asks which to keep (the kit's SaveConflict); leaving
// with changes asks first (episodes' editor is the pattern). The photos under it
// are saved as they're changed, and never move `version`, so the two don't meet.
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";

import { ApiProblem, Button, Dialog, Field, History, Input, SaveConflict, TextArea, UnsavedDialog, buttonClass, failureWords, useToast, useTrashNote, useUnsavedGuard, when, type SettingsConflict } from "@/kernel";

import { ONE, albumPath, api, oneKey, type AdminAlbum, type AdminAlbumPage } from "../api";
import { LABELS, MAX_ABOUT, MAX_LINE, MAX_SLUG, MAX_TITLE, body, changed, conflictOf, formOf, merged, problems, said, type Form, type FormField } from "../editing";
import { forget, siteChanged } from "../uploads";

export type AlbumEditorProps = {
  album: AdminAlbumPage;
  onDeleted: () => void;
};

type Conflict = { said: SettingsConflict; theirs: AdminAlbum; mine: Form; fields: FormField[] };

const PUBLISH = "/api/galleries/admin/albums/{album_id}/publish";
const UNPUBLISH = "/api/galleries/admin/albums/{album_id}/unpublish";

function answered<T extends AdminAlbum>(data: T | undefined): T {
  if (!data) throw new Error("The site answered without the album.");
  return data;
}

export function AlbumEditor({ album, onDeleted }: AlbumEditorProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const trashed = useTrashNote();
  // Its own copy, not the page's: a photo saved below reads nothing new into the fields.
  const [saved, setSaved] = useState<AdminAlbum>(album);
  const [form, setForm] = useState<Form>(() => formOf(album));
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
  const [scheduling, setScheduling] = useState(false);
  const [at, setAt] = useState("");
  const saveButton = useRef<HTMLButtonElement>(null);

  const params = { path: { album_id: saved.id } };
  const dirty = changed(form, formOf(saved)).length > 0;
  const live = saved.status === "published";

  function set(field: FormField, value: string) {
    setForm((now) => ({ ...now, [field]: value }));
  }

  /** Takes in the album the server answered with: what was typed that `sent` didn't hold stays as typed, still unsaved. */
  function took(data: AdminAlbum, sent: Form) {
    // The photos and what's made from them are the photos' own answers to give.
    queryClient.setQueryData<AdminAlbumPage>(oneKey(data.id), (page) => (page ? { ...page, ...data, count: page.count, cover: page.cover, cover_id: page.cover_id } : page));
    setSaved(data);
    setForm((now) => {
      const answer = formOf(data);
      for (const field of changed(now, sent)) answer[field] = now[field];
      return answer;
    });
    setConflict(null);
    siteChanged(queryClient);
  }

  async function save(from: Form = form, onto: AdminAlbum = saved, carried: readonly FormField[] = []): Promise<AdminAlbum> {
    const found = problems(from);
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setRefused(null);
    const sent = changed(from, formOf(onto));
    if (sent.length === 0) {
      setConflict(null); // theirs kept for every field: nothing to send, and the question is answered
      return onto;
    }
    try {
      const { data } = await api.PATCH(ONE, { params, body: { version: onto.version, ...body(from, sent) } });
      const now = answered(data);
      took(now, from);
      return now;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "galleries.changed") {
        const theirs = error.extra.album as AdminAlbum;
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
      if (!(error instanceof ApiProblem && error.code === "galleries.changed")) {
        toast({ tone: "danger", text: failureWords(error) || "That didn't go through. Try again." });
      }
    } finally {
      setBusy(false);
    }
  }

  async function publish(schedule: boolean) {
    const current = dirty ? await save() : saved;
    const { data } = await api.POST(PUBLISH, { params, body: schedule ? { at: new Date(at).toISOString() } : {} });
    took(answered(data), formOf(current));
    setScheduling(false);
  }

  async function unpublish() {
    const { data } = await api.POST(UNPUBLISH, { params });
    took(answered(data), formOf(saved));
  }

  /** A version from the album's History is back: its words and its photos, as the server has them now. */
  async function reread() {
    const { data } = await api.GET(ONE, { params });
    const back = answered(data);
    queryClient.setQueryData(oneKey(back.id), back);
    setSaved(back);
    setForm(formOf(back));
    setChecked({});
    setRefused(null);
    setConflict(null);
    siteChanged(queryClient);
  }

  async function remove() {
    await api.DELETE(ONE, { params });
    guard.release();
    forget(saved.id);
    setDeleting(false);
    trashed({ type: "galleries.album", id: saved.id, title: saved.title });
    onDeleted();
    queryClient.removeQueries({ queryKey: oneKey(saved.id) });
    siteChanged(queryClient);
  }

  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await save();
      return null;
    } catch (error) {
      return failureWords(error);
    }
  });

  const errorOf = (field: FormField) => checked[field] ?? (refused instanceof ApiProblem ? refused.errors[field]?.[0] : undefined);
  const state =
    saved.status === "scheduled"
      ? `Scheduled for ${when(saved.publish_at)}. Changes made before then go live with it.`
      : live
        ? "Live on the site. Changes show there at once."
        : "A draft. Nothing shows on the site until you publish it.";

  return (
    <>
      <form
        className="mf-galleries-editor"
        aria-label={saved.title}
        onSubmit={(event) => {
          event.preventDefault();
          void act(() => save(), live ? "The album is updated on the site." : "Saved.");
        }}
      >
        <p className="mf-galleries-hint">{state}</p>
        {conflict ? (
          <SaveConflict
            conflict={conflict.said}
            labels={LABELS}
            saving={busy}
            returnTo={saveButton}
            format={(field, value) => said(field as FormField, value)}
            onResolve={(picked) => {
              const keep = new Set(Object.entries(picked).filter(([, choice]) => choice === "theirs").map(([field]) => field));
              const next = merged(formOf(saved), conflict.mine, conflict.theirs, keep, conflict.fields);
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
        {/* Held still while SaveConflict asks about what they say. */}
        <fieldset className="mf-galleries-fields" disabled={conflict !== null}>
          <legend className="mf-visually-hidden">The album</legend>
          <Field label={LABELS.title} error={errorOf("title")}>
            <Input
              value={form.title}
              maxLength={MAX_TITLE}
              onChange={(event) => {
                set("title", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.date} hint="The day it happened. The list runs newest first." error={errorOf("date")}>
            <Input
              type="date"
              value={form.date}
              onChange={(event) => {
                set("date", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.place} hint="Optional. Where it was." error={errorOf("place")}>
            <Input
              value={form.place}
              maxLength={MAX_LINE}
              onChange={(event) => {
                set("place", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.credit} hint="Optional. Who took them." error={errorOf("credit")}>
            <Input
              value={form.credit}
              maxLength={MAX_LINE}
              onChange={(event) => {
                set("credit", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.about} hint="Optional. A few words above the photos, and what a search engine shows." error={errorOf("about")}>
            <TextArea
              value={form.about}
              rows={4}
              maxLength={MAX_ABOUT}
              onChange={(event) => {
                set("about", event.target.value);
              }}
            />
          </Field>
          <Field label={LABELS.slug} hint={albumPath(form.slug)} error={errorOf("slug")}>
            <Input
              value={form.slug}
              maxLength={MAX_SLUG}
              onChange={(event) => {
                set("slug", event.target.value);
              }}
            />
          </Field>
        </fieldset>
        <div className="mf-galleries-actions">
          <Button ref={saveButton} type="submit" variant="primary" disabled={busy || !dirty}>
            {live ? "Update" : "Save"}
          </Button>
          {live ? (
            <Button disabled={busy} onClick={() => void act(unpublish, "It's a draft again: it's gone from the site.")}>
              Unpublish
            </Button>
          ) : (
            <>
              <Button disabled={busy} onClick={() => void act(() => publish(false), "It's live on the site.")}>
                Publish
              </Button>
              {saved.status === "scheduled" ? (
                <Button disabled={busy} onClick={() => void act(unpublish, "It's a draft again: it won't go live.")}>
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
          {saved.path ? (
            <a className={buttonClass({})} href={saved.path} target="_blank" rel="noreferrer">
              View on the site
            </a>
          ) : null}
          <History type="galleries.album" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => act(reread)} />
          <Button
            disabled={busy}
            onClick={() => {
              setDeleting(true);
            }}
          >
            Delete
          </Button>
        </div>
        {scheduling && !live ? (
          <div className="mf-galleries-actions">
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
      {deleting ? (
        <Dialog
          title={`Delete ${saved.title}?`}
          onClose={() => {
            setDeleting(false);
          }}
        >
          <p className="mf-dialog-lead">
            {live ? "Its page goes from the site at once. " : ""}
            The album goes to Trash for 30 days, and can be brought back from there. Its photos stay in the library.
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
      <UnsavedDialog guard={guard} what="This album" />
    </>
  );
}
