// Saying what's wrong with what was picked. The words are kept in this tab until they're saved
// or left, so a look at another page never loses them.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type SubmitEvent } from "react";

import { Button, Field, TextArea, failureWords, useToast } from "@/kernel";

import { LIST, MAX_WORDS, api, readAgain, thingWords } from "../api";
import type { Draft } from "../kept";

export function Writing({
  draft,
  path,
  onWords,
  onAround,
  onPointAgain,
  onDone,
}: {
  draft: Draft;
  /** The page that's open now, which may be another by now. */
  path: string;
  onWords: (words: string) => void;
  /** Takes what the picked thing sits in; none when there's nothing more to take. */
  onAround: (() => void) | null;
  onPointAgain: () => void;
  /** It's saved, or left. */
  onDone: () => void;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const box = useRef<HTMLTextAreaElement>(null);
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState("");

  useEffect(() => {
    box.current?.focus({ preventScroll: true });
  }, []);

  const save = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!draft.words.trim()) {
      setRefused("Say what's wrong first.");
      box.current?.focus();
      return;
    }
    setBusy(true);
    setRefused("");
    try {
      await api.POST(LIST, { body: draft });
      await readAgain(queryClient);
      toast({ tone: "success", text: "It's on the list." });
      onDone();
    } catch (error) {
      setRefused(failureWords(error));
      setBusy(false);
    }
  };
  return (
    <form className="mf-snag-stack" noValidate onSubmit={(event) => void save(event)}>
      <p className="mf-snag-picked">
        <span className="mf-snag-strong">{thingWords({ thing: draft.thing, says: draft.says ?? "" })}</span>
        {draft.path === path ? null : <span className="mf-snag-quiet">{`On ${draft.path}, not the page that's open`}</span>}
      </p>
      <div className="mf-snag-actions">
        {onAround ? (
          <Button size="small" onClick={onAround}>
            Take what&apos;s around it
          </Button>
        ) : null}
        <Button size="small" onClick={onPointAgain}>
          Point again
        </Button>
      </div>
      <Field label="What's wrong?" error={refused}>
        <TextArea
          ref={box}
          rows={4}
          value={draft.words}
          maxLength={MAX_WORDS}
          onChange={(event) => {
            onWords(event.target.value);
          }}
        />
      </Field>
      <div className="mf-snag-actions">
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </Button>
        <Button onClick={onDone} disabled={busy}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
