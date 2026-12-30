// The pages in a browser (`dev plans/contracts/pages.md` §7): an editor writes a
// page in the editor, sees it under Preview, is asked before leaving with changes,
// publishes it into the footer's menu, and a visitor reads it at its address, the
// same words the server's copy says; the list, the editor and the page itself have
// nothing serious for axe, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WORDS = ":is(h1, h2, h3, p)";

/** The page's headings and paragraphs, the Updated line without its date: the page says it in the reader's own format. */
async function visibleWords(page: Page, within: string): Promise<string[]> {
  const found = await page.locator(`${within} ${WORDS}`).filter({ visible: true }).allInnerTexts();
  return found
    .map((text) => text.replace(/\s+/g, " ").trim())
    .filter(Boolean)
    .map((text) => (text.startsWith("Updated ") ? "Updated" : text));
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor writes and publishes a page, and a visitor reads it (${name})`, async ({ page, browser }) => {
    const editor = await makeUser(page.request, "pages", { totp: true, roles: ["member", "editor"] });
    const tag = randomBytes(4).toString("hex");
    const title = `Studio notes ${tag}`;
    const address = `/studio-notes-${tag}`;

    await signInTo(page, editor, "/admin/pages");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Pages" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Pages" })).toBeVisible();
    expect(await axe(page)).toEqual([]);

    await page.getByRole("link", { name: "New page" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "New page" })).toBeVisible();
    await page.getByRole("textbox", { name: "Title", exact: true }).fill(title);
    await expect(page.getByRole("textbox", { name: "Address" })).toHaveValue(address);
    await page.getByRole("textbox", { name: "Page body" }).fill("## Where we work\n\nA room with **two** windows.");
    await page.getByLabel("Menu").selectOption({ label: "Footer" });
    expect(await axe(page)).toEqual([]);

    await page.getByRole("tab", { name: "Preview" }).click();
    await expect(page.getByRole("heading", { name: "Where we work" })).toBeVisible();
    await page.getByRole("tab", { name: "Write" }).click();

    // Leaving with changes asks first; staying keeps them.
    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Pages" }).click();
    const asked = page.getByRole("dialog", { name: "You have changes that aren't saved" });
    await expect(asked).toBeVisible();
    await asked.getByRole("button", { name: "Stay" }).click();
    await expect(page.getByRole("textbox", { name: "Title", exact: true })).toHaveValue(title);

    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByText("Live. Saving changes the page on the site at once.")).toBeVisible();
    await expect(page).toHaveURL(/\/admin\/pages\/[0-9a-f-]{36}$/);

    // A visitor, with no session: the page, and the footer's link to it.
    const visitor = await browser.newContext();
    const reader = await visitor.newPage();
    const answer = await reader.goto(address);
    expect(answer?.status()).toBe(200);
    await theme(reader, name, canvas);
    await expect(reader.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(reader.getByRole("navigation", { name: "Footer" }).getByRole("link", { name: title })).toBeVisible();
    expect(await axe(reader)).toEqual([]);
    await visitor.close();

    // The server's copy says the same words, in the same order.
    const plain = await browser.newContext({ javaScriptEnabled: false });
    const crawler = await plain.newPage();
    await crawler.goto(address);
    const served = await visibleWords(crawler, "[data-server-copy]");
    await plain.close();
    const drawn = await browser.newContext();
    const person = await drawn.newPage();
    await person.goto(address);
    await expect(person.getByRole("heading", { level: 1, name: title })).toBeVisible();
    expect(await visibleWords(person, "main")).toEqual(served);
    await drawn.close();
  });
}

// What an editor writes is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md` §7): a
// live page's words before its last save, brought back from its History; then the page deleted
// and undone from the note, and restored from Trash.
for (const [where, size] of [
  ["a desktop", { width: 1440, height: 900 }],
  ["a phone", { width: 390, height: 844 }],
] as const) {
  test(`an earlier version of a page comes back, and so does the page from the trash, on ${where}`, async ({ page }) => {
    await page.setViewportSize(size);
    const editor = await makeUser(page.request, "pages-history", { totp: true, roles: ["member", "editor"] });
    const tag = randomBytes(4).toString("hex");
    const title = `Studio notes ${tag}`;
    const address = `/studio-notes-${tag}`;
    await signInTo(page, editor, "/admin/pages/new");
    await page.getByRole("textbox", { name: "Title", exact: true }).fill(title);
    const words = page.getByRole("textbox", { name: "Page body" });
    await words.fill("The room has two windows.");
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByText("Live. Saving changes the page on the site at once.")).toBeVisible();
    await words.fill("The room has three windows.");
    await page.getByRole("button", { name: "Update", exact: true }).first().click();
    await expect(page.getByText("The page is updated on the site.")).toBeVisible();
    const editing = page.url();

    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    await list.getByRole("listitem").nth(1).getByRole("button").click();
    const version = page.getByRole("dialog", { name: /^Version from / });
    await expect(version.getByRole("region", { name: "Page" }).locator("ins")).toHaveText("two");
    await expect(version.getByText("This is live on your site")).toBeVisible();
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(words).toHaveValue("The room has two windows.");
    await expect(page.getByRole("button", { name: "History" })).toBeFocused();
    expect((await page.request.get(address)).status()).toBe(200);

    await page.getByRole("button", { name: "Delete page" }).click();
    const asked = page.getByRole("dialog", { name: `Delete ${title}?` });
    await expect(asked).toContainText(`${address} stops working at once. The page goes to Trash for 30 days, and can be brought back from there.`);
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `the delete's question in ${name}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete page" }).click();
    await expect(page).toHaveURL(/\/admin\/pages$/);
    await expect(page.getByText(`“${title}” moved to Trash.`)).toBeVisible();
    expect((await page.request.get(address)).status()).toBe(404);
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${title}” is back, as a draft.`)).toBeVisible();
    await page.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(editing);
    await expect(words).toHaveValue("The room has two windows.");
    await expect(page.getByText("Saved as a draft. Nothing changes on the site until you publish.")).toBeVisible();

    // Deleted again, it's in Trash with the day it goes, and Restore brings it back.
    await page.getByRole("button", { name: "Delete page" }).click();
    await asked.getByRole("button", { name: "Delete page" }).click();
    await expect(page.getByText(`“${title}” moved to Trash.`)).toBeVisible();
    await page.goto("/admin/trash");
    await page.getByRole("button", { name: `Restore “${title}”` }).click();
    await expect(page.getByText(`“${title}” is back, as a draft.`)).toBeVisible();
    await page.goto(editing);
    await expect(words).toHaveValue("The room has two windows.");
  });
}
