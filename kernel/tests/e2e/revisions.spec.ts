// Versions and the trash in a browser (hook 15, decision 0134; `dev plans/contracts/revisions.md`
// §7), on the probe's note in the harness's own editor (`harness/web/src/probe.tsx`): what differs
// marked in words, a version brought back, a delete undone from its note, Trash's Restore and
// Delete forever. All of it by keyboard alone too, with nothing serious for axe in both themes,
// at 1440 and at 390 px. Each module's own spec does the same through its own editor.
import { randomBytes } from "node:crypto";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "./support";

const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };

type Note = { id: string; slug: string; title: string };

function same(page: Page): Record<string, string> {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

async function call(page: Page, method: "POST" | "PUT", path: string, data: unknown, status: number): Promise<unknown> {
  const answer = await page.request.fetch(`/api/probe${path}`, { method, headers: same(page), data });
  expect(answer.status(), await answer.text()).toBe(status);
  return status === 204 ? undefined : await answer.json();
}

/** An editor signed in on Trash, which every editor may open: they delete their own notes. */
async function editor(page: Page): Promise<void> {
  await signInTo(page, await makeUser(page.request, "revisions-editor", { totp: true, roles: ["member", "editor"] }), "/admin/trash");
}

/** A note of theirs, its first words kept, then live and saved over: two versions. */
async function note(page: Page, words: string, now?: string): Promise<Note> {
  const slug = `note-${randomBytes(4).toString("hex")}`;
  const title = `Spring tour ${slug.slice(5)}`;
  const { id } = (await call(page, "POST", "/notes", { slug, title, body: words }, 201)) as { id: string };
  if (now !== undefined) {
    await call(page, "POST", `/notes/${id}/publish`, undefined, 204);
    await call(page, "PUT", `/notes/${id}`, { slug, title, body: now, version: 1 }, 200);
  }
  return { id, slug, title };
}

/** Nothing of `inside` cut off at the window's sides. */
async function fits(page: Page, inside: Locator): Promise<void> {
  const box = await inside.boundingBox();
  const width = page.viewportSize()?.width ?? 0;
  expect(box, "it's drawn").not.toBeNull();
  expect(box?.x ?? -1).toBeGreaterThanOrEqual(0);
  expect((box?.x ?? 0) + (box?.width ?? 0)).toBeLessThanOrEqual(width);
}

async function nothingSerious(page: Page): Promise<void> {
  for (const [name, canvas] of Object.entries(THEMES)) {
    await theme(page, name, canvas);
    expect(await axe(page), name).toEqual([]);
  }
}

/** The probe's History is in a card, whose type and whose notes' darker ground aren't the window's:
 * its words are the page's size, and its note a card's colour, as when the button is in the page's head. */
async function sameAsOutsideACard(page: Page, window: Locator): Promise<void> {
  for (const [name, canvas] of Object.entries(THEMES)) {
    await theme(page, name, canvas);
    const words = await page.evaluate(() => getComputedStyle(document.body).fontSize);
    await expect.soft(window.locator(".mf-versions-words").first(), name).toHaveCSS("font-size", words);
    const surface = await page.locator(".mf-card").first().evaluate((card) => getComputedStyle(card).backgroundColor);
    await expect.soft(window.locator(".mf-attention"), name).toHaveCSS("background-color", surface);
  }
}

for (const [where, size] of [
  ["a desktop", DESKTOP],
  ["a phone", PHONE],
] as const) {
  test(`a version says what differs and comes back, on ${where}`, async ({ page }) => {
    await page.setViewportSize(size);
    await editor(page);
    const { id, title } = await note(page, "The tour opens in Leeds on March 3.", "The tour opens in York on March 5.");
    await page.goto(`/admin/probe/${id}`);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(page.getByLabel("Words")).toHaveValue("The tour opens in York on March 5.");
    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    await expect(list.getByRole("listitem").first()).toContainText("This is live");
    await fits(page, list);
    await nothingSerious(page);

    await list.getByRole("listitem").nth(1).getByRole("button").click();
    const one = page.getByRole("dialog", { name: /^Version from / });
    const words = one.getByRole("region", { name: "Note" });
    await expect(words.locator("del")).toHaveText(["York", "5."]);
    await expect(words.locator("ins")).toHaveText(["Leeds", "3."]);
    await expect(one.getByText("This is live on your site")).toBeVisible();
    await sameAsOutsideACard(page, one);
    await fits(page, one.getByRole("button", { name: "Bring back this version" }));
    await nothingSerious(page);

    await one.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(page.getByLabel("Words")).toHaveValue("The tour opens in Leeds on March 3.");
    // It's a version of its own, so the one it replaced can come back the same way.
    await page.getByRole("button", { name: "History" }).click();
    await expect(page.getByRole("dialog", { name: "History" }).getByRole("listitem")).toHaveCount(3);
  });

  test(`what's deleted is in Trash, to restore or to let go, on ${where}`, async ({ page }) => {
    await page.setViewportSize(size);
    await editor(page);
    const kept = await note(page, "To come back.");
    const gone = await note(page, "To go for good.");
    for (const each of [kept, gone]) {
      const answer = await page.request.delete(`/api/probe/notes/${each.id}`, { headers: same(page) });
      expect(answer.status(), await answer.text()).toBe(204);
    }
    await page.reload();
    if (size === PHONE) await page.getByRole("button", { name: "Menu" }).click();
    await expect(page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Trash" })).toHaveAttribute("aria-current", "page");
    if (size === PHONE) await page.getByRole("button", { name: "Menu" }).click();
    const row = page.getByRole("row", { name: new RegExp(kept.title) });
    await expect(row).toContainText("Goes for good");
    // The kind under the name is the row's second line, not its name: 400 under 600.
    await expect(row.getByText(kept.title, { exact: true })).toHaveCSS("font-weight", "600");
    await expect(row.getByText("Note", { exact: true })).toHaveCSS("font-weight", "400");
    await fits(page, row.getByRole("button", { name: `Delete forever “${kept.title}”` }));
    await nothingSerious(page);

    await row.getByRole("button", { name: `Restore “${kept.title}”` }).click();
    await expect(page.getByText(`“${kept.title}” is back, as a draft.`)).toBeVisible();
    await expect(row).toHaveCount(0);

    await page.getByRole("button", { name: `Delete forever “${gone.title}”` }).click();
    const asks = page.getByRole("dialog", { name: `Delete “${gone.title}” forever?` });
    await fits(page, asks);
    await nothingSerious(page);
    await asks.getByRole("button", { name: "Delete forever" }).click();
    await expect(page.getByText(`“${gone.title}” is gone for good.`)).toBeVisible();
    await expect(page.getByText("Trash is empty")).toBeVisible();
    // The kit's empty state in a card, a dashed box off the card's edge, its words in the middle.
    const list = page.getByRole("group", { name: "In the trash", exact: true });
    const card = await list.locator(".mf-card").boundingBox();
    const empty = list.locator(".mf-empty");
    const dashed = await empty.boundingBox();
    await expect(empty).toHaveCSS("border-top-style", "dashed");
    await expect(empty).toHaveCSS("text-align", "center");
    expect.soft((dashed?.x ?? 0) - (card?.x ?? 0)).toBeGreaterThanOrEqual(20);
    expect.soft((dashed?.y ?? 0) - (card?.y ?? 0)).toBeGreaterThanOrEqual(20);

    await page.getByRole("button", { name: "Open" }).click();
    await expect(page.getByRole("heading", { level: 1, name: kept.title })).toBeVisible();
    await expect(page.getByText("A draft.")).toBeVisible();
  });
}

/** Presses Tab until `target` has the focus, so it's reached as a keyboard reaches it. */
async function tabTo(page: Page, target: Locator, key: "Tab" | "Shift+Tab" = "Tab"): Promise<void> {
  for (let presses = 0; presses < 60; presses += 1) {
    if (await target.evaluate((element) => element === document.activeElement).catch(() => false)) return;
    await page.keyboard.press(key);
  }
  throw new Error("the keyboard never reached it");
}

test("a delete undone, a version brought back and a thing restored, by keyboard alone", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await editor(page);
  const { id, title } = await note(page, "As it was.", "As it is.");
  await page.goto(`/admin/probe/${id}`);
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();

  await tabTo(page, page.getByRole("button", { name: "Delete" }));
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("dialog").getByRole("button", { name: "Delete" }));
  await page.keyboard.press("Enter");
  await expect(page.getByText(`“${title}” moved to Trash.`)).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Notes" })).toBeFocused();
  const undo = page.getByRole("button", { name: "Undo" });
  await tabTo(page, undo);
  // A note with the keyboard in it stays, however long that takes.
  await nothingSerious(page);
  await page.keyboard.press("Enter");
  await expect(page.getByText(`“${title}” is back, as a draft.`)).toBeVisible();
  await tabTo(page, page.getByRole("button", { name: "Open" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();

  const history = page.getByRole("button", { name: "History" });
  await tabTo(page, history);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "History" }).getByRole("heading", { name: "History" })).toBeFocused();
  const oldest = page.getByRole("dialog").getByRole("listitem").last().getByRole("button");
  await tabTo(page, oldest);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /^Version from / })).toBeFocused();
  await tabTo(page, page.getByRole("button", { name: "Bring back this version" }));
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Words")).toHaveValue("As it was.");

  await tabTo(page, page.getByRole("button", { name: "Delete" }));
  await page.keyboard.press("Enter");
  await tabTo(page, page.getByRole("dialog").getByRole("button", { name: "Delete" }));
  await page.keyboard.press("Enter");
  await expect(page.getByText(`“${title}” moved to Trash.`)).toBeVisible();
  await tabTo(page, page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Trash" }), "Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Trash" })).toBeFocused();
  await tabTo(page, page.getByRole("button", { name: `Restore “${title}”` }));
  await page.keyboard.press("Enter");
  await expect(page.getByText(`“${title}” is back, as a draft.`)).toBeVisible();
  await expect(page.getByRole("group", { name: "In the trash", exact: true })).toBeFocused();
});
