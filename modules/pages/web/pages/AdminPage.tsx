// One page's editor, /admin/pages/:id and /admin/pages/new (`dev plans/contracts/pages.md`;
// the canvas's AdminPost board, which pages share with blog posts): the title and
// the body in the kit's MarkdownEditor, then Publish, Details and Search and sharing
// beside them. A live page's save changes the site at once (the owner, §8, 3): its
// panel says Live, and its button Update. A save someone else got to first asks
// field by field (the kit's SaveConflict); leaving with changes asks first.
import { useQueryClient } from "@tanstack/react-query";
import { useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Button,
  buttonClass,
  Card,
  Dialog,
  Field,
  History,
  Input,
  LoadError,
  MarkdownEditor,
  Pill,
  SaveBar,
  SaveConflict,
  SLOT_LINKS,
  SearchFields,
  Select,
  UnsavedDialog,
  failureWords,
  useSession,
  useSite,
  useToast,
  useTrashNote,
  useUnsavedGuard,
  when,
  type SettingsConflict,
} from "@/kernel";

import { LIST, ONE, STATUS_WORDS, api, preview, useApiQuery, type Full, type NewPage } from "../api";
import {
  BLANK,
  LABELS,
  MAX_ADDRESS,
  MAX_BODY,
  MAX_TITLE,
  MENUS,
  PRIVACY_START,
  addressFor,
  body,
  changed,
  conflictOf,
  formOf,
  merged,
  mineOf,
  openingWords,
  problems,
  rebased,
  type Form,
  type FormField,
  type Menu,
} from "../editing";
import "../pages.css";

const TONE = { draft: "neutral", scheduled: "info", published: "success" } as const;

export default function PageEditor() {
  const { id = "" } = useParams();
  const [search] = useSearchParams();
  const location = useLocation();
  const isNew = id === "new";
  // A page just made here keeps its editor as the address becomes its own, so
  // what follows the first save (a Publish) lands in the same editor.
  const created = (location.state as { created?: boolean } | null)?.created === true;
  const read = useApiQuery("get", ONE, { params: { path: { page_id: id } } }, { enabled: !isNew });
  if (isNew) {
    const start = search.get("address") === "privacy" ? PRIVACY_START : BLANK;
    return <Editor key="new" saved={null} start={start} />;
  }
  if (read.error) {
    const gone = read.error instanceof ApiProblem && read.error.status === 404;
    return (
      <AdminPage page="Page" title="Edit page">
        <LoadError what={gone ? "That page" : "The page"} error={read.error} onRetry={() => void read.refetch()} />
      </AdminPage>
    );
  }
  if (!read.data) return null;
  return <Editor key={created ? "new" : read.data.id} saved={read.data} start={formOf(read.data)} />;
}

/** A field's errors from a refused save: the server's, by its name or as `body.<name>`. */
function fieldErrors(problem: unknown, field: string): string[] | undefined {
  if (!(problem instanceof ApiProblem)) return undefined;
  const found = [...(problem.errors[field] ?? []), ...(problem.errors[`body.${field}`] ?? [])];
  return found.length ? found : undefined;
}

