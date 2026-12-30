/**
 * An editor's versions (decision 0134; `dev plans/contracts/revisions.md` §2):
 * a **History** button for its bar, and the dialog behind it. The saves, newest
 * first, with who and when, and which one the site shows; choosing one says
 * what differs from now, field by field, the words that would come back
 * underlined and those that would go struck through. **Bring back this version**
 * saves it as a new version, so it can itself be undone.
 *
 *     <History type="blog.post" id={post.id} version={post.version}
 *              unsaved={dirty} onRestored={reread} />
 *
 * `version` is the one the editor holds: bringing back is refused, in the
 * module's own words, when someone saved meanwhile. `onRestored` reads the
 * thing again and answers once it has: the dialog stays until then, so nothing
 * is typed into fields that are about to change. The button is never disabled:
 * the focus comes back to it as the dialog closes, and a disabled one can't hold
 * it. What the person sees here is what they may edit: the server asks for the
 * permission the editor saves with.
 */
import "./history.css";

import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useMemo, useRef, useState, type RefObject } from "react";

import { ApiProblem, api, useApiQuery } from "../api/client";
import type { components } from "../api/schema";
import { said } from "../auth/words";
import { Attention } from "../ui/Attention";
import { Button, type ButtonLook } from "../ui/Button";
import { Dialog } from "../ui/Dialog";
import { Icon } from "../ui/Icon";
import { LoadError } from "../ui/LoadError";
import { Pill } from "../ui/Pill";
import { useToast } from "../ui/Toast";
import { when } from "../ui/words";
import { differences, type Piece } from "./diff";
import { without } from "./words";

/** A module's `<id>.changed` is worded for an editor that draws their values under it: here nothing would follow. */
const CHANGED = "Someone saved this since you opened it, so nothing was brought back. Reload the page to see how it reads now, then open History again.";

function refusal(error: unknown): string {
  if (!(error instanceof ApiProblem)) return "That didn't work. Try again.";
  return error.status === 409 && error.code.endsWith(".changed") ? CHANGED : said(error);
}

const VERSIONS = "/api/kernel/admin/revisions";
const VERSION = "/api/kernel/admin/revisions/{revision_id}";

type Version = components["schemas"]["Version"];
type Difference = components["schemas"]["Difference"];
export type VersionBack = components["schemas"]["VersionBack"];

export type HistoryProps = {
  /** The thing's content type, as its module's source names it: "blog.post". */
  type: string;
  id: string;
  /** The version the editor holds, as its own save sends it. */
  version: number;
  /** The editor has changes that aren't saved: the person is told they'd go. */
  unsaved?: boolean;
  /** Once a version is back: read the thing again. The dialog closes once it's done. */
  onRestored: (back: VersionBack) => void | Promise<void>;
  size?: ButtonLook["size"];
};

/** Who saved it. Null is what stood before versions were kept, or an account that's gone. */
const who = (version: { by: string | null }): string => version.by ?? "Someone";

const SPOKEN = { goes: "Would go:", comes: "Would come back:" } as const;

function Words({ piece }: { piece: Piece }) {
  if (piece.kind === "same") return <>{piece.text}</>;
  if (piece.kind === "skipped") {
    return (
      <span className="mf-versions-skipped">
        <span aria-hidden="true">…</span>
        <span className="mf-visually-hidden"> More that's the same. </span>
      </span>
    );
  }
  const Mark = piece.kind === "goes" ? "del" : "ins";
  // The spaces it begins and ends with stay outside the mark: a struck space reads as a dash.
  const words = piece.text.trim();
  const at = words === "" ? 0 : piece.text.indexOf(words);
  return (
    <>
      {piece.text.slice(0, at)}
      <span className="mf-visually-hidden"> {SPOKEN[piece.kind]} </span>
      {/* A blank line inside it stays outside too, or it draws a mark of its own with no words in it. */}
      {(words === "" ? [piece.text] : words.split(/(\n\s*\n)/)).map((part, place) =>
        place % 2 === 1 ? part : <Mark key={place} className={`mf-versions-${piece.kind}`}>{part}</Mark>,
      )}
      {words === "" ? "" : piece.text.slice(at + words.length)}
    </>
  );
}

