// One error, all of it: what a visitor saw, the line of code, what led there, and every page
// and browser it happened in. And what becomes of it.
import { useEffect, useRef, useState, type RefObject } from "react";

import { Button, Dialog, Field, LoadError, Pill, TextArea, TimeAgo, useToast } from "@/kernel";

import { MOVES, ONE, SAW, STANDS, errorWords, moreWords, pageWords, plural, useApiQuery, whoseWords, type FaultOpened, type State } from "../api";
import { NOT_COPIED, copied } from "../copy";

/** The ones it happened on most; `others` is how many there are beside the first. */
function Times({ title, items, others, one, words = (which) => which }: { title: string; items: FaultOpened["pages"]; others: number; one: string; words?: (which: string) => string }) {
  const unnamed = others + 1 - items.length;
  return (
    <section className="mf-error-desk-part">
      <h3 className="mf-error-desk-heading">{title}</h3>
      <ul className="mf-error-desk-list">
        {items.map(({ which, times }) => (
          <li key={which} className="mf-error-desk-times">
            <span>{words(which)}</span>
            <span className="mf-error-desk-quiet">{plural(times, "time")}</span>
          </li>
        ))}
      </ul>
      {unnamed > 0 ? <p className="mf-error-desk-quiet">{moreWords(unnamed, one)}</p> : null}
    </section>
  );
}

/** Where it is in the code, and what led there. */
function Place({ error }: { error: FaultOpened }) {
  const { file, line, column, code, mapped, frames } = error;
  if (!file) return null;
  const at = (each: { file: string; line: number | null; column: number | null }) => `${each.file}:${String(each.line)}:${String(each.column)}`;
  return (
    <section className="mf-error-desk-part">
      <h3 className="mf-error-desk-heading">Where it is</h3>
      <p className="mf-error-desk-code">{at({ file, line, column })}</p>
      {code ? <p className="mf-error-desk-line mf-error-desk-code">{code}</p> : null}
      <p className="mf-error-desk-quiet">
        {mapped
          ? whoseWords(error)
          : "That's in the built files, which say little. Add sourcemap: \"hidden\" to build in the site's web/vite.config.ts: from the next update on, this names the file, the line and its words."}
      </p>
      {frames.length > 1 ? (
        <details className="mf-error-desk-led">
          <summary>What led there</summary>
          <ol className="mf-error-desk-list">
            {frames.map((frame, index) => (
              <li key={index} className={frame.own ? "mf-error-desk-code" : "mf-error-desk-code mf-error-desk-quiet"}>
                {at(frame)}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
    </section>
  );
}

function Whole({ error }: { error: FaultOpened }) {
  const { says } = SAW[error.saw];
  const stands = STANDS[error.state];
  return (
    <>
      <div className="mf-error-desk-part">
        <p className="mf-error-desk-strong">{errorWords(error)}</p>
        <div>
          <Pill tone={stands.tone}>{stands.label}</Pill>
        </div>
        <p>
          {`What visitors saw: ${says.charAt(0).toLowerCase()}${says.slice(1)}`}
          {error.part ? ` It was ${error.part}.` : null}
        </p>
        <p className="mf-error-desk-quiet">
          {`${plural(error.times, "time")}, the first `}
          <TimeAgo at={error.first_at} />
          {", the last "}
          <TimeAgo at={error.last_at} />
          {`, in the build ${error.build}.`}
          {error.back_at ? (
            <>
              {" It was marked fixed, and came back "}
              <TimeAgo at={error.back_at} />.
            </>
          ) : null}
        </p>
      </div>
      <Place error={error} />
      <div className="mf-error-desk-two">
        <Times title="Pages" items={error.pages} others={error.more_pages} one="page" words={pageWords} />
        <Times title="Browsers" items={error.browsers} others={error.more_browsers} one="browser" />
      </div>
    </>
  );
}

export function ErrorDialog({
  id,
  returnTo,
  busy,
  onMove,
  onClose,
}: {
  id: string;
  /** Where the focus goes when its row has gone. */
  returnTo: RefObject<HTMLElement | null>;
  busy: boolean;
  onMove: (to: State, said: string) => void;
  onClose: () => void;
}) {
  const toast = useToast();
  const box = useRef<HTMLTextAreaElement>(null);
  /** How often the browser wouldn't copy it: its words are in the box from the first on. */
  const [byHand, setByHand] = useState(0);
  const read = useApiQuery("get", ONE, { params: { path: { error_id: id } } }, { gcTime: 0 });
  const found = read.data;
  useEffect(() => {
    if (byHand === 0) return;
    box.current?.focus();
    box.current?.select();
  }, [byHand]);

  const copy = async (text: string) => {
    if (await copied(text)) {
      toast({ tone: "success", text: "It's copied." });
      return;
    }
    setByHand((before) => before + 1);
    toast({ tone: "danger", text: NOT_COPIED });
  };
  return (
    <Dialog title="An error in a visitor's browser" wide returnTo={returnTo} onClose={onClose}>
      {read.error && !found ? (
        <LoadError inline what="The error" error={read.error} onRetry={() => void read.refetch()} />
      ) : !found ? (
        <p className="mf-error-desk-quiet">Loading…</p>
      ) : (
        <div className="mf-error-desk-stack">
          <Whole error={found} />
          {byHand > 0 ? (
            <Field label="As text">
              <TextArea ref={box} className="mf-error-desk-text" readOnly rows={10} value={found.text} />
            </Field>
          ) : null}
        </div>
      )}
      <div className="mf-dialog-actions">
        <Button onClick={onClose}>Close</Button>
        {found ? (
          <>
            <Button onClick={() => void copy(found.text)}>Copy as text</Button>
            {[...MOVES[found.state]].reverse().map(({ to, press, said }) => (
              <Button
                key={to}
                variant={to === "ignored" ? "secondary" : "primary"}
                disabled={busy}
                onClick={() => {
                  onMove(to, said);
                }}
              >
                {press}
              </Button>
            ))}
          </>
        ) : null}
      </div>
    </Dialog>
  );
}
