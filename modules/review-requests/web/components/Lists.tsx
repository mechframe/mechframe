// The page's three lists (`dev plans/contracts/review-requests.md` §2): who is still
// to be asked, who was, and the addresses that are never asked.
import { useRef, useState, type ReactNode, type SubmitEvent } from "react";

import { Button, Card, Dialog, EmptyState, Field, Input, LoadError, Pill, Table, failureWords, type Column } from "@/kernel";

import { MAX_EMAIL, STOPPED, WHY_WORDS, api, dayOf, dayWords, fieldError, moduleWords, type Request, type Stopped } from "../api";
import { useAct, useReadAgain, useRequests, useStopped } from "../reads";
import { CustomerForm } from "./CustomerForm";

type Pages = Pick<ReturnType<typeof useRequests>, "error" | "hasNextPage" | "isFetchNextPageError" | "isFetchingNextPage"> & {
  fetchNextPage: () => unknown;
  refetch: () => unknown;
};

/** Beside a list: Show more, or what couldn't be read. The rows already here stay. */
function More({ list, what, next }: { list: Pages; what: string; next: string }) {
  if (list.isFetchNextPageError) {
    return (
      <LoadError
        what={next}
        error={list.error}
        onRetry={() => {
          list.fetchNextPage();
        }}
      />
    );
  }
  if (list.error) {
    return (
      <LoadError
        what={what}
        error={list.error}
        onRetry={() => {
          list.refetch();
        }}
      />
    );
  }
  if (!list.hasNextPage) return null;
  return (
    <Button
      size="small"
      disabled={list.isFetchingNextPage}
      onClick={() => {
        list.fetchNextPage();
      }}
    >
      {list.isFetchingNextPage ? "Loading…" : "Show more"}
    </Button>
  );
}

function Who({ name, email }: { name: string; email: string }) {
  return (
    <span className="mf-reviews-cell">
      <span className="mf-reviews-name">{name}</span>
      <span className="mf-reviews-quiet mf-reviews-address">{email}</span>
    </span>
  );
}

function Work({ request }: { request: Request }) {
  return (
    <span className="mf-reviews-cell">
      <span>{request.about || "Their work"}</span>
      <span className="mf-reviews-quiet">
        Finished {dayWords(request.done_on)}
        {request.from_module ? `, added by ${moduleWords(request.from_module)}` : ""}
      </span>
    </span>
  );
}

type Asking = { kind: "ask" | "remove" | "edit"; request: Request };

/** A question before something a customer would notice, or that can't be put back. */
function Sure({ title, children, yes, no, busy, onYes, onClose, back }: {
  title: string;
  children: ReactNode;
  yes: string;
  no: string;
  busy: boolean;
  onYes: () => void;
  onClose: () => void;
  back: React.RefObject<HTMLElement | null>;
}) {
  // Open until the site answers, by Escape too: it closes whatever is open then.
  const close = () => {
    if (!busy) onClose();
  };
  return (
    <Dialog title={title} onClose={close} returnTo={back}>
      <p className="mf-dialog-lead">{children}</p>
      <div className="mf-dialog-actions">
        <Button disabled={busy} onClick={close}>
          {no}
        </Button>
        <Button variant="primary" disabled={busy} onClick={onYes}>
          {yes}
        </Button>
      </div>
    </Dialog>
  );
}

const ACTIONS = { key: "actions", header: <span className="mf-visually-hidden">Actions</span>, align: "end" } as const;

