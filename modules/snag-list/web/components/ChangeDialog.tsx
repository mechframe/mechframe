// One on the list: its words said better, or taken off for good.
import { useEffect, useRef, useState, type RefObject, type SubmitEvent } from "react";
import { flushSync } from "react-dom";

import { ApiProblem, Button, Dialog, Field, TextArea, failureWords } from "@/kernel";

import { MAX_WORDS, ONE, STATE_WORDS, api, change, read, screenWords, thingWords, type SnagView } from "../api";

export function ChangeDialog({
  snag,
  returnTo,
  onDone,
  onStale,
  onClose,
}: {
  snag: SnagView;
  /** Where the focus goes when its row has gone. */
  returnTo: RefObject<HTMLElement | null>;
  /** It's done, in words for a note: the list is to be read again. */
  onDone: (said: string) => Promise<void>;
  /** Someone else got there first: the list is to be read again. What's typed here stays. */
  onStale: () => void;
  onClose: () => void;
}) {
  const [words, setWords] = useState(snag.words);
  /** Someone else's, once a save has met it: the next save is over that one. */
  const [theirs, setTheirs] = useState<SnagView | null>(null);
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const here = useRef(true);
  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
    };
  }, []);

  const run = async (act: () => Promise<unknown>, said: string) => {
    setBusy(true);
    setRefused("");
    try {
      await act();
      await onDone(said);
      if (here.current) onClose(); // cancelled meanwhile, what's open now is another's
    } catch (error) {
      if (error instanceof ApiProblem) onStale();
      setRefused(await met(error));
      setBusy(false);
    }
  };
  /** What to say of a refusal. Changed by someone else, theirs is read, to be seen and saved over. */
  const met = async (error: unknown): Promise<string> => {
    if (!(error instanceof ApiProblem && error.code === "snag-list.changed")) return failureWords(error);
    try {
      setTheirs(await read(snag.id));
      return "Someone changed it since. Save again to put your words in place of theirs.";
    } catch (unread) {
      return failureWords(unread);
    }
  };
  /** The one dialog, on to its other question: the button pressed goes with the last one. */
  const ask = (gone: boolean) => {
    flushSync(() => {
      setRemoving(gone);
      setRefused("");
    });
    heading.current?.focus();
  };
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (words.trim()) void run(() => change(theirs ?? snag, { words }), "It's changed.");
    else {
      setRefused("Say what's wrong.");
      box.current?.focus();
    }
  };
  return (
    <Dialog title={removing ? "Take it off the list?" : "Change it"} heading={heading} returnTo={returnTo} onClose={onClose}>
      {removing ? (
        <>
          <p className="mf-snag-said">{snag.words}</p>
          <p className="mf-dialog-lead">It goes for good, for everyone. If it&apos;s fixed, mark it fixed instead.</p>
          {refused ? (
            <p className="mf-dialog-error" role="alert">
              {refused}
            </p>
          ) : null}
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                ask(false);
              }}
            >
              Keep it
            </Button>
            <Button variant="strong" disabled={busy} onClick={() => void run(() => api.DELETE(ONE, { params: { path: { snag_id: snag.id } } }), "It's off the list.")}>
              Take it off
            </Button>
          </div>
        </>
      ) : (
        <form className="mf-snag-stack" noValidate onSubmit={save}>
          <p className="mf-snag-said">{`${thingWords(snag)}, on ${snag.path}${snag.query}. Seen on ${screenWords(snag)}.`}</p>
          {theirs ? <p className="mf-snag-said">{`Now, under ${STATE_WORDS[theirs.state]}: “${theirs.words}”`}</p> : null}
          <Field label="What's wrong?" error={refused}>
            <TextArea
              ref={box}
              rows={4}
              value={words}
              maxLength={MAX_WORDS}
              onChange={(event) => {
                setWords(event.target.value);
              }}
            />
          </Field>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                ask(true);
              }}
            >
              Take it off the list
            </Button>
            <Button onClick={onClose}>Cancel</Button>
            <Button type="submit" variant="primary" disabled={busy}>
              Save
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
