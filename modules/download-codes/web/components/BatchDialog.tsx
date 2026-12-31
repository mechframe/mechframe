// Codes made, or changed after they're printed: what they're for, the files they give, how
// many people, how many downloads each, and a last day. The codes themselves never change.
import { useId, useRef, useState, type SubmitEvent } from "react";

import { ApiProblem, Button, DatePicker, Dialog, Field, Input, ItemPicker, Select, failureWords, isoOf, localOf, type ItemAsk } from "@/kernel";

import { BATCH, BATCHES, FILE, FILES, MOST_CODES, MOST_FILES, MOST_PEOPLE, MOST_USES, api, many, type BatchView } from "../api";

type Chosen = { id: string; title: string; line: string };
type Errors = Partial<Record<string, readonly string[]>>;

const KINDS = [{ type: FILE, label: "Files" }] as const;

async function find({ q, cursor }: ItemAsk) {
  const { data } = await api.GET(FILES, { params: { query: { ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without the list.");
  return data;
}

/** A whole number from 1 to `most`, or null. */
function number(typed: string, most: number): number | null {
  const found = /^\d{1,6}$/.test(typed.trim()) ? Number(typed) : 0;
  return found >= 1 && found <= most ? found : null;
}

export function BatchDialog({
  batch,
  onDone,
  onDelete,
  onStale,
  onClose,
}: {
  /** The ones to change; none, and they're new. */
  batch?: BatchView | undefined;
  onDone: (saved: BatchView | undefined) => void;
  onDelete: (batch: BatchView) => Promise<void>;
  /** Somebody else got there first: the list is to be read again. */
  onStale: () => void;
  onClose: () => void;
}) {
  const id = useId();
  const [name, setName] = useState(batch?.name ?? "");
  const [files, setFiles] = useState<readonly Chosen[]>(batch?.files ?? []);
  const [shared, setShared] = useState(batch?.shared ?? false);
  const [count, setCount] = useState(batch ? String(batch.count) : "");
  const [uses, setUses] = useState(String(batch?.uses ?? 5));
  const [ends, setEnds] = useState(localOf(batch?.ends_at).slice(0, 10));
  const [note, setNote] = useState(batch?.note ?? "");
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [whole, setWhole] = useState("");
  const adder = useRef<HTMLButtonElement>(null);

  const run = async (ask: () => Promise<void>) => {
    setBusy(true);
    setErrors({});
    setWhole("");
    try {
      await ask();
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "download-codes.changed") onStale();
      const fields = error instanceof ApiProblem ? error.errors : {};
      setErrors(fields);
      setWhole(["name", "files", "count", "uses", "ends_at", "note"].some((field) => fields[field]) ? "" : failureWords(error));
      setBusy(false);
    }
  };

  const most = shared ? MOST_PEOPLE : MOST_CODES;
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const people = number(count, most);
    const each = number(uses, MOST_USES);
    // How many different codes there are is settled once they're made.
    const counted = shared || batch === undefined;
    const wrong: Errors = {
      ...(name.trim() ? {} : { name: ["Say what they're for."] }),
      ...(files.length > 0 ? {} : { files: ["Add at least one file."] }),
      ...(people === null && counted ? { count: [`A number from 1 to ${most.toLocaleString("en-US")}.`] } : {}),
      ...(each === null ? { uses: [`A number from 1 to ${String(MOST_USES)}.`] } : {}),
    };
    if (Object.keys(wrong).length > 0 || each === null) {
      setErrors(wrong);
      return;
    }
    // Its last day is open until midnight, where whoever picked it is. Left alone, it's as it was.
    const held = batch?.ends_at ?? null;
    const ends_at = ends === localOf(held).slice(0, 10) ? held : isoOf(ends && `${ends}T23:59`);
    const fields = { name, note, files: files.map((file) => file.id), uses: each, ends_at };
    void run(async () => {
      if (batch === undefined) {
        const { data } = await api.POST(BATCHES, { body: { ...fields, shared, count: people ?? 1 } });
        onDone(data);
      } else {
        const { data } = await api.PUT(BATCH, { params: { path: { batch_id: batch.id } }, body: { ...fields, version: batch.version, count: shared ? people : null } });
        onDone(data);
      }
    });
  };
  const filesError = errors.files?.join(" ");

  return (
    <>
      <Dialog title={batch ? "Change these codes" : "Make codes"} onClose={onClose}>
        <form className="mf-codes-form" noValidate onSubmit={save}>
          <Field label="What they're for" hint="It's printed on the cards, and it's what people see. Such as Night Drive, the CD." error={errors.name}>
            <Input
              value={name}
              maxLength={120}
              required
              onChange={(event) => {
                setName(event.target.value);
              }}
            />
          </Field>
          <div role="group" aria-labelledby={`${id}-files`} aria-describedby={filesError ? `${id}-wrong` : undefined} className="mf-codes-group">
            <span id={`${id}-files`} className="mf-field-label">
              The files they give
            </span>
            {files.length > 0 ? (
              <ul className="mf-codes-chosen">
                {files.map((file) => (
                  <li key={file.id}>
                    <span className="mf-codes-words">
                      <span className="mf-codes-name">{file.title}</span>
                      {file.line ? <span className="mf-codes-quiet">{file.line}</span> : null}
                    </span>
                    <Button
                      size="small"
                      aria-label={`Take off ${file.title}`}
                      onClick={() => {
                        setFiles(files.filter((each) => each.id !== file.id));
                        adder.current?.focus();
                      }}
                    >
                      Take off
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mf-codes-quiet">Add them on Downloads first, then pick them here.</p>
            )}
            <div>
              <Button
                ref={adder}
                disabled={files.length >= MOST_FILES}
                onClick={() => {
                  setPicking(true);
                }}
              >
                Add a file
              </Button>
            </div>
            {filesError ? (
              <p id={`${id}-wrong`} role="alert" className="mf-field-error">
                {filesError}
              </p>
            ) : null}
          </div>
          {batch === undefined ? (
            <Field label="How they work" hint={shared ? "One code to read out, or print on every shirt. It works for as many people as you say." : "Each works for one person, so one posted online gives nothing much away."}>
              <Select
                value={shared ? "one" : "each"}
                onChange={(event) => {
                  setShared(event.target.value === "one");
                }}
              >
                <option value="each">A different code on each</option>
                <option value="one">One code for everyone</option>
              </Select>
            </Field>
          ) : null}
          {batch === undefined || shared ? (
            <Field
              label={shared ? "For how many people" : "How many codes"}
              hint={shared ? (batch ? `${many(batch.opened, "person has", "people have")} opened it.` : undefined) : "Up to 5,000 at once. You can always make more."}
              error={errors.count}
            >
              <Input
                value={count}
                inputMode="numeric"
                maxLength={6}
                required
                onChange={(event) => {
                  setCount(event.target.value);
                }}
              />
            </Field>
          ) : null}
          <Field label="Downloads each" hint={batch ? "How many times each person may download each file. It's for whoever opens one from now on." : "How many times each person may download each file."} error={errors.uses}>
            <Input
              value={uses}
              inputMode="numeric"
              maxLength={2}
              required
              onChange={(event) => {
                setUses(event.target.value);
              }}
            />
          </Field>
          <DatePicker plain label="Last day to open them, if there is one" hint="What somebody opened before it still downloads." value={ends} onChange={setEnds} error={errors.ends_at} />
          <Field label="A line for whoever opens one, if you like" hint="Such as: Thanks for coming out." error={errors.note}>
            <Input
              value={note}
              maxLength={300}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          </Field>
          {whole ? (
            <p className="mf-dialog-error" role="alert">
              {whole}
            </p>
          ) : null}
          <div className="mf-dialog-actions">
            {batch?.opened === 0 ? (
              <Button disabled={busy} onClick={() => void run(() => onDelete(batch))}>
                Delete them
              </Button>
            ) : null}
            <Button onClick={onClose}>Cancel</Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {batch ? "Save" : busy ? "Making them…" : "Make them"}
            </Button>
          </div>
        </form>
      </Dialog>
      {picking ? (
        <ItemPicker
          title="Add a file"
          kinds={KINDS}
          queryKey={["get", FILES]}
          find={find}
          verb="Add"
          none="No files yet. Add them on Downloads first."
          taken={(file) => files.some((each) => each.id === file.id)}
          full={files.length >= MOST_FILES ? `That's ${String(MOST_FILES)}, the most one code gives.` : null}
          onPick={({ id: file, title, line }) => {
            setFiles((now) => [...now, { id: file, title, line }]);
            setErrors({});
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </>
  );
}
