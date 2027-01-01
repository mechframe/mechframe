/**
 * shop 0.1.1's admin (`dev plans/contracts/marketplace.md` §2 B and §7: "Vitest for
 * the cart and the editor"; VM Website's AdminProducts and AdminOrders boards):
 * Marketplace › Products with its note, chips and rows; the product editor's save,
 * its 409 and its refused delete; Orders with its note, an order's panel, shipping,
 * the refund it asks about first and other modules' actions; and the rates.
 * Every answer comes from a fetch that answers by method and path.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { defineModule, type OrderActionPartProps } from "@/kernel";
import { renderApp, testUser } from "@/kernel/testing";

import { amountFrom, deliveryOf, itemsOf, paymentOf, priceOf, stockOf, type AdminOrder, type AdminOrderRow, type AdminProduct, type AdminProductRow } from "../../web/admin";
import { blank, body, created, problems, tagsFrom, type Form } from "../../web/editing";
import { countriesFrom } from "../../web/components/RatesEditor";
import shop from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const P = "11111111-1111-4111-8111-111111111111";
const V = "21111111-1111-4111-8111-111111111111";
const O = "31111111-1111-4111-8111-111111111111";
const D = "41111111-1111-4111-8111-111111111111";
const FILE = "51111111-1111-4111-8111-111111111111";
const STATUS = { open: true, currency: "usd", path: "/shop" };
const CATEGORIES = {
  vocabulary: { key: "shop_category", label: "Categories", hierarchical: false },
  items: [
    { id: "c1", vocabulary: "shop_category", slug: "cds", label: "CDs", parent_id: null, position: 0 },
    { id: "c2", vocabulary: "shop_category", slug: "vinyl", label: "Vinyl", parent_id: null, position: 1 },
  ],
  next_cursor: null,
};
const TAGS = { vocabulary: { key: "shop_tag", label: "Tags", hierarchical: false }, items: [], next_cursor: null };

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const url = new URL(request.url);
      const all: Answers = {
        "GET /api/shop/status": { status: 200, body: STATUS },
        "GET /api/shop/products": { status: 200, body: { items: [], next_cursor: null } },
        "GET /api/kernel/terms": { status: 200, body: url.searchParams.get("vocabulary") === "shop_tag" ? TAGS : CATEGORIES },
        "GET /api/shop/admin/refs": { status: 200, body: { items: url.searchParams.get("for") === "delivers" ? [] : [{ type: "discography.release", label: "Releases" }] } },
        ...answers,
      };
      const found = all[`${request.method} ${url.pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

function problem(status: number, code: string, detail: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...extra } };
}

async function json(request: Request | undefined): Promise<Record<string, unknown>> {
  if (!request) throw new Error("Nothing was sent.");
  return (await request.json()) as Record<string, unknown>;
}

const owner = testUser({
  roles: ["member", "owner"],
  second_factor: true,
  permissions: ["shop.product.manage", "shop.order.manage", "payments.settings.manage", "kernel.taxonomy.manage", "media.image.upload"],
});
const editor = testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["shop.product.manage"] });

function row(overrides: Partial<AdminProductRow> = {}): AdminProductRow {
  return {
    id: P,
    title: "Unified Vibration",
    slug: "unified-vibration",
    status: "published",
    publish_at: null,
    published_at: "2026-12-01T12:00:00+00:00",
    price: 1500,
    available: 7,
    stock: 8,
    variants: 2,
    ships: true,
    preorder: false,
    handled_by: ["shop", "downloads"],
    category: { slug: "cds", label: "CDs" },
    picture: null,
    path: "/shop/product/unified-vibration",
    updated_at: "2026-12-01T12:00:00+00:00",
    ...overrides,
  };
}

function product(overrides: Partial<AdminProduct> = {}): AdminProduct {
  return {
    id: P,
    version: 1,
    title: "Unified Vibration",
    slug: "unified-vibration",
    line: "",
    description: "",
    status: "draft",
    publish_at: null,
    published_at: null,
    category: null,
    tags: [],
    pictures: [],
    about: null,
    variants: [{ id: V, label: "CD", price: 1500, stock: 10, held: 0, preorder: false, ships: true, delivers: [], sold: false }],
    path: "/shop/product/unified-vibration",
    sold: false,
    created_at: "2026-12-01T12:00:00+00:00",
    updated_at: "2026-12-01T12:00:00+00:00",
    ...overrides,
  };
}

function orderRow(overrides: Partial<AdminOrderRow> = {}): AdminOrderRow {
  return {
    id: O,
    number: 1001,
    status: "paid",
    fulfilment: "to_ship",
    name: "Ada Buyer",
    email: "ada@example.test",
    items: 1,
    summary: "Unified Vibration, CD",
    ships: true,
    member: false,
    refund_asked: false,
    held: false,
    lost: false,
    total: 2000,
    currency: "usd",
    live: false,
    created_at: "2026-12-01T12:00:00+00:00",
    paid_at: "2026-12-01T12:05:00+00:00",
    ...overrides,
  };
}

function order(overrides: Partial<AdminOrder> = {}): AdminOrder {
  return {
    id: O,
    number: 1001,
    status: "paid",
    fulfilment: "to_ship",
    name: "Ada Buyer",
    email: "ada@example.test",
    address: { line1: "1 Harbour Street", line2: null, city: "Boston", state: "MA", postal_code: "02110", country: "US" },
    rate_label: "Standard",
    card_last4: "4242",
    country: "US",
    live: false,
    currency: "usd",
    subtotal: 1500,
    shipping: 500,
    tax: 0,
    total: 2000,
    tracking: null,
    picture: null,
    lines: [{ id: "l1", variant_id: V, product_id: P, title: "Unified Vibration", variant_label: "CD", unit_price: 1500, quantity: 1, ships: true, delivers: [] }],
    user_id: null,
    created_at: "2026-12-01T12:00:00+00:00",
    paid_at: "2026-12-01T12:05:00+00:00",
    receipt_at: "2026-12-01T12:05:10+00:00",
    shipped_at: null,
    refunded_at: null,
    refund_asked_at: null,
    held_at: null,
    lost: false,
    refundable: true,
    ...overrides,
  };
}

function orders(items: AdminOrderRow[], extra: Record<string, unknown> = {}) {
  return { items, next_cursor: null, counts: { to_ship: 2, shipped: 0, digital: 0, refunded: 0 }, oldest_to_ship: { id: O, number: 1001, paid_at: "2026-12-02T12:00:00+00:00" }, ...extra };
}

// --- the words ---------------------------------------------------------------------------------

describe("how the boards say things", () => {
  it("says a product's price and stock as the Products board does", () => {
    expect(priceOf(row(), "usd")).toBe("From $15.00");
    expect(priceOf(row({ variants: 1 }), "usd")).toBe("$15.00");
    expect(stockOf(row())).toBe("7");
    expect(stockOf(row({ preorder: true }))).toBe("Pre-order");
    expect(stockOf(row({ stock: null, available: null }))).toBe("Unlimited");
    expect(stockOf(row({ stock: 1, available: 1, variants: 1 }))).toBe("1 of 1");
    expect(stockOf(row({ stock: 1, available: 0, variants: 1 }))).toBe("Sold out");
  });

  it("says an order's payment and delivery as the Orders board does", () => {
    expect(paymentOf(orderRow())).toEqual({ tone: "success", words: "Paid" });
    expect(deliveryOf(orderRow())).toEqual({ tone: "warning", words: "To ship" });
    expect(deliveryOf(orderRow({ fulfilment: "shipped" }))?.words).toBe("Shipped");
    expect(deliveryOf(orderRow({ fulfilment: "none" }))?.words).toBe("Delivered");
    expect(paymentOf(orderRow({ status: "refunded" })).words).toBe("Refunded");
    expect(deliveryOf(orderRow({ status: "refunded" }))?.words).toBe("Not shipped");
    // A refund leaves nothing to ship (fulfilment none): one that would have shipped never did.
    expect(deliveryOf(orderRow({ status: "refunded", fulfilment: "none", ships: true }))?.words).toBe("Not shipped");
    expect(deliveryOf(orderRow({ status: "refunded", fulfilment: "none", ships: false }))?.words).toBe("Withdrawn");
    expect(paymentOf(orderRow({ refund_asked: true })).words).toBe("Refunding");
    // Decision 0153: the buyer's bank took the payment back while it looks into it.
    expect(paymentOf(orderRow({ held: true }))).toEqual({ tone: "danger", words: "With their bank" });
    expect(deliveryOf(orderRow({ held: true }))).toEqual({ tone: "warning", words: "On hold" });
    expect(deliveryOf(orderRow({ status: "refunded", held: true }))?.words).toBe("Not shipped");
    // The bank decided for the buyer: it isn't with their bank any more, nor waiting.
    expect(paymentOf(orderRow({ held: true, lost: true }))).toEqual({ tone: "neutral", words: "Chargeback lost" });
    expect(deliveryOf(orderRow({ held: true, lost: true }))).toEqual({ tone: "neutral", words: "Not shipped" });
    expect(deliveryOf(orderRow({ fulfilment: "none", held: true, lost: true }))).toEqual({ tone: "neutral", words: "Withdrawn" });
    expect(deliveryOf(orderRow({ fulfilment: "shipped", held: true, lost: true }))?.words).toBe("Shipped");
    expect(deliveryOf(orderRow({ status: "pending", fulfilment: "none" }))).toBeNull();
    expect(itemsOf([{ title: "Badge tee", variant_label: "M", quantity: 2 }, { title: "Catalyst", variant_label: "CD", quantity: 1 }])).toBe("2 × Badge tee, M; Catalyst, CD");
  });

  it("reads a price as typed, in cents", () => {
    expect(amountFrom("15")).toBe(1500);
    expect(amountFrom("$15.5")).toBe(1550);
    expect(amountFrom("1,200.00")).toBe(120000);
    expect(amountFrom("15.555")).toBeNull();
    expect(amountFrom("free")).toBeNull();
    expect(countriesFrom("us, ca")).toEqual(["US", "CA"]);
    expect(countriesFrom("USA")).toBeNull();
  });

  it("checks a product and sends it as the server takes it", () => {
    const form: Form = { ...blank(), title: "Catalyst", tags: tagsFrom("CD, Parental Advisory, cd", []) };
    const [variant] = form.variants;
    if (!variant) throw new Error("A new product has a variant.");
    expect(Object.keys(problems(form, true))).toEqual(["variant", "variants"]);
    form.variants = [{ ...variant, label: "CD", price: "15", stock: "" }];
    expect(problems(form, true)).toEqual({});
    expect(created(form, false)).toEqual({
      title: "Catalyst",
      line: "",
      description: "",
      tags: ["cd", "parental-advisory"],
      images: [],
      variants: [{ label: "CD", price: 1500, stock: null, preorder: false, ships: true, delivers: [] }],
    });
    expect(body({ ...form, category: "" }, ["category", "about"])).toEqual({ category: null, about: null });
    expect(problems({ ...form, variants: [{ ...variant, label: "CD", price: "15", stock: "1", held: 2 }] }, true).variant).toEqual({
      [variant.key]: { stock: "Checkouts under way hold 2: it can't be less." },
    });
  });
});

// --- Products ----------------------------------------------------------------------------------

describe("Marketplace › Products", () => {
  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    let up = false;
    routed({
      "GET /api/shop/admin/products": (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { items: [row()], next_cursor: "next" } } : up ? { status: 200, body: { items: [row({ id: "2", title: "Night Drive" })], next_cursor: null } } : problem(500, "kernel.internal", "Broken."),
    });
    renderApp({ path: "/admin/shop/products", modules: [shop], session: owner });

    await userEvent.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByText("The next products couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Unified Vibration/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();

    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("row", { name: /Night Drive/ })).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Unified Vibration/ })).toBeInTheDocument();
    expect(screen.queryByText("The next products couldn't be loaded.")).toBeNull();
  });

  it("lists the products as the board draws them, each opening its editor", async () => {
    routed({ "GET /api/shop/admin/products": { status: 200, body: { items: [row(), row({ id: "2", title: "Night Drive", status: "draft", handled_by: ["downloads"], ships: false, stock: null, available: null, variants: 1, category: null })], next_cursor: null } } });
    renderApp({ path: "/admin/shop/products", modules: [shop], session: owner });

    const table = await screen.findByRole("table", { name: "Products" });
    const first = within(table).getByRole("row", { name: /Unified Vibration/ });
    expect(first).toHaveTextContent("CDs");
    expect(first).toHaveTextContent("shopdownloads");
    expect(first).toHaveTextContent("From $15.00");
    expect(first).toHaveTextContent("Live");
    expect(within(table).getByRole("row", { name: /Night Drive/ })).toHaveTextContent("Unlimited");
    expect(within(first).getByRole("link", { name: "Unified Vibration" })).toHaveAttribute("href", `/admin/shop/products/${P}`);
    expect(screen.getByText("Everything the Marketplace sells, across its 2 categories.")).toBeInTheDocument();
    expect(screen.queryByText("The marketplace isn't live")).not.toBeInTheDocument();
  });

  it("heads the picture and the name together as Product, each row named by its product alone (SP5)", async () => {
    const picture = { id: FILE, url: "https://cdn.example.test/cd.jpg", width: 400, height: 400, alt: "The CD's sleeve", srcset: "" };
    routed({ "GET /api/shop/admin/products": { status: 200, body: { items: [row({ picture })], next_cursor: null } } });
    renderApp({ path: "/admin/shop/products", modules: [shop], session: owner });

    const table = await screen.findByRole("table", { name: "Products" });
    expect(within(table).getAllByRole("columnheader").map((each) => each.textContent)).toEqual(["Product", "Category", "Handled by", "Price", "Stock", "Status"]);
    const named = within(table).getByRole("rowheader", { name: "Unified Vibration" });
    // One cell holds the picture and the name, so the row's cells match the heads.
    expect(named.querySelector(".mf-shop-thumb")).not.toBeNull();
    expect(within(named).getByRole("link", { name: "Unified Vibration" })).toBeInTheDocument();
    const first = within(table).getByRole("row", { name: /Unified Vibration/ });
    expect(within(first).getAllByRole("cell").length + within(first).getAllByRole("rowheader").length).toBe(6);
  });

  it("folds How products are handled as the kit's Accordion, its line beside the title while shut (SP9)", async () => {
    routed({ "GET /api/shop/admin/products": { status: 200, body: { items: [row()], next_cursor: null } } });
    renderApp({ path: "/admin/shop/products", modules: [shop], session: owner });

    const title = await screen.findByRole("heading", { name: "How products are handled" });
    const section = title.closest("details");
    expect(section).toHaveClass("mf-accordion");
    expect(section).not.toHaveAttribute("open");
    expect(within(section as HTMLElement).getByText("Shop ships; other modules deliver")).toHaveClass("mf-accordion-meta");
    expect(within(section as HTMLElement).getByText(/A variant that ships is the shop.s/)).toBeInTheDocument();
  });

  it("asks for one category when its chip is pressed", async () => {
    const sent = routed({ "GET /api/shop/admin/products": { status: 200, body: { items: [], next_cursor: null } } });
    renderApp({ path: "/admin/shop/products", modules: [shop], session: owner });

    await userEvent.click(await screen.findByRole("button", { name: "Vinyl" }));
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("category") === "vinyl")).toBe(true);
    });
    expect(await screen.findByText("No products in this category yet")).toBeInTheDocument();
  });

  it("says the Marketplace isn't live, sending only the owner to Payments", async () => {
    routed({
      "GET /api/shop/status": { status: 200, body: { ...STATUS, open: false } },
      "GET /api/shop/admin/products": { status: 200, body: { items: [], next_cursor: null } },
    });
    const { unmount } = renderApp({ path: "/admin/shop/products", modules: [shop], session: owner });
    expect(await screen.findByText("The marketplace isn't live")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Payments" })).toHaveAttribute("href", "/admin/payments");
    unmount();

    renderApp({ path: "/admin/shop/products", modules: [shop], session: editor });
    expect(await screen.findByText("The marketplace isn't live")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Go to Payments" })).not.toBeInTheDocument();
  });

  it("asks for an order to check it before opening, a word true with a test key or a live one", async () => {
    routed({
      "GET /api/shop/status": { status: 200, body: { ...STATUS, open: false } },
      "GET /api/shop/products": { status: 200, body: { items: [{ slug: "catalyst" }], next_cursor: null } },
      "GET /api/shop/admin/products": { status: 200, body: { items: [], next_cursor: null } },
    });
    renderApp({ path: "/admin/shop/products", modules: [shop], session: owner });
    expect(
      await screen.findByText(
        "Visitors see it's opening soon until it's open on Payments: connect Stripe, place an order to check it, then open it.",
      ),
    ).toBeInTheDocument();
  });
});

// --- the editor --------------------------------------------------------------------------------

describe("the product editor", () => {
  it("saves a new product with what was typed, and moves to its own address", async () => {
    const sent = routed({
      "POST /api/shop/admin/products": { status: 201, body: product({ title: "Catalyst", slug: "catalyst" }) },
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ title: "Catalyst", slug: "catalyst" }) },
    });
    const { router } = renderApp({ path: "/admin/shop/products/new", modules: [shop], session: owner });

    // Marks past the common ones go from the address, as the server drops them.
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Ca\u20d7t\u1dc4");
    expect(screen.getByRole("textbox", { name: "Address" })).toHaveValue("cat");
    await userEvent.clear(screen.getByRole("textbox", { name: "Title" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Title" }), "Catalyst");
    expect(screen.getByRole("textbox", { name: "Address" })).toHaveValue("catalyst");
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "CD");
    await userEvent.type(screen.getByRole("textbox", { name: /^Price/ }), "15");
    await userEvent.type(screen.getByRole("textbox", { name: /^Stock/ }), "200");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "cds");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/shop/products/${P}`);
    });
    expect(await json(sent.find((each) => each.method === "POST" && each.url.endsWith("/admin/products")))).toEqual({
      title: "Catalyst",
      line: "",
      description: "",
      category: "cds",
      tags: [],
      images: [],
      variants: [{ label: "CD", price: 1500, stock: 200, preorder: false, ships: true, delivers: [] }],
    });
  });

  it("says Pictures once on its card, and still names the group for a screen reader", async () => {
    routed({});
    renderApp({ path: "/admin/shop/products/new", modules: [shop], session: owner });

    expect(await screen.findByRole("heading", { name: "Pictures" })).toBeVisible();
    const group = screen.getByRole("group", { name: "Pictures" });
    expect(group.querySelector("legend")).toHaveClass("mf-visually-hidden");
  });

  it("marks what's wrong before it sends anything", async () => {
    const sent = routed({});
    renderApp({ path: "/admin/shop/products/new", modules: [shop], session: owner });

    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Catalyst");
    await userEvent.type(screen.getByRole("textbox", { name: /^Price/ }), "free");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("A price such as 15 or 15.50.")).toBeInTheDocument();
    expect(screen.getByText("Name it: CD, Vinyl, Medium.")).toBeInTheDocument();
    expect(sent.some((each) => each.method === "POST")).toBe(false);
  });

  it("asks which to keep when someone else saved the same field first", async () => {
    const theirs = product({ version: 2, title: "Unified Vibration (CD)", updated_at: "2026-12-02T09:00:00+00:00" });
    routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product() },
      [`PATCH /api/shop/admin/products/${P}`]: problem(409, "shop.changed", "Someone saved this product since you opened it. Here is how it reads now.", { product: theirs }),
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Unified Vibration, signed");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    expect(within(asked).getByRole("group", { name: "Title" })).toHaveTextContent("Unified Vibration (CD)");
    expect(within(asked).getByRole("group", { name: "Title" })).toHaveTextContent("Unified Vibration, signed");
  });

  it("clears no category or tag for a name it can't use", async () => {
    // The beat editor's fault (CodeRabbit on #327), here too: each was saved as none at all, and "Saved." was said.
    const signed = { slug: "signed", label: "Signed" };
    const filed = product({ category: { slug: "albums", label: "Albums" }, tags: [signed] });
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: filed },
      [`PATCH /api/shop/admin/products/${P}`]: { status: 200, body: product({ version: 2, category: null, tags: [] }) },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const tags = await screen.findByRole("textbox", { name: /^Tags/ });
    await userEvent.clear(tags);
    await userEvent.type(tags, "夜");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "A new category…");
    const save = screen.getByRole("button", { name: "Save" });
    await userEvent.click(save);
    const category = await screen.findByRole("textbox", { name: "The new category's name" });
    expect(category).toHaveAccessibleDescription(/Name the new category, or pick None\./);
    expect(tags).toHaveAccessibleDescription(/A tag needs a letter from A to Z, or a digit\./);
    await userEvent.type(category, "中文");
    await userEvent.click(save);
    expect(category).toHaveAccessibleDescription(/Its name needs a letter from A to Z, or a digit\./);
    expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(0);

    // An empty box, and None, still clear them.
    await userEvent.clear(tags);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "None");
    await userEvent.click(save);
    await waitFor(() => {
      expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(1);
    });
    expect(await json(sent.find((each) => each.method === "PATCH"))).toEqual({ version: 1, category: null, tags: [] });
  });

  it("saves the rest when theirs is kept over a new category, and theirs is none", async () => {
    // CodeRabbit on #342: the name let go was still asked for, so nothing was saved and the question stayed.
    const cds = { slug: "cds", label: "CDs" };
    const theirs = product({ version: 2, category: null, updated_at: "2026-12-02T09:00:00+00:00" });
    let patches = 0;
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ category: cds }) },
      "POST /api/kernel/admin/terms": problem(409, "kernel.term_exists", "That term is there already."),
      [`PATCH /api/shop/admin/products/${P}`]: () => {
        patches += 1;
        return patches === 1
          ? problem(409, "shop.changed", "Someone saved this product since you opened it. Here is how it reads now.", { product: theirs })
          : { status: 200, body: product({ version: 3, title: "Catalyst", category: null }) };
      },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Catalyst");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "A new category…");
    await userEvent.type(screen.getByRole("textbox", { name: "The new category's name" }), "Books");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    await userEvent.click(within(within(asked).getByRole("group", { name: "Category" })).getByRole("radio", { name: "Use theirs" }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(patches).toBe(2);
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1])).toEqual({ version: 2, title: "Catalyst" });
    await waitFor(() => {
      expect(screen.queryByRole("textbox", { name: "The new category's name" })).not.toBeInTheDocument();
    });
  });

  it.each([
    ["the one it has", { slug: "cds", label: "CDs" }],
    ["none", null],
  ])("keeps a new category begun while a save is on its way, over %s", async (_, category) => {
    // CodeRabbit on #342: the answer closed the name's box, and the next save cleared the category.
    let answer = () => {};
    const answered = new Promise<void>((resolve) => {
      answer = resolve;
    });
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ category }) },
      [`PATCH /api/shop/admin/products/${P}`]: async () => {
        await answered;
        return { status: 200, body: product({ version: 2, title: "Catalyst", category }) };
      },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Catalyst");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(1);
    });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "A new category…");
    answer();
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "The new category's name" })).toBeInTheDocument();
  });

  it("keeps a new category's box open when the product comes off sale", async () => {
    // No category was sent, so the box is still yours: closed, the next save cleared the one it has.
    const cds = { slug: "cds", label: "CDs" };
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ category: cds, status: "published" }) },
      [`POST /api/shop/admin/products/${P}/unpublish`]: { status: 200, body: product({ version: 2, category: cds, status: "draft" }) },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Category" }), "A new category…");
    await userEvent.click(screen.getByRole("button", { name: "Unpublish" }));
    await waitFor(() => {
      expect(sent.some((each) => each.url.endsWith("/unpublish"))).toBe(true);
    });
    expect(await screen.findByRole("button", { name: "Publish" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "The new category's name" })).toBeInTheDocument();
  });

  it("closes the question when theirs is kept and nothing is left to save", async () => {
    // Portfolio's fault (CodeRabbit on #327), here too: "Saved." was said, and the question stayed.
    const theirs = product({ version: 2, title: "Unified Vibration (CD)", updated_at: "2026-12-02T09:00:00+00:00" });
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product() },
      [`PATCH /api/shop/admin/products/${P}`]: problem(409, "shop.changed", "Someone saved this product since you opened it. Here is how it reads now.", { product: theirs }),
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Unified Vibration, signed");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    await userEvent.click(within(asked).getByRole("radio", { name: "Use theirs" }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(screen.queryByRole("group", { name: "Saved by someone else since you opened it" })).not.toBeInTheDocument();
    });
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Unified Vibration (CD)");
    expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(1);
  });

  it("shows the tags a merge brought in, keeping a title typed meanwhile", async () => {
    // They tagged it; you changed only the title: theirs, with yours on top, saved again (Codex on #222).
    const signed = { slug: "signed", label: "Signed" };
    const theirs = product({ version: 2, tags: [signed], updated_at: "2026-12-02T09:00:00+00:00" });
    let patches = 0;
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product() },
      // Their tag is made already.
      "POST /api/kernel/admin/terms": problem(409, "kernel.term_exists", "That term is there already."),
      [`PATCH /api/shop/admin/products/${P}`]: () => {
        patches += 1;
        return patches === 1
          ? problem(409, "shop.changed", "Someone saved this product since you opened it. Here is how it reads now.", { product: theirs })
          : { status: 200, body: product({ version: 3, title: "Unified Vibration, signed", tags: [signed] }) };
      },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Unified Vibration, signed");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(patches).toBe(2);
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1])).toEqual({ version: 2, title: "Unified Vibration, signed" });
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: /^Tags/ })).toHaveValue("Signed");
    });
  });

  it("keeps what's typed while a new product is being made", async () => {
    // CodeRabbit on #222: the move to its own address mustn't start the form again from the answer.
    let answer = () => {};
    const answered = new Promise<void>((resolve) => {
      answer = resolve;
    });
    const sent = routed({
      "POST /api/shop/admin/products": async () => {
        await answered;
        return { status: 201, body: product({ title: "Catalyst", slug: "catalyst" }) };
      },
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ title: "Catalyst", slug: "catalyst" }) },
    });
    const { router } = renderApp({ path: "/admin/shop/products/new", modules: [shop], session: owner });

    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Catalyst");
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "CD");
    await userEvent.type(screen.getByRole("textbox", { name: /^Price/ }), "15");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "POST" && each.url.endsWith("/admin/products"))).toBe(true);
    });
    await userEvent.type(screen.getByRole("textbox", { name: /^One line/ }), "Signed, 300 pressed");
    answer();

    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/shop/products/${P}`);
    });
    // The move renders as a transition: let it land before looking.
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 50));
    });
    expect(screen.getByRole("textbox", { name: /^One line/ })).toHaveValue("Signed, 300 pressed");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("starts a new product afresh after making one", async () => {
    routed({
      "POST /api/shop/admin/products": { status: 201, body: product({ title: "Catalyst", slug: "catalyst" }) },
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ title: "Catalyst", slug: "catalyst" }) },
    });
    const { router } = renderApp({ path: "/admin/shop/products/new", modules: [shop], session: owner });

    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Catalyst");
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "CD");
    await userEvent.type(screen.getByRole("textbox", { name: /^Price/ }), "15");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/shop/products/${P}`);
    });
    await act(async () => {
      await router.navigate("/admin/shop/products/new");
    });
    expect(await screen.findByRole("heading", { name: "New product", level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("");
  });

  it("keeps an edit made while it asks which to keep", async () => {
    // CodeRabbit on #222: what's typed while the question is open is yours too.
    const theirs = product({ version: 2, title: "Unified Vibration (CD)", updated_at: "2026-12-02T09:00:00+00:00" });
    let patches = 0;
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product() },
      [`PATCH /api/shop/admin/products/${P}`]: () => {
        patches += 1;
        return patches === 1
          ? problem(409, "shop.changed", "Someone saved this product since you opened it. Here is how it reads now.", { product: theirs })
          : { status: 200, body: product({ version: 3, title: "Unified Vibration, signed", line: "Signed, 300 pressed" }) };
      },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Unified Vibration, signed");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    await userEvent.type(screen.getByRole("textbox", { name: /^One line/ }), "Signed, 300 pressed");
    await userEvent.click(within(asked).getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));

    await waitFor(() => {
      expect(patches).toBe(2);
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1])).toEqual({ version: 2, title: "Unified Vibration, signed", line: "Signed, 300 pressed" });
  });

  it("says why a product orders name can't be deleted", async () => {
    routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ sold: true }) },
      [`DELETE /api/shop/admin/products/${P}`]: problem(409, "shop.in_use", "Orders name this product: unpublish it instead."),
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    expect(await screen.findByText(/Orders name it, so it can.t be deleted/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Orders name this product: unpublish it instead.")).toBeInTheDocument();
  });

  it("says a product has too many tags, and saves none of them short", async () => {
    // Every tag past the twentieth was dropped without a word, and "Saved." was said.
    const sent = routed({
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product() },
      [`PATCH /api/shop/admin/products/${P}`]: { status: 200, body: product({ version: 2 }) },
      "POST /api/kernel/admin/terms": { status: 201, body: { id: "t1", vocabulary: "shop_tag", slug: "tag-1", label: "Tag 1", parent_id: null, position: 0 } },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    const tags = await screen.findByRole("textbox", { name: /^Tags/ });
    const twenty = Array.from({ length: 20 }, (_, at) => `Tag ${String(at + 1)}`);
    fireEvent.change(tags, { target: { value: [...twenty, "Signed", "Rare"].join(", ") } });
    const save = screen.getByRole("button", { name: "Save" });
    await userEvent.click(save);
    expect(tags).toHaveAccessibleDescription(/A product has 20 tags at most: take 2 off\./);
    expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(0);

    fireEvent.change(tags, { target: { value: twenty.join(", ") } });
    await userEvent.click(save);
    await waitFor(() => {
      expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(1);
    });
    expect(await json(sent.find((each) => each.method === "PATCH"))).toEqual({ version: 1, tags: twenty.map((tag) => tag.toLowerCase().replace(" ", "-")) });
  });

  it("sends a deleted product to Trash, with Undo in the note (hook 15)", async () => {
    const sent = routed({
      "GET /api/shop/admin/products": { status: 200, body: { items: [], next_cursor: null } },
      [`GET /api/shop/admin/products/${P}`]: { status: 200, body: product({ status: "published" }) },
      [`DELETE /api/shop/admin/products/${P}`]: { status: 204 },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete Unified Vibration?" });
    expect(within(dialog).getByText("It goes from the shop at once. The product goes to Trash for 30 days, and can be brought back from there.")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("“Unified Vibration” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(sent.some((each) => each.method === "DELETE")).toBe(true);
  });

  it("reads the product again once a version is back, the edits not saved gone (hook 15)", async () => {
    const VERSION = "81111111-1111-4111-8111-111111111111";
    const older = { id: VERSION, number: 1, at: "2026-12-01T12:00:00+00:00", by: "Pat", too_big: false, now: false };
    const variant = product().variants[0] as AdminProduct["variants"][number];
    let back = false;
    const signed = { id: "t1", vocabulary: "shop_tag", slug: "signed", label: "Signed", parent_id: null, position: 0 };
    const sent = routed({
      "GET /api/kernel/terms": (request) => ({
        status: 200,
        body: new URL(request.url).searchParams.get("vocabulary") === "shop_tag" ? { ...TAGS, items: [signed] } : CATEGORIES,
      }),
      [`GET /api/shop/admin/products/${P}`]: () => ({
        status: 200,
        body: product(
          back
            ? { version: 4, tags: [{ slug: "signed", label: "Signed" }], variants: [{ ...variant, price: 1200, stock: 3 }] }
            : { version: 3, line: "300 pressed", variants: [{ ...variant, stock: 3 }] },
        ),
      }),
      "GET /api/kernel/admin/revisions": {
        status: 200,
        body: { items: [{ ...older, id: "82222222-2222-4222-8222-222222222222", number: 2, now: true }, older], live: false, next_cursor: null },
      },
      [`GET /api/kernel/admin/revisions/${VERSION}`]: {
        status: 200,
        body: { ...older, live: false, changes: [{ key: "variants", label: "Variants", then: "CD at $12.00, ships", now: "CD at $15.00, ships" }] },
      },
      [`POST /api/kernel/admin/revisions/${VERSION}/restore`]: () => {
        back = true;
        return { status: 200, body: { version: 4, left_out: ["the category"] } };
      },
      [`PATCH /api/shop/admin/products/${P}`]: { status: 200, body: product({ version: 5 }) },
    });
    renderApp({ path: `/admin/shop/products/${P}`, modules: [shop], session: owner });

    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), " and more");
    await userEvent.type(screen.getByRole("textbox", { name: /^Tags/ }), "Rare");
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));

    expect(await screen.findByText(/is back\. It came back without the category\.$/)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: /^Price/ })).toHaveValue("12.00");
    });
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Unified Vibration");
    expect(screen.getByRole("textbox", { name: /^Tags/ })).toHaveValue("Signed");
    expect(screen.getByRole("textbox", { name: /^Stock/ })).toHaveValue("3");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

    await userEvent.type(screen.getByRole("textbox", { name: /^One line/ }), "Signed");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH"))).toEqual({ version: 4, line: "Signed" });
  });
});

// --- Orders ------------------------------------------------------------------------------------

describe("Marketplace › Orders", () => {
  it("says how many wait to ship and how long the oldest has, with a way to it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, now: new Date("2026-12-05T12:00:00Z") });
    routed({ "GET /api/shop/admin/orders": { status: 200, body: orders([orderRow(), orderRow({ id: "2", number: 1002, member: true, name: "Grace" })]) } });
    renderApp({ path: "/admin/shop/orders", modules: [shop], session: owner });

    expect(await screen.findByText("2 orders are waiting to ship")).toBeInTheDocument();
    expect(screen.getByText(/The oldest was paid 3 days ago\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ship the oldest" })).toHaveAttribute("href", `/admin/shop/orders/${O}?view=to_ship`);
    const table = screen.getByRole("table", { name: "Orders" });
    const second = within(table).getByRole("row", { name: /#1002/ });
    expect(second).toHaveTextContent("Grace");
    expect(second).toHaveTextContent("Member");
    expect(second).toHaveTextContent("Unified Vibration, CD");
    expect(second).toHaveTextContent("$20.00");
    expect(second).toHaveTextContent("Paid");
    expect(second).toHaveTextContent("To ship");
  });

  it("asks for a view when its chip is pressed", async () => {
    const sent = routed({ "GET /api/shop/admin/orders": { status: 200, body: orders([], { counts: { to_ship: 0, shipped: 0, digital: 0, refunded: 0 }, oldest_to_ship: null }) } });
    renderApp({ path: "/admin/shop/orders", modules: [shop], session: owner });

    await userEvent.click(await screen.findByRole("button", { name: "Refunded" }));
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("view") === "refunded")).toBe(true);
    });
    expect(await screen.findByText("No orders here")).toBeInTheDocument();
  });

  it("opens an order to ship, ships it with its tracking, and refunds only after asking", async () => {
    const sent = routed({
      "GET /api/shop/admin/orders": { status: 200, body: orders([orderRow()]) },
      [`GET /api/shop/admin/orders/${O}`]: { status: 200, body: order() },
      [`POST /api/shop/admin/orders/${O}/ship`]: { status: 200, body: order({ fulfilment: "shipped", tracking: "USPS 9400", shipped_at: "2026-12-05T12:00:00+00:00", refundable: false }) },
      [`POST /api/shop/admin/orders/${O}/refund`]: { status: 200, body: order({ refund_asked_at: "2026-12-05T12:00:00+00:00", refundable: false }) },
    });
    const { router } = renderApp({ path: "/admin/shop/orders", modules: [shop], session: owner });

    await userEvent.click(await screen.findByRole("button", { name: "#1001" }));
    expect(router.state.location.pathname).toBe(`/admin/shop/orders/${O}`);
    const panel = await screen.findByRole("region", { name: "#1001" });
    expect(panel).toHaveTextContent("Ada Buyer, Guest, ada@example.test");
    expect(panel).toHaveTextContent("$20.00, shipping $5.00");
    expect(panel).toHaveTextContent("Stripe in test mode, card ending 4242");
    expect(panel).toHaveTextContent("1 Harbour Street, Boston, MA 02110, US");

    await userEvent.click(within(panel).getByRole("button", { name: "Refund" }));
    const asked = await screen.findByRole("dialog", { name: "Refund #1001?" });
    expect(asked).toHaveTextContent(/All \$20\.00 goes back to the buyer’s card through Stripe, and it won’t ship\./);
    await userEvent.click(within(asked).getByRole("button", { name: "Keep it" }));
    expect(sent.some((each) => each.url.endsWith("/refund"))).toBe(false);

    await userEvent.type(within(panel).getByRole("textbox", { name: /^Tracking number/ }), "USPS 9400");
    await userEvent.click(within(panel).getByRole("button", { name: "Mark as shipped" }));
    await waitFor(() => {
      expect(sent.some((each) => each.url.endsWith("/ship"))).toBe(true);
    });
    expect(await json(sent.find((each) => each.url.endsWith("/ship")))).toEqual({ tracking: "USPS 9400" });
    expect(await within(panel).findByText("Shipped, tracking USPS 9400", { exact: false })).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Resend receipt" })).toBeInTheDocument();
  });

  it("draws other modules' actions on an order with nothing to ship, and says a refund is under way", async () => {
    function Resend({ orderId, number, status, delivers }: OrderActionPartProps) {
      return <button type="button">{`Resend download links ${String(number)} ${orderId === D ? "right order" : "wrong"} ${status} ${String(delivers.length)}`}</button>;
    }
    const downloads = defineModule({
      id: "downloads",
      routes: { public: [], member: [], admin: [] },
      slots: { "shop.order.actions": [{ id: "resend", lazy: () => Promise.resolve({ default: Resend }) }] },
    });
    const digital = order({
      id: D,
      number: 1003,
      fulfilment: "none",
      address: null,
      shipping: 0,
      lines: [{ id: "l2", variant_id: V, product_id: P, title: "Night Drive", variant_label: "Download", unit_price: 900, quantity: 1, ships: false, delivers: [{ type: "downloads.file", id: FILE }] }],
    });
    routed({
      "GET /api/shop/admin/orders": { status: 200, body: orders([orderRow({ id: D, number: 1003, fulfilment: "none" })]) },
      [`GET /api/shop/admin/orders/${D}`]: { status: 200, body: digital },
      [`GET /api/shop/admin/orders/${O}`]: { status: 200, body: order({ refund_asked_at: "2026-12-05T12:00:00+00:00", refundable: false }) },
    });
    const { unmount } = renderApp({ path: `/admin/shop/orders/${D}`, modules: [shop, downloads], session: owner });
    const panel = await screen.findByRole("region", { name: "#1003" });
    expect(await within(panel).findByRole("button", { name: "Resend download links 1003 right order paid 1" })).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Refund" })).toBeInTheDocument();
    expect(within(panel).queryByText("Ships to")).not.toBeInTheDocument();
    unmount();

    renderApp({ path: `/admin/shop/orders/${O}`, modules: [shop], session: owner });
    const held = await screen.findByRole("region", { name: "#1001" });
    expect(held).toHaveTextContent("A refund is under way");
    expect(within(held).queryByRole("button", { name: "Mark as shipped" })).not.toBeInTheDocument();
    expect(within(held).queryByRole("button", { name: "Refund" })).not.toBeInTheDocument();
  });

  it("ships and refunds nothing while the buyer's bank has the payment, and says so", async () => {
    routed({
      "GET /api/shop/admin/orders": { status: 200, body: orders([orderRow({ held: true })]) },
      [`GET /api/shop/admin/orders/${O}`]: { status: 200, body: order({ held_at: "2026-12-05T12:00:00+00:00", refundable: false }) },
    });
    renderApp({ path: `/admin/shop/orders/${O}`, modules: [shop], session: owner });
    const panel = await screen.findByRole("region", { name: "#1001" });
    expect(panel).toHaveTextContent("The buyer’s bank took this payment back while it looks into it, so it doesn’t ship.");
    expect(panel).toHaveTextContent("On hold: their bank took the payment back");
    expect(within(panel).queryByRole("button", { name: "Mark as shipped" })).not.toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Refund" })).not.toBeInTheDocument();
    expect(within(await screen.findByRole("table", { name: /orders/i })).getByText("With their bank")).toBeInTheDocument();
  });

  it.each([
    ["to_ship", true, "so it doesn’t ship."],
    ["shipped", true, "It had shipped already."],
    ["none", false, "so what it delivered stays closed."],
  ] as const)("says a payment lost to the buyer's bank is lost, not on hold (%s)", async (fulfilment, ships, ending) => {
    const lines = order().lines.map((each) => ({ ...each, ships }));
    routed({
      "GET /api/shop/admin/orders": { status: 200, body: orders([orderRow({ fulfilment, ships, held: true, lost: true })]) },
      [`GET /api/shop/admin/orders/${O}`]: { status: 200, body: order({ fulfilment, lines, held_at: "2026-12-05T12:00:00+00:00", lost: true, refundable: false }) },
    });
    renderApp({ path: `/admin/shop/orders/${O}`, modules: [shop], session: owner });
    const panel = await screen.findByRole("region", { name: "#1001" });
    expect(panel).toHaveTextContent("The buyer’s bank decided for the buyer and gave them the money back");
    expect(panel).toHaveTextContent(ending);
    expect(panel).toHaveTextContent("Their bank took the payment back,");
    expect(panel).not.toHaveTextContent(/on hold/i);
    expect(within(panel).queryByRole("button", { name: "Mark as shipped" })).not.toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Refund" })).not.toBeInTheDocument();
    const table = within(await screen.findByRole("table", { name: /orders/i }));
    expect(table.getByText("Chargeback lost")).toBeInTheDocument();
    expect(table.queryByText("With their bank")).not.toBeInTheDocument();
    expect(table.queryByText("On hold")).not.toBeInTheDocument();
  });

  it("saves the shipping rates whole, refusing a country it can't read", async () => {
    const sent = routed({
      "GET /api/shop/admin/orders": { status: 200, body: orders([]) },
      "GET /api/shop/admin/rates": { status: 200, body: { items: [], version: "v0" } },
      "PUT /api/shop/admin/rates": { status: 200, body: { items: [], version: "v1" } },
    });
    renderApp({ path: "/admin/shop/orders", modules: [shop], session: owner });

    await userEvent.click(await screen.findByText("Shipping rates"));
    await userEvent.click(await screen.findByRole("button", { name: "Add a rate" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Standard");
    await userEvent.type(screen.getByRole("textbox", { name: /^Amount/ }), "5");
    await userEvent.type(screen.getByRole("textbox", { name: /^Countries/ }), "USA");
    await userEvent.click(screen.getByRole("button", { name: "Save the rates" }));
    expect(await screen.findByText("Two-letter country codes, separated by commas: US, CA.")).toBeInTheDocument();
    expect(sent.some((each) => each.method === "PUT")).toBe(false);

    const countries = screen.getByRole("textbox", { name: /^Countries/ });
    await userEvent.clear(countries);
    await userEvent.type(countries, "us, ca");
    await userEvent.click(screen.getByRole("button", { name: "Save the rates" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PUT")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PUT"))).toEqual({
      version: "v0",
      rates: [{ label: "Standard", amount: 500, countries: ["US", "CA"], min_days: 3, max_days: 7 }],
    });
  });

  it("keeps unsaved rates through a read in the background, and shows a new one while nothing's changed", async () => {
    // A tab focused again reads the rates again: what's typed stays (Codex on #222).
    const standard = { id: "r1", label: "Standard", amount: 500, countries: ["US"], min_days: 3, max_days: 7 };
    let saved = [standard];
    const sent = routed({
      "GET /api/shop/admin/orders": { status: 200, body: orders([]) },
      "GET /api/shop/admin/rates": () => ({ status: 200, body: { items: saved, version: saved[0]?.label ?? "none" } }),
      "PUT /api/shop/admin/rates": () => problem(409, "shop.rates_changed", "Someone saved the shipping rates since you opened them.", { rates: saved, version: "Tracked" }),
    });
    const { queryClient } = renderApp({ path: "/admin/shop/orders", modules: [shop], session: owner });
    // Read again, then let TanStack tell its observers (on a timer) before looking.
    const reread = () =>
      act(async () => {
        await queryClient.refetchQueries({ queryKey: ["get", "/api/shop/admin/rates"] });
        await new Promise((resolve) => setTimeout(resolve, 20));
      });

    await userEvent.click(await screen.findByText("Shipping rates"));
    const amount = await screen.findByRole("textbox", { name: /^Amount/ });
    expect(amount).toHaveValue("5.00");
    await reread();
    saved = [{ ...standard, label: "Standard post" }];
    await reread();
    expect(await screen.findByDisplayValue("Standard post")).toBeInTheDocument();

    await userEvent.clear(screen.getByRole("textbox", { name: /^Amount/ }));
    await userEvent.type(screen.getByRole("textbox", { name: /^Amount/ }), "6");
    await reread();
    saved = [{ ...standard, label: "Tracked" }];
    await reread();
    expect(screen.getByRole("textbox", { name: /^Amount/ })).toHaveValue("6");
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Standard post");
    // Saved, it says which read it was typed over, not the newest one (CodeRabbit on #222).
    await userEvent.click(screen.getByRole("button", { name: "Save the rates" }));
    expect(await screen.findByRole("button", { name: "Show theirs" })).toBeInTheDocument();
    expect((await json(sent.find((each) => each.method === "PUT"))).version).toBe("Standard post");
  });

  it("sends the version it read, and keeps what's typed when someone saved the rates since", async () => {
    // CodeRabbit on #222: a later save mustn't erase an earlier one in silence.
    const standard = { id: "r1", label: "Standard", amount: 500, countries: ["US"], min_days: 3, max_days: 7 };
    const tracked = { ...standard, id: "r2", label: "Tracked" };
    let puts = 0;
    const sent = routed({
      "GET /api/shop/admin/orders": { status: 200, body: orders([]) },
      "GET /api/shop/admin/rates": { status: 200, body: { items: [standard], version: "v1" } },
      "PUT /api/shop/admin/rates": () => {
        puts += 1;
        return puts === 1
          ? problem(409, "shop.rates_changed", "Someone saved the shipping rates since you opened them. Here they are now.", { rates: [tracked], version: "v2" })
          : { status: 200, body: { items: [tracked], version: "v3" } };
      },
    });
    renderApp({ path: "/admin/shop/orders", modules: [shop], session: owner });

    await userEvent.click(await screen.findByText("Shipping rates"));
    const amount = await screen.findByRole("textbox", { name: /^Amount/ });
    await userEvent.clear(amount);
    await userEvent.type(amount, "6");
    await userEvent.click(screen.getByRole("button", { name: "Save the rates" }));
    expect(await screen.findByText(/Someone saved the shipping rates since you opened them/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /^Amount/ })).toHaveValue("6");
    expect((await json(sent.filter((each) => each.method === "PUT")[0])).version).toBe("v1");

    await userEvent.click(screen.getByRole("button", { name: "Show theirs" }));
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Tracked");
    await userEvent.click(screen.getByRole("button", { name: "Save the rates" }));
    await waitFor(() => {
      expect(puts).toBe(2);
    });
    expect((await json(sent.filter((each) => each.method === "PUT")[1])).version).toBe("v2");
  });
});
