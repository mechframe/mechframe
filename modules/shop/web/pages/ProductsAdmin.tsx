// Marketplace › Products, /admin/shop/products (`dev plans/contracts/marketplace.md`
// §2 B; VM Website's AdminProducts board): the note while the Marketplace isn't
// open, the chips by category, and the table of products with their picture,
// category, who handles each (shop ships it; another module delivers it), price,
// stock and state. Add product opens the editor. The board's Import isn't built
// (§6: WooCommerce holds only its samples).
import { useInfiniteQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router";

import { Accordion, AdminPage, Attention, Button, Card, Chip, EmptyState, LoadError, Pill, Table, useApiQuery as useKernelQuery, useSession, type Column } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { ADMIN_PRODUCTS, CATEGORY, NEW, PAYMENTS_MANAGE, PAYMENTS_PAGE, PRODUCTS_PAGE, STATUS_WORDS, TERMS, priceOf, stockOf, type AdminProductRow } from "../admin";
import { MANAGE_PRODUCTS, api, useApiQuery } from "../api";
import { useShopStatus } from "../reads";
import "../shop.css";

function Thumb({ row }: { row: AdminProductRow }) {
  return row.picture ? (
    <Picture image={{ ...row.picture, decorative: true }} sizes="40px" className="mf-shop-thumb" />
  ) : (
    <span className="mf-shop-thumb" aria-hidden="true" />
  );
}

export default function ProductsAdmin() {
  const session = useSession();
  const mayPayments = session.status === "signed-in" && session.can(PAYMENTS_MANAGE);
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const category = search.get("category") ?? "";
  const status = useShopStatus();
  const categories = useKernelQuery("get", TERMS, { params: { query: { vocabulary: CATEGORY } } });
  const query = category ? { category } : {};
  const listed = useInfiniteQuery({
    queryKey: ["get", ADMIN_PRODUCTS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(ADMIN_PRODUCTS, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the products.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  // A live product, so the note can say what's left to open the Marketplace.
  const anyLive = useApiQuery("get", "/api/shop/products", {});
  const rows = listed.data?.pages.flatMap((page) => page.items) ?? [];
  const terms = categories.data?.items ?? [];
  const currency = status.data?.currency ?? "usd";
  const hasLive = (anyLive.data?.items.length ?? 0) > 0;

  const columns: Column<AdminProductRow>[] = [
    // SP5: one head over the picture and the name, as the board's colspan draws it. One cell holds
    // both, so the picture takes no share of the table's spare width, and a screen reader names
    // the row by the product alone (the picture is decorative).
    {
      key: "product",
      header: "Product",
      cell: (row) => (
        <span className="mf-shop-product">
          <Thumb row={row} />
          <Link className="mf-shop-row-link" to={`${PRODUCTS_PAGE}/${row.id}`}>
            {row.title}
          </Link>
        </span>
      ),
    },
    { key: "category", header: "Category", cell: (row) => <span className="mf-shop-cell">{row.category?.label ?? "None"}</span> },
    {
      key: "handled",
      header: "Handled by",
      cell: (row) => (
        <span className="mf-shop-codes">
          {row.handled_by.map((each) => (
            <code key={each} className="mf-shop-code">
              {each}
            </code>
          ))}
        </span>
      ),
    },
    { key: "price", header: "Price", cell: (row) => <span className="mf-shop-cell">{priceOf(row, currency)}</span> },
    { key: "stock", header: "Stock", cell: (row) => <span className="mf-shop-cell">{stockOf(row)}</span> },
    {
      key: "status",
      header: "Status",
      align: "end",
      cell: (row) => <Pill tone={STATUS_WORDS[row.status].tone}>{STATUS_WORDS[row.status].words}</Pill>,
    },
  ];

  const lead = terms.length
    ? `Everything the Marketplace sells, across its ${terms.length === 1 ? "1 category" : `${String(terms.length)} categories`}.`
    : "Everything the Marketplace sells.";
  const closedWhy = hasLive
    ? "Visitors see it's opening soon until it's open on Payments: connect Stripe, place an order to check it, then open it."
    : "Visitors see it's opening soon. Publish a product, then open the Marketplace on Payments once Stripe is connected.";

  function filter(slug: string) {
    setSearch(slug ? { category: slug } : {}, { replace: true });
  }

  return (
    <AdminPage
      page="Products"
      title="Products"
      lead={lead}
      actions={
        session.status === "signed-in" && session.can(MANAGE_PRODUCTS) ? (
          <Button
            variant="primary"
            icon="plus"
            onClick={() => {
              void navigate(`${PRODUCTS_PAGE}/${NEW}`);
            }}
          >
            Add product
          </Button>
        ) : null
      }
    >
      {status.data && !status.data.open ? (
        <Attention tone="warning" what="The marketplace isn't live" why={closedWhy} {...(mayPayments ? { action: { label: "Go to Payments", to: PAYMENTS_PAGE } } : {})} />
      ) : null}
      <div className="mf-shop-chips mf-shop-categories" role="group" aria-label="Show">
        <Chip
          pressed={category === ""}
          onPressedChange={() => {
            filter("");
          }}
        >
          All
        </Chip>
        {terms.map((each) => (
          <Chip
            key={each.slug}
            pressed={category === each.slug}
            onPressedChange={() => {
              filter(each.slug);
            }}
          >
            {each.label}
          </Chip>
        ))}
      </div>
      {listed.error && !listed.data ? (
        <LoadError what="The products" error={listed.error} onRetry={() => void listed.refetch()} />
      ) : listed.data ? (
        <div className="mf-shop-stack mf-shop-products">
          <Card flush>
            <Table
            caption="Products"
            captionHidden
            columns={columns}
            rows={rows}
            rowKey={(row) => row.id}
            rowHeader="product"
            empty={
              <EmptyState title={category ? "No products in this category yet" : "No products yet"}>
                {category ? "Pick All to see every product." : "Add product puts up the first: its price, its stock and whether it ships."}
              </EmptyState>
            }
            />
          </Card>
          {listed.isFetchNextPageError ? (
            <LoadError what="The next products" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
          ) : listed.error ? (
            <LoadError what="The products" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : listed.hasNextPage ? (
            <div>
              <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
                Load more
              </Button>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="mf-shop-hint" role="status">
          Loading the products…
        </p>
      )}
      {/* SP9: the kit's Accordion, as Orders' Shipping rates. */}
      <div className="mf-shop-handled">
        <Accordion id="shop-handled" title="How products are handled" meta="Shop ships; other modules deliver">
          <p>
            A variant that ships is the shop&rsquo;s: the buyer gives an address on Stripe&rsquo;s page, and Orders marks it shipped. A variant that
            delivers a thing, a download&rsquo;s file, is handed to the module that gives it once the order is paid. Stock is held while someone
            pays, so a one-of-one never sells twice.
          </p>
        </Accordion>
      </div>
    </AdminPage>
  );
}
