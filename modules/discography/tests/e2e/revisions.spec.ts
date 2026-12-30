// What the music library's editors write is kept (hook 15, decision 0134; `dev plans/contracts/
// revisions.md` §7), in a browser, on a desktop and a phone: a live album's words before its last
// save, brought back from its History; then the album deleted with its song and undone from the
// note, a draft with the song on it. And a song's lyrics brought back, the song deleted from an
// album that's live, and undone: it has no draft of its own, so it's on the site again at once.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, closeNotes, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const SONG = "One more time";

/** A draft of an album with a song on it, its editor open; its address on the site. */
async function album(page: Page, title: string): Promise<string> {
  const editor = await makeUser(page.request, "music-history", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/music");
  await page.getByRole("button", { name: "New release" }).click();
  const making = page.getByRole("dialog", { name: "New release" });
  await making.getByRole("textbox", { name: "Title" }).fill(title);
  await making.getByRole("button", { name: "Make the draft" }).click();
  await expect(page).toHaveURL(/\/admin\/music\/[0-9a-f-]{36}$/);
  await page.getByRole("button", { name: "Add SoundCloud link" }).click();
  const linking = page.getByRole("dialog", { name: "Add a SoundCloud link" });
  await linking.getByRole("textbox", { name: "Title" }).fill(SONG);
  await linking.getByRole("textbox", { name: /SoundCloud link/ }).fill("https://soundcloud.com/petrodestroys/one-more-time");
  await linking.getByRole("button", { name: "Add the track" }).click();
  await expect(page.getByRole("link", { name: SONG })).toBeVisible();
  return `/music/${title.toLowerCase().replaceAll(" ", "-")}`;
}

async function publish(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.getByText(/Live: saving changes its page at once\./)).toBeVisible();
}

/** The version under the newest, opened from History, with `word` as what it had in `region`. */
async function bringBack(page: Page, region: string, word: string): Promise<void> {
  await page.getByRole("button", { name: "History" }).click();
  await page.getByRole("dialog", { name: "History" }).getByRole("listitem").nth(1).getByRole("button").click();
  const version = page.getByRole("dialog", { name: /^Version from / });
  await expect(version.getByRole("region", { name: region }).locator("ins")).toHaveText(word);
  await expect(version.getByText("This is live on your site")).toBeVisible();
  await version.getByRole("button", { name: "Bring back this version" }).click();
  await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
}

async function cleanInEachTheme(page: Page, what: string): Promise<void> {
  for (const [name, canvas] of Object.entries(THEMES)) {
    await theme(page, name, canvas);
    expect(await axe(page), `${what} in ${name}`).toEqual([]);
  }
}

for (const [where, size] of [
  ["a desktop", { width: 1440, height: 900 }],
  ["a phone", { width: 390, height: 844 }],
] as const) {
  test(`an earlier version of a release comes back, and so does the release with its song from the trash, on ${where}`, async ({ page }) => {
    await page.setViewportSize(size);
    const title = `Weightless ${randomBytes(4).toString("hex")}`;
    const address = await album(page, title);
    const editing = page.url();
    const summary = page.getByRole("textbox", { name: "Summary" });
    await closeNotes(page);
    await summary.fill("Pressed two times.");
    await page.getByRole("button", { name: "Save", exact: true }).first().click();
    await expect(page.getByText("Saved.", { exact: true })).toBeVisible();
    await closeNotes(page);
    await publish(page);
    await closeNotes(page);
    await summary.fill("Pressed three times.");
    await page.getByRole("button", { name: "Update", exact: true }).first().click();
    await expect(page.getByText("The release is updated on the site.")).toBeVisible();
    await closeNotes(page);

    await bringBack(page, "Summary", "two");
    await expect(summary).toHaveValue("Pressed two times.");
    await expect(page.getByRole("button", { name: "History" })).toBeFocused();
    expect((await page.request.get(address)).status()).toBe(200);

    await closeNotes(page);
    await page.getByRole("button", { name: "Delete release" }).click();
    const asked = page.getByRole("dialog", { name: `Delete ${title}?` });
    await expect(asked).toContainText(
      `${address} stops working at once. The release goes to Trash for 30 days with its track and that track's file, and can be brought back from there.`,
    );
    await cleanInEachTheme(page, "the delete's question");
    await asked.getByRole("button", { name: "Delete release" }).click();
    await expect(page).toHaveURL(/\/admin\/music$/);
    await expect(page.getByText(`“${title}” moved to Trash.`)).toBeVisible();
    expect((await page.request.get(address)).status()).toBe(404);
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${title}” is back, as a draft.`)).toBeVisible();
    await expect(page.getByRole("main").getByRole("link", { name: title })).toBeVisible();
    await page.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(editing);
    await expect(summary).toHaveValue("Pressed two times.");
    await expect(page.getByRole("link", { name: SONG })).toBeVisible();
    await expect(page.getByText(/A draft: nothing is on the site until you publish it\./)).toBeVisible();
  });

  test(`an earlier version of a song comes back, and so does the song from the trash, on ${where}`, async ({ page }) => {
    await page.setViewportSize(size);
    const title = `Weightless ${randomBytes(4).toString("hex")}`;
    const address = `${await album(page, title)}/one-more-time`;
    const lyrics = page.getByRole("textbox", { name: "Lyrics" });
    const panel = page.locator(".mf-music-side");
    const write = async (words: string) => {
      await page.getByRole("link", { name: SONG }).click();
      await expect(panel.getByRole("heading", { level: 2, name: SONG })).toBeVisible();
      await lyrics.fill(words);
      // The last save's note says "Saved." for 8 seconds, and would answer for this one.
      await closeNotes(page);
      await panel.getByRole("button", { name: "Save", exact: true }).click();
      await expect(page.getByText("Saved.", { exact: true })).toBeVisible();
    };
    await write("One more time, she said");
    await panel.getByRole("link", { name: "Open the release" }).click();
    await publish(page);
    await write("One more time, he said");

    await bringBack(page, "Lyrics", "she");
    await expect(lyrics).toHaveValue("One more time, she said");
    expect((await page.request.get(address)).status()).toBe(200);

    await page.getByRole("button", { name: "Delete track" }).click();
    const asked = page.getByRole("dialog", { name: `Delete ${SONG}?` });
    await expect(asked).toContainText(
      `It goes from the site at once. The track goes to Trash for 30 days, and can be brought back to ${title} from there.`,
    );
    await cleanInEachTheme(page, "the delete's question");
    await asked.getByRole("button", { name: "Delete track" }).click();
    await expect(page.getByText(`“${SONG}” moved to Trash.`)).toBeVisible();
    expect((await page.request.get(address)).status()).toBe(404);
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${SONG}” is back, and on the site.`)).toBeVisible();
    expect((await page.request.get(address)).status()).toBe(200);
    await page.getByRole("button", { name: "Open" }).click();
    await expect(lyrics).toHaveValue("One more time, she said");
  });
}
