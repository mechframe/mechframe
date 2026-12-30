// Email log, /admin/mail (`dev plans/contracts/mail-log.md` §2): the last 7 days in one
// line, then one row for each email to one person, newest first: who it was for, what it
// was, how it stands and why. Search by address, and only one kind or one standing.
// Newsletters are left out until asked for. A row opened says its steps with their
// times, and one that failed can be sent again while its words are held. No page here
// shows what an email said: nothing on the site keeps it.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router";

import {
  Accordion,
  AdminPage,
  Attention,
  Button,
  Card,
  LoadError,
  Pill,
  SearchBox,
  Select,
  Table,
  failureWords,
  useSession,
  useToast,
  when,
  type Column,
} from "@/kernel";

import {
  LIST,
  RETRY,
  STANDINGS,
  STATES,
  SUMMARY,
  api,
  asideWords,
  count,
  isState,
  monthWords,
  readAgainIn,
  steps,
  stoppedWords,
  useApiQuery,
  weekWords,
  type Mail,
  type Month,
  type State,
  type Summary,
} from "../api";
import "../mail-log.css";

/** Every kind, newsletters too, as the API is asked for it. */
const EVERY_KIND = "all";

/** Who it was for: its row's name. */
const whom = (mail: Mail): string => mail.address ?? "An account that's gone";
const stepsButton = (mail: Mail): string => `mail-log-button-${mail.id}`;

function Week({ summary }: { summary: Summary }) {
  const aside = asideWords(summary);
  return (
    <>
      {summary.set_up ? null : <Attention tone="danger" what="This site has no mail set up" why={stoppedWords(summary)} />}
      <Card title="The last 7 days">
        <p className="mf-mail-log-week">{weekWords(summary)}</p>
        {aside ? <p className="mf-mail-log-aside">{aside}</p> : null}
      </Card>
    </>
  );
}

