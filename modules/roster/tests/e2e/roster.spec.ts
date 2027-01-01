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

// On a phone, 600px and under, a member's name has a line of its own (the owner's pick, 2026-12-31):
// whole words, clear of the buttons. One pixel wider it stands beside them again.
for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a member's name keeps its words whole on a phone (${name})`, async ({ page }) => {
    const editor = await makeUser(page.request, "roster-small", { totp: true, roles: ["member", "editor"] });
    const member = `Anneliese Hollingsworth ${randomBytes(3).toString("hex")}`;
    await signInTo(page, editor, "/admin/roster");
    await page.getByRole("button", { name: "Add a member" }).click();
    const adding = page.getByRole("dialog", { name: "Add a member" });
    await adding.getByRole("textbox", { name: "Name" }).fill(member);
    await adding.getByRole("button", { name: "Add", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: member })).toBeVisible();
    await page.goto("/admin/roster");
    const row = page.getByRole("list", { name: "Members, in order" }).getByRole("listitem").filter({ hasText: member });
    for (const width of [320, 360, 390, 430, 600]) {
      await page.setViewportSize({ width, height: 720 });
      await theme(page, name, canvas);
      const at = `${String(width)}px`;
      const broken = await row.locator(".mf-roster-row-name").evaluate((found) => {
        const text = found.firstChild as Text;
        return [...text.data.matchAll(/\S+/g)]
          .filter((word) => {
            const range = document.createRange();
            range.setStart(text, word.index);
            range.setEnd(text, word.index + word[0].length);
            return range.getClientRects().length > 1;
          })
          .map((word) => word[0]);
      });
      expect.soft(broken, at).toEqual([]);
      const [up, words, edit] = await Promise.all([
        boxOf(row.getByRole("button", { name: `Move ${member} up` }), "Move up"),
        boxOf(row.locator(".mf-roster-row-member"), "the name"),
        boxOf(row.getByRole("link", { name: `Edit ${member}` }), "Edit"),
      ]);
      // The buttons keep one line, in the order the keyboard takes them, and the name is under them.
      expect.soft(Math.round(up.y), at).toBe(Math.round(edit.y));
      expect.soft(words.y, at).toBeGreaterThanOrEqual(up.y + up.height);
      expect.soft(await page.evaluate(() => document.documentElement.scrollWidth), at).toBeLessThanOrEqual(width);
    }
    expect(await axe(page)).toEqual([]);
    await page.setViewportSize({ width: 601, height: 720 });
    const beside = await boxOf(row.getByRole("button", { name: `Move ${member} up` }), "Move up");
    expect((await boxOf(row.locator(".mf-roster-row-member"), "the name")).y).toBeLessThan(beside.y + beside.height);

    // Small letters picked in the browser: 48rem is 576px then, and the columns a computer has are still
    // away wherever the name has its own line (CodeRabbit on #381).
    const browser = await page.context().newCDPSession(page);
    await browser.send("Page.setFontSizes", { fontSizes: { standard: 12 } });
    await page.setViewportSize({ width: 590, height: 720 });
    await page.reload();
    await expect(row.locator(".mf-roster-row-member")).toBeVisible();
    expect(await page.evaluate(() => matchMedia("(max-width: 48rem)").matches)).toBe(false);
    await expect(row.locator(".mf-roster-row-number")).toBeHidden();
    await expect(page.locator(".mf-roster-head").first()).toBeHidden();
  });
}

// What's written about a member is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md`
// §7): the bio before the last save, brought back from History; then the profile deleted, and
// undone from the note, hidden until it's shown again.
for (const size of WIDTHS) {
  test(`an earlier version of a profile comes back, and so does the profile from the trash, at ${String(size.width)} px`, async ({ page }) => {
    await page.setViewportSize(size);
    const editor = await makeUser(page.request, "roster-history", { totp: true, roles: ["member", "editor"] });
    const name = `Moya ${randomBytes(4).toString("hex")}`;
    await signInTo(page, editor, "/admin/roster");
    await page.getByRole("button", { name: "Add a member" }).click();
    const adding = page.getByRole("dialog", { name: "Add a member" });
    await adding.getByRole("textbox", { name: "Name" }).fill(name);
    await adding.getByRole("button", { name: "Add", exact: true }).click();
    const bio = page.getByRole("textbox", { name: "Bio" });
    await bio.fill("Two albums and counting.");
    await page.getByRole("switch", { name: "Show on the Collective page" }).click();
    await page.getByRole("button", { name: "Save", exact: true }).click();
    const view = page.getByRole("link", { name: "View profile" });
    const path = (await view.getAttribute("href")) ?? "";
    await bio.fill("Three albums and counting.");
    // Its note reads as the last save's does, so the answer itself is waited for.
    const saved = page.waitForResponse((answer) => answer.request().method() === "PATCH");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    expect((await saved).status()).toBe(200);

    // Made hidden, shown, and saved again within ten minutes by one person: two versions.
    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    await page.keyboard.press("Escape");
    await expect(list).toBeHidden();
    await expect(page.getByRole("button", { name: "History" })).toBeFocused();

    await page.getByRole("button", { name: "Delete this profile" }).click();
    const asked = page.getByRole("dialog", { name: `Delete ${name}?` });
    await expect(asked).toContainText("Their page goes from the site at once. The profile goes to Trash for 30 days, and can be brought back from there.");
    for (const [look, canvas] of Object.entries(THEMES)) {
      await theme(page, look, canvas);
      expect(await axe(page), `the delete's question in ${look}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page.getByText(`“${name}” moved to Trash.`)).toBeVisible();
    expect((await page.request.get(path)).status()).toBe(404);
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${name}” is back, as a draft.`)).toBeVisible();
    await page.getByRole("button", { name: "Open" }).click();
    await expect(bio).toHaveValue("Three albums and counting.");
    await expect(page.getByText("Hidden: nothing of it shows on the site until it's shown.")).toBeVisible();
    expect((await page.request.get(path)).status()).toBe(404);

    // The version from before it was ever shown: no bio yet, and still hidden.
    await page.getByRole("button", { name: "History" }).click();
    await list.getByRole("listitem").last().getByRole("button").click();
    const version = page.getByRole("dialog", { name: /^Version from / });
    await expect(version.getByRole("region", { name: "Bio" })).toBeVisible();
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(bio).toHaveValue("");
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
