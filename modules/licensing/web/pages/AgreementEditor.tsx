// One agreement, /admin/licensing/agreements/<key> (`/new` for a new one): its newest
// version's words, the fields the site fills in, and what's left for the lawyer. A
// save is the next version, and changes no sale until it's put in use, which asks
// first. Licenses already sold keep the words they were sold with.
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Attention,
  Button,
  Card,
  Dialog,
  Field,
  Input,
  LinkButton,
  LoadError,
  Pill,
  TextArea,
  UnsavedDialog,
  failureWords,
  useToast,
  useUnsavedGuard,
} from "@/kernel";

import { AGREEMENTS_PAGE, NEW, STORE, TEMPLATE, TEMPLATES, agreementName, keyFrom, lawyerMarks, type Agreement, type AgreementField } from "../admin";
import { api, useApiQuery } from "../api";
import { useOwnMove, useTurns } from "../saves";
import { agreementRows, inUseOf, type AgreementRow } from "./AgreementsAdmin";
import "../licensing.css";

const MAX_BODY = 60_000;
const NOT_SAVED = "That didn't go through. Try again.";

export default function AgreementEditor() {
  const key = useParams().key ?? NEW;
  const listed = useApiQuery("get", TEMPLATES, {});
  // One made here keeps its editor as the address moves to it, so what was typed while it
  // was being saved stays; each visit to "new" starts afresh (the beat editor's).
  const [fresh, setFresh] = useState(0);
  const [made, setMade] = useState<string | null>(null);
  const [was, setWas] = useState(key);
  if (was !== key) {
    setWas(key);
    if (key === NEW) {
      setFresh((now) => now + 1);
      setMade(null);
    }
  }
  const rows = agreementRows(listed.data?.items ?? []);
  const row = rows.find((each) => each.key === key) ?? null;
  if (listed.data && (key === NEW || row)) {
    const own = key === NEW || key === made ? `${NEW}-${String(fresh)}` : key;
    return <Editor key={own} row={key === NEW ? null : row} taken={rows.map((each) => each.key)} fields={listed.data.fields} onMade={setMade} />;
  }
  return (
    <AdminPage page="Agreement" title="Edit agreement">
      {listed.error ? (
        <LoadError what="The agreement" error={listed.error} onRetry={() => void listed.refetch()} />
      ) : listed.data ? (
        <Attention tone="warning" what="There's no such agreement" why="It may be under another name." action={{ label: "All agreements", to: AGREEMENTS_PAGE }} />
      ) : (
        <p className="mf-licensing-hint" role="status">
          Loading the agreement…
        </p>
      )}
    </AdminPage>
  );
}

type TemplateList = { items: Agreement[]; fields: AgreementField[] };
type EditorProps = { row: AgreementRow | null; taken: readonly string[]; fields: readonly AgreementField[]; onMade: (key: string) => void };

