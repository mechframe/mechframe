// featured in a browser (`dev plans/contracts/featured.md` §7): an admin makes a
// player on Players, adds a probe note from the picker and a YouTube link pasted
// (titled by the harness's fake YouTube), and saves it live; Players has nothing
// serious for axe in both themes at 1440 and 390, with no sideways scroll, and
// nothing loads from YouTube there. Then a note added, given a start and saved
// shows on the harness's /featured.html, which reads the slot through
// useFeatured, only once it starts.
import { randomBytes } from "node:crypto";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, padded, recordWebm, signInTo, silentWav, theme } from "../../../../kernel/tests/e2e/support";

const VIDEO = "https://youtu.be/aBcDeFgHiJk";

/** A probe note, published: what a slot points at in the harness (`probe.note`). */
async function note(page: Page, title: string): Promise<void> {
  const origin = new URL(page.url()).origin;
  const headers = { Origin: origin, "Sec-Fetch-Site": "same-origin" };
  const made = await page.request.post("/api/probe/notes", { headers, data: { slug: `n-${randomBytes(6).toString("hex")}`, title } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  const published = await page.request.post(`/api/probe/notes/${id}/publish`, { headers });
  expect(published.status(), await published.text()).toBe(204);
}

/** A new player made on Players: its name, Notes and YouTube links. */
async function newPlayer(page: Page, label: string): Promise<void> {
  await page.getByRole("button", { name: "New player" }).click();
  const dialog = page.getByRole("dialog", { name: "New player" });
  await dialog.getByRole("textbox", { name: "Name" }).fill(label);
  await dialog.getByRole("checkbox", { name: "Notes" }).check();
  await dialog.getByRole("checkbox", { name: "YouTube links" }).check();
  await dialog.getByRole("button", { name: "Add a kind" }).click();
  await dialog.getByRole("textbox", { name: "Kind 1" }).fill("Music video");
  await dialog.getByRole("button", { name: "Make the player" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("tab", { name: new RegExp(`^${label}`) })).toHaveAttribute("aria-selected", "true");
}

async function addNote(page: Page, title: string): Promise<void> {
  await page.getByRole("button", { name: "Add note" }).click();
  const picker = page.getByRole("dialog", { name: "Add note" });
  await picker.getByRole("searchbox", { name: "Search notes" }).fill(title);
  await picker.getByRole("button", { name: "Search" }).click();
  await picker.getByRole("button", { name: `Add ${title}` }).click();
  await picker.getByRole("button", { name: "Done" }).click();
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Players: a player made, filled and saved, at 1440 and 390 (${name})`, async ({ page }) => {
    const admin = await makeUser(page.request, "players", { totp: true, roles: ["member", "admin"] });
    const tag = randomBytes(3).toString("hex");
    const asked: string[] = [];
    page.on("request", (request) => {
      if (/youtube|ytimg|googlevideo/.test(new URL(request.url()).hostname)) asked.push(request.url());
    });
    await signInTo(page, admin, "/admin/featured");
    await theme(page, name, canvas);
    await note(page, `Catalyst ${tag}`);
    await newPlayer(page, `Spotlight ${tag}`);
    await addNote(page, `Catalyst ${tag}`);

    await page.getByRole("button", { name: "Paste links" }).click();
    const paste = page.getByRole("dialog", { name: "Paste links" });
    await paste.getByRole("textbox", { name: "YouTube links" }).fill(`${VIDEO}\nhttps://vimeo.com/1`);
    await paste.getByRole("button", { name: "Read the links" }).click();
    await expect(paste.getByText("https://vimeo.com/1")).toBeVisible();
    await expect(paste.getByRole("textbox", { name: "Title of youtu.be/aBcDeFgHiJk" })).toHaveValue("A video aBcDeFgHiJk");
    await paste.getByRole("button", { name: "Add 1 video" }).click();

    const bar = page.getByRole("region", { name: "Changes not saved" });
    await expect(bar).toHaveText(new RegExp(`2 changes not saved: Catalyst ${tag} added, A video aBcDeFgHiJk added`));
    await bar.getByRole("button", { name: "Save and go live" }).click();
    await expect(bar).toBeHidden();
    await expect(page.getByText(`Now playing: Catalyst ${tag}, then A video aBcDeFgHiJk`)).toBeVisible();

    for (const [width, height] of [
      [1440, 900],
      [390, 844],
    ] as const) {
      await page.setViewportSize({ width, height });
      await expect(page.getByRole("heading", { level: 1, name: "Players" })).toBeVisible();
      expect(await axe(page), `axe at ${String(width)}`).toEqual([]);
      const sideways = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(sideways, `sideways scroll at ${String(width)}`).toBeLessThanOrEqual(0);
    }
    await page.getByRole("button", { name: `Dates of Catalyst ${tag}: Always` }).click();
    const dates = page.getByRole("dialog", { name: `Dates of Catalyst ${tag}` });
    expect(await axe(page)).toEqual([]);
    await dates.getByRole("button", { name: "Cancel" }).click();
    expect(asked).toEqual([]);
  });
}

test("a note added, given a start and saved shows on the page once it starts", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const editor = await makeUser(page.request, "players", { totp: true, roles: ["member", "admin"] });
  const tag = randomBytes(3).toString("hex");
  await signInTo(page, editor, "/admin/featured");
  await note(page, `Gather Around ${tag}`);
  await newPlayer(page, `Releases ${tag}`);
  const key = new URL(page.url()).searchParams.get("slot") ?? "";
  expect(key).toBe(`releases-${tag}`);
  await addNote(page, `Gather Around ${tag}`);

  // The next whole minute at least 5 s away: the dates dialog takes minutes.
  const startsAt = Math.ceil((Date.now() + 5_000) / 60_000) * 60_000;
  const local = new Date(startsAt);
  const pad = (n: number) => String(n).padStart(2, "0");
  const value = `${String(local.getFullYear())}-${pad(local.getMonth() + 1)}-${pad(local.getDate())}T${pad(local.getHours())}:${pad(local.getMinutes())}`;
  await page.getByRole("button", { name: `Dates of Gather Around ${tag}: Always` }).click();
  const dates = page.getByRole("dialog", { name: `Dates of Gather Around ${tag}` });
  await dates.getByLabel("Starts").fill(value);
  await dates.getByRole("button", { name: "Set the dates" }).click();
  const bar = page.getByRole("region", { name: "Changes not saved" });
  await expect(bar).toHaveText(new RegExp(`Gather Around ${tag} added`));
  await bar.getByRole("button", { name: "Save and go live" }).click();
  await expect(bar).toBeHidden();
  await expect(page.getByText(`Up next: Gather Around ${tag}`, { exact: false })).toBeVisible();

  // A visitor of their own each time: no cached read between the two.
  const before = await browser.newContext();
  const early = await before.newPage();
  await early.goto(`/featured.html?slot=${key}`);
  await expect(early.getByRole("heading", { level: 1, name: `Releases ${tag}` })).toBeVisible();
  await expect(early.getByText("Nothing is live in it now.")).toBeVisible();
  await before.close();

  await page.waitForTimeout(Math.max(0, startsAt - Date.now()) + 1_500);
  const after = await browser.newContext();
  const later = await after.newPage();
  await later.goto(`/featured.html?slot=${key}`);
  await expect(later.getByRole("list", { name: `Live in the Releases ${tag}` })).toContainText(`Gather Around ${tag}`);
  await after.close();
});

