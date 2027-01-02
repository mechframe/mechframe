// Backups, /admin/backups (`dev plans/contracts/backups.md` §2): one card on top that
// says how the copies are doing, in one of four states (Working, Failing, Not tested
// yet, Not set up with its steps), the copies, and what to know before one is needed.
// Back up now and Test the newest copy, for whoever may. There's no way to download
// or restore a copy here, and there won't be: either would hand the whole database to
// a stolen staff session. While a copy is made or tested the page keeps itself fresh.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { AdminPage, Attention, Button, Card, LoadError, Pill, Table, TimeAgo, failureWords, useSession, useToast, when, type Column, type Tone } from "@/kernel";

import { COPIES, MANAGE, STATUS, api, copyFiles, filesWords, keptWords, size, useApiQuery, went, type Copy, type Status } from "../api";
import "../backups.css";

/** How often the page asks again while a copy is made or tested, or its files are still going up. */
const FRESH_MS = 5_000;

const STATES: Record<Status["state"], { tone: Tone; label: string }> = {
  working: { tone: "success", label: "Working" },
  failing: { tone: "danger", label: "Failing" },
  not_tested: { tone: "warning", label: "Not tested yet" },
  not_set_up: { tone: "neutral", label: "Not set up" },
};

/** Something is still going on, so what the page says is about to change. */
function goingOn(status: Status | undefined): boolean {
  if (!status || status.state === "not_set_up") return false;
  const copy = status.last_copy;
  return status.copying || status.testing || (copy !== null && copy.files_at === null && copy.files_reason === null);
}

function Notices({ status }: { status: Status }) {
  return (
    <>
      {status.state === "failing" ? (
        <Attention
          tone="danger"
          what={status.since ? `Backups haven't worked since ${when(status.since)}` : "Backups aren't working"}
          why={status.why ?? "No copy has worked for a day and a half."}
        />
      ) : null}
      {status.state === "not_tested" && status.why && !status.testing ? (
        <Attention tone="warning" what="The last test couldn't be run" why={status.why} />
      ) : null}
      {status.state !== "not_set_up" && status.same_address ? (
        <Attention
          tone="warning"
          what="The copies are kept in the same place as the site's files"
          why="They share one storage account, so losing it takes the files and their copies together. Use a store with another company."
        />
      ) : null}
    </>
  );
}

