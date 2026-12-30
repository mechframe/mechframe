// A beat, /admin/licensing/beats/<id> (`/new` for a new one; `dev plans/contracts/licensing.md`
// §2; no board draws it, so it's drawn on the kit as shop's product editor is): its
// title, tempo and key, who made it, its files and its prices; then its state, its
// address, genre and moods, and its cover. The files go up by themselves; the rest
// waits for Save. A save someone else got to first asks which to keep (the kit's
// SaveConflict); leaving with changes asks first.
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
  Input,
  LinkButton,
  LoadError,
  Pill,
  SaveConflict,
  Select,
  UnsavedDialog,
  api as kernel,
  failureWords,
  useApiQuery as useKernelQuery,
  useSession,
  useToast,
  useUnsavedGuard,
  when,
  type SettingsConflict,
} from "@/kernel";

import { BEATS_PAGE, GENRE, MOOD, NEW, STATE_WORDS, STORE, TERMS, WORK, WORKS, type Beat } from "../admin";
import { api, useApiQuery } from "../api";
import { CoverField } from "../components/CoverField";
import { FilesCard } from "../components/FilesCard";
import { MakersField } from "../components/MakersField";
import { PricesField } from "../components/PricesField";
import { StoreNotes } from "../components/StoreNotes";
import {
  LABELS,
  MAX_KEY,
  MAX_SLUG,
  MAX_TITLE,
  absorbed,
  blank,
  body,
  changed,
  conflictOf,
  created,
  formOf,
  merged,
  moodsFrom,
  problems,
  said,
  slugFor,
  type Form,
  type FormField,
  type Problems,
  type Term,
} from "../editing";
import { useOwnMove, useTurns } from "../saves";
import { stopUploads } from "../uploads";
import "../licensing.css";

const TAXONOMY = "kernel.taxonomy.manage";
const NEW_GENRE = "+new";
const NOT_SAVED = "That didn't go through. Try again.";

/** A save that waits for the person's choices: the panel says it, so no toast does too. */
class Asked extends Error {}

type Conflict = { said: SettingsConflict; theirs: Beat; mine: Form; fields: FormField[] };

function serverError(problem: unknown, field: FormField): string | undefined {
  return problem instanceof ApiProblem ? problem.errors[field]?.[0] : undefined;
}

function keyOf(id: string) {
  return ["get", WORK, { params: { path: { work_id: id } } }];
}

export default function BeatEditor() {
  const id = useParams().id ?? NEW;
  // A beat made here keeps its editor as the address moves to it, so what was typed while
  // it was being made stays; each visit to "new" starts afresh (shop's, CodeRabbit on #222).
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
  const one = useApiQuery("get", WORK, { params: { path: { work_id: id } } }, { enabled: id !== NEW });
  const newOne = `${NEW}-${String(fresh)}`;
  if (id === NEW) return <Editor key={newOne} beat={null} onMade={setMade} />;
  if (one.data) return <Editor key={one.data.id === made ? newOne : one.data.id} beat={one.data} />;
  return (
    <AdminPage page="Beat" title="Edit beat">
      {one.error ? (
        <LoadError what="The beat" error={one.error} onRetry={() => void one.refetch()} />
      ) : (
        <p className="mf-licensing-hint" role="status">
          Loading the beat…
        </p>
      )}
    </AdminPage>
  );
}

function stateLine(beat: Beat | null): string {
  if (!beat) return "A new beat. Nobody sees it until it's on sale.";
  switch (beat.state) {
    case "draft":
      return "A draft. Nobody sees it until it's on sale.";
    case "scheduled":
      return `It goes on sale ${when(beat.publish_at)}. Saving changes what goes on sale then.`;
    case "for_sale":
      return "On sale. Saving changes it there at once; licenses already sold keep their terms.";
    case "sold_exclusive":
      return "Its exclusive license is sold, so nobody else can buy it.";
    case "withdrawn":
      return "Off sale. Licenses already sold stand.";
  }
}