// Players' Add video and Add track offer an upload where the picker adds those types
// (`video-and-players.md` §2 B and G): the file goes to the module that makes the type (a video
// straight to the bucket through Media, a track through Music's checks), and what's made is added
// to the player's list. The e2e server's bucket is moto's, behind the site's own address.

/** A new player taking `types` (the checkboxes' names), made and open on its tab. */
async function playerTaking(page: Page, label: string, types: string[]): Promise<void> {
  await page.getByRole("button", { name: "New player" }).click();
  const dialog = page.getByRole("dialog", { name: "New player" });
  await dialog.getByRole("textbox", { name: "Name" }).fill(label);
  for (const type of types) await dialog.getByRole("checkbox", { name: type }).check();
  await dialog.getByRole("button", { name: "Make the player" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("tab", { name: new RegExp(`^${label}`) })).toHaveAttribute("aria-selected", "true");
}

test("Add video: a video uploaded from the picker goes into Media and the player, is saved, and plays on the page", async ({ page, browser }) => {
  test.setTimeout(120_000);
  const admin = await makeUser(page.request, "players", { totp: true, roles: ["member", "admin"] });
  const tag = randomBytes(3).toString("hex");
  const title = `Cypher ${tag}`;
  await signInTo(page, admin, "/admin/featured");
  await playerTaking(page, `Videos ${tag}`, ["Videos"]);

  await page.getByRole("button", { name: "Add video" }).click();
  const picker = page.getByRole("dialog", { name: "Add video" });
  await expect(picker.getByText("MP4 or WebM, up to 500 MB. It goes into Media too.")).toBeVisible();
  await picker.getByLabel("Upload a video: choose a file").setInputFiles({ name: `${title}.webm`, mimeType: "video/webm", buffer: await recordWebm(page, 5000) });
  await expect(picker.getByRole("button", { name: `Added: ${title} is in the list` })).toBeVisible({ timeout: 45_000 });
  expect(await axe(page)).toEqual([]);
  await picker.getByRole("button", { name: "Done" }).click();

  const bar = page.getByRole("region", { name: "Changes not saved" });
  await expect(bar).toHaveText(new RegExp(`${title} added`));
  await bar.getByRole("button", { name: "Save and go live" }).click();
  await expect(bar).toBeHidden();
  await expect(page.getByText(`Now playing: ${title}`)).toBeVisible();

  // The harness's page reads the player and plays its video from the bucket on media's useVideo:
  // a press on Play, then the state and the clock go on.
  const key = new URL(page.url()).searchParams.get("slot") ?? "";
  const visitor = await browser.newContext();
  const live = await visitor.newPage();
  const refused: string[] = [];
  live.on("console", (message) => {
    if (/Content Security Policy|violates the following/.test(message.text())) refused.push(message.text());
  });
  await live.goto(`/featured.html?slot=${key}`);
  await expect(live.getByRole("list", { name: `Live in the Videos ${tag}` })).toContainText(title);
  await expect(live.getByText("State: idle")).toBeVisible();
  await live.getByRole("button", { name: "Play" }).click();
  await expect(live.getByText("State: playing")).toBeVisible({ timeout: 20_000 });
  await expect(live.getByText(/^Seconds in: [1-9]/)).toBeVisible({ timeout: 20_000 });
  await live.getByRole("button", { name: "Pause" }).click();
  await expect(live.getByText("State: paused")).toBeVisible();
  // How loud it is: the bar's, the Mute button's, and the bar's keys (media 0.2.11). Paused, as
  // the short clip could end meanwhile (CodeRabbit on #295).
  const sound = () => live.locator("video").evaluate((video: HTMLVideoElement) => ({ volume: video.volume, muted: video.muted }));
  const volume = live.getByRole("slider", { name: "Volume" });
  await expect(volume).toHaveValue("100");
  expect(await sound()).toEqual({ volume: 1, muted: false });
  await volume.fill("30");
  expect(await sound()).toEqual({ volume: 0.3, muted: false });
  await live.getByRole("button", { name: "Mute" }).click();
  await expect(volume).toHaveValue("0");
  expect(await sound()).toEqual({ volume: 0.3, muted: true });
  await live.getByRole("button", { name: "Unmute" }).click();
  await expect(volume).toHaveValue("30");
  expect(await sound()).toEqual({ volume: 0.3, muted: false });
  await volume.press("ArrowRight");
  await expect(volume).toHaveValue("31");
  await volume.press("Home");
  await expect(live.getByRole("button", { name: "Unmute" })).toBeVisible();
  expect((await sound()).muted).toBe(true);
  await volume.press("End");
  expect(await sound()).toEqual({ volume: 1, muted: false });
  expect(await axe(live)).toEqual([]);
  expect(refused).toEqual([]);
  await visitor.close();

  // It's in Media too, as the hint said.
  await page.goto("/admin/media?tab=video");
  await expect(page.getByRole("button", { name: new RegExp(`${title}\\.webm.*, ${title}$`) })).toBeVisible();
});

/** How tall an upload's row is, and where its Cancel and the picker's Done are, at each width. */
async function places(page: Page, picker: Locator, name: string): Promise<Record<string, number[]>> {
  const at: Record<string, number[]> = {};
  for (const [width, height] of [[1440, 900], [430, 932], [390, 844], [360, 800]] as const) {
    await page.setViewportSize({ width, height });
    const row = await picker.getByRole("listitem").filter({ hasText: name }).boundingBox();
    const cancel = await picker.getByRole("button", { name: `Cancel the upload of ${name}` }).boundingBox();
    const done = await picker.getByRole("button", { name: "Done" }).boundingBox();
    if (!row || !cancel || !done) throw new Error(`Nothing to measure at ${String(width)}`);
    at[String(width)] = [row.y, row.height, cancel.y, done.y].map((value) => Math.round(value * 10) / 10);
  }
  return at;
}

// A big file goes in parts (decision 0115): the row says so while the line is down, and
// nothing moves: its height, its Cancel and the picker's Done stay where they were.
test("Add video: a big video whose connection drops says so on its row, goes on, and is added", async ({ page }) => {
  test.setTimeout(120_000);
  const admin = await makeUser(page.request, "players", { totp: true, roles: ["member", "admin"] });
  const tag = randomBytes(3).toString("hex");
  const title = `The whole set ${tag}`;
  await signInTo(page, admin, "/admin/featured");
  await playerTaking(page, `Sets ${tag}`, ["Videos"]);

  // The second part hangs until it's cut off, then is cut off until the line is back.
  let down = true;
  let cut = (): void => undefined;
  const hung = new Promise<void>((done) => {
    cut = done;
  });
  await page.route(/\/e2e-public\/media\/.*partNumber=2/, async (route) => {
    await hung;
    if (down) await route.abort("connectionreset");
    else await route.continue();
  });

  await page.getByRole("button", { name: "Add video" }).click();
  const picker = page.getByRole("dialog", { name: "Add video" });
  await picker.getByLabel("Upload a video: choose a file").setInputFiles({ name: `${title}.webm`, mimeType: "video/webm", buffer: padded(await recordWebm(page)) });
  const row = picker.getByRole("listitem").filter({ hasText: `${title}.webm` });
  const percent = row.getByText(/^94% of 17 MB\. /); // The first 16 MB, all but the part that hangs.
  await expect(percent).toBeVisible({ timeout: 45_000 });
  const going = await places(page, picker, `${title}.webm`);
  cut();
  await expect(row.getByRole("status")).toHaveText("Connection dropped. Trying again.", { timeout: 45_000 });
  await expect(percent).toBeHidden();
  expect(await places(page, picker, `${title}.webm`)).toEqual(going);
  await expect(row.getByRole("status")).toBeVisible();
  await expect(row.getByRole("button", { name: `Cancel the upload of ${title}.webm` })).toBeEnabled();
  expect(await axe(page)).toEqual([]);

  down = false;
  await expect(picker.getByRole("button", { name: `Added: ${title} is in the list` })).toBeVisible({ timeout: 60_000 });
  await expect(picker.getByText("Connection dropped. Trying again.")).toHaveCount(0);
});

// Over 16 MB, so in parts (discography 0.1.9, decision 0117), the second cut off until the row says so.
test("Add track: a big track whose connection drops is a single in Music, is added, and plays on the site", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const admin = await makeUser(page.request, "players", { totp: true, roles: ["member", "admin"] });
  const tag = randomBytes(3).toString("hex");
  const title = `Catalyst ${tag}`;
  await signInTo(page, admin, "/admin/featured");
  await playerTaking(page, `Tracks ${tag}`, ["Tracks"]);

  let down = true;
  await page.route(/\/e2e-private\/discography\/.*partNumber=2/, async (route) => {
    if (down) await route.abort("connectionreset");
    else await route.continue();
  });
  await page.getByRole("button", { name: "Add track" }).click();
  const picker = page.getByRole("dialog", { name: "Add track" });
  await picker.getByLabel("Upload a track: choose files").setInputFiles({ name: `${title}.wav`, mimeType: "audio/wav", buffer: silentWav(1100) });
  const row = picker.getByRole("listitem").filter({ hasText: `${title}.wav` });
  await expect(row.getByRole("status")).toHaveText("Connection dropped. Trying again.", { timeout: 45_000 });
  down = false;
  await expect(picker.getByRole("button", { name: `Added: ${title} is in the list` })).toBeVisible({ timeout: 60_000 });
  expect(await axe(page)).toEqual([]);
  await picker.getByRole("button", { name: "Done" }).click();

  const bar = page.getByRole("region", { name: "Changes not saved" });
  await expect(bar).toHaveText(new RegExp(`${title} added`));
  await bar.getByRole("button", { name: "Save and go live" }).click();
  await expect(bar).toBeHidden();

  // It's a single in Music's own list, named for its file, and live once its stream file is made, in the player too.
  const player = new URL(page.url()).searchParams.get("slot") ?? "";
  await page.goto("/admin/music");
  await expect(page.getByText(title).first()).toBeVisible();
  expect((await page.request.post("/api/_test/jobs/run")).status()).toBe(204);
  const live = (await (await page.request.get(`/api/featured/slots/${player}`)).json()) as { items: { ref: { title: string } | null }[] };
  expect(live.items.map((each) => each.ref?.title)).toEqual([title]);
  const visitor = await browser.newContext();
  const listener = await visitor.newPage();
  await listener.goto("/music");
  await listener.getByRole("link", { name: title }).click();
  await listener.getByRole("button", { name: `Play 01 ${title}` }).click();
  await expect(listener.getByRole("region", { name: "Player" }).getByRole("button", { name: `Pause ${title}` })).toBeVisible({ timeout: 20_000 });
  await visitor.close();
});