function Editor({ row, taken, fields, onMade }: EditorProps) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  // The version a save follows: the one on screen when typing began, not one read since.
  const [base, setBase] = useState<Agreement | null>(row?.newest ?? null);
  const [name, setName] = useState("");
  const [body, setBody] = useState(row?.newest.body ?? "");
  const [theirs, setTheirs] = useState<Agreement | null>(null);
  const [wrong, setWrong] = useState<{ name?: string; body?: string }>({});
  const [busy, setBusy] = useState(false);
  // A new one's name holds still while it's being made: its answer has no such field to keep it in.
  const [making, setMaking] = useState(false);
  // As they stand now, for a save that starts, or is answered, after this was drawn.
  const typed = useRef({ base, name, body });
  const inTurn = useTurns();
  useLayoutEffect(() => {
    typed.current = { base, name, body };
  });
  // The version asked about is the one that was read: a newer one read meanwhile isn't put in its place.
  const [asking, setAsking] = useState<Agreement | null>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const dirty = base === null ? name.trim() !== "" || body.trim() !== "" : body !== base.body;
  // Nothing typed: a newer read is simply shown.
  if (row && base && !dirty && row.newest.version > base.version) {
    setBase(row.newest);
    setBody(row.newest.body);
  }
  const marks = lawyerMarks(body);
  const title = base ? agreementName(base.key) : "New agreement";
  // Whether it's in use is the list's to say: someone may have put another version in use since.
  const ready = base !== null && row?.active?.version !== base.version;

  /** A version just saved or put in use, in the list at once: the read after it may fail, and this page is drawn from the list. */
  function keep(data: Agreement) {
    queryClient.setQueryData<TemplateList>(["get", TEMPLATES, {}], (now) => {
      if (!now) return now;
      const others = now.items.filter((each) => !(each.key === data.key && each.version === data.version));
      return { ...now, items: [...others.map((each) => (data.active && each.key === data.key ? { ...each, active: false } : each)), data] };
    });
  }

  async function refresh() {
    await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", TEMPLATES] }), queryClient.invalidateQueries({ queryKey: ["get", STORE] })]);
  }

  /** What's typed, saved as the next version, after any save still on its way: that version. */
  function send(): Promise<Agreement> {
    return inTurn(put);
  }

  async function put(): Promise<Agreement> {
    const { base, name, body } = typed.current;
    // The save before this one sent it all.
    if (base && body === base.body) return base;
    const key = base?.key ?? keyFrom(name);
    const found: typeof wrong = {};
    if (!base && !key) found.name = name.trim() ? "Its name needs a letter from A to Z." : "An agreement needs a name.";
    else if (!base && (key === NEW || taken.includes(key))) found.name = "There's an agreement with that name already. Pick another.";
    if (!body.trim()) found.body = "An agreement needs its words.";
    setWrong(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setMaking(!base);
    try {
      const { data } = await api.PUT(TEMPLATE, { params: { path: { key } }, body: { version: base?.version ?? 0, body } });
      if (!data) throw new Error("The site answered without the agreement.");
      setTheirs(null);
      const since = typed.current.body;
      const words = since === body ? data.body : since;
      typed.current = { ...typed.current, base: data, body: words };
      setBase(data);
      setBody(words);
      keep(data);
      await refresh();
      return data;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "licensing.changed") {
        const { data } = await api.GET(TEMPLATES).catch(() => ({ data: undefined }));
        const now = agreementRows(data?.items ?? []).find((each) => each.key === key);
        if (now) setTheirs(now.newest);
      }
      if (error instanceof ApiProblem && error.errors.body?.[0]) setWrong({ body: error.errors.body[0] });
      throw error;
    } finally {
      setMaking(false);
    }
  }

  async function act(what: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await what();
      toast({ tone: "success", text: done });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : NOT_SAVED });
    } finally {
      setBusy(false);
    }
  }

  async function activate(version: Agreement) {
    try {
      const { data } = await api.POST("/api/licensing/admin/templates/{key}/{version}/activate", { params: { path: { key: version.key, version: version.version } } });
      if (data) keep(data);
    } finally {
      setAsking((now) => (now === version ? null : now));
      await refresh();
    }
  }

  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await send();
      return null;
    } catch (error) {
      return error instanceof Error ? failureWords(error) : "";
    }
  });
  const own = useOwnMove(guard);

  /** One just made moves to its own address, unless the person has left, or may be about to. */
  function moveOn(made: Agreement) {
    if (row || !own.free()) return;
    guard.release();
    onMade(made.key);
    void navigate(`${AGREEMENTS_PAGE}/${made.key}`, { replace: true });
  }

  async function save() {
    moveOn(await send());
  }

  /** Chosen over leaving: one made meanwhile, or by a save still on its way, moves to its address then. */
  function stayHere() {
    own.guard.stay();
    void inTurn(() => Promise.resolve(typed.current.base)).then(
      (made) => {
        if (made) moveOn(made);
      },
      () => undefined,
    );
  }

  const said = row ? inUseOf(row) : null;

  return (
    <AdminPage
      page={title}
      crumb={title}
      title={title}
      lead="Saving keeps these words as the next version. No sale uses it until you put it in use."
      actions={
        <>
          <LinkButton to={AGREEMENTS_PAGE}>All agreements</LinkButton>
          <Button variant="primary" disabled={busy || !dirty} onClick={() => void act(save, "Saved as the next version.")}>
            Save
          </Button>
        </>
      }
    >
      {theirs ? (
        <div className="mf-licensing-theirs" role="alert">
          <p className="mf-licensing-strong">Someone saved version {theirs.version} since you opened this</p>
          <p className="mf-licensing-hint">Yours isn&rsquo;t saved. Read theirs in place of yours, or keep yours to save as the version after it.</p>
          <div className="mf-licensing-actions">
            <Button
              onClick={() => {
                setBase(theirs);
                setBody(theirs.body);
                setTheirs(null);
                textarea.current?.focus();
              }}
            >
              Use theirs
            </Button>
            <Button
              onClick={() => {
                setBase(theirs);
                setTheirs(null);
                textarea.current?.focus();
              }}
            >
              Keep mine
            </Button>
          </div>
        </div>
      ) : null}
      <div className="mf-licensing-editor">
        <div className="mf-licensing-main">
          {base ? null : (
            <Field label="Name" hint="For the team only, such as Lease." error={wrong.name}>
              <Input
                value={name}
                maxLength={40}
                disabled={making}
                onChange={(event) => {
                  setName(event.target.value);
                }}
              />
            </Field>
          )}
          <Field label="The agreement's words" hint="A line that starts with ## is a heading." error={wrong.body}>
            <TextArea
              ref={textarea}
              className="mf-licensing-body"
              rows={24}
              maxLength={MAX_BODY}
              value={body}
              onChange={(event) => {
                setBody(event.target.value);
              }}
            />
          </Field>
        </div>
        <div className="mf-licensing-side">
          <Card title="Use" level={2}>
            <div className="mf-licensing-stack">
              {said ? (
                <p className="mf-licensing-state">
                  <Pill tone={said.tone}>{said.words}</Pill>
                </p>
              ) : null}
              {marks.length > 0 ? (
                <div className="mf-licensing-needs">
                  <p>A lawyer still has to write:</p>
                  <ul>
                    {marks.map((each, at) => (
                      <li key={`${String(at)}-${each}`}>{each}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {ready ? (
                <>
                  <div>
                    <Button
                      disabled={busy || dirty || base.unfinished}
                      onClick={() => {
                        setAsking(base);
                      }}
                    >
                      Put version {base.version} in use
                    </Button>
                  </div>
                  {base.unfinished || dirty ? (
                    <p className="mf-licensing-hint">{dirty ? "Save first, then put it in use." : "Every [LAWYER: …] mark has to go before it can be used."}</p>
                  ) : null}
                </>
              ) : null}
            </div>
          </Card>
          <Card title="What the site fills in" level={2} description="Write a name in double braces, and each sale prints its own.">
            <dl className="mf-licensing-fields">
              {fields.map((each) => (
                <div key={each.name}>
                  <dt>
                    <code>{`{{ ${each.name} }}`}</code>
                  </dt>
                  <dd>{each.what}</dd>
                </div>
              ))}
            </dl>
          </Card>
        </div>
      </div>
      {asking ? (
        <Dialog
          title={`Put version ${String(asking.version)} in use?`}
          onClose={() => {
            setAsking(null);
          }}
        >
          <p className="mf-dialog-lead">
            Every sale from now uses these words, and buyers are held to them. Do it only once a lawyer has written or checked them. Licenses already sold keep
            the words they were sold with.
          </p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setAsking(null);
              }}
            >
              Not yet
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void act(() => activate(asking), `Version ${String(asking.version)} is in use.`)}>
              Put it in use
            </Button>
          </div>
        </Dialog>
      ) : null}
      <UnsavedDialog guard={{ ...own.guard, stay: stayHere }} what="This agreement" />
    </AdminPage>
  );
}
