// shop measured against VM Website's boards (decision 0089): Marketplace › Products against
// AdminProducts and Orders against AdminOrders, in both themes at 1440 and at a phone's
// 390. shop's admin reads are answered here with the boards' own stand-ins (two products;
// an order to ship from a guest, one from a member, a refunded one), so nothing is bought.
// Sizes the boards fix in code are compared as numbers, a gap as the space between two
// boxes (the harness has no Geist, so no height that rides on the font), and a colour as
// the theme's token as the page computes it.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

type Box = { x: number; y: number; width: number; height: number };

async function boxOf(locator: Locator, what: string): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

async function styleOf(locator: Locator, names: string[]): Promise<Record<string, string>> {
  return locator.evaluate((node, wanted) => {
    const style = getComputedStyle(node);
    return Object.fromEntries(wanted.map((name) => [name, style.getPropertyValue(name)]));
  }, names);
}

/** `value` for `property` as the page computes it: a token's colour. */
async function computed(page: Page, property: string, value: string): Promise<string> {
  return page.evaluate(
    ([name, given]) => {
      const probe = document.createElement("span");
      probe.style.setProperty(name, given);
      document.body.append(probe);
      const got = getComputedStyle(probe).getPropertyValue(name);
      probe.remove();
      return got;
    },
    [property, value] as const,
  );
}

async function colours(page: Page): Promise<Record<"strong" | "text" | "muted" | "border", string>> {
  return {
    strong: await computed(page, "color", "var(--mf-color-text-strong)"),
    text: await computed(page, "color", "var(--mf-color-text)"),
    muted: await computed(page, "color", "var(--mf-color-text-muted)"),
    border: await computed(page, "color", "var(--mf-color-border)"),
  };
}

const DAY = 86_400_000;
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString();
const ID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

function product(n: number, title: string, handledBy: string[]) {
  return {
    id: ID(n),
    title,
    slug: title.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
    status: n === 1 ? "draft" : "published",
    publish_at: null,
    published_at: n === 1 ? null : ago(2),
    price: 1500,
    available: 40,
    stock: 40,
    variants: 1,
    ships: handledBy.includes("shop"),
    preorder: false,
    handled_by: handledBy,
    category: { slug: "cds", label: "CDs" },
    picture: null,
    path: `/shop/product/${String(n)}`,
    updated_at: ago(1),
  };
}

type Row = { n: number; name: string; member: boolean; summary: string; status: "paid" | "refunded"; fulfilment: "to_ship" | "none" };

function orderRow({ n, name, member, summary, status, fulfilment }: Row) {
  return {
    id: ID(100 + n),
    number: 1000 + n,
    status,
    fulfilment,
    name,
    email: `${name.toLowerCase()}@example.test`,
    items: 1,
    summary,
    ships: true,
    member,
    refund_asked: false,
    held: false,
    lost: false,
    total: 2000,
    currency: "usd",
    live: false,
    created_at: ago(5 - n),
    paid_at: ago(5 - n),
  };
}

const ROWS: Row[] = [
  { n: 1, name: "Ama", member: false, summary: "Unified Vibration, CD", status: "paid", fulfilment: "to_ship" },
  { n: 2, name: "Kofi", member: true, summary: "Badge tee, M; Unified Vibration, CD", status: "paid", fulfilment: "to_ship" },
  { n: 3, name: "Esi", member: false, summary: "Badge tee, M", status: "refunded", fulfilment: "none" },
];

/** The first order, open beside the list: to ship, from a guest. */
function order() {
  return {
    ...orderRow(ROWS[0] as Row),
    address: { line1: "1 Harbour Street", line2: null, city: "Boston", state: "MA", postal_code: "02110", country: "US" },
    rate_label: "Standard",
    country: "US",
    card_last4: "4242",
    subtotal: 1500,
    shipping: 500,
    tax: 0,
    tracking: null,
    picture: null,
    lines: [{ id: ID(201), variant_id: ID(301), product_id: ID(2), title: "Unified Vibration", variant_label: "CD", unit_price: 1500, quantity: 1, ships: true, delivers: [] }],
    user_id: null,
    receipt_at: ago(4),
    shipped_at: null,
    refunded_at: null,
    refund_asked_at: null,
    held_at: null,
    lost: false,
    refundable: true,
  };
}

