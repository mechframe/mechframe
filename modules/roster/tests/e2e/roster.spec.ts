// roster in a browser (`dev plans/contracts/roster.md` §7): an editor adds a member on
// Collective › Members, fills in and shows their profile, and finds them in the
// order; a visitor finds them on the Collective page and opens their page. Each page
// has nothing serious for axe, in both themes, at 1440 and at a phone's 390. Every
// answer is the e2e server's own: a profile needs no storage until it has a photo.
// Then Members and a profile's editor are measured against VM Website's AdminMembers
// and AdminMember boards (its board check of 2026-11-29: D1 to D4, K3 to K6).
import { randomBytes } from "node:crypto";

import { expect, test, type Locator, type Page, type Route } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

/** axe at each width, the page as it is. */
async function cleanAtEachWidth(page: Page): Promise<void> {
  for (const size of WIDTHS) {
    await page.setViewportSize(size);
    expect(await axe(page)).toEqual([]);
  }
  await page.setViewportSize(WIDTHS[0]);
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor adds and shows a member, and a visitor opens their page (${name})`, async ({ page, browser }) => {
    const editor = await makeUser(page.request, "roster", { totp: true, roles: ["member", "editor"] });
    const tag = randomBytes(4).toString("hex");
    const member = `Moya ${tag}`;

    await signInTo(page, editor, "/admin/roster");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Members" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Members" })).toBeVisible();

    await page.getByRole("button", { name: "Add a member" }).click();
    const adding = page.getByRole("dialog", { name: "Add a member" });
    await adding.getByRole("textbox", { name: "Name" }).fill(member);
    expect(await axe(page)).toEqual([]);
    await adding.getByRole("button", { name: "Add", exact: true }).click();

    await expect(page.getByRole("heading", { level: 1, name: member })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Address" })).toHaveValue(`moya-${tag}`);
    await page.getByRole("textbox", { name: "What they do" }).fill("Singer and poet");
    await page.getByRole("textbox", { name: "Bio" }).fill("Soul from the city.\n\nA second thought.");
    await page.getByRole("textbox", { name: "Link 1" }).fill("https://soundcloud.com/moya");
    await page.getByRole("switch", { name: "Show on the Collective page" }).click();
    await cleanAtEachWidth(page);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("link", { name: "View profile" })).toHaveAttribute("href", `/collective/moya-${tag}`);
    await cleanAtEachWidth(page);

    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Members" }).click();
    const order = page.getByRole("list", { name: "Members, in order" });
    await expect(order.getByRole("listitem").filter({ hasText: member })).toContainText("Shown");
    await cleanAtEachWidth(page);

    // A visitor, with no session: the Collective page lists them, and their card opens their page.
    const visitor = await browser.newContext();
    const reader = await visitor.newPage();
    await reader.goto("/collective");
    await theme(reader, name, canvas);
    await expect(reader.getByRole("heading", { level: 1, name: "Members" })).toBeVisible();
    const card = reader.getByRole("link", { name: new RegExp(member) });
    await expect(card).toHaveAttribute("href", `/collective/moya-${tag}`);
    await cleanAtEachWidth(reader);

    await card.click();
    await expect(reader).toHaveURL(new RegExp(`/collective/moya-${tag}$`));
    await expect(reader.getByRole("heading", { level: 1, name: member })).toBeVisible();
    await expect(reader.getByText("A second thought.")).toBeVisible();
    await expect(reader.getByRole("link", { name: "SoundCloud" })).toHaveAttribute("href", "https://soundcloud.com/moya");
    await cleanAtEachWidth(reader);
    await visitor.close();
  });
}

type Box = { x: number; y: number; width: number; height: number };

async function boxOf(locator: Locator, what: string): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

/** The right edge of a node's words as drawn, past its box when they overflow it. */
async function inkRight(locator: Locator): Promise<number> {
  return locator.evaluate((node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    return Math.max(...[...range.getClientRects()].map((rect) => rect.right));
  });
}

/** How many lines a node's words take. */
async function linesOf(locator: Locator): Promise<number> {
  return locator.evaluate((node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    return new Set([...range.getClientRects()].map((rect) => Math.round(rect.top))).size;
  });
}

async function styleOf(locator: Locator, property: "fontSize" | "fontWeight" | "lineHeight"): Promise<string> {
  return locator.evaluate((node, name) => getComputedStyle(node)[name], property);
}

/** One thing on the work list, as the board draws J Tone's: the editor's read answers it, so no other module's item is needed. */
const CATALYST = {
  type: "discography.release",
  id: "00000000-0000-4000-8000-0000000000c1",
  title: "Catalyst (full album)",
  line: "Album · 2024",
  image: null,
  live: true,
  gone: false,
};

async function withWork(route: Route): Promise<void> {
  if (route.request().method() !== "GET") {
    await route.fallback();
    return;
  }
  const response = await route.fetch();
  const body = (await response.json()) as Record<string, unknown>;
  await route.fulfill({ response, json: { ...body, work: [CATALYST] } });
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Members and a profile's editor sit as VM Website's boards draw them (${name})`, async ({ page }) => {
    const editor = await makeUser(page.request, "roster-boards", { totp: true, roles: ["member", "editor"] });
    const long = `petroTHAdestroyer${randomBytes(3).toString("hex")}`;
    await page.route(/\/api\/roster\/admin\/profiles\/[0-9a-f-]{36}(\?.*)?$/, withWork);
    await signInTo(page, editor, "/admin/roster");
    await theme(page, name, canvas);
    await page.getByRole("button", { name: "Add a member" }).click();
    const adding = page.getByRole("dialog", { name: "Add a member" });
    await adding.getByRole("textbox", { name: "Name" }).fill(long);
    await adding.getByRole("button", { name: "Add", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: long })).toBeVisible();
    const work = page.getByRole("list", { name: "On this page" }).getByRole("listitem").first();
    await expect(work).toContainText("Catalyst (full album)");

    // K5: a card's heading in the font's own line, as the kit's card titles are.
    for (const heading of ["Profile", "Account", "On the site"]) {
      expect.soft(await styleOf(page.getByRole("heading", { level: 2, name: heading, exact: true }), "lineHeight"), heading).toBe("normal");
    }
    // K5's rest (0.1.2): the fieldsets' headings, legends, the same.
    for (const [legend, fieldset] of [
      ["Disciplines", ".mf-roster-disciplines"],
      ["On this page", ".mf-roster-work"],
      ["Links", ".mf-roster-links"],
    ] as const) {
      expect.soft(await styleOf(page.locator(`${fieldset} > legend`), "lineHeight"), legend).toBe("normal");
    }
    // K6: the side column 320 px, beside the main one.
    const side = await boxOf(page.locator(".mf-roster-editor-side"), "the side column");
    const main = await boxOf(page.locator(".mf-roster-editor-main"), "the main column");
    expect.soft(Math.round(side.width)).toBe(320);
    expect.soft(side.x).toBeGreaterThan(main.x + main.width);

    // D4: a work row's words keep its width, in two lines at most; on a phone its buttons sit under them.
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      const at = `${String(size.width)}px`;
      const [row, words, actions] = await Promise.all([
        boxOf(work, "the work row"),
        boxOf(work.locator(".mf-roster-work-words"), "the work's words"),
        boxOf(work.locator(".mf-roster-work-actions"), "the work's buttons"),
      ]);
      expect.soft(await linesOf(work.locator(".mf-roster-work-title")), at).toBeLessThanOrEqual(2);
      if (size.width < 640) {
        expect.soft(actions.y, at).toBeGreaterThanOrEqual(words.y + words.height - 1);
        expect.soft(words.width, at).toBeGreaterThanOrEqual(row.width * 0.75);
      } else {
        expect.soft(actions.y, at).toBeLessThan(words.y + words.height);
      }
    }
    await page.setViewportSize(WIDTHS[0]);

    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Members" }).click();
    const order = page.getByRole("list", { name: "Members, in order" });
    const row = order.getByRole("listitem").filter({ hasText: long });
    await expect(row).toBeVisible();
    const notes = page.getByRole("main").locator(".mf-attention");
    await expect(notes).toHaveCount(2);
    const card = page.locator(".mf-card", { has: order });
    // K4: the list in the kit's card, its heads 12 px at 600, a name 14 px at 600.
    await expect.soft(card).toHaveCount(1);
    const heads = page.locator(".mf-roster-head");
    expect.soft(await styleOf(heads.getByText("Member", { exact: true }), "fontSize")).toBe("12px");
    expect.soft(await styleOf(heads.getByText("Member", { exact: true }), "fontWeight")).toBe("600");
    expect.soft(await styleOf(row.locator(".mf-roster-row-name"), "fontSize")).toBe("14px");
    expect.soft(await styleOf(row.locator(".mf-roster-row-name"), "fontWeight")).toBe("600");

    // D1: each head over its column.
    const first = order.getByRole("listitem").first();
    const columns: [string, Locator][] = [
      ["#", first.locator(".mf-roster-row-number")],
      ["Member", first.locator(".mf-roster-row-member")],
      ["Photo", first.locator(".mf-roster-row-cell").nth(0)],
      ["Account", first.locator(".mf-roster-row-cell").nth(1)],
      ["On the site", first.locator(".mf-roster-row-cell").nth(2)],
    ];
    for (const [label, cell] of columns) {
      const [head, under] = await Promise.all([boxOf(heads.getByText(label, { exact: true }), label), boxOf(cell, `${label}'s cell`)]);
      expect.soft(Math.abs(head.x - under.x), label).toBeLessThan(1);
    }

    const edit = row.getByRole("link", { name: `Edit ${long}` });
    const up = row.getByRole("button", { name: `Move ${long} up` });
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      const at = `${String(size.width)}px`;
      // D3: 12 px between the notes, 20 px under the last.
      const [one, two, listed] = await Promise.all([boxOf(notes.nth(0), "the first note"), boxOf(notes.nth(1), "the second note"), boxOf(card, "the members' card")]);
      expect.soft(Math.round(two.y - (one.y + one.height)), at).toBe(12);
      expect.soft(Math.round(listed.y - (two.y + two.height)), at).toBe(20);
      // K3: Edit is the kit's small button, as tall as Move up.
      const [editBox, upBox] = await Promise.all([boxOf(edit, "Edit"), boxOf(up, "Move up")]);
      expect.soft(Math.round(editBox.height), at).toBe(Math.round(upBox.height));
      // D2: a long name breaks in its cell, clear of Edit.
      expect.soft(await inkRight(row.locator(".mf-roster-row-name")), at).toBeLessThanOrEqual(editBox.x - 6);
    }
    await page.setViewportSize(WIDTHS[0]);
  });
}