// A file that lands is itself a change that isn't saved, so the words grow, by a line at some widths: once as the first of
// two goes in with the other still sending, and again as that one does (CodeRabbit on #300).
test("the question's buttons stay under the finger as two tracks go in, on a computer and a phone (VM Website's UP5)", async ({ page }) => {
  test.setTimeout(240_000);
  const admin = await makeUser(page.request, "players", { totp: true, roles: ["member", "admin"] });
  const tag = randomBytes(3).toString("hex");
  await signInTo(page, admin, "/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Homepage", exact: true }).click();
  await playerTaking(page, `Pressed late ${tag}`, ["Tracks"]);
  // At 460 the first growth is what takes a second line; on a phone the words have two from the start.
  for (const width of [1440, 460, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 844 });
    const at = `${String(width)}px`;
    // Each file waits at the bucket's door until it's let in.
    const land: (() => void)[] = [];
    const held = [0, 1].map(
      () =>
        new Promise<void>((done) => {
          land.push(done);
        }),
    );
    let sent = 0;
    await page.route(/\/e2e-private\/discography\//, async (route) => {
      if (route.request().method() === "PUT") await held[sent++];
      await route.continue();
    });
    await page.getByRole("button", { name: "Add track" }).click();
    const picker = page.getByRole("dialog", { name: "Add track" });
    const files = [1, 2].map((n) => ({ name: `At ${at} ${tag} ${String(n)}.wav`, mimeType: "audio/wav", buffer: silentWav(n) }));
    await picker.getByLabel("Upload a track: choose files").setInputFiles(files);
    for (const file of files) await expect(picker.getByRole("listitem").filter({ hasText: file.name })).toBeVisible();
    await picker.getByRole("button", { name: "Done" }).click();
    await page.evaluate(() => {
      history.back();
    });
    const asking = page.getByRole("dialog", { name: /going up/ });
    await expect(asking).toContainText("If you leave now, it stops.");
    const stay = asking.getByRole("button", { name: "Stay" });
    const places = async () => ({ stay: await stay.boundingBox(), leave: await asking.getByRole("button", { name: "Leave anyway" }).boundingBox() });
    const before = await places();
    // A file's last step makes its track on the server, which takes a while on a busy machine.
    land[0]?.();
    await expect(asking).toContainText("If you leave now, it stops, and the changes you haven't saved are lost.", { timeout: 60_000 });
    expect(await places(), `${at}, one in and one going`).toEqual(before);
    land[1]?.();
    await expect(asking).toContainText("If you leave now, the changes you haven't saved are lost.", { timeout: 60_000 });
    expect(await places(), `${at}, both in`).toEqual(before);
    await stay.click();
    await expect(asking).toBeHidden();
    await expect(page).toHaveURL(/\/admin\/featured/);
    const bar = page.getByRole("region", { name: "Changes not saved" });
    await bar.getByRole("button", { name: "Save and go live" }).click();
    await expect(bar).toBeHidden();
    await page.unrouteAll({ behavior: "ignoreErrors" });
  }
});
