// Licenses sold, /admin/licensing/licenses (`dev plans/contracts/licensing.md` §2): a
// search, every license, and the one chosen beside the list, at its own address.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router";

import { AdminPage, Button, Card, EmptyState, LoadError, Pill, SearchBox, Table, when, type Column } from "@/kernel";

import { LICENSE, LICENSES, LICENSES_PAGE, money, type License } from "../admin";
import { api, useApiQuery } from "../api";
import { LicensePanel } from "../components/LicensePanel";
import "../licensing.css";

export default function LicensesAdmin() {
  const navigate = useNavigate();
  const location = useLocation();
  const chosen = useParams().id ?? "";
  const [search, setSearch] = useSearchParams();
  const q = search.get("q") ?? "";
  const [typed, setTyped] = useState(q);
  // The box follows the address when it changes (Back): only on a new one.
  const [seenQ, setSeenQ] = useState(q);
  if (seenQ !== q) {
    setSeenQ(q);
    setTyped(q);
  }
  const query = q ? { q } : {};
  const listed = useInfiniteQuery({
    queryKey: ["get", LICENSES, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LICENSES, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the licenses.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const one = useApiQuery("get", LICENSE, { params: { path: { license_id: chosen } } }, { enabled: chosen !== "" });
  const rows = listed.data?.pages.flatMap((page) => page.items) ?? [];

  const columns: Column<License>[] = [
    {
      key: "license",
      header: "License",
      cell: (row) => (
        <span className="mf-licensing-words">
          <button
            type="button"
            className="mf-licensing-pick"
            aria-pressed={row.id === chosen}
            onClick={() => {
              void navigate({ pathname: `${LICENSES_PAGE}/${row.id}`, search: location.search });
            }}
          >
            {row.beat}, {row.tier}
          </button>
          <span className="mf-licensing-quiet mf-licensing-id">{row.license_id}</span>
          <span className="mf-licensing-quiet">{when(row.issued_at)}</span>
        </span>
      ),
    },
    {
      key: "buyer",
      header: "Buyer",
      cell: (row) => (
        <span className="mf-licensing-words">
          <span className="mf-licensing-strong">{row.artist_name ?? row.legal_name ?? "Erased"}</span>
          {row.email ? <span className="mf-licensing-quiet mf-licensing-id">{row.email}</span> : null}
        </span>
      ),
    },
    { key: "price", header: "Paid", cell: (row) => <span className="mf-licensing-strong">{money(row.price, row.currency)}</span> },
    {
      key: "state",
      header: "Status",
      align: "end",
      cell: (row) => (
        <span className="mf-licensing-status">
          {row.status === "active" && row.held_at !== null ? (
            <Pill tone="warning">On hold</Pill>
          ) : (
            <Pill tone={row.status === "active" ? "success" : "neutral"}>{row.status === "active" ? "Active" : "Ended"}</Pill>
          )}
        </span>
      ),
    },
  ];

  return (
    <AdminPage page="Licenses sold" title="Licenses sold" lead="Every license, with its agreement. Pick one to open its files, mail its link again or refund it.">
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
          label="Search licenses, names or emails"
          value={typed}
          maxLength={200}
          onChange={(event) => {
            setTyped(event.target.value);
          }}
        />
      </form>
      <div className="mf-licensing-beside">
        <div className="mf-licensing-stack mf-licensing-picks">
          {listed.error && !listed.data ? (
            <LoadError what="The licenses" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : listed.data ? (
            <>
              <Card flush>
                <Table
                  caption="Licenses sold"
                  captionHidden
                  columns={columns}
                  rows={rows}
                  rowKey={(row) => row.id}
                  rowHeader="license"
                  stacks
                  empty={<EmptyState title={q ? "No licenses match" : "No licenses yet"}>{q ? `Nothing matches “${q}”.` : "Each one shows here once someone buys a beat."}</EmptyState>}
                />
              </Card>
              {listed.isFetchNextPageError ? (
                <LoadError what="The next licenses" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
              ) : listed.error ? (
                <LoadError what="The licenses" error={listed.error} onRetry={() => void listed.refetch()} />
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
              Loading the licenses…
            </p>
          )}
        </div>
        <div className="mf-licensing-side">
          {chosen && one.data ? (
            <Card>
              <LicensePanel key={one.data.id} license={one.data} />
            </Card>
          ) : chosen && one.error ? (
            <LoadError what="The license" error={one.error} onRetry={() => void one.refetch()} />
          ) : (
            <p className="mf-licensing-hint" role={chosen ? "status" : undefined}>
              {chosen ? "Loading the license…" : "Pick a license to see it here."}
            </p>
          )}
        </div>
      </div>
    </AdminPage>
  );
}
