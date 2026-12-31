// One old address: added, from nothing or from one somebody asked for, or changed, or taken
// away. What can't be used is said at its field, in the server's words.
import { useRef, useState, type RefObject, type SubmitEvent } from "react";

import { ApiProblem, Button, Dialog, Field, Input, Switch } from "@/kernel";

import { LIST, ONE, api, example, saidOf, typed, type RedirectView } from "../api";

const NOTHING_SAID = { old: "", to: "", whole: "" };
/** Someone else got there first: the list this was opened from is out of date. */
const STALE = ["redirects.changed", "redirects.redirect_not_found"];

export function RedirectDialog({
  redirect,
  old: asked = "",
  returnTo,
  onDone,
  onStale,
  onClose,
}: {
  /** The one to change; none, and it's a new one. */
  redirect?: RedirectView | undefined;
  /** For a new one, the address somebody asked for, as it was counted. */
  old?: string | undefined;
  /** Where the focus goes when the row this was opened from has gone. */
  returnTo: RefObject<HTMLElement | null>;
  /** It's done, in words for a note. */
  onDone: (said: string) => Promise<void>;
  /** The list is to be read again, so it opens as it stands now. What's typed here stays. */
  onStale: () => void;
  onClose: () => void;
}) {
  const [old, setOld] = useState(typed(redirect?.old ?? asked));
  const [to, setTo] = useState(redirect?.to ?? "");
  const [under, setUnder] = useState(redirect?.under ?? false);
  const [rest, setRest] = useState(redirect?.rest ?? false);
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState(NOTHING_SAID);
  const first = useRef<HTMLInputElement>(null);
  const second = useRef<HTMLInputElement>(null);

  const run = async (ask: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setSaid(NOTHING_SAID);
    try {
      await ask();
      await onDone(done);
    } catch (error) {
      if (error instanceof ApiProblem && STALE.includes(error.code)) onStale();
      const why = saidOf(error);
      setSaid(why);
      setBusy(false);
      if (why.old) first.current?.focus();
      else if (why.to) second.current?.focus();
    }
  };
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = { old, to, under, rest: under && rest };
    if (redirect === undefined) void run(() => api.POST(LIST, { body }), "It's on. Old links to it land from now on.");
    else
      void run(
        () => api.PUT(ONE, { params: { path: { redirect_id: redirect.id } }, body: { ...body, version: redirect.version } }),
        "It's changed. A browser that has the old way keeps it for up to an hour.",
      );
  };
  const wrong = said.whole ? (
    <p className="mf-dialog-error" role="alert">
      {said.whole}
    </p>
  ) : null;

  if (redirect !== undefined && removing)
    return (
      <Dialog key="remove" title={<span className="mf-redirects-old">{`Take ${redirect.old} away?`}</span>} returnTo={returnTo} onClose={onClose}>
        <p className="mf-redirects-aside">Whoever follows an old link to it is told there&apos;s no such page.</p>
        {wrong}
        <div className="mf-dialog-actions">
          <Button
            onClick={() => {
              setRemoving(false);
              setSaid(NOTHING_SAID);
            }}
          >
            Keep it
          </Button>
          <Button
            variant="strong"
            disabled={busy}
            onClick={() => void run(() => api.DELETE(ONE, { params: { path: { redirect_id: redirect.id } } }), "It's off the list.")}
          >
            Take it away
          </Button>
        </div>
      </Dialog>
    );
  return (
    <Dialog key="edit" title={redirect === undefined ? "Add an old address" : "Change an old address"} returnTo={returnTo} onClose={onClose}>
      <form className="mf-redirects-form" noValidate onSubmit={save}>
        <Field label="Old address" hint="Paste the whole of it, or start with /. What comes after a ? makes no difference." error={said.old}>
          <Input
            ref={first}
            value={old}
            maxLength={4000}
            autoCapitalize="none"
            autoComplete="off"
            spellCheck={false}
            placeholder="/about-us"
            onChange={(event) => {
              setOld(event.target.value);
            }}
          />
        </Field>
        <Field label="Where it goes" hint="A page here, such as /about, or another site's whole address." error={said.to}>
          <Input
            ref={second}
            value={to}
            maxLength={4000}
            autoCapitalize="none"
            autoComplete="off"
            spellCheck={false}
            placeholder="/about"
            onChange={(event) => {
              setTo(event.target.value);
            }}
          />
        </Field>
        <Switch label="Everything under it too" hint="For a whole section that went, not one page." checked={under} onChange={setUnder} />
        {under ? <Switch label="Keep the rest of the address" hint={`For a section that moved whole: ${example(old, to)}`} checked={rest} onChange={setRest} /> : null}
        {wrong}
        <div className="mf-dialog-actions">
          {redirect === undefined ? null : (
            <Button
              onClick={() => {
                setRemoving(true);
                setSaid(NOTHING_SAID);
              }}
            >
              Take it away
            </Button>
          )}
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy}>
            {redirect === undefined ? "Add it" : "Save"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