function Change({ change }: { change: Difference }) {
  const id = useId();
  const pieces = useMemo(() => differences(change.now, change.then), [change.now, change.then]);
  return (
    <section className="mf-versions-change" aria-labelledby={id}>
      <h3 id={id} className="mf-versions-field">
        {change.label}
      </h3>
      <p className="mf-versions-words">
        {pieces.map((piece, at) => (
          <Words key={at} piece={piece} />
        ))}
      </p>
      {change.now === change.then ? (
        // Two pictures, say, whose files have one name: the words can't show it.
        <p className="mf-versions-quiet">It was a different one then, by the same name.</p>
      ) : change.then === "" ? (
        <p className="mf-versions-quiet">It was empty then.</p>
      ) : change.now === "" ? (
        <p className="mf-versions-quiet">It's empty now.</p>
      ) : null}
    </section>
  );
}

function List({ type, id, chosen, onChoose }: { type: string; id: string; chosen: string | null; onChoose: (version: Version) => void }) {
  const pages = useInfiniteQuery({
    queryKey: ["get", VERSIONS, { type, id }, "pages"],
    initialPageParam: null as string | null,
    // Read again each time it's opened: a save since then is a version.
    staleTime: 0,
    refetchOnMount: "always",
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(VERSIONS, { params: { query: { type, id, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  // Back from a version: the focus is on the one it was.
  const last = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    last.current?.focus();
  }, []);

  if (pages.error && !pages.data) return <LoadError what="The versions" error={pages.error} onRetry={() => void pages.refetch()} inline />;
  if (!pages.data) return <p className="mf-versions-quiet">Loading…</p>;
  const versions = pages.data.pages.flatMap((page) => page.items);
  const live = pages.data.pages[0]?.live ?? false;
  if (versions.length === 0) {
    return <p className="mf-versions-quiet">No versions yet. Each save from now on is kept here, to look at and bring back.</p>;
  }
  return (
    <>
      <ol className="mf-versions-list">
        {versions.map((version) => {
          const words = (
            <span className="mf-versions-row-words">
              <time className="mf-versions-when" dateTime={version.at}>
                {when(version.at)}
              </time>
              <span className="mf-versions-who">{who(version)}</span>
              {version.too_big ? <span className="mf-versions-who">Too big to keep, so it can't come back.</span> : null}
            </span>
          );
          const state = version.now ? <Pill tone={live ? "success" : "neutral"}>{live ? "This is live" : "How it is now"}</Pill> : null;
          return (
            <li key={version.id}>
              {version.now || version.too_big ? (
                <div className="mf-versions-row">
                  {words}
                  {state}
                </div>
              ) : (
                <button
                  type="button"
                  ref={version.id === chosen ? last : undefined}
                  className="mf-versions-row mf-versions-row--opens mf-pick"
                  onClick={() => {
                    onChoose(version);
                  }}
                >
                  {words}
                  <Icon name="chevron-right" />
                </button>
              )}
            </li>
          );
        })}
      </ol>
      {pages.isFetchNextPageError ? (
        <LoadError what="The older versions" error={pages.error} onRetry={() => void pages.fetchNextPage()} inline />
      ) : pages.error ? (
        <LoadError what="The versions" error={pages.error} onRetry={() => void pages.refetch()} inline />
      ) : pages.hasNextPage ? (
        <div>
          <Button size="small" disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
            {pages.isFetchingNextPage ? "Loading…" : "Show more"}
          </Button>
        </div>
      ) : null}
    </>
  );
}

type OneProps = {
  chosen: Version;
  unsaved: boolean;
  busy: boolean;
  refused: string | null;
  onBack: () => void;
  onBring: () => void;
};

function One({ chosen, unsaved, busy, refused, onBack, onBring }: OneProps) {
  const read = useApiQuery("get", VERSION, { params: { path: { revision_id: chosen.id } } }, { staleTime: 0, refetchOnMount: "always" });
  const shown = read.data;
  return (
    <>
      <div>
        <Button size="small" disabled={busy} onClick={onBack}>
          All versions
        </Button>
      </div>
      {read.error ? (
        <LoadError what="This version" error={read.error} onRetry={() => void read.refetch()} inline />
      ) : !shown ? (
        <p className="mf-versions-quiet">Loading…</p>
      ) : shown.changes.length === 0 ? (
        <p className="mf-dialog-lead">It reads the same as it does now, so there's nothing to bring back.</p>
      ) : (
        <>
          <p className="mf-dialog-lead">
            Saved by {who(shown)}. This is what would change. Words that come back are <ins className="mf-versions-comes">underlined</ins>, and words that go
            are <del className="mf-versions-goes">struck through</del>.
          </p>
          {shown.live ? (
            <Attention tone="info" what="This is live on your site" why="Bringing this version back changes what visitors see at once." />
          ) : null}
          {unsaved ? (
            <Attention tone="warning" what="You have changes that aren't saved" why="They go if you bring this version back. Save first, and they're kept as a version of their own." />
          ) : null}
          {shown.changes.map((change) => (
            <Change key={change.key} change={change} />
          ))}
          <div className="mf-versions-foot">
            {refused ? (
              <p className="mf-dialog-error" role="alert">
                {refused}
              </p>
            ) : null}
            <div className="mf-dialog-actions">
              <Button variant="primary" disabled={busy} onClick={onBring}>
                {busy ? "Bringing it back…" : "Bring back this version"}
              </Button>
            </div>
          </div>
        </>
      )}
    </>
  );
}

function Versions({ type, id, version, unsaved = false, onRestored, onClose, opener }: HistoryProps & { onClose: () => void; opener: RefObject<HTMLButtonElement | null> }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const heading = useRef<HTMLHeadingElement>(null);
  const [chosen, setChosen] = useState<Version | null>(null);
  // The one looked at last, so the list gives the focus back to it.
  const [seen, setSeen] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState<string | null>(null);

  // A version's own heading says which it is, and takes the focus.
  useEffect(() => {
    if (chosen) heading.current?.focus();
  }, [chosen]);

  const bring = async () => {
    if (!chosen) return;
    setBusy(true);
    setRefused(null);
    let back: VersionBack;
    try {
      const { data } = await api.POST("/api/kernel/admin/revisions/{revision_id}/restore", {
        params: { path: { revision_id: chosen.id } },
        body: { version },
      });
      if (!data) throw ApiProblem.unreachable();
      toast({ tone: "success", text: `The version from ${when(chosen.at)} is back.${without(data.left_out)}`, returnTo: opener });
      void queryClient.invalidateQueries({ queryKey: ["get", VERSIONS] });
      back = data;
    } catch (error) {
      setRefused(refusal(error));
      setBusy(false);
      return;
    }
    // The dialog is what keeps the editor still: typed now, words would go as its fields are replaced.
    try {
      await onRestored(back);
    } finally {
      onClose();
    }
  };

  return (
    <Dialog
      title={chosen ? `Version from ${when(chosen.at)}` : "History"}
      heading={heading}
      wide
      className="mf-versions"
      returnTo={opener}
      onClose={() => {
        if (!busy) onClose();
      }}
    >
      {chosen ? (
        <One
          chosen={chosen}
          unsaved={unsaved}
          busy={busy}
          refused={refused}
          onBack={() => {
            setRefused(null);
            setChosen(null);
          }}
          onBring={() => void bring()}
        />
      ) : (
        <>
          <p className="mf-dialog-lead">The last 50 versions are kept. Choose one to see what's different now.</p>
          <List
            type={type}
            id={id}
            chosen={seen}
            onChoose={(version) => {
              setSeen(version.id);
              setChosen(version);
            }}
          />
          <div className="mf-dialog-actions">
            <Button onClick={onClose}>Close</Button>
          </div>
        </>
      )}
    </Dialog>
  );
}

export function History(props: HistoryProps) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  return (
    <>
      <Button
        ref={opener}
        icon="history"
        size={props.size}
        aria-haspopup="dialog"
        onClick={() => {
          setOpen(true);
        }}
      >
        History
      </Button>
      {open ? (
        <Versions
          {...props}
          opener={opener}
          onClose={() => {
            setOpen(false);
          }}
        />
      ) : null}
    </>
  );
}
