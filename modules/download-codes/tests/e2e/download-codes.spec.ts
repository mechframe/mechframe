// Download codes in a browser (`dev plans/contracts/download-codes.md` §6): staff add a file on
// Downloads, make codes for it and get the cards and the list; a stranger opens one from its QR
// code's link and downloads the very file; staff look the code up and stop the rest. Then the
// pages and their dialogs at their worst, the answers given by the test, as a computer and a
// phone draw them: nothing serious for axe, nothing wider than the screen, in both themes.
import { expect, test, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { readFile } from "node:fs/promises";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { BatchView, FoundCode, Opened } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const LONG = "averylongnamewithnobreakinitanywhereatallsoithastobebrokensomewherebythepage";
const CODE = "WWWW-MMMM-QQQQ";
const ID = "0190a000-0000-7000-8000-00000000000";
const FILE = { file_id: `${ID}1`, title: LONG, kind: "document", bytes: 5 * 1024 ** 3, uses: 45, uses_left: 5, revoked: false } as const;
const OPENED: Opened = {
  code: CODE,
  name: LONG,
  note: `${LONG}${LONG}`,
  files: [FILE, { ...FILE, file_id: `${ID}2`, uses: 50, uses_left: 0 }, { ...FILE, file_id: `${ID}3`, revoked: true }],
  key: null,
  in_account: false,
};
const BATCH: BatchView = {
  id: `${ID}4`,
  version: 1,
  name: LONG,
  note: LONG,
  files: [
    { id: `${ID}1`, title: LONG, line: LONG },
    { id: `${ID}2`, title: LONG, line: "Document, 5 GB" },
  ],
  shared: true,
  uses: 50,
  ends_at: "2030-12-31T23:59:00+00:00",
  state: "on",
  count: 100_000,
  opened: 0,
  code: CODE,
  link: `https://${LONG}.example/code#${CODE}`,
  prints: true,
  created_at: "2030-01-07T15:00:00+00:00",
};
const FOUND: FoundCode = { code: CODE, batch_id: BATCH.id, name: LONG, shared: false, state: "used", count: 1, opened: 1, opened_at: "2030-01-08T15:00:00+00:00", files: OPENED.files };

/** The page is no wider than the screen, whatever it holds, nor with wider letters (WCAG 1.4.12). */
async function fits(page: Page, what: string): Promise<void> {
  const over = () => page.evaluate(() => Math.max(...[document.documentElement, ...document.querySelectorAll("dialog[open], [role=dialog]")].map((each) => each.scrollWidth - each.clientWidth)));
  expect(await over(), what).toBe(0);
  // In the widest face a machine draws them in: GitHub's, which isn't this one's.
  await page.evaluate(() => {
    const wider = new CSSStyleSheet();
    wider.replaceSync("* { font-family: 'DejaVu Sans' !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }");
    document.adoptedStyleSheets = [wider];
  });
  expect(await over(), `${what}, with wider letters`).toBe(0);
  await page.evaluate(() => {
    document.adoptedStyleSheets = [];
  });
}

async function saved(page: Page, name: string): Promise<{ name: string; bytes: Buffer }> {
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name }).click()]);
  return { name: file.suggestedFilename(), bytes: await readFile(await file.path()) };
}

