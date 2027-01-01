// A site's name, the pages that are opened on it, and whether it's watched at all. Or off the
// list for good, which asks once more.
import { useRef, useState, type SubmitEvent } from "react";
import { flushSync } from "react-dom";

import { ApiProblem, Button, Dialog, Field, Input, Switch, TextArea, failureWords } from "@/kernel";

import { SITE, api, plainPath, type SiteOpened } from "../api";

type Props = {
  site: SiteOpened;
  onSaved: (site: SiteOpened) => void;
  onGone: () => void;
  /** Somebody else got there first: the page reads it again. What's typed here stays. */
  onStale: () => void;
  onClose: () => void;
};

export function ChangeDialog({ site, onSaved, onGone, onStale, onClose }: Props) {
  // As it stood when this opened: the page behind it reads on, and a save over somebody
  // else's change is refused.
  const [version] = useState(site.version);
  const [name, setName] = useState(site.name);
  const [pages, setPages] = useState(() => site.paths.map(plainPath).join("\n"));
  const [on, setOn] = useState(site.on);
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const said = (field: "name" | "paths"): string | undefined => {
    if (!(error instanceof ApiProblem)) return undefined;
    // A page's own fault is under its place in the list: `body.paths.3`.
    const found = Object.entries(error.errors).filter(([key]) => key === `body.${field}` || key.startsWith(`body.${field}.`));
    return found.flatMap(([, words]) => words).join(" ") || undefined;
  };
  const params = { path: { site_id: site.id } };

  const run = async (act: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await act();
    } catch (caught) {
      if (caught instanceof ApiProblem && [404, 409].includes(caught.status)) onStale();
      setError(caught);
      setBusy(false);
    }
  };
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    void run(async () => {
      const paths = pages.split("\n").filter((line) => line.trim());
      const { data } = await api.PUT(SITE, { params, body: { name, paths, on, version } });
      if (data) onSaved(data);
    });
  };
  const remove = () =>
    run(async () => {
      await api.DELETE(SITE, { params });
      onGone();
    });
  /** The one dialog, on to its other question: the button pressed goes with the last one. */
  const ask = (gone: boolean) => {
    flushSync(() => {
      setRemoving(gone);
      setError(null);
    });
    heading.current?.focus();
  };
  const refused =
    error && !said("name") && !said("paths") ? (
      <p className="mf-dialog-error" role="alert">
        {failureWords(error)}
      </p>
    ) : null;

  return (
    <Dialog title={removing ? "Take it off the list?" : "Change what's watched"} heading={heading} onClose={onClose}>
      {removing ? (
        <>
          <p className="mf-site-watch-strong">{site.name}</p>
          <p className="mf-dialog-lead">Nobody is told when it breaks, and what&rsquo;s known of it here goes for good. To stop for a while, switch it off instead. Nothing changes on the site itself.</p>
          {refused}
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                ask(false);
              }}
            >
              Keep it
            </Button>
            <Button variant="strong" disabled={busy} onClick={() => void remove()}>
              Take it off
            </Button>
          </div>
        </>
      ) : (
        <form className="mf-site-watch-stack" noValidate onSubmit={save}>
          <Field label="Its name" hint="What the emails call it." error={said("name")}>
            <Input
              value={name}
              maxLength={80}
              onChange={(event) => {
                setName(event.target.value);
              }}
            />
          </Field>
          <Field label="The pages to open" hint={`One a line, like /shop. The home page is always opened, and up to ${String(site.most_paths)} more.`} error={said("paths")}>
            <TextArea
              rows={6}
              value={pages}
              spellCheck={false}
              autoCapitalize="none"
              onChange={(event) => {
                setPages(event.target.value);
              }}
            />
          </Field>
          <Switch label="Watch it" hint="Switch it off while you're working on the site, and nobody is emailed about it." checked={on} onChange={setOn} />
          {refused}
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
