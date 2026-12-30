// Requests, /admin/licensing/requests (`dev plans/contracts/licensing.md` §2): who
// asked for a beat for a film, a show, an ad or a game; the ones still new first,
// by chip; and the one chosen beside the list, at its own address.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router";

import { AdminPage, Button, Card, Chip, EmptyState, LoadError, Pill, Table, when, type Column } from "@/kernel";

import { REQUEST, REQUESTS, REQUESTS_PAGE, REQUEST_WORDS, USE_WORDS, type LicenseRequest, type RequestStatus } from "../admin";
import { api, useApiQuery } from "../api";
import { PhoneLabel } from "../components/PhoneLabel";
import { RequestPanel } from "../components/RequestPanel";
import "../licensing.css";

const VIEWS: readonly { status: RequestStatus | ""; label: string }[] = [
  { status: "", label: "All" },
  { status: "new", label: "New" },
  { status: "answered", label: "Answered" },
  { status: "closed", label: "Closed" },
];

function statusOf(value: string | null): RequestStatus | "" {
  return VIEWS.find((each) => each.status === value)?.status ?? "";
}

export function waitingWords(count: number): string {
  if (count === 0) return "Nobody is waiting for an answer.";
  return count === 1 ? "1 request is waiting for an answer." : `${String(count)} requests are waiting for an answer.`;
}

export default function RequestsAdmin() {
  const navigate = useNavigate();
  const location = useLocation();
  const chosen = useParams().id ?? "";
  const [search, setSearch] = useSearchParams();
  const status = statusOf(search.get("status"));
  const query = status ? { status } : {};
  const listed = useInfiniteQuery({
    queryKey: ["get", REQUESTS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(REQUESTS, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the requests.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const one = useApiQuery("get", REQUEST, { params: { path: { request_id: chosen } } }, { enabled: chosen !== "" });
  const rows = listed.data?.pages.flatMap((page) => page.items) ?? [];
  const waiting = listed.data?.pages[0]?.waiting;

  const columns: Column<LicenseRequest>[] = [
    {
      key: "request",
      header: "Request",
      cell: (row) => (
        <span className="mf-licensing-words">
          <button
            type="button"
            className="mf-licensing-pick"
            aria-pressed={row.id === chosen}
            onClick={() => {
              void navigate({ pathname: `${REQUESTS_PAGE}/${row.id}`, search: location.search });
            }}
          >
            {row.project}
          </button>
          <span className="mf-licensing-quiet">
            {row.name}
            {row.company ? `, ${row.company}` : ""}
          </span>
          <span className="mf-licensing-quiet">{when(row.created_at)}</span>
        </span>
      ),
    },
    { key: "beat", header: "Beat", cell: (row) => <span className="mf-licensing-cell">{row.beat}</span> },
    {
      key: "use",
      header: "For",
      cell: (row) => (
        <span className="mf-licensing-cell">
          <PhoneLabel>For</PhoneLabel>
          {USE_WORDS[row.use]}
        </span>
      ),
    },
    {
      key: "state",
      header: "Status",
      align: "end",
      cell: (row) => (
        <span className="mf-licensing-status">
          {row.held ? <Pill tone="danger">Maybe spam</Pill> : null}
          <Pill tone={REQUEST_WORDS[row.status].tone}>{REQUEST_WORDS[row.status].words}</Pill>
        </span>
      ),
    },
  ];

  return (
    <AdminPage
      page="Requests"
      title="Requests"
      lead={`People who want a beat for a film, a show, an ad or a game.${waiting === undefined ? "" : ` ${waitingWords(waiting)}`}`}
    >
      <div className="mf-licensing-filters">
        <div className="mf-licensing-chips" role="group" aria-label="Show">
          {VIEWS.map((each) => (
            <Chip
              key={each.label}
              pressed={status === each.status}
              onPressedChange={() => {
                setSearch(each.status ? { status: each.status } : {}, { replace: true });
              }}
            >
              {each.label}
            </Chip>
          ))}
        </div>
      </div>
      <div className="mf-licensing-beside">
        <div className="mf-licensing-stack mf-licensing-picks">
          {listed.error && !listed.data ? (
            <LoadError what="The requests" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : listed.data ? (
            <>
              <Card flush>
                <Table
                  caption="Requests"
                  captionHidden
                  columns={columns}
                  rows={rows}
                  rowKey={(row) => row.id}
                  rowHeader="request"
                  stacks
                  empty={
                    <EmptyState title={status ? "No requests here" : "No requests yet"}>
                      {status ? "Pick All to see every request." : "Each one shows here once someone asks for a license."}
                    </EmptyState>
                  }
                />
              </Card>
              {listed.isFetchNextPageError ? (
                <LoadError what="The next requests" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
              ) : listed.error ? (
                <LoadError what="The requests" error={listed.error} onRetry={() => void listed.refetch()} />
              ) : listed.hasNextPage ? (
                <div>
                  <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
                    Load more
                  </Button>
                </div>
              ) : null}
            </>
          ) : (
            <p className="mf-licensing-hint" role="status">
              Loading the requests…
            </p>
          )}
        </div>
        <div className="mf-licensing-side">
          {chosen && one.data ? (
            <Card>
              <RequestPanel key={one.data.id} request={one.data} />
            </Card>
          ) : chosen && one.error ? (
            <LoadError what="The request" error={one.error} onRetry={() => void one.refetch()} />
          ) : (
            <p className="mf-licensing-hint" role={chosen ? "status" : undefined}>
              {chosen ? "Loading the request…" : "Pick a request to read it here."}
            </p>
          )}
        </div>
      </div>
    </AdminPage>
  );
}