/** The one sentence that says it all. */
function sentence(status: Status): string {
  if (status.state === "working") return "The site is copied every night, and the newest test brought a copy back whole.";
  if (status.state === "failing") return "The copies already made are still in the second store. What's written since the last one is in no copy.";
  if (status.last_copy === null) return "No copy has been made yet. The first is made tonight, or now with Back up now.";
  return "There's a copy, and nothing has yet shown that it can be put back. A test restores it and counts every table.";
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="mf-backups-fact">
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function lastTest(copy: Copy | null): ReactNode {
  if (copy === null || copy.tested_at === null) return "None yet";
  return (
    <>
      {copy.test_state === "passed" ? "Passed" : "Failed"} <TimeAgo at={copy.tested_at} />
    </>
  );
}

function State({ status }: { status: Status }) {
  const { tone, label } = STATES[status.state];
  const copy = status.last_copy;
  const now = status.copying
    ? "A copy is being made now."
    : status.testing
      ? "A copy is being tested now: it's restored into a database of its own, counted, and that database is dropped."
      : "";
  return (
    <Card title="How it's going" actions={<Pill tone={tone}>{label}</Pill>}>
      <p className="mf-backups-words">{sentence(status)}</p>
      <dl className="mf-backups-facts">
        <Fact name="Last copy">
          {copy === null ? (
            "None yet"
          ) : (
            <>
              <TimeAgo at={copy.finished_at ?? copy.started_at} />
              {copy.bytes === null ? null : `, ${size(copy.bytes)}`}
            </>
          )}
        </Fact>
        <Fact name="Last test">{lastTest(status.last_test)}</Fact>
        <Fact name="Files copied">{filesWords(status.files, status.files_bytes)}</Fact>
        <Fact name="Next copy">{when(status.next_at)}</Fact>
      </dl>
      <p role="status" className="mf-backups-now">
        {now}
      </p>
    </Card>
  );
}

/** The steps before the first copy, the variables still missing by name. */
function SetUp({ status }: { status: Status }) {
  const { tone, label } = STATES.not_set_up;
  if (status.test_copy) {
    return (
      <Card title="No backups on a test copy" actions={<Pill tone={tone}>Off here</Pill>}>
        <p className="mf-backups-words">This is a test copy of the site, so it makes no backups. The live site goes on making its own.</p>
      </Card>
    );
  }
  return (
    <Card
      title="Set up backups"
      description="Nothing is copied yet, so what the host loses is gone. Four steps, and it can be put back."
      actions={<Pill tone={tone}>{label}</Pill>}
    >
      <ol className="mf-backups-steps">
        <li>
          <strong>Open an account with another storage company</strong> than the one that keeps the site's files. Any store that speaks S3 works,
          such as Backblaze B2. Make a private bucket in it, used for nothing else.
        </li>
        <li>
          <strong>Make a key for that bucket alone,</strong> able to read, write, list and delete.
        </li>
        <li>
          <strong>Make the key the copies are sealed with:</strong> run <code>python -m backups key</code> where the site's code is, and keep what it
          prints in a password manager too. No copy opens without it.
        </li>
        <li>
          <strong>Set the variables on the host,</strong> then deploy.
          {status.missing.length > 0 ? (
            <>
              {" "}
              Still to set:
              <ul className="mf-backups-names">
                {status.missing.map((name) => (
                  <li key={name}>
                    <code>{name}</code>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </li>
      </ol>
      {status.problems.length > 0 ? (
        <Attention
          tone="danger"
          what={status.problems.length === 1 ? "One variable isn't right" : `${String(status.problems.length)} variables aren't right`}
          why={status.problems.join(" ")}
        />
      ) : null}
    </Card>
  );
}

const COLUMNS: readonly Column<Copy>[] = [
  { key: "made", header: "Copy", cell: (copy) => <span className="mf-backups-whole">{when(copy.started_at)}</span> },
  {
    key: "went",
    header: "How it went",
    cell: (copy) => {
      const { tone, label, why } = went(copy);
      return (
        <span className="mf-backups-went">
          <Pill tone={tone}>{label}</Pill>
          {why ? <span className="mf-backups-why">{why}</span> : null}
        </span>
      );
    },
  },
  { key: "size", header: "Size", cell: (copy) => (copy.bytes === null ? null : <Said name="Size"><span className="mf-backups-whole">{size(copy.bytes)}</span></Said>) },
  { key: "files", header: "Files", cell: (copy) => (copyFiles(copy) ? <Said name="Files">{copyFiles(copy)}</Said> : null) },
  { key: "kept", header: "Kept as", cell: (copy) => (keptWords(copy) ? <Said name="Kept as">{keptWords(copy)}</Said> : null) },
];

/** A cell's words, with its column's name before them on a phone, where the heads aren't drawn. */
function Said({ name, children }: { name: string; children: ReactNode }) {
  return (
    <span className="mf-backups-said">
      <span className="mf-backups-said-name" aria-hidden="true">
        {name}
      </span>
      {children}
    </span>
  );
}

function Copies({ status }: { status: Status }) {
  // What the list says changes when the state above does, so that's when it's read again. The
  // newest copy counts whole: a test can be over before the page has seen it running.
  const { copying, testing, since, last_copy } = status;
  const pages = useInfiniteQuery({
    queryKey: ["get", COPIES, { copying, testing, since, last_copy }],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(COPIES, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw new Error("The site answered without the copies.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
    placeholderData: (before) => before,
  });
  const rows = pages.data?.pages.flatMap((page) => page.items) ?? [];
  if (pages.error && !pages.data) return <LoadError what="The copies" error={pages.error} onRetry={() => void pages.refetch()} />;
  // Before it's set up there's nothing to list, unless it was once.
  if (status.state === "not_set_up" && rows.length === 0) return null;
  return (
    <section aria-labelledby="backups-copies" className="mf-backups-list">
      <h2 id="backups-copies" className="mf-backups-heading">
        The copies
      </h2>
      <Card flush>
        <Table
          caption="The copies, newest first"
          captionHidden
          columns={COLUMNS}
          rows={rows}
          rowKey={(each) => each.id}
          rowHeader="made"
          stacks
          empty={<p className="mf-backups-empty">{pages.isPending ? "Loading…" : "No copies yet."}</p>}
        />
      </Card>
      {pages.isFetchNextPageError ? (
        <LoadError what="The older copies" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
      ) : pages.error ? (
        <LoadError what="The copies" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : pages.hasNextPage ? (
        <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
          {pages.isFetchingNextPage ? "Loading…" : "Show more"}
        </Button>
      ) : null}
    </section>
  );
}

function Know() {
  return (
    <div className="mf-backups-know">
      <Card title="Two keys to keep">
        <p className="mf-backups-words">
          Keep <code>BACKUPS_KEY</code> and <code>ENCRYPTION_KEYS</code> somewhere that isn't the host, such as a password manager. No copy opens
          without the first. Without the second, what the site sealed, such as saved API keys, can't be read once it's back.
        </p>
        <p className="mf-backups-words">The host's variables, unfinished uploads and export files aren't in the copies.</p>
      </Card>
      <Card title="Putting the site back">
        <p className="mf-backups-words">
          It's a command, run where the site's code and variables are: <code>python -m backups list</code>, then <code>python -m backups restore</code>{" "}
          with the copy's name and a new, empty database. It says what's left to do by hand.
        </p>
        <p className="mf-backups-words">
          There's no button for it here, or to download a copy: whoever got into one staff account would have the whole database.
        </p>
      </Card>
    </div>
  );
}

export default function AdminBackups() {
  const session = useSession();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [asking, setAsking] = useState<"copy" | "test" | null>(null);
  const read = useApiQuery("get", STATUS, {}, { refetchInterval: (query) => (goingOn(query.state.data) ? FRESH_MS : false) });
  const status = read.data;
  const mayAct = session.status === "signed-in" && session.can(MANAGE) && status !== undefined && status.state !== "not_set_up";
  const newest = status?.last_copy ?? null;

  const ask = async (what: "copy" | "test") => {
    setAsking(what);
    try {
      if (what === "copy") await api.POST(COPIES);
      else if (newest) await api.POST("/api/backups/admin/copies/{copy_id}/test", { params: { path: { copy_id: newest.id } } });
      toast({ tone: "success", text: what === "copy" ? "The copy has begun. This page says when it's done." : "The test has begun. This page says how it went." });
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      await queryClient.invalidateQueries({ queryKey: ["get", STATUS] });
      setAsking(null);
    }
  };

  let body;
  if (read.error && !status) body = <LoadError what="The backups" error={read.error} onRetry={() => void read.refetch()} />;
  else if (!status) body = <p className="mf-backups-words">Loading…</p>;
  else {
    body = (
      <>
        <Notices status={status} />
        {status.state === "not_set_up" ? <SetUp status={status} /> : <State status={status} />}
        <Copies status={status} />
        <Know />
      </>
    );
  }
  return (
    <AdminPage
      page="Backups"
      title="Backups"
      lead="The whole database and every file, copied each night, sealed, and kept with another company."
      actions={
        mayAct ? (
          <>
            <Button disabled={newest === null || status.testing || asking !== null} onClick={() => void ask("test")}>
              Test the newest copy
            </Button>
            <Button variant="primary" disabled={status.copying || asking !== null} onClick={() => void ask("copy")}>
              Back up now
            </Button>
          </>
        ) : null
      }
    >
      <div className="mf-backups">{body}</div>
    </AdminPage>
  );
}
