// Chargebacks, /admin/chargebacks (`dev plans/contracts/chargebacks.md` §4): each payment a
// buyer's bank took back or asks about, the ones waiting for an answer first, the soonest at
// the top. One opens on a page of its own.
import { useInfiniteQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { AdminPage, Button, Card, EmptyState, LoadError, Pill, Table, TimeAgo, when, type Column } from "@/kernel";

import { DISPUTES, PAGE, api, standing, type DisputeRow } from "../api";
import { StripeTells } from "../components/StripeTells";
import "../chargebacks.css";

const COLUMNS: readonly Column<DisputeRow>[] = [
  {
    key: "payment",
    header: "Payment",
    cell: (row) => (
      <span className="mf-chargebacks-words">
        <Link className="mf-chargebacks-link" to={`${PAGE}/${row.id}`}>
          {row.money}
          {row.test ? " (test)" : ""}
        </Link>
        <span className="mf-chargebacks-quiet">{row.sold ?? "The site can't say what was bought"}</span>
      </span>
    ),
  },
  {
    key: "stands",
    header: "How it stands",
    cell: (row) => {
      const { tone, label } = standing(row);
      return <Pill tone={tone}>{label}</Pill>;
    },
  },
  { key: "says", header: "What the buyer told their bank", cell: (row) => row.says },
  {
    key: "when",
    header: "Answer by",
    cell: (row) =>
      row.answerable && row.due_by ? (
        <span className="mf-chargebacks-words">
          <span className="mf-chargebacks-strong">{when(row.due_by)}</span>
          {row.staged_at ? <span className="mf-chargebacks-quiet">In Stripe, not sent</span> : null}
        </span>
      ) : (
        <span className="mf-chargebacks-quiet">
          {row.closed_at ? "Closed " : "Opened "}
          <TimeAgo at={row.closed_at ?? row.opened_at} />
        </span>
      ),
  },
];

export default function AdminChargebacks() {
  const read = useInfiniteQuery({
    queryKey: ["get", DISPUTES, {}, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(DISPUTES, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw new Error("The site answered without the chargebacks.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const rows = read.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <AdminPage page="Chargebacks" title="Chargebacks" lead="When a buyer asks their bank for the money back, the bank asks you why it shouldn't. The site gathers the proof, and you send it.">
      <div className="mf-chargebacks">
        <StripeTells />
        {read.error && !read.data ? (
          <LoadError what="The chargebacks" error={read.error} onRetry={() => void read.refetch()} />
        ) : read.isPending ? (
          <p className="mf-chargebacks-quiet" role="status">
            Loading the chargebacks…
          </p>
        ) : rows.length === 0 ? (
          <Card>
            <EmptyState title="No chargebacks">If a buyer&rsquo;s bank ever takes a payment back, it&rsquo;s here with what to do, and you&rsquo;re told.</EmptyState>
          </Card>
        ) : (
          <Card flush>
            <Table caption="The chargebacks, the ones waiting for your answer first" captionHidden columns={COLUMNS} rows={rows} rowKey={(row) => row.id} rowHeader="payment" stacks />
          </Card>
        )}
        {read.isFetchNextPageError ? (
          <LoadError what="The older ones" error={read.error} onRetry={() => void read.fetchNextPage()} />
        ) : read.error && read.data ? (
          <LoadError what="The chargebacks" error={read.error} onRetry={() => void read.refetch()} />
        ) : read.hasNextPage ? (
          <Button disabled={read.isFetchingNextPage} onClick={() => void read.fetchNextPage()}>
            {read.isFetchingNextPage ? "Loading…" : "Show more"}
          </Button>
        ) : null}
      </div>
    </AdminPage>
  );
}
