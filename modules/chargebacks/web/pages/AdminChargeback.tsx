// One chargeback, /admin/chargebacks/<id> (`dev plans/contracts/chargebacks.md` §4): what the
// bank asks and until when, the proof the site holds, the owner's own words, and what was
// bought. "Put this in Stripe" leaves the proof there as a draft: the bank takes one answer,
// so a person reads it in Stripe and sends it themselves.
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import { useParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Attention,
  Button,
  Card,
  Dialog,
  Field,
  LinkButton,
  LoadError,
  Pill,
  QuietLink,
  TextArea,
  UnsavedDialog,
  buttonClass,
  failureWords,
  useToast,
  useUnsavedGuard,
  when,
} from "@/kernel";

import {
  DISPUTE,
  DISPUTES,
  MAX_WORDS,
  PAGE,
  REOPEN,
  STAGE,
  WORDS,
  api,
  asText,
  failedName,
  moneyWords,
  standing,
  useApiQuery,
  type DisputeOpened,
} from "../api";
import "../chargebacks.css";

const keyOf = (id: string) => ["get", DISPUTE, { params: { path: { dispute_id: id } } }] as const;

export default function AdminChargeback() {
  const id = useParams().id ?? "";
  const read = useApiQuery("get", DISPUTE, { params: { path: { dispute_id: id } } });
  if (read.data) return <Opened key={id} id={id} found={read.data} />;
  const none = read.error instanceof ApiProblem && read.error.status === 404;
  return (
    <AdminPage page="Chargeback" title="Chargeback">
      {none ? (
        <Attention tone="warning" what="There's no such chargeback" why="The address may be cut short." action={{ label: "All chargebacks", to: PAGE }} />
      ) : read.error ? (
        <LoadError what="The chargeback" error={read.error} onRetry={() => void read.refetch()} />
      ) : (
        <p className="mf-chargebacks-quiet" role="status">
          Loading the chargeback…
        </p>
      )}
    </AdminPage>
  );
}

/** The words as last saved, and which save that was. */
type Saved = { words: string; version: number };