/** shop's admin reads answered with the stand-ins. */
async function standIns(page: Page): Promise<void> {
  await page.route(/\/api\/shop\/admin\/products(\?.*)?$/, (route) =>
    route.fulfill({ json: { items: [product(1, "Unified Vibration (CD)", ["shop"]), product(2, "Night Drive (video)", ["downloads"])], next_cursor: null } }),
  );
  // What the site has live, which picks the note's words on Products: another spec may have
  // published something, and an answer that came mid-measure moved all that's under the note.
  await page.route(/\/api\/shop\/products(\?.*)?$/, (route) => route.fulfill({ json: { items: [], next_cursor: null } }));
  await page.route(/\/api\/shop\/admin\/orders(\?.*)?$/, (route) =>
    route.fulfill({
      json: {
        items: ROWS.map(orderRow),
        next_cursor: null,
        counts: { to_ship: 2, shipped: 0, digital: 0, refunded: 1 },
        oldest_to_ship: { id: ID(101), number: 1001, paid_at: ago(4) },
      },
    }),
  );
  await page.route(new RegExp(`/api/shop/admin/orders/${ID(101)}$`), (route) => route.fulfill({ json: order() }));
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Products measures as VM Website's AdminProducts board (${name})`, async ({ page }) => {
    const owner = await makeUser(page.request, "shop-boards", { totp: true, roles: ["member", "owner"] });
    await standIns(page);
    await signInTo(page, owner, "/admin/shop/products");
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.reload();
      await theme(page, name, canvas);
      const at = `${name} at ${String(size.width)}`;
      const colour = await colours(page);
      const table = page.locator(".mf-shop-products .mf-table");
      await expect(table.getByRole("rowheader", { name: "Unified Vibration (CD)" })).toBeVisible();

      // The chips 22px under the note, the table's card 16px under the chips.
      const note = await boxOf(page.locator(".mf-attention"), "the note");
      const chips = await boxOf(page.locator(".mf-shop-categories"), "the chips");
      expect(chips.y - (note.y + note.height), `note to chips, ${at}`).toBeCloseTo(22, 0);
      const card = await boxOf(page.locator(".mf-shop-products > .mf-card"), "the table's card");
      expect(card.y - (chips.y + chips.height), `chips to the table, ${at}`).toBeCloseTo(16, 0);

      // The cells: 10px by 8px, 18px at the table's edges; the heads 12px by 8px.
      const row = table.locator("tbody tr").first();
      expect(await styleOf(row.locator(":scope > *").nth(2), ["padding-top", "padding-right", "padding-bottom", "padding-left"]), `a cell, ${at}`).toEqual({
        "padding-top": "10px",
        "padding-right": "8px",
        "padding-bottom": "10px",
        "padding-left": "8px",
      });
      expect(await styleOf(row.locator(":scope > *").first(), ["padding-left"]), `the first cell, ${at}`).toEqual({ "padding-left": "18px" });
      expect(await styleOf(row.locator(":scope > *").last(), ["padding-right", "text-align"]), `the status cell, ${at}`).toEqual({
        "padding-right": "18px",
        "text-align": "right",
      });
      expect(await styleOf(table.locator("thead th").nth(2), ["padding-top", "padding-left"]), `a head, ${at}`).toEqual({ "padding-top": "12px", "padding-left": "8px" });

      // The picture 40px square, its corners 8px; the name 600 in the strong colour.
      const thumb = await boxOf(row.locator(".mf-shop-thumb"), "the picture");
      expect([thumb.width, thumb.height], `the picture, ${at}`).toEqual([40, 40]);
      // SP5: one head, Product, 18px in over the picture and the name; the picture 18px in, and
      // the name where the board's 66px picture cell and its own 8px leave it, 74px in. The
      // table's spare width goes elsewhere: no column of the picture's own.
      const tableBox = await boxOf(table, "the table");
      const heads = table.locator("thead th");
      expect(await heads.allTextContents(), `the heads, ${at}`).toEqual(["Product", "Category", "Handled by", "Price", "Stock", "Status"]);
      expect((await boxOf(heads.first(), "Product's head")).x - tableBox.x, `Product's head, ${at}`).toBeCloseTo(0, 0);
      expect(await styleOf(heads.first(), ["padding-left"]), `Product's head, ${at}`).toEqual({ "padding-left": "18px" });
      expect(thumb.x - tableBox.x, `the picture's place, ${at}`).toBeCloseTo(18, 0);
      const nameBox = await boxOf(row.locator(".mf-shop-row-link"), "the name");
      expect(nameBox.x - tableBox.x, `the name's place, ${at}`).toBeCloseTo(74, 0);
      expect(await styleOf(row.locator(".mf-shop-thumb"), ["border-top-left-radius"]), `the picture's corners, ${at}`).toEqual({ "border-top-left-radius": "8px" });
      expect(await styleOf(row.locator(".mf-shop-row-link"), ["font-weight", "color"]), `the name, ${at}`).toEqual({ "font-weight": "600", color: colour.strong });
      expect(await styleOf(row.locator(".mf-shop-cell").first(), ["color"]), `the category, ${at}`).toEqual({ color: colour.text });

      // Handled by: a 12px code in the muted colour, 2px by 6px, its corners 6px.
      expect(
        await styleOf(row.locator(".mf-shop-code"), ["font-size", "color", "padding-top", "padding-left", "border-top-left-radius", "border-top-color"]),
        `handled by, ${at}`,
      ).toEqual({
        "font-size": "12px",
        color: colour.muted,
        "padding-top": "2px",
        "padding-left": "6px",
        "border-top-left-radius": "6px",
        "border-top-color": colour.border,
      });

      // SP9, How products are handled: the kit's Accordion, shut, 18px under the table; its
      // summary 14px by 18px with no floor of its own, the title 600, the line 14px muted beside
      // it (at 390 too), the chevron 18px from the right.
      const details = page.locator(".mf-shop-handled > details.mf-accordion");
      const box = await boxOf(details, "the details");
      expect(box.y - (card.y + card.height), `the table to the details, ${at}`).toBeCloseTo(18, 0);
      expect(await details.getAttribute("open"), `the details shut, ${at}`).toBeNull();
      expect(await styleOf(details, ["border-top-left-radius", "border-top-color"]), `the details' box, ${at}`).toEqual({ "border-top-left-radius": "12px", "border-top-color": colour.border });
      const summary = details.locator("summary");
      expect(await styleOf(summary, ["padding-top", "padding-left", "padding-right", "min-height"]), `the summary, ${at}`).toEqual({
        "padding-top": "14px",
        "padding-left": "18px",
        "padding-right": "18px",
        "min-height": "0px",
      });
      const title = summary.getByRole("heading", { name: "How products are handled" });
      expect(await styleOf(title, ["font-weight", "color"]), `the details' title, ${at}`).toEqual({ "font-weight": "600", color: colour.strong });
      const line = summary.locator(".mf-accordion-meta");
      expect(await styleOf(line, ["font-size", "color"]), `the summary's line, ${at}`).toEqual({ "font-size": "14px", color: colour.muted });
      const titleBox = await boxOf(title, "the details' title");
      const lineBox = await boxOf(line, "the summary's line");
      expect(lineBox.y < titleBox.y + titleBox.height && lineBox.x > titleBox.x + titleBox.width, `the line beside the title, ${at}`).toBe(true);
      const chevron = await boxOf(summary.locator(".mf-accordion-chevron"), "the chevron");
      expect(box.x + box.width - (chevron.x + chevron.width), `the chevron, ${at}`).toBeCloseTo(19, 0);
    }
  });

  test(`How products are handled keeps its line inside its box on a small phone (${name})`, async ({ page }) => {
    const owner = await makeUser(page.request, "shop-small", { totp: true, roles: ["member", "owner"] });
    await standIns(page);
    await page.setViewportSize({ width: 320, height: 720 });
    await signInTo(page, owner, "/admin/shop/products");
    await theme(page, name, canvas);
    const details = page.locator(".mf-shop-handled > details.mf-accordion");
    const box = await boxOf(details, "the details");
    const line = await boxOf(details.locator(".mf-accordion-meta"), "the summary's line");
    const chevron = await boxOf(details.locator(".mf-accordion-chevron"), "the chevron");
    expect(line.x + line.width).toBeLessThanOrEqual(chevron.x);
    expect(chevron.x + chevron.width).toBeLessThanOrEqual(box.x + box.width - 18);
    expect(await details.locator(".mf-accordion-meta").evaluate((found) => found.scrollWidth - found.clientWidth)).toBeLessThanOrEqual(0);
  });

  test(`Orders measures as VM Website's AdminOrders board (${name})`, async ({ page }) => {
    const owner = await makeUser(page.request, "shop-boards", { totp: true, roles: ["member", "owner"] });
    await standIns(page);
    await signInTo(page, owner, `/admin/shop/orders/${ID(101)}`);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.reload();
      await theme(page, name, canvas);
      const at = `${name} at ${String(size.width)}`;
      const colour = await colours(page);
      const panel = page.locator(".mf-shop-order");
      await expect(panel.getByRole("heading", { name: /^#1001$/ })).toBeVisible();

      // The search and chips 18px under the note, the table 14px under them; the chips 8px apart.
      const note = await boxOf(page.locator(".mf-attention"), "the note");
      const filters = await boxOf(page.locator(".mf-shop-filters"), "the filters");
      expect(filters.y - (note.y + note.height), `note to filters, ${at}`).toBeCloseTo(18, 0);
      const list = page.locator(".mf-shop-order-list > .mf-card");
      const card = await boxOf(list, "the table's card");
      expect(card.y - (filters.y + filters.height), `filters to the table, ${at}`).toBeCloseTo(14, 0);
      const chip = page.locator(".mf-shop-filters .mf-shop-chips > *");
      const first = await boxOf(chip.nth(0), "All");
      expect((await boxOf(chip.nth(1), "To ship")).x - (first.x + first.width), `the chips apart, ${at}`).toBeCloseTo(8, 0);
      const search = await boxOf(page.locator(".mf-shop-search"), "the search");
      if (size.width === 1440) expect(search.width, `the search, ${at}`).toBeCloseTo(320, 0);
      else expect(search.width, `the search, ${at}`).toBeLessThanOrEqual(320);

      // The cells 10px round; the number 600 and 6px above and below; its date and Guest 13px muted.
      const row = list.locator("tbody tr").first();
      expect(await styleOf(row.locator(":scope > *").nth(2), ["padding-top", "padding-left"]), `a cell, ${at}`).toEqual({ "padding-top": "10px", "padding-left": "10px" });
      expect(await styleOf(row.locator(".mf-shop-pick"), ["font-weight", "padding-top", "padding-left", "color"]), `the number, ${at}`).toEqual({
        "font-weight": "600",
        "padding-top": "6px",
        "padding-left": "0px",
        color: colour.strong,
      });
      for (const [what, found] of [
        ["the date", row.locator(".mf-shop-order-cell .mf-shop-quiet")],
        ["Guest", row.getByText("Guest", { exact: true })],
      ] as const) {
        expect(await styleOf(found, ["font-size", "font-weight", "color"]), `${what}, ${at}`).toEqual({ "font-size": "13px", "font-weight": "400", color: colour.muted });
      }
      expect(await styleOf(row.locator(".mf-shop-items"), ["color", "max-width"]), `the items, ${at}`).toEqual({ color: colour.text, "max-width": "260px" });
      // The order open is its row, tinted 8% of the accent.
      const tint = await computed(page, "background-color", "color-mix(in srgb, var(--mf-color-accent) 8%, transparent)");
      expect(await styleOf(row, ["background-color"]), `the open order's row, ${at}`).toEqual({ "background-color": tint });

      // The panel: 340px beside the list and 20px from it, or 20px under it on a phone.
      const side = page.locator(".mf-shop-side > .mf-card");
      const sideBox = await boxOf(side, "the panel");
      const listBox = await boxOf(page.locator(".mf-shop-order-list"), "the list");
      if (size.width === 1440) {
        expect(sideBox.width, `the panel, ${at}`).toBeCloseTo(340, 0);
        expect(sideBox.x - (listBox.x + listBox.width), `the list to the panel, ${at}`).toBeCloseTo(20, 0);
      } else {
        expect(sideBox.y - (listBox.y + listBox.height), `the list to the panel, ${at}`).toBeCloseTo(20, 0);
      }
      expect(await styleOf(side, ["padding-top", "padding-left"]), `the panel's card, ${at}`).toEqual({ "padding-top": "18px", "padding-left": "18px" });

      // Its parts 14px apart: the number 18px 600, who bought it 13px muted, a 48px picture
      // with 8px corners beside the items at 14px, then Total and the rest at 14px.
      expect(await styleOf(panel, ["row-gap"]), `the panel's parts, ${at}`).toEqual({ "row-gap": "14px" });
      expect(await styleOf(panel.locator(".mf-shop-order-number"), ["font-size", "font-weight"]), `the number, ${at}`).toEqual({ "font-size": "18px", "font-weight": "600" });
      // SO6 and SO7: the number and the item line beside the picture in the font's own line, as
      // the board's (23px for 18px Big Shoulders, 18px for 14px Geist), not the page's or the
      // small type's (VM Website's measure of #228).
      expect(await styleOf(panel.locator(".mf-shop-order-number"), ["line-height"]), `the number's line, ${at}`).toEqual({ "line-height": "normal" });
      expect(await styleOf(panel.locator(".mf-shop-order-items > span").last(), ["line-height"]), `the item line, ${at}`).toEqual({ "line-height": "normal" });
      expect(await styleOf(panel.locator(".mf-shop-order-head .mf-shop-quiet"), ["font-size", "color"]), `who bought it, ${at}`).toEqual({ "font-size": "13px", color: colour.muted });
      const picture = panel.locator(".mf-shop-order-picture");
      const pictureBox = await boxOf(picture, "the picture");
      expect([pictureBox.width, pictureBox.height], `the picture, ${at}`).toEqual([48, 48]);
      expect(await styleOf(picture, ["border-top-left-radius"]), `the picture's corners, ${at}`).toEqual({ "border-top-left-radius": "8px" });
      expect(await styleOf(panel.locator(".mf-shop-order-items"), ["font-size", "color", "column-gap"]), `the items, ${at}`).toEqual({
        "font-size": "14px",
        color: colour.text,
        "column-gap": "10px",
      });
      const fact = panel.locator(".mf-shop-fact").first();
      expect(await styleOf(fact, ["font-size", "column-gap"]), `Total's row, ${at}`).toEqual({ "font-size": "14px", "column-gap": "12px" });
      expect(await styleOf(fact.locator("dt"), ["color"]), `Total, ${at}`).toEqual({ color: colour.muted });
      // SO2: Total, Paid with and Ships to in the font's own line, as the board's 18px for 14px
      // Geist, and 14px apart (the harness has no Geist, so the line is compared, not 32px).
      const facts = panel.locator(".mf-shop-fact");
      for (const [index, what] of ["Total", "Paid with", "Ships to"].entries()) {
        for (const part of ["dt", "dd"]) {
          expect(await styleOf(facts.nth(index).locator(part), ["line-height"]), `${what}'s ${part}, ${at}`).toEqual({ "line-height": "normal" });
        }
      }
      const total = await boxOf(facts.nth(0), "Total");
      expect((await boxOf(facts.nth(1), "Paid with")).y - (total.y + total.height), `Total to Paid with, ${at}`).toBeCloseTo(14, 0);

      // To ship: under a rule, 6px down, its parts 10px apart; the buttons 8px apart; the note 12px.
      const act = panel.locator(".mf-shop-order-act");
      expect(await styleOf(act, ["border-top-width", "padding-top", "row-gap"]), `shipping, ${at}`).toEqual({
        "border-top-width": "1px",
        "padding-top": "6px",
        "row-gap": "10px",
      });
      const shipped = await boxOf(act.getByRole("button", { name: "Mark as shipped" }), "Mark as shipped");
      expect((await boxOf(act.getByRole("button", { name: "Refund" }), "Refund")).x - (shipped.x + shipped.width), `the buttons apart, ${at}`).toBeCloseTo(8, 0);
      expect(await styleOf(act.locator(".mf-shop-note"), ["font-size", "color"]), `the note, ${at}`).toEqual({ "font-size": "12px", color: colour.muted });

      // History: under a rule, 6px down and 6px apart, at 13px.
      const history = panel.locator(".mf-shop-history");
      expect(await styleOf(history, ["border-top-width", "padding-top", "row-gap"]), `History, ${at}`).toEqual({
        "border-top-width": "1px",
        "padding-top": "6px",
        "row-gap": "6px",
      });
      expect(await styleOf(history.locator("h3"), ["font-size", "font-weight"]), `History's title, ${at}`).toEqual({ "font-size": "13px", "font-weight": "600" });
      expect(await styleOf(history.locator("li").first(), ["font-size", "color"]), `a line of History, ${at}`).toEqual({ "font-size": "13px", color: colour.text });
    }

    // The panel stacks at 960 and below, where every admin board stacks (`a-grid2`), and
    // keeps its column beside the list above.
    for (const [width, stacked] of [
      [960, true],
      [961, false],
    ] as const) {
      await page.setViewportSize({ width, height: 900 });
      await expect(page.locator(".mf-shop-order")).toBeVisible();
      const listBox = await boxOf(page.locator(".mf-shop-order-list"), "the list");
      const side = await boxOf(page.locator(".mf-shop-side"), "the panel");
      expect(side.y >= listBox.y + listBox.height, `stacked at ${String(width)} (${name})`).toBe(stacked);
    }
  });
}
