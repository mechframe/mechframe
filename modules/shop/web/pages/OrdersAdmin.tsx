// Marketplace › Orders, /admin/shop/orders (`dev plans/contracts/marketplace.md`
// §2 B; VM Website's AdminOrders board): the note while orders wait to ship, with
// Ship the oldest; a search and the chips All, To ship, Shipped, Digital and
// Refunded; the table of orders; and the order chosen beside it, at its own
// address (`/admin/shop/orders/<id>`), the view and search kept. Export saves
// what the view and search show as CSV. The shipping rates are folded under.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router";

import { Accordion, AdminPage, Attention, Button, Card, Chip, EmptyState, LoadError, Pill, SearchBox, Table, failureWords, useToast, when, type Column } from "@/kernel";

import { ADMIN_ORDER, ADMIN_ORDERS, ORDERS_EXPORT, ORDERS_PAGE, VIEWS, ago, daysSince, deliveryOf, isView, numberOf, paymentOf, type AdminOrderRow, type OrderView } from "../admin";
import { api, money, useApiQuery } from "../api";
import { OrderPanel } from "../components/OrderPanel";
import { RatesEditor } from "../components/RatesEditor";
import "../shop.css";

function waiting(count: number): string {
  return count === 1 ? "1 order is waiting to ship" : `${String(count)} orders are waiting to ship`;
}

/** Saves `text` as a file the browser downloads. */
function download(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 0);
}