function Opened({ id, found }: { id: string; found: DisputeOpened }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  // What the typing began from, not what was read since: a save follows that one.
  const [base, setBase] = useState<Saved>({ words: found.words, version: found.version });
  const [words, setWords] = useState(found.words);
  const [theirs, setTheirs] = useState<Saved | null>(null);
  const [busy, setBusy] = useState<"save" | "stage" | "reopen" | null>(null);
  const [wrong, setWrong] = useState("");
  const [asking, setAsking] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);
  const holding = useRef<HTMLParagraphElement>(null);
  // As they stand now, for a save that starts, or is answered, after this was drawn.
  const typed = useRef({ base, words });
  useLayoutEffect(() => {
    typed.current = { base, words };
  });
  const dirty = words !== base.words;
  // Nothing typed: a newer read is simply shown.
  if (!dirty && found.version > base.version) {
    setBase({ words: found.words, version: found.version });
    setWords(found.words);
  }
  const { tone, label } = standing(found);

  /** What an action answered is how it stands now: a read still on its way is older. Done
      once the page shows it, which TanStack tells it in a timer of its own. */
  async function keep(data: DisputeOpened) {
    await queryClient.cancelQueries({ queryKey: keyOf(id) });
    queryClient.setQueryData(keyOf(id), data);
    void queryClient.invalidateQueries({ queryKey: ["get", DISPUTES] });
    await new Promise((shown) => setTimeout(shown));
  }

  /** Someone saved these words meanwhile: theirs, to choose from, with nothing typed here lost. */
  async function changed() {
    const { data } = await api.GET(DISPUTE, { params: { path: { dispute_id: id } } }).catch(() => ({ data: undefined }));
    if (!data) return;
    await keep(data);
    if (data.words !== typed.current.words) setTheirs({ words: data.words, version: data.version });
    else setBase({ words: data.words, version: data.version });
  }

  /** The words saved, if there's anything to save: which save they're in now. */
  async function save(): Promise<number> {
    const { base, words } = typed.current;
    if (words === base.words) return base.version;
    const { data } = await api.PUT(WORDS, { params: { path: { dispute_id: id } }, body: { words, version: base.version } });
    if (!data) throw new Error("The site answered without the words.");
    await keep(data);
    const now = { words: data.words, version: data.version };
    typed.current = { ...typed.current, base: now };
    setBase(now);
    setTheirs(null);
    return data.version;
  }

  async function act(what: "save" | "stage" | "reopen", work: () => Promise<unknown>, done: string) {
    setBusy(what);
    setWrong("");
    try {
      await work();
      toast({ tone: "success", text: done });
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "chargebacks.changed") await changed();
      else setWrong(error instanceof Error ? failureWords(error) : "That didn't go through. Try again.");
    } finally {
      setBusy(null);
    }
  }

  async function stage() {
    const version = await save();
    const { data } = await api.POST(STAGE, { params: { path: { dispute_id: id } }, body: { version } });
    if (data) await keep(data);
  }

  async function reopen() {
    try {
      const { data } = await api.POST(REOPEN, { params: { path: { dispute_id: id } } });
      if (data) await keep(data);
    } finally {
      setAsking(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(asText(found.parts, words));
      toast({ tone: "success", text: "The proof is copied." });
    } catch {
      toast({ tone: "danger", text: "Your browser didn't copy it. Select the text and copy it." });
    }
  }

  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await save();
      return null;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "chargebacks.changed") await changed();
      return error instanceof Error ? failureWords(error) : "";
    }
  });

  const open = found.answerable;
  return (
    <AdminPage
      page={`Chargeback, ${found.money}`}
      crumb={found.money}
      title={`${found.money}${found.test ? " (test)" : ""}`}
      lead={<span className="mf-chargebacks-sold">{found.sold ?? "The site can't say what was bought."}</span>}
      actions={
        <>
          <LinkButton to={PAGE}>All chargebacks</LinkButton>
          <a className={buttonClass({})} href={found.stripe_url} target="_blank" rel="noreferrer">
            Open it in Stripe
          </a>
        </>
      }
    >
      <div className="mf-chargebacks-opened">
        <div className="mf-chargebacks-main">
          <Card title={found.says}>
            <div className="mf-chargebacks-stack">
              <p className="mf-chargebacks-state">
                <Pill tone={tone}>{label}</Pill>
              </p>
              {open && found.due_by ? (
                <p className="mf-chargebacks-strong">
                  The bank waits until {when(found.due_by)}. With no answer the buyer keeps the money.
                </p>
              ) : null}
              <p>{moneyWords(found)}</p>
              {open ? (
                <>
                  <p>{found.means}</p>
                  <div>
                    <h3 className="mf-chargebacks-sub">What usually answers it</h3>
                    <ul className="mf-chargebacks-list">
                      {found.answers.map((each) => (
                        <li key={each}>{each}</li>
                      ))}
                    </ul>
                  </div>
                </>
              ) : null}
            </div>
          </Card>
          {open
            ? found.gaps.map((gap) => (
                <Attention
                  key={gap}
                  tone="warning"
                  what={gap}
                  why="Stripe isn't told this: it's for you to know before you answer. If the buyer is right, you may be better off letting them have it."
                />
              ))
            : null}
          <Card
            title="The proof"
            description={open ? "What the site and Stripe know of this sale, word for word as it goes to Stripe." : "What the site and Stripe know of this sale."}
            actions={found.parts.length > 0 ? <Button onClick={() => void copy()}>Copy it all</Button> : undefined}
          >
            <div className="mf-chargebacks-stack">
              {found.failed.map((each) => (
                <Attention key={each} tone="warning" what={`${failedName(each)} couldn't be asked`} why="What it knows is missing here. Reload the page before you put this in Stripe." />
              ))}
              {found.parts.length === 0 ? <p className="mf-chargebacks-quiet">The site has nothing to show for this one.</p> : null}
              <dl className="mf-chargebacks-parts">
                {found.parts.map((each) => (
                  <div key={each.key}>
                    <dt>{each.label}</dt>
                    <dd>{each.text}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </Card>
          {open || base.words ? (
            <Card title="In your own words" description={open ? "They go ahead of what happened, for whoever reads it at the bank." : "What you wrote for the bank."}>
              {open ? (
                <div className="mf-chargebacks-stack">
                  {theirs ? (
                    <div className="mf-chargebacks-theirs" role="alert">
                      <p className="mf-chargebacks-strong">Someone saved other words since you opened this</p>
                      <p className="mf-chargebacks-written">{theirs.words || "They left it blank."}</p>
                      <div className="mf-chargebacks-actions">
                        <Button
                          onClick={() => {
                            setBase(theirs);
                            setWords(theirs.words);
                            setTheirs(null);
                            field.current?.focus();
                          }}
                        >
                          Use theirs
                        </Button>
                        <Button
                          onClick={() => {
                            setBase(theirs);
                            setTheirs(null);
                            field.current?.focus();
                          }}
                        >
                          Keep mine
                        </Button>
                      </div>
                    </div>
                  ) : null}
                  <Field label="Your side of it" hint="What you sold, what you told the buyer, and anything they wrote back. Keep to what you can show.">
                    <TextArea
                      ref={field}
                      rows={7}
                      maxLength={MAX_WORDS}
                      value={words}
                      onChange={(event) => {
                        setWords(event.target.value);
                      }}
                    />
                  </Field>
                  <div className="mf-chargebacks-actions">
                    <Button disabled={busy !== null || !dirty || theirs !== null} onClick={() => void act("save", save, "Your words are saved.")}>
                      {busy === "save" ? "Saving…" : "Save"}
                    </Button>
                  </div>
                </div>
              ) : (
                <p className="mf-chargebacks-written">{base.words}</p>
              )}
            </Card>
          ) : null}
        </div>
        <div className="mf-chargebacks-side">
          {open ? (
            <Card title="Send it">
              <div className="mf-chargebacks-stack">
                <p>The bank takes one answer, so nothing is sent from here. Put the proof in Stripe, read it there, and send it there.</p>
                {found.staged_at ? (
                  <p className="mf-chargebacks-strong" role="status">
                    {found.changed || dirty
                      ? "What's in Stripe is older than your words. Put it in again."
                      : `It's in Stripe since ${when(found.staged_at)}, and nobody has sent it yet.`}
                  </p>
                ) : null}
                {wrong ? (
                  <p role="alert" className="mf-chargebacks-wrong">
                    {wrong}
                  </p>
                ) : null}
                <div className="mf-chargebacks-actions">
                  <Button
                    variant={found.staged_at && !found.changed && !dirty ? "secondary" : "primary"}
                    disabled={busy !== null || theirs !== null}
                    onClick={() => void act("stage", stage, "It's in Stripe. Read it there, then send it.")}
                  >
                    {busy === "stage" ? "Putting it in…" : found.staged_at ? "Put it in Stripe again" : "Put this in Stripe"}
                  </Button>
                </div>
              </div>
            </Card>
          ) : null}
          <Card title="What they bought">
            <div className="mf-chargebacks-stack">
              <p ref={holding} tabIndex={-1} className="mf-chargebacks-state">
                <Pill tone={found.held ? "warning" : "success"}>{found.held ? "Closed to the buyer" : "Open to the buyer"}</Pill>
              </p>
              <p>
                {found.held
                  ? found.state === "lost"
                    ? "They have their money back, so their downloads and licenses stay closed and nothing ships."
                    : "While the bank has the money, their downloads and licenses are closed and nothing ships. It opens by itself if you win."
                  : found.let_go_at
                    ? `Someone opened it again ${when(found.let_go_at)}, whatever the bank says.`
                    : "Nothing is held back from them."}
              </p>
              {!open && wrong ? (
                <p role="alert" className="mf-chargebacks-wrong">
                  {wrong}
                </p>
              ) : null}
              {found.held || found.links.length > 0 ? (
                <div className="mf-chargebacks-actions">
                  {found.held ? (
                    <Button
                      disabled={busy !== null}
                      onClick={() => {
                        setAsking(true);
                      }}
                    >
                      Open it again
                    </Button>
                  ) : null}
                  {found.links.map((each) => (
                    <QuietLink key={each} to={each}>
                      See the sale
                    </QuietLink>
                  ))}
                </div>
              ) : null}
            </div>
          </Card>
        </div>
      </div>
      {asking ? (
        <Dialog
          title="Open it to the buyer again?"
          returnTo={holding}
          onClose={() => {
            setAsking(false);
          }}
        >
          <p className="mf-dialog-lead">
            They can download it and use its license again, and you can ship it, though the bank still has your money. Do this when you&rsquo;ve talked to them and
            it was a mistake. It stays open whatever the bank decides.
          </p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setAsking(false);
              }}
            >
              Keep it closed
            </Button>
            <Button variant="primary" disabled={busy !== null} onClick={() => void act("reopen", reopen, "It's open to the buyer again.")}>
              Open it again
            </Button>
          </div>
        </Dialog>
      ) : null}
      <UnsavedDialog guard={guard} what="Your words for the bank" several />
    </AdminPage>
  );
}
