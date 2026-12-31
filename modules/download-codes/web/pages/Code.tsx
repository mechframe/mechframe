// Where a code is typed, /code (`dev plans/contracts/download-codes.md` §2), and what it
// opens. A QR code's link holds the code after its `#`, so it's in the box already and one
// press opens it: a camera's preview of the address spends nobody's code. The site's frame
// draws the `<main>` it sits in.
import { useEffect, useRef, useState, type SubmitEvent } from "react";
import { Link, useLocation } from "react-router";

import { ApiProblem, Button, Card, Field, Input, Seo, failureWords, signInFor, useSession, useSite } from "@/kernel";
import { kindAndSize, usesLeft } from "@/modules/downloads/public";

import { PATH, type OpenedFile } from "../api";
import { lastOpened, useCode } from "../reads";
import "../download-codes.css";

const TITLE = "Use your download code";
const LINE = "Type the code on your card, and download what comes with it. You don't need an account.";

/** Why a file didn't download, for whoever has the card. */
function refusal(error: unknown): string {
  if (error instanceof ApiProblem) {
    if (error.code === "downloads.used_up") return "You've used all your downloads of this one. Ask whoever gave you the code for more.";
    if (error.code === "downloads.revoked") return "This one was taken back, so it doesn't download any more.";
    if (error.status === 429) return "That's a lot of tries. Wait a few minutes, then try again.";
  }
  return failureWords(error);
}

function FileLine({ file, onDownload }: { file: OpenedFile; onDownload: (id: string) => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const spent = file.revoked || file.uses_left <= 0;
  const press = async () => {
    setBusy(true);
    setProblem("");
    try {
      await onDownload(file.file_id);
    } catch (error) {
      setProblem(refusal(error));
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="mf-codes-file">
      <span className="mf-codes-words">
        <span className="mf-codes-name">{file.title}</span>
        <span className="mf-codes-quiet">{kindAndSize(file)}</span>
        <span className="mf-codes-quiet">{file.revoked ? "Taken back, so it doesn't download any more" : usesLeft(file)}</span>
      </span>
      {spent ? null : (
        <Button variant="primary" aria-label={`Download ${file.title}`} disabled={busy} onClick={() => void press()}>
          Download
        </Button>
      )}
      {problem ? (
        <p role="alert" className="mf-codes-problem">
          {problem}
        </p>
      ) : null}
    </li>
  );
}

export default function Code() {
  const site = useSite();
  const session = useSession();
  const { hash } = useLocation();
  const { opened, opening, error, open, download, close } = useCode();
  const [typed, setTyped] = useState(() => hash.slice(1, 61) || lastOpened());
  const box = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  // Open in this tab before a reload, or before they went to sign in: open it again.
  const again = useRef(typed !== "" && typed.toUpperCase() === lastOpened());
  useEffect(() => {
    if (!again.current) return;
    again.current = false;
    void open(typed);
  }, [open, typed]);

  const submit = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    // What it opened takes the box's place, so the focus goes to its name.
    if (await open(typed)) setTimeout(() => heading.current?.focus(), 0);
    else box.current?.focus();
  };

  return (
    <div className="mf-codes">
      <Seo title={site ? `${TITLE} · ${site.name}` : TITLE} description={LINE} noindex />
      {opened ? (
        <>
          <div className="mf-codes-top">
            <h1 ref={heading} tabIndex={-1}>
              {opened.name}
            </h1>
            {opened.note ? <p>{opened.note}</p> : null}
          </div>
          <Card>
            <ul className="mf-codes-files" aria-label="What your code opens">
              {opened.files.map((file) => (
                <FileLine key={file.file_id} file={file} onDownload={download} />
              ))}
            </ul>
          </Card>
          <p className="mf-codes-quiet">
            {opened.in_account ? (
              "They're in your account's Downloads too."
            ) : (
              <>
                Come back with the same code, <span className="mf-codes-whole">{opened.code}</span>, any time.
                {session.status !== "signed-out" ? null : (
                  <>
                    {" "}
                    Or <Link to={signInFor(PATH)}>sign in</Link> to keep them in your account.
                  </>
                )}
              </>
            )}
          </p>
          <div>
            <Button
              onClick={() => {
                close();
                setTyped("");
                setTimeout(() => box.current?.focus(), 0);
              }}
            >
              Use another code
            </Button>
          </div>
        </>
      ) : (
        <>
          <div className="mf-codes-top">
            <h1>{TITLE}</h1>
            <p>{LINE}</p>
          </div>
          <form className="mf-codes-form" noValidate onSubmit={(event) => void submit(event)}>
            <Field label="Your code" hint="Twelve letters and numbers, like K7TM-2XWP-9BHQ." error={error ? refusal(error) : undefined}>
              <Input
                ref={box}
                className="mf-codes-box"
                value={typed}
                maxLength={60}
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                onChange={(event) => {
                  setTyped(event.target.value);
                }}
              />
            </Field>
            <Button type="submit" variant="primary" disabled={opening || typed.trim() === ""}>
              {opening ? "Opening…" : "Open it"}
            </Button>
          </form>
        </>
      )}
    </div>
  );
}
