// Page errors, /admin/errors (`dev plans/contracts/error-desk.md` §4): what broke in visitors'
// browsers, the last seen first, each with its page, its browser and where it is in the code.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useSearchParams } from "react-router";

import { AdminPage, ApiProblem, Button, Card, Chip, LoadError, Pill, Table, TimeAgo, failureWords, useToast, type Column } from "@/kernel";

import { LIST, MOVES, SAW, api, count, errorWords, moreWords, move, pageWords, plural, readAgain, shortPlace, whoseWords, type FaultView, type State } from "../api";
import { ErrorDialog } from "../components/ErrorDialog";
import { TextDialog } from "../components/TextDialog";
import { leftAlone } from "../focus";
import "../error-desk.css";

type Shown = { state: State; label: string; none: string };
const OPEN: Shown = { state: "open", label: "Open", none: "No errors. When something breaks in a visitor's browser, it's listed here." };
const STATES: readonly Shown[] = [
  OPEN,
  { state: "fixed", label: "Fixed", none: "Nothing is marked fixed. What is waits here, and opens again if it happens after an update." },
  { state: "ignored", label: "Ignored", none: "Nothing is ignored. What is goes on being counted, and the Dashboard leaves it out." },
];

export default function AdminErrors() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  /** One's id, or all of them as text. */
  const [open, setOpen] = useState<string | null>(null);
  const [asText, setAsText] = useState(false);
  const [busy, setBusy] = useState(false);
  /** The pressed one, where the focus goes once a row has gone. */
  const chip = useRef<HTMLButtonElement>(null);
  const { state, label, none } = STATES.find((each) => each.state === params.get("show")) ?? OPEN;
  const list = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query: { state } } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { state, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the list.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const rows = list.data?.pages.flatMap((page) => page.items) ?? [];
  const counts = list.data?.pages.at(-1)?.counts;

  /** Moves one, from its row or from all of it open; either goes once it's done, or once it turns
   * out to have gone. Another opened meanwhile stays. */
  const moved = async (id: string, to: State, said: string) => {
    const mayMove = leftAlone();
    const shut = () => {
      setOpen((now) => (now === id ? null : now));
    };
    setBusy(true);
    try {
      await move(id, to);
      await readAgain(queryClient);
      // The page hears of it a moment after: its row goes first, so the focus finds the chip.
      await new Promise((done) => setTimeout(done, 0));
      shut();
      toast({ tone: "success", text: said });
    } catch (error) {
      if (error instanceof ApiProblem) {
        await readAgain(queryClient); // it's gone, or isn't ours to move
        if (error.status === 404) shut();
      }
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
    if (open === null && mayMove()) chip.current?.focus(); // its row went
  };

  const columns: readonly Column<FaultView>[] = [
    {
      key: "error",
      header: "What broke",
      cell: (one) => (
        <span className="mf-error-desk-cell">
          <span className="mf-error-desk-words">{errorWords(one)}</span>
          {one.file ? (
            <span className="mf-error-desk-quiet">
              {shortPlace(one)}
              {whoseWords(one) ? <span>{` · ${whoseWords(one)}`}</span> : null}
            </span>
          ) : null}
          {one.back_at ? (
            <span className="mf-error-desk-back">
              Marked fixed, and came back <TimeAgo at={one.back_at} />
            </span>
          ) : null}
        </span>
      ),
    },
    {
      key: "saw",
      header: "What visitors saw",
      cell: (one) => <Pill tone={SAW[one.saw].tone}>{SAW[one.saw].label}</Pill>,
    },
    {
      key: "where",
      header: "Where",
      cell: (one) => (
        <span className="mf-error-desk-cell">
          <span>{pageWords(one.page)}</span>
          {one.more_pages > 0 ? <span className="mf-error-desk-quiet">{moreWords(one.more_pages, "page")}</span> : null}
          <span>{one.browser}</span>
          {one.more_browsers > 0 ? <span className="mf-error-desk-quiet">{moreWords(one.more_browsers, "browser")}</span> : null}
        </span>
      ),
    },
    {
      key: "times",
      header: "How often",
      cell: (one) => (
        <span className="mf-error-desk-cell">
          <span>{plural(one.times, "time")}</span>
          <span className="mf-error-desk-quiet">
            Last <TimeAgo at={one.last_at} />
          </span>
        </span>
      ),
    },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (one) => (
        <span className="mf-error-desk-actions mf-error-desk-row-actions">
          <Button
            size="small"
            aria-label={`Open it: ${errorWords(one)}`}
            onClick={() => {
              setOpen(one.id);
            }}
          >
            Open it
          </Button>
          {MOVES[one.state].map(({ to, press, said }) => (
            <Button key={to} size="small" disabled={busy} aria-label={`${press}: ${errorWords(one)}`} onClick={() => void moved(one.id, to, said)}>
              {press}
            </Button>
          ))}
        </span>
      ),
    },
  ];

  return (
    <AdminPage
      page="Page errors"
      title="Page errors"
      lead="What broke in visitors' browsers: on which page, in which browser, and where it is in the code. Nothing here says who it happened to."
      actions={
        <Button
          onClick={() => {
            setAsText(true);
          }}
        >
          Copy as text
        </Button>
      }
    >
      <div className="mf-error-desk-stack">
        <div className="mf-error-desk-actions" role="group" aria-label="Show">
          {STATES.map((each) => (
            <Chip
              key={each.state}
              ref={each.state === state ? chip : undefined}
              pressed={each.state === state}
              onPressedChange={() => {
                setParams(each.state === "open" ? {} : { show: each.state }, { replace: true });
              }}
            >
              {counts ? `${each.label} ${count(counts[each.state])}` : each.label}
            </Chip>
          ))}
        </div>
        {list.error && !list.isFetchNextPageError ? <LoadError what="The list" error={list.error} onRetry={() => void list.refetch()} /> : null}
        {list.error && !list.data ? null : (
          <Card flush>
            <Table
              caption={`${label}, the last seen first`}
              captionHidden
              columns={columns}
              rows={rows}
              rowKey={(one) => one.id}
              rowHeader="error"
              stacks
              empty={<p className="mf-error-desk-empty">{list.isPending ? "Loading…" : none}</p>}
            />
          </Card>
        )}
        {list.isFetchNextPageError ? (
          <LoadError what="The rest of the list" error={list.error} onRetry={() => void list.fetchNextPage()} />
        ) : list.hasNextPage ? (
          <Button className="mf-error-desk-more" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>
            {list.isFetchingNextPage ? "Loading…" : "Show more"}
          </Button>
        ) : null}
      </div>
      {open === null ? null : (
        <ErrorDialog
          id={open}
          returnTo={chip}
          busy={busy}
          onMove={(to, said) => void moved(open, to, said)}
          onClose={() => {
            setOpen(null);
          }}
        />
      )}
      {asText ? (
        <TextDialog
          onClose={() => {
            setAsText(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
