// Beats, /admin/licensing/beats (`dev plans/contracts/licensing.md` §2 and §5): why
// nothing sells, while something's in the way; a search; and the table of beats
// with their cover, tempo and key, the licenses each can be bought under now, how
// many it has sold, and its state. An artist who only adds beats sees their own.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { AdminPage, Button, Card, EmptyState, LinkButton, LoadError, Pill, SearchBox, Table, useSession, type Column } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { BEATS_PAGE, MANAGE_BEATS, NEW, STATE_WORDS, STORE, WORKS, type Beat } from "../admin";
import { api, useApiQuery } from "../api";
import { PhoneLabel } from "../components/PhoneLabel";
import { StoreNotes } from "../components/StoreNotes";
import "../licensing.css";

/** "92 BPM, A minor", or whichever it has. */
export function soundOf(beat: Pick<Beat, "bpm" | "key">): string {
  return [beat.bpm === null ? "" : `${String(beat.bpm)} BPM`, beat.key ?? ""].filter(Boolean).join(", ") || "No tempo or key";
}

/** What it can be bought under: "2 of 3", or none. A beat off sale says so by its state. */
export function offeredOf(beat: Pick<Beat, "tiers">): string {
  const now = beat.tiers.filter((each) => each.available).length;
  return now === 0 ? "None now" : `${String(now)} of ${String(beat.tiers.length)}`;
}

export default function BeatsAdmin() {
  const session = useSession();
  const everyones = session.status === "signed-in" && session.can(MANAGE_BEATS);
  const [search, setSearch] = useSearchParams();
  const q = search.get("q") ?? "";
  const [typed, setTyped] = useState(q);
  // The box follows the address when it changes (Back): only on a new one.
  const [seenQ, setSeenQ] = useState(q);
  if (seenQ !== q) {
    setSeenQ(q);
    setTyped(q);
  }
  const store = useApiQuery("get", STORE, {});
  const query = q ? { q } : {};
  const listed = useInfiniteQuery({
    queryKey: ["get", WORKS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(WORKS, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the beats.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const rows = listed.data?.pages.flatMap((page) => page.items) ?? [];

  const columns: Column<Beat>[] = [
    {
      key: "beat",
      header: "Beat",
      cell: (row) => (
        <span className="mf-licensing-beat">
          {row.cover ? (
            <Picture image={{ ...row.cover, decorative: true }} sizes="40px" className="mf-licensing-thumb" />
          ) : (
            <span className="mf-licensing-thumb" aria-hidden="true" />
          )}
          <Link className="mf-licensing-link" to={`${BEATS_PAGE}/${row.id}`}>
            {row.title}
          </Link>
        </span>
      ),
    },
    { key: "sound", header: "Tempo and key", cell: (row) => <span className="mf-licensing-cell">{soundOf(row)}</span> },
    {
      key: "licenses",
      header: "Licenses offered",
      cell: (row) => (
        <span className="mf-licensing-cell">
          <PhoneLabel>Licenses offered</PhoneLabel>
          {offeredOf(row)}
        </span>
      ),
    },
    {
      key: "sold",
      header: "Sold",
      cell: (row) => (
        <span className="mf-licensing-cell">
          <PhoneLabel>Sold</PhoneLabel>
          {String(row.sold)}
        </span>
      ),
    },
    {
      key: "state",
      header: "Status",
      align: "end",
      cell: (row) => (
        <span className="mf-licensing-status">
          <Pill tone={STATE_WORDS[row.state].tone}>{STATE_WORDS[row.state].words}</Pill>
        </span>
      ),
    },
  ];

  return (
    <AdminPage
      page="Beats"
      title="Beats"
      lead={everyones ? "Every beat the site sells licenses for." : "The beats you've added."}
      actions={
        <LinkButton variant="primary" icon="plus" to={`${BEATS_PAGE}/${NEW}`}>
          Add beat
        </LinkButton>
      }
    >
      <StoreNotes store={store.data} />
      <form
        role="search"
        className="mf-licensing-search"
        onSubmit={(event) => {
          event.preventDefault();
          const words = typed.trim();
          setSearch(words ? { q: words } : {}, { replace: true });
        }}
      >
        <SearchBox
          label="Search beats"
          value={typed}
          maxLength={200}
          onChange={(event) => {
            setTyped(event.target.value);
          }}
        />
      </form>
      {listed.error && !listed.data ? (
        <LoadError what="The beats" error={listed.error} onRetry={() => void listed.refetch()} />
      ) : listed.data ? (
        <div className="mf-licensing-stack mf-licensing-rows">
          <Card flush>
            <Table
              caption="Beats"
              captionHidden
              columns={columns}
              rows={rows}
              rowKey={(row) => row.id}
              rowHeader="beat"
              stacks
              empty={
                <EmptyState title={q ? "No beats match" : "No beats yet"}>
                  {q ? `Nothing matches “${q}”.` : "Add beat starts the first: its title, who made it, its files and its prices."}
                </EmptyState>
              }
            />
          </Card>
          {listed.isFetchNextPageError ? (
            <LoadError what="The next beats" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
          ) : listed.error ? (
            <LoadError what="The beats" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : listed.hasNextPage ? (
            <div>
              <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
                Load more
              </Button>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="mf-licensing-hint" role="status">
          Loading the beats…
        </p>
      )}
    </AdminPage>
  );
}
