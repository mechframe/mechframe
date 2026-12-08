// downloads measured against VM Website's AdminDownloads board (downloads 0.1.2, its DA1 to
// DA8), in both themes at 1440 and at a phone's 390. downloads' admin reads are answered
// here with the board's own stand-ins (three purchases of one video: a member who used all
// five downloads, a guest with two used, a member with one; two private files, each sold as
// it; the default Rules), so nothing is bought. Sizes the board fixes in code are compared
// as numbers, a gap as the space between two boxes (the harness has no Geist, so no height
// that rides on the font), and a colour as the theme's token as the page computes it.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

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

async function colours(page: Page): Promise<Record<"strong" | "text" | "muted" | "danger", string>> {
  return {
    strong: await computed(page, "color", "var(--mf-color-text-strong)"),
    text: await computed(page, "color", "var(--mf-color-text)"),
    muted: await computed(page, "color", "var(--mf-color-text-muted)"),
    danger: await computed(page, "color", "var(--mf-color-danger)"),
  };
}

const DAY = 86_400_000;
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString();
const ID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const TITLE = "Night Drive (video)";

function grant(n: number, customer: string, member: boolean, uses: number) {
  return {
    id: ID(100 + n),
    file: { id: ID(1), title: TITLE },
    customer,
    email: member ? null : `${customer.toLowerCase()}@example.test`,
    member,
    order_number: 1000 + n,
    uses,
    uses_left: 5 - uses,
    revoked: false,
    bought_at: ago(n),
    used_at: uses ? ago(0) : null,
  };
}

function file(n: number) {
  return {
    id: ID(n),
    version: 1,
    title: TITLE,
    filename: `night-drive-${String(n)}.mp4`,
    content_type: "video/mp4",
    bytes: Math.round(1.2 * 1024 ** 3),
    created_at: ago(9),
    uses: [{ label: `Sold as ${TITLE}`, link: "/admin/shop/products" }],
    grants: 3,
  };
}

