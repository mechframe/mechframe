// One code, for whoever wrote that theirs doesn't work: what it's for, when it was opened,
// what's left, and more downloads with a press.
import { useState, type SubmitEvent } from "react";

import { Button, Card, Field, Input, failureWords, useToast } from "@/kernel";
import { usesLeft } from "@/modules/downloads/public";

import { FIND, MORE, api, day, many, type FoundCode } from "../api";

/** What became of it, in a line. */
export function becameOf(found: FoundCode): string {
  const stopped = { stopped: " These codes are stopped, so nobody new can open one.", ended: " Its last day has gone by, so nobody new can open one.", used: "", on: "" }[found.state];
  if (found.shared) return `One code for everyone: ${many(found.opened, "person has", "people have")} opened it, of ${found.count.toLocaleString("en-US")}.${stopped}`;
  if (found.opened_at) return `Opened ${day(found.opened_at)}. It opens again for whoever has it, with what's left.`;
  return `Nobody has opened it yet.${stopped || " It works."}`;
}

export function LookUp() {
  const toast = useToast();
  const [typed, setTyped] = useState("");
  const [found, setFound] = useState<FoundCode | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const look = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setFound(null);
    try {
      const { data } = await api.POST(FIND, { body: { code: typed } });
      setFound(data ?? null);
    } catch (caught) {
      setError(failureWords(caught));
    } finally {
      setBusy(false);
    }
  };
  const more = async (code: string) => {
    setBusy(true);
    try {
      const { data } = await api.POST(MORE, { body: { code } });
      if (data) setFound(data);
      toast({ tone: "success", text: "They can download it again." });
    } catch (caught) {
      toast({ tone: "danger", text: failureWords(caught) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Look up a code" description="For when somebody writes that theirs doesn't work.">
      <form className="mf-codes-look" noValidate onSubmit={(event) => void look(event)}>
        <Field label="The code" error={error || undefined}>
          <Input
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
        <Button type="submit" disabled={busy || typed.trim() === ""}>
          Look it up
        </Button>
      </form>
      <div role="status">
        {found ? (
          <div className="mf-codes-found">
            <p>
              <span className="mf-codes-name">{found.name}.</span> {becameOf(found)}
            </p>
            {found.files.length > 0 ? (
              <>
                <ul>
                  {found.files.map((file) => (
                    <li key={file.file_id}>
                      {file.title}: {file.revoked ? "taken back" : usesLeft(file).toLowerCase()}
                    </li>
                  ))}
                </ul>
                <div>
                  <Button size="small" disabled={busy} onClick={() => void more(found.code)}>
                    Allow more downloads
                  </Button>
                </div>
              </>
            ) : null}
          </div>
        ) : null}
      </div>
    </Card>
  );
}
