// A song's file from Music's own pages (0.1.9, decision 0117,
// `dev plans/contracts/masters-in-parts.md` §7): a WAV of over 16 MB goes from the
// album editor to the private bucket in parts, one of them cut off. Its row says so
// and goes on, the release saves meanwhile, and once the job has made its stream
// file a visitor plays it. Then another file for the track, from Tracks, is cancelled.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { axe, makeUser, signInTo, silentWav } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
  { width: 360, height: 800 },
] as const;

/** Nothing for axe and no sideways scroll at each width, the page as it is. */
async function cleanAtEachWidth(page: Page): Promise<void> {
  for (const size of WIDTHS) {
    await page.setViewportSize(size);
    const at = `${String(size.width)}px`;
    expect(await axe(page), at).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), at).toBeLessThanOrEqual(0);
  }
  await page.setViewportSize(WIDTHS[0]);
}

test("a big WAV from the album editor goes on after a cut, holds nothing up, and plays on the site", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const tag = randomBytes(3).toString("hex");
  const title = `Half an hour ${tag}`;
  const song = `The long one ${tag}`;
  const editor = await makeUser(page.request, "music", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/music");
  await page.getByRole("button", { name: "New release" }).click();
  const making = page.getByRole("dialog");
  await making.getByRole("textbox", { name: "Title" }).fill(title);
  await making.getByRole("button", { name: "Make the draft" }).click();
  await expect(page).toHaveURL(/\/admin\/music\/[0-9a-f-]{36}$/);

  // The second part hangs until it's cut off, then is cut off until the line is back.
  let down = true;
  let cut = (): void => undefined;
  const hung = new Promise<void>((done) => {
    cut = done;
  });
  await page.route(/\/e2e-private\/discography\/.*partNumber=2/, async (route) => {
    await hung;
    if (down) await route.abort("connectionreset");
    else await route.continue();
  });
  // 18 minutes at 8 kHz: 17 MB, so two parts.
  await page.getByLabel("Upload tracks").and(page.locator("input")).setInputFiles({ name: `${song}.wav`, mimeType: "audio/wav", buffer: silentWav(1100) });
  const bar = page.getByRole("progressbar", { name: `Uploading ${song}.wav` });
  await expect(bar).toHaveAttribute("aria-valuenow", "95", { timeout: 45_000 }); // the first 16 MB
  await expect(page.getByText("95% of 17 MB")).toBeVisible();
  await expect(page.getByRole("button", { name: `Cancel ${song}.wav` })).toBeVisible();
  await cleanAtEachWidth(page);

  await page.getByRole("textbox", { name: "Artist line" }).fill("Vibrant Mindz");
  await page.getByRole("button", { name: "Save", exact: true }).first().click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await expect(bar).toBeVisible();

  cut();
  await expect(page.getByRole("status").filter({ hasText: "Connection dropped. Trying again." })).toBeVisible({ timeout: 45_000 });
  await cleanAtEachWidth(page);
  down = false;
  await expect(page.getByRole("link", { name: song })).toBeVisible({ timeout: 60_000 });
  await expect(bar).toBeHidden();
  await expect(page.getByRole("textbox", { name: "Artist line" })).toHaveValue("Vibrant Mindz");

  // The job makes its stream file, which the page finds for itself; then it goes live and a visitor hears it.
  await expect(page.getByText(/Making the stream file/)).toBeVisible();
  expect((await page.request.post("/api/_test/jobs/run")).status()).toBe(204);
  await expect(page.getByText(/Making the stream file/)).toHaveCount(0, { timeout: 30_000 });
  await page.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(page.getByText(/Live: saving changes its page at once\./)).toBeVisible();
  const visitor = await browser.newContext();
  const listener = await visitor.newPage();
  await listener.goto("/music");
  await listener.getByRole("link", { name: title }).click();
  await listener.getByRole("button", { name: "Play album" }).click();
  await expect(listener.getByRole("region", { name: "Player" }).getByRole("button", { name: `Pause ${song}` })).toBeVisible({ timeout: 20_000 });
  await expect(listener.getByRole("status").filter({ hasText: `Now playing: ${song}` })).toHaveCount(1);
  await visitor.close();

  // Another file for it, from Tracks, cancelled: the track keeps what it plays.
  down = true;
  await page.getByRole("link", { name: song }).click();
  await expect(page.getByRole("heading", { level: 2, name: song })).toBeVisible();
  await page.getByLabel("Upload a file").and(page.locator("input")).setInputFiles({ name: "take two.wav", mimeType: "audio/wav", buffer: silentWav(1100) });
  await expect(page.getByRole("progressbar", { name: "Uploading take two.wav" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Replace the file" })).toBeDisabled();
  await cleanAtEachWidth(page);
  await page.getByRole("button", { name: "Cancel take two.wav" }).click();
  await expect(page.getByRole("progressbar", { name: "Uploading take two.wav" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Replace the file" })).toBeEnabled();
  await expect(page.getByText(`${song}.wav`)).toBeVisible();
});