/** downloads' admin reads answered with the board's stand-ins. */
async function standIns(page: Page): Promise<void> {
  await page.route(/\/api\/downloads\/admin\/grants(\?.*)?$/, (route) =>
    route.fulfill({ json: { items: [grant(1, "Ama", true, 5), grant(2, "Kofi", false, 2), grant(3, "Esi", true, 1)], next_cursor: null } }),
  );
  await page.route(/\/api\/downloads\/admin\/files(\?.*)?$/, (route) => route.fulfill({ json: { items: [file(1), file(2)], next_cursor: null } }));
  await page.route(/\/api\/downloads\/admin\/rules$/, (route) =>
    route.fulfill({ json: { version: 1, per_purchase: 5, link_minutes: 5, email_guests: true, in_account: true } }),
  );
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Downloads measures as VM Website's AdminDownloads board (${name})`, async ({ page }) => {
    const staff = await makeUser(page.request, "downloads-boards", { totp: true, roles: ["member", "admin"] });
    await standIns(page);
    await signInTo(page, staff, "/admin/downloads");
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.reload();
      await theme(page, name, canvas);
      const at = `${name} at ${String(size.width)}`;
      const colour = await colours(page);
      const table = page.getByRole("table", { name: "Who can download what" });
      await expect(table.getByRole("rowheader", { name: /Ama/ })).toBeVisible();
      await expect(page.getByText("night-drive-2.mp4")).toBeVisible();

      // DA1: the alert in the warning tone, its Allow more the kit's small button, 20px over
      // the purchases' card.
      const alert = page.locator(".mf-attention");
      await expect(alert).toHaveClass(/mf-attention--warning/);
      await expect(alert.getByRole("img", { name: "Warning" })).toBeVisible();
      const allow = alert.getByRole("button", { name: "Allow more" });
      expect((await boxOf(allow, "the alert's Allow more")).height, `the alert's Allow more, ${at}`).toBeCloseTo(34, 0);
      const card = page.locator(".mf-downloads-page > .mf-card");
      const cardBox = await boxOf(card, "the purchases' card");
      const alertBox = await boxOf(alert, "the alert");
      expect(cardBox.y - (alertBox.y + alertBox.height), `the alert to the purchases, ${at}`).toBeCloseTo(20, 0);

      // DA2: the table fills its card: no padding, the head row at the card's top, the head's
      // first word 10px in from the card's edge (its 1px border, then the cell's 10px).
      expect(await styleOf(card, ["padding-top", "padding-left"]), `the purchases' card, ${at}`).toEqual({ "padding-top": "0px", "padding-left": "0px" });
      const head = table.locator("thead th").first();
      const headBox = await boxOf(head, "the Customer head");
      expect(headBox.y - cardBox.y, `the head row at the card's top, ${at}`).toBeCloseTo(1, 0);
      expect(headBox.x - cardBox.x, `the head at the card's edge, ${at}`).toBeCloseTo(1, 0);
      expect(await styleOf(head, ["padding-left"]), `the head's first word, ${at}`).toEqual({ "padding-left": "10px" });

      // DA3: the rows 63px, as their 38px buttons and the cells' 12px make them; the buttons at
      // the start of their column, after the cell's 10px.
      const rows = table.locator("tbody tr");
      await expect(rows).toHaveCount(3);
      // At 1440, as the ask measures it (at 390 the words wrap in the table's scroll box, as the
      // board's do). Top to top: the collapsed table gives each row half of its 1px rule, so the
      // last, with no rule under it, is 62.5 by itself.
      if (size.width === 1440) {
        const rowBoxes: Box[] = [];
        for (let index = 0; index < 3; index += 1) rowBoxes.push(await boxOf(rows.nth(index), `row ${String(index + 1)}`));
        for (let index = 0; index < 2; index += 1) {
          expect((rowBoxes[index + 1]?.y ?? 0) - (rowBoxes[index]?.y ?? 0), `row ${String(index + 1)}, ${at}`).toBeCloseTo(63, 0);
        }
        const last = rowBoxes[2]?.height ?? 0;
        expect(last >= 62.5 && last <= 63, `row 3 (${String(last)}), ${at}`).toBe(true);
      }
      const used = rows.nth(0);
      const actions = used.locator(":scope > *").last();
      const first = actions.getByRole("button", { name: "Allow more" });
      const firstBox = await boxOf(first, "the row's Allow more");
      expect(firstBox.height, `the row's Allow more, ${at}`).toBeCloseTo(38, 0);
      expect((await boxOf(actions.getByRole("button", { name: "Revoke" }), "Revoke")).height, `Revoke, ${at}`).toBeCloseTo(38, 0);
      expect(firstBox.x - (await boxOf(actions, "the actions' cell")).x, `the actions at their column's start, ${at}`).toBeCloseTo(10, 0);
      expect(await styleOf(actions, ["padding-top", "padding-left"]), `the actions' cell, ${at}`).toEqual({ "padding-top": "12px", "padding-left": "10px" });

      // DA4: the customer's name 600 in the strong colour, and their second line 13px, 400, muted.
      const who = used.locator(".mf-downloads-who");
      expect(await styleOf(who.locator(":scope > *").first(), ["font-weight", "color"]), `the customer, ${at}`).toEqual({ "font-weight": "600", color: colour.strong });
      for (const [what, found] of [
        ["Member", who.getByText("Member", { exact: true })],
        ["Guest, by email", rows.nth(1).getByText("Guest, by email", { exact: true })],
      ] as const) {
        expect(await styleOf(found, ["font-size", "font-weight", "color"]), `${what}, ${at}`).toEqual({ "font-size": "13px", "font-weight": "400", color: colour.muted });
      }
      expect(await styleOf(who, ["row-gap"]), `the customer's two lines, ${at}`).toEqual({ "row-gap": "2px" });

      // DA5: a used-up count in the danger colour; DA6: the item, the other counts and the day
      // in the soft text colour.
      expect(await styleOf(used.getByText("5 of 5 used"), ["color"]), `5 of 5 used, ${at}`).toEqual({ color: colour.danger });
      expect(await styleOf(rows.nth(1).getByText("2 of 5 used"), ["color"]), `2 of 5 used, ${at}`).toEqual({ color: colour.text });
      const cells = used.locator(":scope > *");
      expect(await styleOf(cells.nth(1).locator("span"), ["color"]), `the item, ${at}`).toEqual({ color: colour.text });
      expect(await styleOf(cells.nth(3).locator("span"), ["color"]), `the day, ${at}`).toEqual({ color: colour.text });

      // Private files and Rules: 20px under the purchases, beside each other and 20px apart at
      // 1440, one under the other at 390; each card 18px in.
      const files = page.locator(".mf-downloads-two > .mf-card").nth(0);
      const rules = page.locator(".mf-downloads-two > .mf-card").nth(1);
      const filesBox = await boxOf(files, "Private files");
      const rulesBox = await boxOf(rules, "Rules");
      expect(filesBox.y - (cardBox.y + cardBox.height), `the purchases to Private files, ${at}`).toBeCloseTo(20, 0);
      if (size.width === 1440) {
        expect(rulesBox.x - (filesBox.x + filesBox.width), `Private files to Rules, ${at}`).toBeCloseTo(20, 0);
        expect(rulesBox.y, `Rules beside Private files, ${at}`).toBeCloseTo(filesBox.y, 0);
      } else {
        expect(rulesBox.y - (filesBox.y + filesBox.height), `Private files to Rules, ${at}`).toBeCloseTo(20, 0);
      }
      for (const [what, part] of [
        ["Private files", files],
        ["Rules", rules],
      ] as const) {
        expect(await styleOf(part, ["padding-top", "padding-left"]), `${what}' card, ${at}`).toEqual({ "padding-top": "18px", "padding-left": "18px" });
        expect(await styleOf(part.locator("h2"), ["font-size", "font-weight"]), `${what}' heading, ${at}`).toEqual({ "font-size": "16px", "font-weight": "600" });
        // DA14 (VM Website's measure of #231): the heading in the font's own line, as the board's
        // (21px for 16px Geist), not the kit's h2 line (1.3, so 20.8px), which set everything under
        // it a fraction of a pixel high. Measured against the same words in the same font.
        expect(await styleOf(part.locator("h2"), ["line-height"]), `${what}' heading's line, ${at}`).toEqual({ "line-height": "normal" });
        const [drawn, ownLine] = await part.locator("h2").evaluate((node) => {
          const style = getComputedStyle(node);
          const probe = document.createElement("span");
          probe.textContent = node.textContent;
          Object.assign(probe.style, {
            display: "block",
            position: "absolute",
            visibility: "hidden",
            whiteSpace: "nowrap",
            fontFamily: style.fontFamily,
            fontSize: style.fontSize,
            fontWeight: style.fontWeight,
            lineHeight: "normal",
          });
          document.body.append(probe);
          const own = probe.getBoundingClientRect().height;
          probe.remove();
          return [node.getBoundingClientRect().height, own];
        });
        expect(drawn, `${what}' heading's height, ${at}`).toBeCloseTo(ownLine, 1);
      }

      // DA7: "In the private storage bucket" 13px beside the heading, at 390 too; a file's name
      // 14px, 400, its line 13px muted; Private in the info tone at the row's end, centred on it.
      const heading = await boxOf(files.locator("h2"), "Private files' heading");
      const where = files.getByText("In the private storage bucket");
      const whereBox = await boxOf(where, "the bucket's words");
      expect(await styleOf(where, ["font-size", "color"]), `the bucket's words, ${at}`).toEqual({ "font-size": "13px", color: colour.muted });
      expect(whereBox.x > heading.x + heading.width && whereBox.y < heading.y + heading.height, `the bucket's words beside the heading, ${at}`).toBe(true);
      const row = files.locator(".mf-downloads-file").first();
      expect(await styleOf(row.getByText("night-drive-1.mp4"), ["font-size", "font-weight"]), `a file's name, ${at}`).toEqual({ "font-size": "14px", "font-weight": "400" });
      const line = row.getByText(`${TITLE}, 1.2 GB, sold as ${TITLE}`);
      expect(await styleOf(line, ["font-size", "color"]), `a file's line, ${at}`).toEqual({ "font-size": "13px", color: colour.muted });
      const pill = row.getByText("Private", { exact: true });
      await expect(pill).toHaveClass(/mf-pill--info/);
      const rowBox = await boxOf(row, "a file's row");
      const pillBox = await boxOf(pill, "Private");
      expect(rowBox.x + rowBox.width - (pillBox.x + pillBox.width), `Private at the row's end, ${at}`).toBeCloseTo(0, 0);
      // Centred on the row under its 1px rule.
      expect(pillBox.y + pillBox.height / 2, `Private centred on the row, ${at}`).toBeCloseTo(rowBox.y + 1 + (rowBox.height - 1) / 2, 0);
      expect(await styleOf(row, ["padding-top", "column-gap"]), `a file's row, ${at}`).toEqual({ "padding-top": "12px", "column-gap": "12px" });

      // DA8: the two fields 12px apart, so each is 245px wide at 1440; one under the other at 390.
      const fields = rules.locator(".mf-downloads-rules > *");
      const perPurchase = await boxOf(fields.nth(0), "Downloads per purchase");
      const minutes = await boxOf(fields.nth(1), "Each link works for");
      if (size.width === 1440) {
        expect(minutes.x - (perPurchase.x + perPurchase.width), `the fields apart, ${at}`).toBeCloseTo(12, 0);
        expect(perPurchase.width, `a field's width, ${at}`).toBeCloseTo(245, 0);
      } else {
        expect(minutes.y - (perPurchase.y + perPurchase.height), `the fields one under the other, ${at}`).toBeCloseTo(12, 0);
      }
      expect(await axe(page), `axe, ${at}`).toEqual([]);
    }

    // Private files and Rules stack at 960 and below, where every admin board stacks (`a-grid2`).
    for (const [width, stacked] of [
      [960, true],
      [961, false],
    ] as const) {
      await page.setViewportSize({ width, height: 900 });
      const files = await boxOf(page.locator(".mf-downloads-two > .mf-card").nth(0), "Private files");
      const rules = await boxOf(page.locator(".mf-downloads-two > .mf-card").nth(1), "Rules");
      expect(rules.y >= files.y + files.height, `stacked at ${String(width)} (${name})`).toBe(stacked);
    }
  });
}