function Editor({ saved: first, start }: { saved: Full | null; start: Form }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const trashed = useTrashNote();
  const session = useSession();
  const site = useSite();
  const mayPublish = session.status === "signed-in" && session.can("pages.page.publish");
  const [saved, setSaved] = useState<Full | null>(first);
  const base = useMemo(() => (saved ? formOf(saved) : BLANK), [saved]);
  const [form, setForm] = useState<Form>(start);
  // A new page's address follows its title until someone types one.
  const [addressTyped, setAddressTyped] = useState(start.address !== "");
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState<unknown>(null);
  const [checked, setChecked] = useState<Partial<Record<FormField, string>>>({});
  // `mine` is the form when the conflict came, typing since the save included; `fields` what the person changed.
  const [conflict, setConflict] = useState<{ said: SettingsConflict; theirs: Full; mine: Form; fields: FormField[] } | null>(null);
  const [scheduling, setScheduling] = useState(false);
  const [at, setAt] = useState("");
  const [deleting, setDeleting] = useState(false);
  const saveButton = useRef<HTMLButtonElement>(null);
  const atId = useId();
  // The fields as they stand now, for an answer that lands after more typing.
  const formNow = useRef(form);
  useLayoutEffect(() => {
    formNow.current = form;
  });

  const edits = changed(form, base);
  const dirty = edits.length > 0;
  const status = saved?.status ?? "draft";
  const live = status === "published";

  function set<Name extends FormField>(field: Name, value: Form[Name]) {
    setForm((now) => {
      const next = { ...now, [field]: value };
      if (field === "title" && saved === null && !addressTyped) next.address = addressFor(String(value));
      return next;
    });
  }

  /** The page as the server has it now, and the list and the site's menus read again (CodeRabbit on #121). */
  function remember(page: Full) {
    queryClient.setQueryData(["get", ONE, { params: { path: { page_id: page.id } } }], page);
    void queryClient.invalidateQueries({ queryKey: ["get", LIST] });
    void queryClient.invalidateQueries({ queryKey: [...SLOT_LINKS, "pages"] });
  }

  /**
   * Saves what changed; the page as the server now has it, or throws why not.
   * `carried` are the fields a retry already knows are the person's, so a field
   * typed back to its saved value stays theirs to ask about (CodeRabbit on #138).
   */
  async function save(from: Form = form, onto: Full | null = saved, carried: readonly FormField[] = []): Promise<Full> {
    const found = problems(from);
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setRefused(null);
    if (onto === null) {
      const { data } = await api.POST("/api/pages/admin/pages", {
        body: body(from, Object.keys(from) as FormField[]) as NewPage,
      });
      if (!data) throw new Error("The site answered without the page.");
      remember(data);
      setSaved(data);
      setForm((now) => rebased(now, from, formOf(data)));
      guard.release();
      void navigate(`/admin/pages/${data.id}`, { replace: true, state: { created: true } });
      return data;
    }
    const sent = changed(from, formOf(onto));
    if (sent.length === 0) {
      setConflict(null); // the form reads as they saved it: nothing to send, and the question is answered
      return onto;
    }
    try {
      const { data } = await api.PATCH(ONE, {
        params: { path: { page_id: onto.id } },
        body: { version: onto.version, ...body(from, sent) },
      });
      if (!data) throw new Error("The site answered without the page.");
      remember(data);
      setSaved(data);
      setForm((now) => rebased(now, from, formOf(data)));
      setConflict(null);
      return data;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "pages.changed") {
        const theirs = error.extra.page as Full;
        // The fields as they stand now, typing since the save went included, even
        // a field typed back to what's saved (pages 0.1.1, as blog's #123).
        const latest = formNow.current;
        const fields = [...new Set([...carried, ...mineOf(latest, formOf(onto), from)])];
        const said = conflictOf(error.detail, formOf(onto), latest, theirs, fields);
        if (said.conflicts.length === 0) {
          // They changed only what you didn't: theirs, with yours on top, saved again.
          const next = merged(formOf(onto), latest, theirs, new Set(), fields);
          setSaved(theirs);
          setForm(next);
          // The fields read as `next` at once, before React draws it, so a retry
          // answered first never takes their change for yours (CodeRabbit on #138).
          formNow.current = next;
          return save(next, theirs, fields);
        }
        setConflict({ said, theirs, mine: latest, fields });
      }
      throw error;
    }
  }

  /**
   * Takes in a page a Publish or an Unpublish answered with, `held` the one this
   * editor had. Someone else's save since (a newer version) comes into the
   * fields you haven't changed; where you both changed one, it asks which to keep
   * (Codex on #121), so the next save never overwrites theirs unseen.
   */
  function adopt(answer: Full, held: Full) {
    if (answer.version === held.version) {
      setSaved(answer);
      return;
    }
    const before = formOf(held);
    const latest = formNow.current;
    const fields = changed(latest, before);
    const said = conflictOf("Someone saved this page since you opened it. Here is how it reads now.", before, latest, answer, fields);
    if (said.conflicts.length > 0) {
      // The publish or unpublish happened: the panel says so while the fields wait on a
      // choice, and the fields' merge base stays the one this editor had (pages 0.1.1, as blog's #123).
      setSaved({ ...held, status: answer.status, publish_at: answer.publish_at, published_at: answer.published_at });
      setConflict({ said, theirs: answer, mine: latest, fields });
      return;
    }
    setForm((now) => merged(before, now, answer, new Set()));
    setSaved(answer);
  }

  async function act(what: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await what();
      if (done) toast({ tone: "success", text: done });
    } catch (error) {
      setRefused(error);
      if (!(error instanceof ApiProblem && error.code === "pages.changed")) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      }
    } finally {
      setBusy(false);
    }
  }

  async function publish(schedule: boolean) {
    if (schedule && !at) throw new Error("Choose when it goes live.");
    const page = dirty || saved === null ? await save() : saved;
    const { data } = await api.POST("/api/pages/admin/pages/{page_id}/publish", {
      params: { path: { page_id: page.id } },
      body: schedule ? { at: new Date(at).toISOString() } : {},
    });
    if (!data) throw new Error("The site answered without the page.");
    remember(data);
    adopt(data, page);
    setScheduling(false);
  }

  async function unpublish() {
    if (!saved) return;
    const { data } = await api.POST("/api/pages/admin/pages/{page_id}/unpublish", {
      params: { path: { page_id: saved.id } },
    });
    if (!data) throw new Error("The site answered without the page.");
    remember(data);
    adopt(data, saved);
  }

  /** A version from the page's History is back: every field as the server has it now. */
  async function reread() {
    if (!saved) return;
    const { data } = await api.GET(ONE, { params: { path: { page_id: saved.id } } });
    if (!data) throw new Error("The site answered without the page.");
    remember(data);
    setSaved(data);
    setForm(formOf(data));
    setChecked({});
    setRefused(null);
    setConflict(null);
  }

  async function remove() {
    if (!saved) return;
    await api.DELETE(ONE, { params: { path: { page_id: saved.id } } });
    queryClient.removeQueries({ queryKey: ["get", ONE, { params: { path: { page_id: saved.id } } }] });
    await queryClient.invalidateQueries({ queryKey: ["get", LIST] });
    void queryClient.invalidateQueries({ queryKey: [...SLOT_LINKS, "pages"] });
    guard.release();
    trashed({ type: "pages.page", id: saved.id, title: saved.title });
    void navigate("/admin/pages");
  }

  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await save();
      return null;
    } catch (error) {
      return error instanceof Error ? failureWords(error) : "";
    }
  });

  const saveLabel = live ? "Update" : "Save draft";
  const errorOf = (field: FormField) => checked[field] ?? fieldErrors(refused, field);
  const lead =
    saved === null
      ? "A new page. Nothing is on the site until you publish it."
      : status === "scheduled"
        ? `Scheduled for ${when(saved.publish_at)}. Saving changes what goes live then.`
        : live
          ? "Live. Saving changes the page on the site at once."
          : "Saved as a draft. Nothing changes on the site until you publish.";

  return (
    <AdminPage
      page={saved?.title ?? "New page"}
      crumb={saved?.title ?? "New page"}
      title={saved === null ? "New page" : "Edit page"}
      lead={lead}
      actions={
        <>
          {saved ? <History type="pages.page" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => act(reread)} /> : null}
          {live && saved ? (
            <a className={buttonClass({})} href={saved.address} target="_blank" rel="noreferrer">
              View on the site
            </a>
          ) : null}
          <Button ref={saveButton} variant="primary" disabled={busy || (!dirty && saved !== null)} onClick={() => void act(() => save(), live ? "The page is updated on the site." : "Saved.")}>
            {saveLabel}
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
          format={(field, value) => (field === "menu" ? MENUS.find((each) => each.value === value)?.label : field === "body" ? openingWords(String(value), 120) : undefined) ?? String(value)}
          onResolve={(choices) => {
            const keep = new Set(Object.entries(choices).filter(([, choice]) => choice === "theirs").map(([field]) => field));
            const next = merged(formOf(saved ?? conflict.theirs), conflict.mine, conflict.theirs, keep, conflict.fields);
            // Your fields stay yours for the save that follows, but those you gave them (CodeRabbit on #138).
            const carried = conflict.fields.filter((field) => !keep.has(field));
            setSaved(conflict.theirs);
            setForm(next);
            formNow.current = next;
            // A resolution may send nothing (every field kept as theirs): it's done all the same (CodeRabbit on #121).
            void act(async () => {
              await save(next, conflict.theirs, carried);
              setConflict(null);
            }, "Saved.");
          }}
          onCancel={() => {
            setConflict(null);
          }}
        />
      ) : null}
      <div className="mf-page-editor">
        <div className="mf-page-main">
          <Field label="Title" error={errorOf("title")}>
            <Input
              value={form.title}
              maxLength={MAX_TITLE}
              onChange={(event) => {
                set("title", event.target.value);
              }}
            />
          </Field>
          <MarkdownEditor
            label="Page body"
            value={form.body}
            onChange={(text) => {
              set("body", text);
            }}
            preview={preview}
            previewTitle={form.title || "Untitled page"}
            previewNote="This is how the page looks on the site."
            hint="Markdown works here: ## for a heading, **bold**, *italic*, > for a quote and [words](address) for a link."
            maxLength={MAX_BODY}
            error={errorOf("body")}
          />
        </div>
        <div className="mf-page-side">
          <Card title="Publish" level={2}>
            <div className="mf-page-panel">
              <p className="mf-page-state">
                <Pill tone={TONE[status]}>{STATUS_WORDS[status]}</Pill>
                {saved?.status === "scheduled" ? <span>{when(saved.publish_at)}</span> : null}
                {live && saved?.published_at ? <span>since {when(saved.published_at)}</span> : null}
              </p>
              {mayPublish && !live ? (
                <fieldset className="mf-page-when">
                  <legend>When</legend>
                  <label>
                    <input
                      type="radio"
                      name="when"
                      checked={!scheduling}
                      onChange={() => {
                        setScheduling(false);
                      }}
                    />{" "}
                    Publish now
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="when"
                      checked={scheduling}
                      onChange={() => {
                        setScheduling(true);
                      }}
                    />{" "}
                    Schedule
                  </label>
                  {scheduling ? (
                    <Field label="Goes live at" id={atId}>
                      <Input
                        type="datetime-local"
                        value={at}
                        onChange={(event) => {
                          setAt(event.target.value);
                        }}
                      />
                    </Field>
                  ) : null}
                </fieldset>
              ) : null}
              <div className="mf-page-actions">
                {mayPublish && !live ? (
                  <Button variant="primary" disabled={busy} onClick={() => void act(() => publish(scheduling), scheduling ? "The page is scheduled." : "The page is live.")}>
                    {scheduling ? "Schedule" : "Publish"}
                  </Button>
                ) : null}
                {live ? (
                  <Button variant="primary" disabled={busy || !dirty} onClick={() => void act(() => save(), "The page is updated on the site.")}>
                    Update
                  </Button>
                ) : null}
                {mayPublish && saved && status !== "draft" ? (
                  <Button disabled={busy} onClick={() => void act(unpublish, live ? "The page is a draft again." : "The schedule is cleared.")}>
                    {live ? "Unpublish" : "Back to a draft"}
                  </Button>
                ) : null}
              </div>
              {mayPublish && saved ? (
                <Button
                  size="small"
                  className="mf-page-delete"
                  disabled={busy}
                  onClick={() => {
                    setDeleting(true);
                  }}
                >
                  Delete page
                </Button>
              ) : null}
            </div>
          </Card>
          <Card title="Details" level={2}>
            <div className="mf-page-panel">
              <Field
                label="Address"
                error={errorOf("address")}
                hint={
                  live && saved && form.address !== saved.address
                    ? `${saved.address} will send visitors here.`
                    : "A slash, then lowercase letters, digits and hyphens, such as /press-kit."
                }
              >
                <Input
                  value={form.address}
                  maxLength={MAX_ADDRESS}
                  spellCheck={false}
                  autoCapitalize="none"
                  onChange={(event) => {
                    setAddressTyped(true);
                    set("address", event.target.value);
                  }}
                />
              </Field>
              {saved && saved.moves.length > 0 ? (
                <p className="mf-field-hint">Also reached from {saved.moves.join(", ")}.</p>
              ) : null}
              <Field label="Menu">
                <Select
                  value={form.menu}
                  onChange={(event) => {
                    set("menu", event.target.value as Menu);
                  }}
                >
                  {MENUS.map((each) => (
                    <option key={each.value} value={each.value}>
                      {each.label}
                    </option>
                  ))}
                </Select>
              </Field>
              {form.menu !== "none" ? (
                <Field label="Place in the menu" hint="Lower comes first; pages with the same place go by title.">
                  <Input
                    type="number"
                    min={0}
                    max={10000}
                    value={form.menu_order}
                    onChange={(event) => {
                      set("menu_order", Math.max(0, Math.min(10_000, Math.trunc(Number(event.target.value) || 0))));
                    }}
                  />
                </Field>
              ) : null}
            </div>
          </Card>
          <Card title="Search and sharing" level={2}>
            <SearchFields
              title={form.search_title}
              description={form.search_description}
              onTitle={(text) => {
                set("search_title", text);
              }}
              onDescription={(text) => {
                set("search_description", text);
              }}
              fallbackTitle={site ? `${form.title || "Untitled page"} · ${site.name}` : form.title}
              fallbackDescription={openingWords(form.body)}
              hint="Left empty, these use the title and the page's opening words."
              errors={{ title: errorOf("search_title"), description: errorOf("search_description") }}
            />
          </Card>
        </div>
      </div>
      {dirty ? (
        <SaveBar
          changes={Math.max(edits.length, 1)}
          saving={busy}
          saveLabel={saveLabel}
          onSave={() => void act(() => save(), live ? "The page is updated on the site." : "Saved.")}
          onDiscard={() => {
            setForm(saved ? formOf(saved) : start);
            setChecked({});
            setRefused(null);
          }}
        />
      ) : null}
      <UnsavedDialog guard={guard} what="This page" />
      {deleting && saved ? (
        <Dialog
          title={`Delete ${saved.title}?`}
          onClose={() => {
            setDeleting(false);
          }}
        >
          <p className="mf-dialog-lead">
            {live ? `${saved.address} stops working at once${saved.moves.length > 0 ? ", and so do the addresses it moved from" : ""}. ` : ""}
            The page goes to Trash for 30 days, and can be brought back from there.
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
              Delete page
            </Button>
          </div>
        </Dialog>
      ) : null}
    </AdminPage>
  );
}