function Standing({ mail, open }: { mail: Mail; open: boolean }) {
  const { tone, label } = STANDINGS[mail.state];
  return (
    <div className="mf-mail-log-standing">
      <Pill tone={tone}>{label}</Pill>
      {mail.why && !open ? <span className="mf-mail-log-why">{mail.why}</span> : null}
      {open ? (
        <ol id={`mail-log-steps-${mail.id}`} className="mf-mail-log-steps" aria-label="What happened">
          {steps(mail).map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}

const MONTHS: readonly Column<Month>[] = [
  { key: "month", header: "Month", cell: (each) => monthWords(each.month) },
  { key: "sent", header: "Sent", align: "end", cell: (each) => count(each.sent) },
  { key: "not", header: "Not delivered", align: "end", cell: (each) => count(each.not_delivered) },
  { key: "skipped", header: "Not sent on purpose", align: "end", cell: (each) => count(each.skipped) },
  { key: "stopped", header: "No mail set up", align: "end", cell: (each) => count(each.stopped) },
  { key: "newsletters", header: "Newsletters", align: "end", cell: (each) => count(each.newsletters) },
];

function Know({ summary }: { summary: Summary }) {
  return (
    <>
      <Accordion id="mail-log-words" title="What each word means">
        <dl className="mf-mail-log-words">
          {STATES.map((state) => (
            <div key={state}>
              <dt>{STANDINGS[state].label}</dt>
              <dd>{STANDINGS[state].means}</dd>
            </div>
          ))}
        </dl>
        <p className="mf-mail-log-aside">
          What an email said is never kept: not its subject, its words, or a link or code in it. Each stays on this page for{" "}
          {summary.keep_days} days.
        </p>
      </Accordion>
      {summary.months.length > 0 ? (
        <Accordion id="mail-log-months" title="Month by month">
          <Table caption="Emails by month, newest first" captionHidden columns={MONTHS} rows={summary.months} rowKey={(each) => each.month} rowHeader="month" />
          <p className="mf-mail-log-aside">The counts stay 13 months, and name nobody.</p>
        </Accordion>
      ) : null}
    </>
  );
}

/** What an empty list says, for what was asked of it. */
function nothing(asked: { q: string; kind: string; state: State | null }): string {
  if (!asked.q && !asked.kind && !asked.state) return "No emails yet. Each one the site sends, or chooses not to, shows here.";
  const aside = asked.kind ? "" : " Newsletters are left out until you pick them.";
  return asked.q ? `Nothing here for “${asked.q}”.${aside}` : `No emails like that.${aside}`;
}

function Mails({ summary }: { summary: Summary | undefined }) {
  const session = useSession();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  // The address stays out of the page's own: it's a person's.
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());
  const [sending, setSending] = useState<string | null>(null);
  const asked = params.get("state");
  const state = isState(asked) ? asked : null;
  const kind = params.get("kind") ?? "";
  const mayRetry = session.status === "signed-in" && session.can(RETRY);

  const query = { ...(q ? { q } : {}), ...(kind ? { kind } : {}), ...(state ? { state } : {}) };
  const pages = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the emails.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
    refetchInterval: ({ state: { data } }) => (data?.pages.length === 1 ? readAgainIn(data.pages[0]?.items ?? [], Date.now()) : false),
  });
  const rows = pages.data?.pages.flatMap((page) => page.items) ?? [];

  const pick = (name: "kind" | "state", value: string) => {
    setParams(
      (before) => {
        const next = new URLSearchParams(before);
        if (value) next.set(name, value);
        else next.delete(name);
        return next;
      },
      { replace: true },
    );
  };
  const toggle = (mail: Mail) => {
    setOpened((before) => {
      const next = new Set(before);
      if (!next.delete(mail.id)) next.add(mail.id);
      return next;
    });
  };
  const again = async (mail: Mail) => {
    setSending(mail.id);
    try {
      await api.POST("/api/mail-log/admin/mail/{mail_id}/retry", { params: { path: { mail_id: mail.id } } });
      toast({ tone: "success", text: "It's in the queue again. This page says how it goes." });
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["get", LIST] }),
        queryClient.invalidateQueries({ queryKey: ["get", SUMMARY] }),
      ]);
      setSending(null);
      // Try again goes with the failure: the focus stays on the row.
      document.getElementById(stepsButton(mail))?.focus();
    }
  };

  const columns: readonly Column<Mail>[] = [
    { key: "to", header: "To", cell: (mail) => <span className="mf-mail-log-to">{whom(mail)}</span> },
    { key: "stands", header: "How it stands", cell: (mail) => <Standing mail={mail} open={opened.has(mail.id)} /> },
    { key: "what", header: "Email", cell: (mail) => mail.label },
    { key: "asked", header: "Asked for", cell: (mail) => <span className="mf-mail-log-when">{when(mail.asked_at)}</span> },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (mail) => {
        const open = opened.has(mail.id);
        const named = `${mail.label} to ${whom(mail)}`;
        return (
          <span className="mf-mail-log-actions">
            {mayRetry && mail.again === "yes" ? (
              <Button size="small" disabled={sending !== null} aria-label={`Try again: ${named}`} onClick={() => void again(mail)}>
                {sending === mail.id ? "Sending…" : "Try again"}
              </Button>
            ) : null}
            <Button
              size="small"
              id={stepsButton(mail)}
              aria-expanded={open}
              aria-controls={open ? `mail-log-steps-${mail.id}` : undefined}
              aria-label={`Steps: ${named}`}
              onClick={() => {
                toggle(mail);
              }}
            >
              Steps
            </Button>
          </span>
        );
      },
    },
  ];

  const kinds = summary?.kinds ?? [];
  return (
    <section aria-labelledby="mail-log-emails" className="mf-mail-log-list">
      <h2 id="mail-log-emails" className="mf-mail-log-heading">
        The emails
      </h2>
      <form
        role="search"
        className="mf-mail-log-search"
        onSubmit={(event) => {
          event.preventDefault();
          setQ(typed.trim());
        }}
      >
        <SearchBox
          label="Search by address"
          value={typed}
          maxLength={254}
          autoComplete="off"
          onChange={(event) => {
            setTyped(event.target.value);
            if (event.target.value === "") setQ("");
          }}
        />
        <Button type="submit">Search</Button>
        <Select
          aria-label="Kind of email"
          value={kind}
          onChange={(event) => {
            pick("kind", event.target.value);
          }}
        >
          <option value="">All but newsletters</option>
          <option value={EVERY_KIND}>Every kind</option>
          {kinds.map((each) => (
            <option key={each.kind} value={each.kind}>
              {each.label}
            </option>
          ))}
          {/* One the address of this page asks for, and the log no longer holds. */}
          {kind && kind !== EVERY_KIND && !kinds.some((each) => each.kind === kind) ? <option value={kind}>{kind}</option> : null}
        </Select>
        <Select
          aria-label="How it stands"
          value={state ?? ""}
          onChange={(event) => {
            pick("state", event.target.value);
          }}
        >
          <option value="">However it stands</option>
          {STATES.map((each) => (
            <option key={each} value={each}>
              {STANDINGS[each].label}
            </option>
          ))}
        </Select>
      </form>
      {pages.error && !pages.data ? (
        <LoadError what="The emails" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : (
        <Card flush>
          <Table
            caption="The emails, newest first"
            captionHidden
            columns={columns}
            rows={rows}
            rowKey={(mail) => mail.id}
            rowHeader="to"
            stacks
            empty={<p className="mf-mail-log-empty">{pages.isPending ? "Loading…" : nothing({ q, kind, state })}</p>}
          />
        </Card>
      )}
      {pages.isFetchNextPageError ? (
        <LoadError what="The older emails" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
      ) : pages.error && pages.data ? (
        <LoadError what="The emails" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : pages.hasNextPage ? (
        <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
          {pages.isFetchingNextPage ? "Loading…" : "Show more"}
        </Button>
      ) : null}
    </section>
  );
}

export default function AdminMail() {
  const read = useApiQuery("get", SUMMARY);
  return (
    <AdminPage page="Email log" title="Email log" lead="Every email the site sent, tried to send, or chose not to, and what became of it.">
      <div className="mf-mail-log">
        {read.error && !read.data ? <LoadError what="The counts" error={read.error} onRetry={() => void read.refetch()} /> : null}
        {read.data ? <Week summary={read.data} /> : null}
        <Mails summary={read.data} />
        {read.data ? <Know summary={read.data} /> : null}
      </div>
    </AdminPage>
  );
}
