// A pasted list of old addresses: read first and shown back, and saved after. The lines that
// can't be used stay in the box, to be put right there.
import { useRef, useState, type SubmitEvent } from "react";

import { Button, Dialog, Field, TextArea, failureWords } from "@/kernel";

import { PASTED, api, leftOver, plural, type PastedList } from "../api";

const HOW = "One a line: the old address, a comma, then where it goes. Two columns copied from a spreadsheet work too.";

function Read({ found }: { found: PastedList }) {
  const bad = found.lines.filter((line) => line.problem !== null);
  const good = found.lines.filter((line) => line.problem === null);
  return (
    <>
      {bad.length > 0 ? (
        <section aria-labelledby="redirects-bad" className="mf-redirects-read">
          <h3 id="redirects-bad" className="mf-redirects-heading">
            {`${plural(bad.length, "line")} can't be used`}
          </h3>
          <ul className="mf-redirects-lines" aria-labelledby="redirects-bad" tabIndex={0}>
            {bad.map((line) => (
              <li key={line.number}>
                <span>{`Line ${String(line.number)}: ${line.old}`}</span>
                <span className="mf-redirects-aside">{line.problem}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {good.length > 0 ? (
        <section aria-labelledby="redirects-good" className="mf-redirects-read">
          <h3 id="redirects-good" className="mf-redirects-heading">
            {`${plural(good.length, "old address", "old addresses")} to add`}
          </h3>
          <ul className="mf-redirects-lines" aria-labelledby="redirects-good" tabIndex={0}>
            {good.map((line) => (
              <li key={line.number}>
                <span>{line.old}</span>
                <span className="mf-redirects-aside">{`Goes to ${line.to}`}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}

export function ListDialog({ onAdded, onClose }: { onAdded: (said: string, all: boolean) => void; onClose: () => void }) {
  const [text, setText] = useState("");
  const [found, setFound] = useState<PastedList | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [left, setLeft] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);

  const ask = async (save: boolean) => {
    setBusy(true);
    setProblem("");
    try {
      const { data } = await api.POST(PASTED, { body: { text, save } });
      if (!data) return;
      if (save) {
        const rest = leftOver(text, data.lines);
        onAdded(`${plural(data.saved, "old address", "old addresses")} added.`, rest === "");
        setText(rest);
        setLeft(true);
        setFound(null);
      } else setFound(data);
      // The button that was pressed is gone: whoever hears the page starts at its top again.
      heading.current?.focus();
    } catch (error) {
      setProblem(failureWords(error));
    } finally {
      setBusy(false);
    }
  };
  const read = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    void ask(false);
  };
  const wrong = problem ? (
    <p className="mf-dialog-error" role="alert">
      {problem}
    </p>
  ) : null;

  return (
    <Dialog wide title={found ? "Look it over" : "Add a list"} heading={heading} onClose={onClose}>
      {found ? (
        <div className="mf-redirects-form">
          <Read found={found} />
          {wrong}
          <div className="mf-dialog-actions">
            <Button
              disabled={busy}
              onClick={() => {
                setFound(null);
                setProblem("");
                heading.current?.focus();
              }}
            >
              Change the list
            </Button>
            <Button variant="primary" disabled={busy || found.good === 0} onClick={() => void ask(true)}>
              {found.good === 0 ? "Nothing to add" : found.good === 1 ? "Add it" : `Add all ${String(found.good)}`}
            </Button>
          </div>
        </div>
      ) : (
        <form className="mf-redirects-form" onSubmit={read}>
          <Field label={left ? "The lines that weren't added" : "The list"} hint={HOW}>
            <TextArea
              className="mf-redirects-box"
              value={text}
              disabled={busy} // what's read is what's saved
              rows={10}
              maxLength={500_000}
              autoCapitalize="none"
              spellCheck={false}
              placeholder={"/about-us, /about\n/news, /blog"}
              onChange={(event) => {
                setText(event.target.value);
              }}
            />
          </Field>
          <p className="mf-redirects-aside">Nothing is saved until you&apos;ve seen how it reads.</p>
          {wrong}
          <div className="mf-dialog-actions">
            <Button onClick={onClose}>{left ? "Done" : "Cancel"}</Button>
            <Button type="submit" variant="primary" disabled={busy || text.trim() === ""}>
              Read it
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
