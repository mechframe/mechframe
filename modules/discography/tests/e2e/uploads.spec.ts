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

/** Signed in as an editor, on a new draft's page. */
async function newDraft(page: Page, title: string): Promise<void> {
  const editor = await makeUser(page.request, "music", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/music");
  await page.getByRole("button", { name: "New release" }).click();
  const making = page.getByRole("dialog");
  await making.getByRole("textbox", { name: "Title" }).fill(title);
  await making.getByRole("button", { name: "Make the draft" }).click();
  await expect(page).toHaveURL(/\/admin\/music\/[0-9a-f-]{36}$/);
}

/** Holds each request to `url` until its turn: `held()` waits for one, and `next()` lets the one that has waited longest go. */
async function hold(page: Page, url: RegExp): Promise<{ held: () => Promise<void>; next: () => Promise<void> }> {
  const waiting: (() => void)[] = [];
  await page.route(url, async (route) => {
    await new Promise<void>((go) => {
      waiting.push(go);
    });
    await route.continue().catch(() => undefined); // cancelled meanwhile
  });
  // The server gives a ticket first, and is slow to on a busy machine.
  const held = () => expect.poll(() => waiting.length, { timeout: 60_000 }).toBeGreaterThan(0);
  return {
    held,
    next: async () => {
      await held();
      waiting.shift()?.();
    },
  };
}

test("a song's row keeps its height as it finishes and the next one starts, and the keyboard its place (VM Website's UP1 and UP2)", async ({ page }) => {
  await newDraft(page, `Four short ones ${randomBytes(3).toString("hex")}`);
  const files = await hold(page, /\/e2e-private\/discography\//);
  const tracks = await hold(page, /\/tracks\/upload$/);
  const pick = page.getByLabel("Upload tracks").and(page.locator("input"));
  await pick.setInputFiles(["One", "Two", "Three", "Four"].map((name) => ({ name: `${name}.wav`, mimeType: "audio/wav", buffer: silentWav(1) })));
  const row = page.locator(".mf-music-upload");
  const under = page.getByRole("button", { name: /^Cancel (all|the rest)/ });
  const places = async () => ({ row: (await row.boundingBox())?.height, under: (await under.boundingBox())?.y });

  await page.getByRole("button", { name: "Cancel One.wav" }).focus();
  await expect(page.getByRole("button", { name: "Cancel all 4" })).toBeVisible();
  const going = await places();
  await files.next();
  await expect(row.getByText("Finishing…")).toBeVisible();
  expect(await places()).toEqual(going);
  await expect(page.getByRole("button", { name: "Cancel the rest" })).toBeVisible(); // it can't stop the one finishing
  await tracks.next();
  await expect(page.getByRole("button", { name: "Cancel Two.wav" })).toBeFocused();
  expect(await places()).toEqual(going);

  await files.held();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Cancel Three.wav" })).toBeFocused();
  await files.next(); // Two's, cancelled
  await files.next();
  await expect(row.getByText("Finishing…")).toBeVisible();
  await tracks.next();
  await expect(page.getByRole("button", { name: "Cancel Four.wav" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Upload tracks" }).and(page.locator("button"))).toBeFocused(); // not its file field
  await expect(page.getByRole("list", { name: "Tracks, in the order they play" }).getByRole("listitem")).toHaveCount(2);
});

test("a big WAV from the album editor goes on after a cut, holds nothing up, and plays on the site", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const tag = randomBytes(3).toString("hex");
  const title = `Half an hour ${tag}`;
  const song = `The long one ${tag}`;
  await newDraft(page, title);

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

test("Music asks before a song still going up is left, by a link or by closing the tab (the owner, 2026-12-24)", async ({ page }) => {
  await newDraft(page, `Left alone ${randomBytes(3).toString("hex")}`);
  const album = page.url();
  const files = await hold(page, /\/e2e-private\/discography\//);
  await page.getByLabel("Upload tracks").and(page.locator("input")).setInputFiles(["One", "Two"].map((name) => ({ name: `${name}.wav`, mimeType: "audio/wav", buffer: silentWav(1) })));
  await files.held();

  const closing = page.waitForEvent("dialog");
  await page.close({ runBeforeUnload: true });
  const browsers = await closing;
  expect(browsers.type()).toBe("beforeunload");
  await browsers.dismiss();

  const away = page.getByRole("navigation").getByRole("link", { name: "Credits", exact: true });
  await away.click();
  const asking = page.getByRole("dialog", { name: "2 files are still going up" });
  await expect(asking).toContainText("If you leave now, they stop.");
  await cleanAtEachWidth(page);
  await asking.getByRole("button", { name: "Stay" }).click();
  await expect(asking).toBeHidden();
  expect(page.url()).toBe(album);
  await expect(page.getByRole("progressbar", { name: "Uploading One.wav" })).toBeVisible();

  await away.click();
  await asking.getByRole("button", { name: "Leave anyway" }).click();
  await expect(page).toHaveURL(/\/admin\/music\/credits$/);
  await page.goto(album); // no question now, and neither song was made
  await expect(page.getByRole("button", { name: "Upload tracks" }).and(page.locator("button"))).toBeEnabled();
  await expect(page.getByRole("progressbar")).toHaveCount(0);
  await expect(page.getByRole("list", { name: "Tracks, in the order they play" })).toHaveCount(0);
});

test("the question's buttons stay under the pointer as the last song goes in (VM Website's UP5)", async ({ page }) => {
  test.setTimeout(150_000);
  await newDraft(page, `Pressed late ${randomBytes(3).toString("hex")}`);
  const album = page.url();
  const files = await hold(page, /\/e2e-private\/discography\//);
  const typed = page.getByRole("textbox", { name: "Artist line" });
  // At 320 the title takes two lines in any font, as it does at 390 in a wide one.
  for (const size of [...WIDTHS, { width: 320, height: 800 }]) {
    await page.setViewportSize(size);
    const at = `${String(size.width)}px`;
    await typed.fill(`Not saved at ${at}`);
    await page.getByLabel("Upload tracks").and(page.locator("input")).setInputFiles({ name: `At ${at}.wav`, mimeType: "audio/wav", buffer: silentWav(1) });
    await files.held();
    await page.evaluate(() => {
      history.back(); // the browser's Back asks as a link does
    });
    const asking = page.getByRole("dialog");
    await expect(asking).toContainText("If you leave now, it stops, and the changes you haven't saved are lost.");
    const stay = asking.getByRole("button", { name: "Stay" });
    const leave = asking.getByRole("button", { name: /^Leave/ });
    const places = async () => ({ stay: await stay.boundingBox(), leave: await leave.boundingBox() });
    const before = await places();
    await files.next();
    await expect(asking.getByRole("heading")).not.toHaveText("A file is still going up", { timeout: 60_000 });
    expect(await places(), at).toEqual(before);
    await expect(asking).toContainText("No file is going up");
    await expect(asking).toContainText("If you leave now, the changes you haven't saved are lost.");

    const spot = before.stay ?? { x: 0, y: 0, width: 0, height: 0 };
    await page.mouse.click(spot.x + spot.width / 2, spot.y + spot.height / 2);
    await expect(asking).toBeHidden();
    expect(page.url(), at).toBe(album);
    await expect(typed).toHaveValue(`Not saved at ${at}`);
    await expect(page.getByRole("progressbar")).toHaveCount(0, { timeout: 60_000 }); // its track is made
  }
});