export function ToAsk({ on, sends }: { on: boolean; /** On, with nothing missing. */ sends: boolean }) {
  const list = useRequests("to-ask");
  const { busy, act } = useAct();
  const [asking, setAsking] = useState<Asking | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const close = () => {
    setAsking(null);
  };
  const path = (request: Request) => ({ params: { path: { request_id: request.id } } });
  const open = (kind: Asking["kind"], request: Request) => () => {
    setAsking({ kind, request });
  };

  if (list.error && !list.data) return <LoadError what="The customers" error={list.error} onRetry={() => void list.refetch()} />;
  if (!list.data) return null;
  const rows = list.data.pages.flatMap((page) => page.items);
  const columns: readonly Column<Request>[] = [
    { key: "who", header: "Customer", cell: (row) => <Who name={row.name} email={row.email} /> },
    {
      key: "when",
      header: "When",
      cell: (row) =>
        row.state === "held" ? (
          <span className="mf-reviews-cell">
            <Pill tone="warning">Ask by hand</Pill>
            <span className="mf-reviews-quiet">Was due {dayWords(row.due_on)}</span>
          </span>
        ) : (
          <span className="mf-reviews-cell">
            <Pill tone={on ? "info" : "neutral"}>Waiting</Pill>
            <span className="mf-reviews-quiet">
              {on ? "Goes" : "Due"} {dayWords(row.due_on)}
            </span>
          </span>
        ),
    },
    { key: "work", header: "What you did", cell: (row) => <Work request={row} /> },
    {
      ...ACTIONS,
      cell: (row) => (
        <span className="mf-reviews-actions">
          {sends ? (
            <Button size="small" aria-label={`Ask now: ${row.name}`} onClick={open("ask", row)}>
              Ask now
            </Button>
          ) : null}
          <Button size="small" aria-label={`Edit ${row.name}`} onClick={open("edit", row)}>
            Edit
          </Button>
          <Button size="small" aria-label={`Remove ${row.name}`} onClick={open("remove", row)}>
            Remove
          </Button>
        </span>
      ),
    },
  ];
  return (
    <div className="mf-reviews-list" ref={box} tabIndex={-1}>
      <Card flush>
        <Table
          caption="Customers to ask, the next to go first"
          captionHidden
          stacks
          columns={columns}
          rows={rows}
          rowKey={(row) => row.id}
          rowHeader="who"
          empty={<EmptyState title="Nobody to ask">Finished a job? Add the customer, and they&rsquo;re asked a few days later.</EmptyState>}
        />
      </Card>
      <More list={list} what="The customers" next="The next customers" />
      {asking?.kind === "edit" ? <CustomerForm request={asking.request} on={on} onClose={close} /> : null}
      {asking?.kind === "ask" ? (
        <Sure
          title={`Ask ${asking.request.name} now?`}
          yes="Ask now"
          no="Not yet"
          busy={busy}
          back={box}
          onClose={close}
          onYes={() => {
            const { request } = asking;
            void act(async () => {
              await api.POST("/api/review-requests/admin/requests/{request_id}/ask", path(request));
              return `The email to ${request.name} is on its way.`;
            }).then(close);
          }}
        >
          The email goes to {asking.request.email} right away, and can&rsquo;t be called back.
        </Sure>
      ) : null}
      {asking?.kind === "remove" ? (
        <Sure
          title={`Remove ${asking.request.name}?`}
          yes="Remove"
          no="Keep them"
          busy={busy}
          back={box}
          onClose={close}
          onYes={() => {
            const { request } = asking;
            void act(async () => {
              await api.DELETE("/api/review-requests/admin/requests/{request_id}", path(request));
              return `${request.name} won't be asked.`;
            }).then(close);
          }}
        >
          They won&rsquo;t be asked for this work. You can add them again later.
        </Sure>
      ) : null}
    </div>
  );
}

const STANDING = {
  asked: { tone: "info", label: "Asked" },
  reviewed: { tone: "success", label: "Left a review" },
  stopped: { tone: "neutral", label: "Stopped" },
} as const;

function Standing({ request }: { request: Request }) {
  const { state, problem, asked_at, reminded_at, remind_on } = request;
  const { tone, label } = state in STANDING ? STANDING[state as keyof typeof STANDING] : STANDING.asked;
  const line = problem ?? (reminded_at ? `Reminded ${dayOf(reminded_at)}` : remind_on ? `Reminder goes ${dayWords(remind_on)}` : null);
  return (
    <span className="mf-reviews-cell">
      {problem ? <Pill tone="danger">Didn&rsquo;t arrive</Pill> : <Pill tone={tone}>{label}</Pill>}
      {asked_at ? <span className="mf-reviews-quiet">Asked {dayOf(asked_at)}</span> : null}
      {line ? <span className="mf-reviews-quiet">{line}</span> : null}
    </span>
  );
}