function Editor({ beat, onMade }: { beat: Beat | null; onMade?: (id: string) => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const session = useSession();
  const mayTerms = session.status === "signed-in" && session.can(TAXONOMY);
  const here = useParams().id ?? NEW;
  const store = useApiQuery("get", STORE, {});
  const genres = useKernelQuery("get", TERMS, { params: { query: { vocabulary: GENRE } } });
  const knownMoods = useKernelQuery("get", TERMS, { params: { query: { vocabulary: MOOD } } });
  const [saved, setSaved] = useState<Beat | null>(beat);
  const [form, setForm] = useState<Form>(() => (beat ? formOf(beat) : blank()));
  // Both as they stand now, for a save that starts, or is answered, after this was drawn.
  const formNow = useRef(form);
  const savedNow = useRef(saved);
  const inTurn = useTurns();
  const [newGenre, setNewGenre] = useState<string | null>(null);
  const newGenreNow = useRef(newGenre);
  useLayoutEffect(() => {
    formNow.current = form;
    savedNow.current = saved;
    newGenreNow.current = newGenre;
  });
  const [slugTyped, setSlugTyped] = useState(false);
  const [moodWords, setMoodWords] = useState(() => form.moods.map((each) => each.label).join(", "));
  const [seenMoods, setSeenMoods] = useState(form.moods);
  const [checked, setChecked] = useState<Problems>({});
  const [refused, setRefused] = useState<unknown>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [busy, setBusy] = useState(false);
  const [scheduling, setScheduling] = useState(false);
  const [at, setAt] = useState("");
  const [deleting, setDeleting] = useState(false);
  const saveButton = useRef<HTMLButtonElement>(null);

  const sells = store.data?.tiers ?? [];
  const currency = store.data?.currency ?? saved?.currency ?? "usd";
  const genreTerms: Term[] = (genres.data?.items ?? []).map((each) => ({ slug: each.slug, label: each.label }));
  const moodTerms: Term[] = (knownMoods.data?.items ?? []).map((each) => ({ slug: each.slug, label: each.label }));
  const names = new Map(genreTerms.map((each) => [each.slug, each.label] as const));

  // A newer read of the beat, a file kept or another person's save: taken in where the
  // person hasn't changed the same field. Where they have, only what no field holds is
  // taken, at the version they started from, so their Save asks which to keep.
  const [seenBeat, setSeenBeat] = useState(beat);
  if (beat !== seenBeat) {
    setSeenBeat(beat);
    if (beat && saved && beat.version > saved.version) {
      const next = absorbed(beat, saved, form);
      setSaved(next.beat);
      setForm(next.form);
    }
  }
  // Moods changed by something other than the box are written back into it; words that
  // still read as the same moods stay as typed (shop's tags, Codex on #222).
  if (seenMoods !== form.moods) {
    setSeenMoods(form.moods);
    const asTyped = moodsFrom(moodWords, moodTerms).map((each) => each.slug);
    if (asTyped.join(",") !== form.moods.map((each) => each.slug).join(",")) setMoodWords(form.moods.map((each) => each.label).join(", "));
  }

  // A new genre named in letters no slug can be made from is something typed, though the form has no genre for it.
  const unusable = form.genre === "" && newGenre !== null && newGenre.trim() !== "";
  const dirty = saved === null || changed(form, formOf(saved)).length > 0 || unusable;
  const live = saved?.state === "for_sale";

  /** The beat and the form to go on from: at once for a save that waits its turn, and in the next drawing. */
  function stand(beatNow: Beat, form_: Form) {
    savedNow.current = beatNow;
    formNow.current = form_;
    setSaved(beatNow);
    setForm(form_);
  }

  function set<K extends FormField>(field: K, value: Form[K]) {
    setForm((now) => {
      const next = { ...now, [field]: value };
      if (field === "title" && saved === null && !slugTyped) next.slug = slugFor(value as string);
      return next;
    });
  }

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["get", WORKS] }),
      queryClient.invalidateQueries({ queryKey: ["get", TERMS] }),
    ]);
  }

  /** Two answers may come out of order: the newest read stays in the cache, and is what's given back. */
  function keep(data: Beat): Beat {
    return queryClient.setQueryData<Beat>(keyOf(data.id), (now) => (now && now.version > data.version ? now : data)) ?? data;
  }

  /** A file's answer: the list says what a beat still needs, so it's read again too. */
  function fileKept(data: Beat) {
    keep(data);
    void queryClient.invalidateQueries({ queryKey: ["get", WORKS] });
  }

  /** New genres and moods made first with the words as typed, for someone who may: else the server makes them from their slugs. */
  async function termsFirst(from: Form) {
    if (!mayTerms) return;
    const naming = newGenreNow.current;
    const wanted: { vocabulary: string; term: Term }[] = [
      ...(from.genre && naming !== null && !genreTerms.some((each) => each.slug === from.genre)
        ? [{ vocabulary: GENRE, term: { slug: from.genre, label: naming.trim() } }]
        : []),
      ...from.moods.filter((mood) => !moodTerms.some((each) => each.slug === mood.slug)).map((term) => ({ vocabulary: MOOD, term })),
    ];
    for (const { vocabulary, term } of wanted) {
      try {
        await kernel.POST("/api/kernel/admin/terms", { body: { vocabulary, slug: term.slug, label: term.label, position: 0 } });
      } catch (error) {
        if (!(error instanceof ApiProblem && error.code === "kernel.term_exists")) throw error;
      }
    }
  }

  /** A save's answer. A file kept while it was on its way may have brought a newer read, which stays; so does a new genre's box (`naming`, as it was sent) opened or typed in since. */
  function took(data: Beat, sent: Form, naming: string | null) {
    const next = absorbed(keep(data), data, formNow.current, sent);
    stand(next.beat, next.form);
    if (newGenreNow.current === naming) setNewGenre(null);
    setConflict(null);
    void refresh();
  }

  /** On sale or off it: no field was sent, so what someone else changed meanwhile is still the save's to ask about. */
  function moved(data: Beat, from: Beat) {
    const next = absorbed(keep(data), savedNow.current ?? from, formNow.current);
    stand(next.beat, next.form);
    void refresh();
  }

  /** What's typed, saved, after any save still on its way: Save, and a leave's Save and leave, may overlap. */
  function save(carried: readonly FormField[] = []): Promise<Beat> {
    return inTurn(() => send(formNow.current, savedNow.current, carried));
  }

  async function send(from: Form, onto: Beat | null, carried: readonly FormField[]): Promise<Beat> {
    const found = problems(from, onto, sells, currency);
    // Else "A new genre…" with no name it can use would clear the one the beat has.
    // As the box is now, not as it was drawn: it may have been opened while a save was on its way.
    const naming = newGenreNow.current;
    if (naming !== null && from.genre === "") found.genre = naming.trim() ? "Its name needs a letter from A to Z, or a digit." : "Name the new genre, or pick None.";
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setRefused(null);
    await termsFirst(from);
    if (onto === null) {
      const { data } = await api.POST(WORKS, { body: created(from, slugTyped, sells, currency) });
      if (!data) throw new Error("The site answered without the beat.");
      took(data, from, naming);
      onMade?.(data.id);
      return data;
    }
    const sent = changed(from, formOf(onto));
    if (sent.length === 0) {
      // Theirs kept for every field, or the save before this one sent it all: nothing to send, and no question left.
      setConflict(null);
      return onto;
    }
    try {
      const { data } = await api.PATCH(WORK, { params: { path: { work_id: onto.id } }, body: { version: onto.version, ...body(from, sent, sells, currency) } });
      if (!data) throw new Error("The site answered without the beat.");
      took(data, from, naming);
      return data;
    } catch (error) {
      if (!(error instanceof ApiProblem && error.code === "licensing.changed")) throw error;
      // The refusal doesn't hold the beat as it reads now, so it's read again.
      const { data: theirs } = await api.GET(WORK, { params: { path: { work_id: onto.id } } });
      // No newer than what was just refused: saving again would only be refused again, for ever.
      if (!theirs || theirs.version <= onto.version) throw error;
      const latest = formNow.current;
      const fields = [...new Set([...carried, ...sent, ...changed(latest, formOf(onto))])];
      const asked = conflictOf(error.detail, formOf(onto), latest, theirs, fields);
      if (asked.conflicts.length === 0) {
        // They changed only what you didn't: theirs, with yours on top, saved again.
        const next = merged(latest, theirs, new Set(), fields);
        stand(theirs, next);
        return send(next, theirs, fields);
      }
      setConflict({ said: asked, theirs, mine: latest, fields });
      throw new Asked(error.detail);
    }
  }

  // A new beat has something to lose once anything is filled in, with a title or not.
  const guard = useUnsavedGuard(saved === null ? changed(form, blank()).length > 0 || unusable : dirty, async () => {
    try {
      await save();
      return null;
    } catch (error) {
      return error instanceof Error ? failureWords(error) : "";
    }
  });
  const own = useOwnMove(guard);

  /** A beat just made moves to its own address, unless the person has left, or may be about to. */
  function moveOn(made: Beat) {
    if (here !== NEW || !own.free()) return;
    guard.release();
    void navigate(`${BEATS_PAGE}/${made.id}`, { replace: true });
  }

  async function saveHere(): Promise<Beat> {
    const now = await save();
    moveOn(now);
    return now;
  }

  /** Chosen over leaving: a beat made meanwhile, or by a save still on its way, moves to its address then. */
  function stayHere() {
    own.guard.stay();
    void inTurn(() => Promise.resolve(savedNow.current)).then(
      (made) => {
        if (made) moveOn(made);
      },
      () => undefined,
    );
  }

  async function act(what: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await what();
      if (done) toast({ tone: "success", text: done });
    } catch (error) {
      if (error instanceof Asked) return;
      setRefused(error);
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : NOT_SAVED });
    } finally {
      setBusy(false);
    }
  }

  async function publish(when_: string | null) {
    const current = dirty ? await saveHere() : saved;
    const { data } = await api.POST("/api/licensing/admin/works/{work_id}/publish", {
      params: { path: { work_id: current.id } },
      body: when_ === null ? {} : { at: new Date(when_).toISOString() },
    });
    if (!data) throw new Error("The site answered without the beat.");
    moved(data, current);
    setScheduling(false);
  }

  async function withdraw() {
    if (!saved) return;
    const { data } = await api.POST("/api/licensing/admin/works/{work_id}/withdraw", { params: { path: { work_id: saved.id } } });
    if (!data) throw new Error("The site answered without the beat.");
    moved(data, saved);
  }

  async function remove() {
    if (!saved) return;
    try {
      await api.DELETE(WORK, { params: { path: { work_id: saved.id } } });
    } finally {
      setDeleting(false);
    }
    stopUploads(saved.id);
    queryClient.removeQueries({ queryKey: keyOf(saved.id) });
    await refresh();
    guard.release();
    toast({ tone: "success", text: `${saved.title} is deleted.` });
    void navigate(BEATS_PAGE);
  }

  const errorOf = (field: FormField) => checked[field] ?? serverError(refused, field);
  const missing = saved?.missing ?? [];

  return (
    <AdminPage
      page={saved?.title ?? "New beat"}
      crumb={saved?.title ?? "New beat"}
      title={saved === null ? "New beat" : "Edit beat"}
      lead={stateLine(saved)}
      actions={
        <>
          <LinkButton to={BEATS_PAGE}>All beats</LinkButton>
          <Button ref={saveButton} variant="primary" disabled={busy || !dirty} onClick={() => void act(saveHere, "Saved.")}>
            Save
          </Button>
        </>
      }
    >
      <StoreNotes store={store.data} />
      {conflict ? (
        <SaveConflict
          conflict={conflict.said}
          labels={LABELS}
          saving={busy}
          returnTo={saveButton}
          format={(field, value) => said(field as FormField, value, names, sells)}
          onResolve={(choices) => {
            const theirs = new Set(Object.entries(choices).filter(([, choice]) => choice === "theirs").map(([field]) => field));
            // What was typed while the question was open is yours too.
            const mine = formNow.current;
            const fields = [...new Set([...conflict.fields, ...changed(mine, conflict.mine)])];
            const next = merged(mine, conflict.theirs, theirs, fields);
            stand(conflict.theirs, next);
            if (theirs.has("genre")) {
              // The name goes with the choice, and now: the save below reads it before the page is drawn again.
              setNewGenre(null);
              newGenreNow.current = null;
            }
            void act(() => save(fields.filter((field) => !theirs.has(field))), "Saved.");
          }}
          onCancel={() => {
            setConflict(null);
          }}
        />
      ) : null}
      <div className="mf-licensing-editor">
        <div className="mf-licensing-main">
          <Field label="Title" error={errorOf("title")}>
            <Input
              value={form.title}
              maxLength={MAX_TITLE}
              onChange={(event) => {
                set("title", event.target.value);
              }}
            />
          </Field>
          <div className="mf-licensing-pair">
            <Field label="Tempo" hint="In BPM, such as 92." error={errorOf("bpm")}>
              <Input
                value={form.bpm}
                inputMode="numeric"
                maxLength={3}
                onChange={(event) => {
                  set("bpm", event.target.value);
                }}
              />
            </Field>
            <Field label="Key" hint="Such as A minor." error={errorOf("key")}>
              <Input
                value={form.key}
                maxLength={MAX_KEY}
                onChange={(event) => {
                  set("key", event.target.value);
                }}
              />
            </Field>
          </div>
          <MakersField
            makers={form.splits}
            onChange={(makers) => {
              set("splits", makers);
            }}
            checked={checked}
            error={errorOf("splits")}
          />
          <FilesCard beat={saved} onKept={fileKept} />
          <Card title="Prices" level={2}>
            {store.error ? (
              <LoadError what="The licenses on offer" error={store.error} onRetry={() => void store.refetch()} inline />
            ) : store.data ? (
              <PricesField
                tiers={store.data.tiers}
                beat={saved}
                prices={form.prices}
                currency={currency}
                onChange={(prices) => {
                  set("prices", prices);
                }}
                checked={checked}
                error={errorOf("prices")}
              />
            ) : (
              <p className="mf-licensing-hint" role="status">
                Loading the licenses…
              </p>
            )}
          </Card>
        </div>
        <div className="mf-licensing-side">
          <Card title="Sale" level={2}>
            <div className="mf-licensing-stack">
              {saved ? (
                <p className="mf-licensing-state">
                  <Pill tone={STATE_WORDS[saved.state].tone}>{STATE_WORDS[saved.state].words}</Pill>
                </p>
              ) : null}
              {saved && missing.length > 0 ? (
                <div className="mf-licensing-needs">
                  <p>Before it can go on sale it needs:</p>
                  <ul>
                    {missing.includes("preview") ? <li>its tagged preview</li> : null}
                    {missing.includes("splits") ? <li>who made it, with shares that make 100%</li> : null}
                  </ul>
                </div>
              ) : null}
              <div className="mf-licensing-pairs">
                {live || saved?.state === "scheduled" ? (
                  <Button disabled={busy} onClick={() => void act(withdraw, live ? "It's off sale." : "It won't go on sale by itself now.")}>
                    {live ? "Take off sale" : "Cancel the date"}
                  </Button>
                ) : null}
                {saved?.state !== "sold_exclusive" && !live ? (
                  <Button disabled={busy} onClick={() => void act(() => publish(null), "It's on sale.")}>
                    Put on sale
                  </Button>
                ) : null}
                {saved && saved.state !== "sold_exclusive" && !live ? (
                  <Button
                    aria-expanded={scheduling}
                    disabled={busy}
                    onClick={() => {
                      setScheduling((now) => !now);
                    }}
                  >
                    {saved.state === "scheduled" ? "Change the date" : "Schedule"}
                  </Button>
                ) : null}
                {saved?.sold === 0 ? (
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
              {scheduling && !live ? (
                <div className="mf-licensing-stack">
                  <Field label="Goes on sale at">
                    <Input
                      type="datetime-local"
                      value={at}
                      onChange={(event) => {
                        setAt(event.target.value);
                      }}
                    />
                  </Field>
                  <div>
                    <Button disabled={busy || !at} onClick={() => void act(() => publish(at), "It's scheduled.")}>
                      Schedule it
                    </Button>
                  </div>
                </div>
              ) : null}
              {saved && saved.sold > 0 ? (
                <p className="mf-licensing-hint">
                  {saved.sold === 1 ? "1 license is sold" : `${String(saved.sold)} licenses are sold`}, so it can&rsquo;t be deleted{live ? ": take it off sale instead" : ""}.
                </p>
              ) : null}
            </div>
          </Card>
          <Card title="Details" level={2}>
            <div className="mf-licensing-stack">
              <Field label="Address" hint={form.slug ? `${store.data?.path ?? "/beats"}/${form.slug}` : "Made from the title."} error={errorOf("slug")}>
                <Input
                  value={form.slug}
                  maxLength={MAX_SLUG}
                  onChange={(event) => {
                    setSlugTyped(true);
                    set("slug", event.target.value);
                  }}
                />
              </Field>
              <Field label="Genre" error={newGenre === null ? errorOf("genre") : undefined}>
                <Select
                  value={newGenre !== null ? NEW_GENRE : form.genre}
                  onChange={(event) => {
                    const made = event.target.value === NEW_GENRE;
                    setNewGenre(made ? "" : null);
                    set("genre", made ? "" : event.target.value);
                  }}
                >
                  <option value="">None</option>
                  {genreTerms.map((each) => (
                    <option key={each.slug} value={each.slug}>
                      {each.label}
                    </option>
                  ))}
                  {form.genre && newGenre === null && !names.has(form.genre) ? <option value={form.genre}>{saved?.genre?.label ?? form.genre}</option> : null}
                  <option value={NEW_GENRE}>A new genre…</option>
                </Select>
              </Field>
              {newGenre !== null ? (
                <Field label="The new genre's name" hint="Such as Boom bap." error={errorOf("genre")}>
                  <Input
                    value={newGenre}
                    maxLength={80}
                    onChange={(event) => {
                      setNewGenre(event.target.value);
                      set("genre", slugFor(event.target.value));
                    }}
                  />
                </Field>
              ) : null}
              <Field label="Moods" hint="Separated by commas: Dark, Late night." error={errorOf("moods")}>
                <Input
                  value={moodWords}
                  maxLength={600}
                  onChange={(event) => {
                    setMoodWords(event.target.value);
                    set("moods", moodsFrom(event.target.value, moodTerms));
                  }}
                />
              </Field>
            </div>
          </Card>
          <Card title="Cover" level={2}>
            <CoverField
              cover={form.cover}
              onChange={(cover) => {
                set("cover", cover);
              }}
              error={errorOf("cover")}
            />
          </Card>
        </div>
      </div>
      {deleting && saved ? (
        <Dialog
          title={`Delete ${saved.title}?`}
          onClose={() => {
            setDeleting(false);
          }}
        >
          <p className="mf-dialog-lead">It goes with its files. This can&rsquo;t be undone. A beat anyone has begun buying can&rsquo;t be deleted.</p>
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
      <UnsavedDialog guard={{ ...own.guard, stay: stayHere }} what="This beat" />
    </AdminPage>
  );
}