// CodeRabbit on #231: a long name with no spaces, on a file nothing sells yet (so Delete is
// beside Private), wraps inside its column at 390 rather than running under the buttons.
test("a long file name stays in its column at 390", async ({ page }) => {
  const staff = await makeUser(page.request, "downloads-boards", { totp: true, roles: ["member", "admin"] });
  await standIns(page);
  const long = { ...file(3), filename: "NightDriveUncompressedMasterFinalFinal4K.mp4", uses: [], grants: 0 };
  await page.route(/\/api\/downloads\/admin\/files(\?.*)?$/, (route) => route.fulfill({ json: { items: [long], next_cursor: null } }));
  await page.setViewportSize({ width: 390, height: 844 });
  await signInTo(page, staff, "/admin/downloads");
  const row = page.locator(".mf-downloads-file").first();
  const name = row.getByText(long.filename);
  await expect(name).toBeVisible();
  const words = await boxOf(row.locator(".mf-downloads-who"), "the file's words");
  const pill = await boxOf(row.getByText("Private", { exact: true }), "Private");
  // The text's own right edge, not its box's: a word too long for the box runs out of it.
  const textRight = await name.evaluate((node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    return Math.max(...Array.from(range.getClientRects(), (rect) => rect.right));
  });
  expect(textRight, "the name inside its column").toBeLessThanOrEqual(words.x + words.width + 0.5);
  expect(words.x + words.width, "the words before Private").toBeLessThanOrEqual(pill.x - 12 + 0.5);
  await expect(row.getByRole("button", { name: "Delete" })).toBeVisible();
});