test("codes made for a file, and one of them opened by a stranger from its QR code's link", async ({ page, browser }) => {
  // An upload through the bucket, which is slow here, and two people.
  test.setTimeout(120_000);
  const mark = randomBytes(4).toString("hex");
  const title = `Night Drive ${mark}`;
  const bytes = randomBytes(4096);
  const staff = await makeUser(page.request, "codes-staff", { roles: ["member", "admin"], totp: true });
  await signInTo(page, staff, "/admin/downloads");
  await page.getByRole("button", { name: "Add a file" }).click();
  const adding = page.getByRole("dialog", { name: "Add a file" });
  await adding.getByLabel("File").setInputFiles({ name: `night-drive-${mark}.wav`, mimeType: "audio/wav", buffer: bytes });
  await adding.getByLabel("Title").fill(title);
  await adding.getByRole("button", { name: "Add the file" }).click();
  await expect(page.getByText(`${title} is in the private files.`)).toBeVisible({ timeout: 45_000 });

  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Download codes", exact: true }).click();
  await page.getByRole("button", { name: "Make codes" }).click();
  const making = page.getByRole("dialog", { name: "Make codes" });
  await making.getByLabel("What they're for").fill(`The CD ${mark}`);
  await making.getByRole("button", { name: "Add a file" }).click();
  const picking = page.getByRole("dialog", { name: "Add a file" });
  await picking.getByRole("searchbox").fill(mark);
  await picking.getByRole("button", { name: new RegExp(`Add.*${title}`) }).click();
  await page.keyboard.press("Escape");
  await expect(picking).toBeHidden();
  await making.getByLabel("How many codes").fill("12");
  await making.getByRole("button", { name: "Make them" }).click();

  const getting = page.getByRole("dialog", { name: "Get the codes" });
  await expect(getting.getByText("12 codes, and each opens for one person.")).toBeVisible();
  const cards = await saved(page, "Get the cards");
  expect(cards.name).toBe("download-cards.pdf");
  expect(cards.bytes.subarray(0, 5).toString()).toBe("%PDF-");
  const list = (await saved(page, "Get the list")).bytes.toString().trim().split(/\r?\n/);
  expect(list).toHaveLength(13);
  const [code = "", link = ""] = (list[1] ?? "").split(",");
  await getting.getByRole("button", { name: "Done" }).click();

  // The link a QR code holds, in the browser of someone who was handed the card.
  const context = await browser.newContext();
  const stranger = await context.newPage();
  const asked: string[] = [];
  stranger.on("request", (request) => asked.push(request.url()));
  await stranger.goto(link.replace(/^https?:\/\/[^/]+/, ""));
  await expect(stranger.getByLabel("Your code")).toHaveValue(code);
  await stranger.getByRole("button", { name: "Open it" }).click();
  await expect(stranger.getByRole("heading", { name: `The CD ${mark}` })).toBeFocused();
  await expect(stranger.getByText("5 of 5 downloads left")).toBeVisible();
  const got = await saved(stranger, `Download ${title}`);
  expect(got.name).toBe(`night-drive-${mark}.wav`);
  expect(got.bytes.equals(bytes)).toBe(true);
  await expect(stranger.getByText("4 of 5 downloads left")).toBeVisible();
  // No address the site was asked for holds the code.
  expect(asked.filter((url) => url.split("#")[0]?.includes(code))).toEqual([]);
  // It's open again after a reload, with nothing spent.
  await stranger.reload();
  await expect(stranger.getByText("4 of 5 downloads left")).toBeVisible();
  await context.close();

  await page.getByLabel("The code", { exact: true }).fill(code);
  await page.getByRole("button", { name: "Look it up" }).click();
  await expect(page.getByText(`${title}: 4 of 5 downloads left`)).toBeVisible();
  await page.getByRole("button", { name: `Stop The CD ${mark}` }).click();
  await expect(page.getByText("Stopped. What somebody opened already stays theirs.")).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: `The CD ${mark}` });
  // The list is read again, or this says what it was.
  await page.reload();
  await expect(row).toContainText("1 of 12 codes");
  await expect(row).toContainText("Stopped");
  const unopened = (list[2] ?? "").split(",")[0] ?? "";
  await page.goto("/code");
  await page.getByLabel("Your code").fill(unopened);
  await page.getByRole("button", { name: "Open it" }).click();
  await expect(page.getByText(/This code was stopped/)).toBeVisible();
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the pages at their worst (${name})`, async ({ page, request }) => {
    const staff = await makeUser(request, "codes-staff", { roles: ["member", "admin"], totp: true });
    await page.route("**/api/download-codes/admin/batches", (route) => route.fulfill({ json: { items: [BATCH, { ...BATCH, id: `${ID}5`, state: "stopped" }], next_cursor: null } }));
    await page.route("**/api/download-codes/admin/find", (route) => route.fulfill({ json: FOUND }));
    await page.route("**/api/download-codes/open", (route) => route.fulfill({ json: OPENED }));
    await signInTo(page, staff, "/admin/download-codes");
    await page.getByLabel("The code", { exact: true }).fill(CODE);
    await page.getByRole("button", { name: "Look it up" }).click();
    await expect(page.getByRole("button", { name: "Allow more downloads" })).toBeVisible();
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      const at = `at ${String(size.width)}`;
      await page.setViewportSize(size);
      await fits(page, `the admin page ${at}`);
      expect(await axe(page), `the admin page ${at}`).toEqual([]);
      for (const [button, title, close] of [
        [`Change ${LONG}`, "Change these codes", "Cancel"],
        [`Get the codes for ${LONG}`, "Get the codes", "Done"],
        ["Make codes", "Make codes", "Cancel"],
      ] as const) {
        await page.getByRole("button", { name: button }).first().click();
        const dialog = page.getByRole("dialog", { name: title });
        await expect(dialog).toBeVisible();
        await fits(page, `${title} ${at}`);
        expect(await axe(page), `${title} ${at}`).toEqual([]);
        await dialog.getByRole("button", { name: close }).click();
        await expect(dialog).toBeHidden();
      }
    }
    await page.goto(`/code#${CODE}`);
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page, `the box at ${String(size.width)}`);
      expect(await axe(page), `the box at ${String(size.width)}`).toEqual([]);
    }
    await page.getByRole("button", { name: "Open it" }).click();
    await expect(page.getByRole("list", { name: "What your code opens" })).toBeVisible();
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page, `what it opens at ${String(size.width)}`);
      expect(await axe(page), `what it opens at ${String(size.width)}`).toEqual([]);
    }
  });
}