export function Asked() {
  const list = useRequests("asked");
  const { busy, act } = useAct();
  const [removing, setRemoving] = useState<Request | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const close = () => {
    setRemoving(null);
  };
  if (list.error && !list.data) return <LoadError what="The customers" error={list.error} onRetry={() => void list.refetch()} />;
  if (!list.data) return null;
  const rows = list.data.pages.flatMap((page) => page.items);
  const mark = (row: Request, reviewed: boolean) => {
    void act(async () => {
      await api.POST("/api/review-requests/admin/requests/{request_id}/reviewed", { params: { path: { request_id: row.id } }, body: { reviewed } });
      return reviewed ? `Marked: ${row.name} left a review.` : `${row.name} is back to asked.`;
    });
  };
  const columns: readonly Column<Request>[] = [
    { key: "who", header: "Customer", cell: (row) => <Who name={row.name} email={row.email} /> },
    { key: "stands", header: "How it stands", cell: (row) => <Standing request={row} /> },
    { key: "work", header: "What you did", cell: (row) => <Work request={row} /> },
    {
      ...ACTIONS,
      cell: (row) => (
        <span className="mf-reviews-actions">
          {row.state === "asked" ? (
            <Button
              size="small"
              disabled={busy}
              aria-label={`They reviewed: ${row.name}`}
              onClick={() => {
                mark(row, true);
              }}
            >
              They reviewed
            </Button>
          ) : null}
          {row.state === "reviewed" ? (
            <Button
              size="small"
              disabled={busy}
              aria-label={`Undo: ${row.name} left a review`}
              onClick={() => {
                mark(row, false);
              }}
            >
              Undo
            </Button>
          ) : null}
          <Button
            size="small"
            aria-label={`Remove ${row.name}`}
            onClick={() => {
              setRemoving(row);
            }}
          >
            Remove
          </Button>
        </span>
      ),
    },
  ];
  return (
    <div className="mf-reviews-list" ref={box} tabIndex={-1}>
      <Card flush>
        <Table
          caption="Customers asked, the newest first"
          captionHidden
          stacks
          columns={columns}
          rows={rows}
          rowKey={(row) => row.id}
          rowHeader="who"
          empty={<EmptyState title="Nobody has been asked yet">Each customer moves here once their email goes.</EmptyState>}
        />
      </Card>
      <More list={list} what="The customers" next="The older customers" />
      <p className="mf-reviews-quiet">The site can&rsquo;t see who left a review. Mark the ones you spot, and they get no reminder.</p>
      {removing ? (
        <Sure
          title={`Remove ${removing.name}?`}
          yes="Remove"
          no="Keep them"
          busy={busy}
          back={box}
          onClose={close}
          onYes={() => {
            void act(async () => {
              await api.DELETE("/api/review-requests/admin/requests/{request_id}", { params: { path: { request_id: removing.id } } });
              return `${removing.name} is removed, and won't be asked again.`;
            }).then(close);
          }}
        >
          Their name and the work are forgotten. Their address goes on the Don&rsquo;t ask list, so they&rsquo;re never asked twice.
        </Sure>
      ) : null}
    </div>
  );
}

function AddStopped({ onClose, back }: { onClose: () => void; back: React.RefObject<HTMLElement | null> }) {
  const readAgain = useReadAgain();
  const [email, setEmail] = useState("");
  const [problem, setProblem] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const close = () => {
    if (!busy) onClose();
  };
  function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    void (async () => {
      try {
        await api.POST(STOPPED, { body: { email: email.trim() } });
        await readAgain();
        onClose();
      } catch (failed) {
        setProblem(failed);
        setBusy(false);
      }
    })();
  }
  const wrong = fieldError(problem, "email");
  return (
    <Dialog title="Never ask someone" onClose={close} returnTo={back}>
      <form className="mf-reviews-form" noValidate onSubmit={send}>
        <p className="mf-dialog-lead">For someone who asked you in person, by phone or by reply. Anything still to go to them is dropped.</p>
        <Field label="Email" error={wrong}>
          <Input
            required
            type="email"
            maxLength={MAX_EMAIL}
            autoComplete="off"
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
            }}
          />
        </Field>
        {problem && !wrong ? (
          <p role="alert" className="mf-dialog-error">
            {failureWords(problem) || "That didn't go through. Try again."}
          </p>
        ) : null}
        <div className="mf-dialog-actions">
          <Button disabled={busy} onClick={close}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy}>
            Never ask them
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export function DontAsk() {
  const list = useStopped();
  const { busy, act } = useAct();
  const [adding, setAdding] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  if (list.error && !list.data) return <LoadError what="The addresses" error={list.error} onRetry={() => void list.refetch()} />;
  if (!list.data) return null;
  const rows = list.data.pages.flatMap((page) => page.items);
  const columns: readonly Column<Stopped>[] = [
    { key: "email", header: "Address", cell: (row) => <span className="mf-reviews-address">{row.email}</span> },
    { key: "why", header: "Why", cell: (row) => WHY_WORDS[row.why] },
    { key: "since", header: "Since", cell: (row) => dayOf(row.since) },
    {
      ...ACTIONS,
      cell: (row) =>
        row.why === "staff" ? (
          <Button
            size="small"
            disabled={busy}
            aria-label={`Take off the list: ${row.email}`}
            onClick={() => {
              void act(async () => {
                await api.DELETE("/api/review-requests/admin/stopped/{stopped_id}", { params: { path: { stopped_id: row.id } } });
                return `${row.email} can be asked again.`;
              }).then(() => {
                box.current?.focus();
              });
            }}
          >
            Take off the list
          </Button>
        ) : null,
    },
  ];
  return (
    <div className="mf-reviews-list" ref={box} tabIndex={-1}>
      <Card flush>
        <Table
          caption="Addresses never asked, the newest first"
          captionHidden
          stacks
          columns={columns}
          rows={rows}
          rowKey={(row) => row.id}
          rowHeader="email"
          empty={<EmptyState title="Nobody here yet">Whoever presses Stop in an email goes here, for good.</EmptyState>}
        />
      </Card>
      <More list={list} what="The addresses" next="The older addresses" />
      <Button
        size="small"
        onClick={() => {
          setAdding(true);
        }}
      >
        Never ask someone
      </Button>
      <p className="mf-reviews-quiet">Only an address you put here yourself can be taken off.</p>
      {adding ? (
        <AddStopped
          back={box}
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
    </div>
  );
}