export default function OrdersAdmin() {
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const chosen = useParams().id ?? "";
  const [search, setSearch] = useSearchParams();
  const asked = search.get("view");
  const view: OrderView | "" = isView(asked) ? asked : "";
  const q = search.get("q") ?? "";
  const [typed, setTyped] = useState(q);
  const [exporting, setExporting] = useState(false);
  // The box follows the address when it changes (a chip, Back): only on a new one.
  const [seenQ, setSeenQ] = useState(q);
  if (seenQ !== q) {
    setSeenQ(q);
    setTyped(q);
  }
  const query = { ...(view ? { view } : {}), ...(q ? { q } : {}) };
  const listed = useInfiniteQuery({
    queryKey: ["get", ADMIN_ORDERS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(ADMIN_ORDERS, {
        params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } },
      });
      if (!data) throw new Error("The site answered without the orders.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const one = useApiQuery("get", ADMIN_ORDER, { params: { path: { order_id: chosen } } }, { enabled: chosen !== "" });
  const first = listed.data?.pages[0];
  const rows = listed.data?.pages.flatMap((page) => page.items) ?? [];
  const oldest = first?.oldest_to_ship ?? null;
  const toShip = first?.counts.to_ship ?? 0;

  function choose(id: string) {
    void navigate({ pathname: id ? `${ORDERS_PAGE}/${id}` : ORDERS_PAGE, search: location.search });
  }

  function show(next: { view?: string; q?: string }) {
    const wanted = { view: next.view ?? view, q: next.q ?? q };
    const params: Record<string, string> = {};
    if (wanted.view) params.view = wanted.view;
    if (wanted.q) params.q = wanted.q;
    setSearch(params, { replace: true });
  }

  async function exported() {
    setExporting(true);
    try {
      const { data } = await api.GET(ORDERS_EXPORT, { params: { query } });
      if (!data) throw new Error("The site answered without the orders.");
      download(data.filename, data.csv);
    } catch (error) {
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
    } finally {
      setExporting(false);
    }
  }

  const columns: Column<AdminOrderRow>[] = [
    {
      key: "order",
      header: "Order",
      cell: (row) => (
        <span className="mf-shop-order-cell">
          <button
            type="button"
            className="mf-shop-pick"
            aria-pressed={row.id === chosen}
            onClick={() => {
              choose(row.id);
            }}
          >
            {numberOf(row)}
          </button>
          <span className="mf-shop-quiet">{when(row.paid_at ?? row.created_at)}</span>
        </span>
      ),
    },
    {
      key: "customer",
      header: "Customer",
      cell: (row) => (
        <span className="mf-shop-words">
          <span className="mf-shop-strong">{row.name ?? row.email ?? "Someone"}</span>
          <span className="mf-shop-quiet">{row.member ? "Member" : "Guest"}</span>
        </span>
      ),
    },
    { key: "items", header: "Items", cell: (row) => <span className="mf-shop-cell mf-shop-items">{row.summary}</span> },
    { key: "total", header: "Total", cell: (row) => <span className="mf-shop-strong">{row.total === null ? "Not paid" : money(row.total, row.currency)}</span> },
    {
      key: "payment",
      header: "Payment",
      cell: (row) => {
        const said = paymentOf(row);
        return <Pill tone={said.tone}>{said.words}</Pill>;
      },
    },
    {
      key: "delivery",
      header: "Delivery",
      cell: (row) => {
        const said = deliveryOf(row);
        return said ? <Pill tone={said.tone}>{said.words}</Pill> : null;
      },
    },
  ];

  return (
    <AdminPage
      page="Orders"
      title="Orders"
      lead="Everything bought in the Marketplace. Pick an order to ship it, refund it or resend its email."
      actions={
        <Button disabled={exporting} onClick={() => void exported()}>
          Export
        </Button>
      }
    >
      {toShip > 0 ? (
        <Attention
          tone="warning"
          what={waiting(toShip)}
          why={`The oldest was paid ${ago(daysSince(oldest?.paid_at))}. Customers get an email with tracking once you mark it shipped.`}
          {...(oldest ? { action: { label: "Ship the oldest", to: `${ORDERS_PAGE}/${oldest.id}?view=to_ship` } } : {})}
        />
      ) : null}
      <div className="mf-shop-filters">
        <form
          role="search"
          className="mf-shop-search"
          onSubmit={(event) => {
            event.preventDefault();
            show({ q: typed.trim() });
          }}
        >
          <SearchBox
            label="Search orders, names or emails"
            value={typed}
            maxLength={200}
            onChange={(event) => {
              setTyped(event.target.value);
            }}
          />
        </form>
        <div className="mf-shop-chips" role="group" aria-label="Show">
          {VIEWS.map((each) => (
            <Chip
              key={each.label}
              pressed={view === each.view}
              onPressedChange={() => {
                show({ view: each.view });
              }}
            >
              {each.label}
            </Chip>
          ))}
        </div>
      </div>
      <div className="mf-shop-orders">
        <div className="mf-shop-stack mf-shop-order-list">
          {listed.error && !listed.data ? (
            <LoadError what="The orders" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : listed.data ? (
            <>
              <Card flush>
                <Table
                caption="Orders"
                captionHidden
                columns={columns}
                rows={rows}
                rowKey={(row) => row.id}
                rowHeader="order"
                empty={
                  <EmptyState title={q ? "No orders match" : view ? "No orders here" : "No orders yet"}>
                    {q ? `Nothing matches “${q}”.` : view ? "Pick All to see every order." : "Orders show here once someone checks out."}
                  </EmptyState>
                }
                />
              </Card>
              {listed.isFetchNextPageError ? (
                <LoadError what="The next orders" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
              ) : listed.error ? (
                <LoadError what="The orders" error={listed.error} onRetry={() => void listed.refetch()} />
              ) : listed.hasNextPage ? (
                <div>
                  <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
                    Load more
                  </Button>
                </div>
              ) : null}
            </>
          ) : (
            <p className="mf-shop-hint" role="status">
              Loading the orders…
            </p>
          )}
        </div>
        <div className="mf-shop-side">
          {chosen && one.data ? (
            <Card>
              <OrderPanel key={one.data.id} order={one.data} />
            </Card>
          ) : chosen && one.error ? (
            <LoadError what="The order" error={one.error} onRetry={() => void one.refetch()} />
          ) : chosen ? (
            <p className="mf-shop-hint" role="status">
              Loading the order…
            </p>
          ) : (
            <p className="mf-shop-hint">Pick an order to see it here.</p>
          )}
        </div>
      </div>
      <div className="mf-shop-rates-section">
        <Accordion id="shop-rates" title="Shipping rates" meta="Where things ship, what it costs and how long it takes">
          <RatesEditor />
        </Accordion>
      </div>
    </AdminPage>
  );
}
