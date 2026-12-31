// The media library's admin page in a browser (`dev plans/contracts/media.md` and
// `video-and-players.md`): an editor reaches it from the sidebar, sees the empty library,
// uploads an image and then a video into the bucket (harness.e2e's moto, behind the site's
// own address), and axe finds nothing serious, in both themes. Nothing the page loads or
// connects to is refused by the CSP.
import { randomBytes } from "node:crypto";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, drawPng, makeUser, padded, recordWebm, signInTo, theme } from "../../../../kernel/tests/e2e/support";

/** A 1 x 1 PNG: the library's pictures where its answers are stubbed. */
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");

/** What the CSP refuses in the console, collected as it happens. */
function refusals(page: Page): string[] {
  const refused: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy|violates the following/.test(message.text())) refused.push(message.text());
  });
  return refused;
}

/** Whether `picture`, the upload's own, has loaded from the bucket's path `part`: its width, once the page has it. */
async function loaded(picture: Locator, part: string) {
  await expect(picture).toBeVisible();
  await expect(picture).toHaveAttribute("src", new RegExp(part));
  await expect.poll(() => picture.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(0);
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor opens the media library and uploads an image into the bucket (${name})`, async ({ page }) => {
    const refused = refusals(page);
    const editor = await makeUser(page.request, "media", { totp: true, roles: ["member", "editor"] });
    await signInTo(page, editor, "/admin/media");
    await theme(page, name, canvas);

    await expect(page.getByRole("heading", { level: 1, name: "Media" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Media" })).toBeVisible();
    expect(await axe(page)).toEqual([]);

    // The library is every test's, and media keeps one image for the same bytes: this one's own.
    const file = `photo-${randomBytes(4).toString("hex")}.png`;
    await page.getByLabel("Upload an image").setInputFiles({ name: file, mimeType: "image/png", buffer: await drawPng(page) });
    await expect(page.getByText(`${file} is in the library.`)).toBeVisible();
    // Its file is in the public bucket, and the page draws it from the site's own address.
    await loaded(page.getByRole("button", { name: file }).locator("img"), "/e2e-public/");
    expect(await axe(page)).toEqual([]);
    expect(refused).toEqual([]);
  });

  test(`an editor uploads a video straight to the bucket and its poster and file load (${name})`, async ({ page }) => {
    test.setTimeout(90_000);
    const refused = refusals(page);
    const editor = await makeUser(page.request, "media", { totp: true, roles: ["member", "editor"] });
    await signInTo(page, editor, "/admin/media?tab=video");
    await theme(page, name, canvas);

    // The browser measures the file, draws its first frame as the poster, and PUTs it to the
    // ticket's address; the app then checks and copies it, and makes the video.
    const title = `Live at the Paradise ${randomBytes(4).toString("hex")}`;
    await page.getByLabel("Upload a video").setInputFiles({ name: `${title}.webm`, mimeType: "video/webm", buffer: await recordWebm(page) });
    const video = page.getByRole("button", { name: new RegExp(`^\\d+:\\d\\d ${title}\\.webm No captions, ${title}$`) });
    await expect(video).toBeVisible({ timeout: 45_000 });
    await loaded(video.locator("img"), "/e2e-public/media/videos/");

    // Opened and played, it plays from the bucket: the file's metadata loads with the picture's
    // own size, and the clock moves.
    await video.click();

    // The panel against its board (VM Website's AdminMedia, its Video states; asks V2 and V3,
    // `2026-12-02-adminmedia-video-tab-parity.md`): the board's preview is 14px above its first
    // field, and the poster's own margin made the site's 16; the Title's words sit 1px higher in
    // the field (9px above and below the line became 8px and 10px; the box stays 40px).
    const panel = await page.evaluate(() => {
      const preview = document.querySelector(".mf-media-stage img");
      const form = document.querySelector(".mf-media-describe");
      const input = form?.querySelector("input.mf-input");
      const label = form?.querySelector("label");
      if (!preview || !input || !label) throw new Error("the video's panel isn't drawn");
      const drawn = getComputedStyle(input);
      return {
        gap: label.getBoundingClientRect().top - preview.getBoundingClientRect().bottom,
        padding: [drawn.paddingTop, drawn.paddingBottom],
        height: input.getBoundingClientRect().height,
      };
    });
    expect(panel.gap).toBeCloseTo(14, 1);
    expect(panel.padding).toEqual(["8px", "10px"]);
    expect(panel.height).toBe(40);

    await page.getByRole("button", { name: `Play ${title}` }).click();
    const player = page.getByLabel(title, { exact: true }).and(page.locator("video"));
    await expect(player).toHaveAttribute("src", /\/e2e-public\/media\/videos\/[0-9a-f-]+\/[0-9a-f-]+\.webm$/);
    await expect.poll(() => player.evaluate((element: HTMLVideoElement) => element.readyState)).toBeGreaterThanOrEqual(1);
    expect(await player.evaluate((element: HTMLVideoElement) => [element.videoWidth, element.videoHeight])).toEqual([320, 180]);
    await expect.poll(() => player.evaluate((element: HTMLVideoElement) => element.currentTime)).toBeGreaterThan(0);
    expect(await axe(page)).toEqual([]);
    expect(refused).toEqual([]);
  });
}

// A big file in parts (decision 0115, `dev plans/contracts/uploads-in-parts.md`).
test("a big video goes to the bucket in parts, one cut off is sent again, and it plays", async ({ page }) => {
  test.setTimeout(120_000);
  const refused = refusals(page);
  const editor = await makeUser(page.request, "media", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/media?tab=video");

  // The second try is held until the note has been read: left alone it's there for a second or so,
  // which a look a second on a busy machine can miss.
  let read = () => {};
  const noteRead = new Promise<void>((resolve) => {
    read = resolve;
  });
  const sent: string[] = [];
  await page.route(/\/e2e-public\/media\/.*partNumber=/, async (route) => {
    const number = new URL(route.request().url()).searchParams.get("partNumber") ?? "";
    sent.push(number);
    if (number === "2" && sent.filter((each) => each === "2").length === 1) {
      await route.abort("connectionreset");
      return;
    }
    if (number === "2") await noteRead;
    await route.continue();
  });

  const title = `The whole set ${randomBytes(4).toString("hex")}`;
  await page.getByLabel("Upload a video").setInputFiles({ name: `${title}.webm`, mimeType: "video/webm", buffer: padded(await recordWebm(page)) });
  const note = page.getByText("Connection dropped. Trying again.");
  await expect(note).toBeVisible({ timeout: 45_000 });
  read();
  await expect(note).toBeHidden({ timeout: 45_000 });
  const video = page.getByRole("button", { name: new RegExp(`^\\d+:\\d\\d ${title}\\.webm No captions, ${title}$`) });
  await expect(video).toBeVisible({ timeout: 60_000 });
  expect([...sent].sort()).toEqual(["1", "2", "2"]);

  await video.click();
  await page.getByRole("button", { name: `Play ${title}` }).click();
  const player = page.getByLabel(title, { exact: true }).and(page.locator("video"));
  await expect.poll(() => player.evaluate((element: HTMLVideoElement) => element.currentTime)).toBeGreaterThan(0);
  expect(refused).toEqual([]);
});

// Replace for a video (VM Website's V1, `dev plans/contracts/video-replace.md`) and the tile's
// length chip on the well (V6), both in media 0.2.4.
for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor replaces a video's file and its id, title and captions stay, the new file playing from the bucket (${name})`, async ({ page }) => {
    test.setTimeout(120_000);
    const refused = refusals(page);
    const editor = await makeUser(page.request, "media", { totp: true, roles: ["member", "editor"] });
    await signInTo(page, editor, "/admin/media?tab=video");
    await theme(page, name, canvas);

    const title = `Cypher ${randomBytes(4).toString("hex")}`;
    await page.getByLabel("Upload a video").setInputFiles({ name: `${title}.webm`, mimeType: "video/webm", buffer: await recordWebm(page) });
    const tile = page.getByRole("button", { name: new RegExp(`^\\d+:\\d\\d ${title}\\.webm No captions, ${title}$`) });
    await expect(tile).toBeVisible({ timeout: 45_000 });

    // V6: the chip mixes the theme's well at 86%, as the board's does, where it mixed the canvas.
    const chip = await tile.locator(".mf-media-length").evaluate((element) => {
      const probe = (background: string) => {
        const made = document.createElement("span");
        made.style.background = background;
        element.parentElement?.append(made);
        const color = getComputedStyle(made).backgroundColor;
        made.remove();
        return color;
      };
      return {
        drawn: getComputedStyle(element).backgroundColor,
        well: probe("color-mix(in srgb, var(--mf-color-well) 86%, transparent)"),
        canvas: probe("color-mix(in srgb, var(--mf-color-canvas) 86%, transparent)"),
      };
    });
    expect(chip.well).not.toBe(chip.canvas);
    expect(chip.drawn).toBe(chip.well);

    // The video's id, from its poster's address in the bucket (`media/videos/<id>/...`).
    const poster = tile.locator("img");
    await expect(poster).toHaveAttribute("src", /\/media\/videos\/[0-9a-f-]{36}\//);
    const id = /\/media\/videos\/([0-9a-f-]{36})\//.exec((await poster.getAttribute("src")) ?? "")?.[1];
    expect(id).toBeDefined();
    await tile.click();
    await page.getByLabel("Captions file").setInputFiles({ name: "cypher.vtt", mimeType: "text/vtt", buffer: Buffer.from("WEBVTT\n\n00:00.000 --> 00:01.000\nOne, two\n") });
    await expect(page.getByText("The captions are added.")).toBeVisible({ timeout: 45_000 });
    const facts = page.locator(".mf-media-facts");
    const before = await facts.locator("div", { hasText: "Length and size" }).locator("dd").innerText();

    // A longer recording, so a larger file: the panel reads its facts, under the same id.
    await page.getByLabel("Replace the file").setInputFiles({ name: `Recut ${title}.webm`, mimeType: "video/webm", buffer: await recordWebm(page, 2400) });
    await expect(page.getByText("Replaced: every page that places it plays the new file.")).toBeVisible({ timeout: 45_000 });
    await expect(facts.locator("div", { hasText: /^File/ }).locator("dd")).toHaveText(`Recut ${title}.webm`);
    await expect(facts.locator("div", { hasText: "Length and size" }).locator("dd")).not.toHaveText(before);
    // The library's tile is the same video, named by its new file.
    await expect(page.getByRole("button", { name: new RegExp(`Recut ${title}.webm`) }).locator(`img[src*="/media/videos/${String(id)}/"]`)).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Title: what the site calls it" })).toHaveValue(title);
    await expect(page.getByRole("button", { name: "Remove captions" })).toBeVisible();
    // The panel's own Replace, beside Copy link and Delete (the captions row's is named Replace captions).
    await expect(page.locator(".mf-media-panel > .mf-media-actions").getByRole("button", { name: "Replace", exact: true })).toBeEnabled();

    // It plays the new file from the bucket, under the video's own id, with its captions.
    await page.getByRole("button", { name: `Play ${title}` }).click();
    const player = page.getByLabel(title, { exact: true }).and(page.locator("video"));
    await expect(player).toHaveAttribute("src", new RegExp(`/e2e-public/media/videos/${String(id)}/replace-[0-9a-f]+\\.webm$`));
    await expect(player.locator("track")).toHaveAttribute("src", /\.vtt$/);
    await expect.poll(() => player.evaluate((element: HTMLVideoElement) => element.readyState), { timeout: 45_000 }).toBeGreaterThanOrEqual(1);
    await expect.poll(() => player.evaluate((element: HTMLVideoElement) => element.duration)).toBeGreaterThan(2);
    expect(await axe(page)).toEqual([]);
    expect(refused).toEqual([]);
  });
}

/** A wide font on everything, or off again: Verdana here and DejaVu Sans on Linux, where a row that fits in a narrower one doesn't. */
const wideFont = (page: Page, on: boolean) =>
  page.evaluate((wide) => {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync('* { font-family: "DejaVu Sans", Verdana, sans-serif !important; }');
    document.adoptedStyleSheets = wide ? [sheet] : [];
  }, on);

// Leaving Media while a video goes up (the owner, 2026-12-24): a new one goes on, and a replace, which leaving stops, asks.
test("a new video goes on when Media is left, and a replace asks, its buttons under the finger as it's done (VM Website's UP5)", async ({ page }) => {
  test.setTimeout(200_000);
  const editor = await makeUser(page.request, "media", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/media?tab=video");
  const title = `Left going ${randomBytes(4).toString("hex")}`;
  const file = { name: `${title}.webm`, mimeType: "video/webm", buffer: await recordWebm(page) };
  const waiting: (() => void)[] = [];
  await page.route(/\/e2e-public\/media\//, async (route) => {
    if (route.request().method() === "PUT") await new Promise<void>((go) => waiting.push(go));
    await route.continue();
  });
  /** Once the file is on its way to the bucket; the server gives its ticket first, slowly on a busy machine. */
  const sending = () => expect.poll(() => waiting.length, { timeout: 60_000 }).toBe(1);
  /** The Dashboard's link, in the phone's closed menu too. */
  const away = () => page.locator('a[href="/admin"]').first().dispatchEvent("click");

  await page.getByLabel("Upload a video").setInputFiles(file);
  await sending();
  await away();
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.getByLabel("Upload a video")).toHaveCount(0);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const closing = page.waitForEvent("dialog");
  await page.close({ runBeforeUnload: true });
  const browsers = await closing;
  expect(browsers.type()).toBe("beforeunload");
  await browsers.dismiss();
  waiting.shift()?.();
  await expect(page.getByText(`${title}.webm is in the library.`)).toBeVisible({ timeout: 60_000 });

  await page.goto("/admin/media?tab=video");
  await page.getByRole("button", { name: new RegExp(`${title}\\.webm No captions`) }).click();
  // With captions, whose row names the file too: a long name breaks there as in the File row (VM Website's UP6).
  await page.getByLabel("Captions file").setInputFiles({ name: "left.vtt", mimeType: "text/vtt", buffer: Buffer.from("WEBVTT\n\n00:00.000 --> 00:01.000\nOne, two\n") });
  await expect(page.getByText("The captions are added.")).toBeVisible({ timeout: 45_000 });
  const panel = page.locator(".mf-media-panel");
  const captions = page.locator(".mf-media-captions");
  /** How far the captions row runs past the panel's right edge, and whether its two buttons share a line. */
  const row = () =>
    captions.evaluate((line, within) => {
      const [replace, remove] = [...line.querySelectorAll("button")].map((button) => button.getBoundingClientRect());
      const edge = line.closest(within)?.getBoundingClientRect().right ?? 0;
      return { past: Math.max(0, Math.round(line.getBoundingClientRect().right - edge), Math.round((remove?.right ?? 0) - edge)), oneLine: replace?.top === remove?.top };
    }, ".mf-media-panel");
  /** The Poster row: whether its buttons stand beside the poster, and how far the wider of them is short of the room for it. */
  const posterRow = () =>
    page.locator(".mf-media-poster-row").evaluate((line) => {
      const picture = line.querySelector(".mf-media-poster");
      const actions = line.querySelector(".mf-media-actions");
      if (!picture || !actions) throw new Error("the Poster row has no poster or no buttons");
      // Each button's width on one line, whatever room it has now.
      const widest = Math.max(
        ...[...actions.querySelectorAll("button")].map((button) => {
          const copy = button.cloneNode(true) as HTMLElement;
          copy.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;width:max-content";
          actions.append(copy);
          const width = copy.getBoundingClientRect().width;
          copy.remove();
          return width;
        }),
      );
      const [drawn, acted] = [picture.getBoundingClientRect(), actions.getBoundingClientRect()];
      const gap = parseFloat(getComputedStyle(line).columnGap) || 0;
      return {
        beside: acted.top < drawn.bottom && acted.left >= drawn.right,
        under: acted.top >= drawn.bottom, // not over it, as a row wrapped in reverse would have them
        short: drawn.width + gap + widest - line.getBoundingClientRect().width,
      };
    });
  const placed: Record<string, Awaited<ReturnType<typeof posterRow>>> = {};
  const typed = page.getByRole("textbox", { name: "Title: what the site calls it" });
  // At 320 the title takes two lines in any font, as it does at 390 in a wide one.
  for (const width of [1440, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 844 });
    const at = `${String(width)}px`;
    const name = `At ${at} ${randomBytes(40).toString("hex")}.webm`; // no space to break it at
    const over = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    await typed.fill(`Not saved at ${at}`);
    await page.getByLabel("Replace the file").setInputFiles({ ...file, name });
    await sending();
    await away();
    const asking = page.getByRole("dialog", { name: /going up/ });
    await expect(asking).toContainText("If you leave now, it stops, and the changes you haven't saved are lost.");
    expect(await axe(page), at).toEqual([]);
    expect(await over(), at).toBeLessThanOrEqual(0);
    const stay = asking.getByRole("button", { name: "Stay" });
    const places = async () => ({ stay: await stay.boundingBox(), leave: await asking.getByRole("button", { name: "Leave anyway" }).boundingBox() });
    const before = await places();
    waiting.shift()?.();
    await expect(asking.getByRole("heading")).toContainText("No file is going up", { timeout: 60_000 });
    await expect(asking).toContainText("If you leave now, the changes you haven't saved are lost.");
    expect(await places(), at).toEqual(before);

    const spot = before.stay ?? { x: 0, y: 0, width: 0, height: 0 };
    await page.mouse.click(spot.x + spot.width / 2, spot.y + spot.height / 2);
    await expect(asking).toBeHidden();
    await expect(page).toHaveURL(/\/admin\/media/);
    await expect(typed).toHaveValue(`Not saved at ${at}`);
    // It takes the next file only once this one has settled, as its button says.
    await expect(page.locator(".mf-media-panel > .mf-media-actions").getByRole("button", { name: "Replace", exact: true })).toBeEnabled({ timeout: 60_000 });
    await expect(page.locator(".mf-media-facts").getByText(name)).toBeVisible();
    await expect(captions.getByText(name.replace(/\.webm$/, ".vtt"))).toBeVisible();
    // In the theme's font, then in a wide one, as the harness's is on Linux: there the Poster row was wider than a
    // 320px panel and took every row with it, so its buttons go under the poster where they can't stand beside it.
    for (const wide of [false, true]) {
      await wideFont(page, wide);
      const face = wide ? `${at} in a wide font` : at;
      expect(await over(), `${face}, its new name in the panel`).toBeLessThanOrEqual(0);
      expect(await panel.evaluate((box) => box.scrollWidth - box.clientWidth), `${face}, nothing runs out of the panel`).toBeLessThanOrEqual(0);
      expect(await row(), `${face}, the captions row`).toEqual({ past: 0, oneLine: true });
      // The Poster row's buttons stay beside the poster wherever the wider of them has room there, and only go under
      // it where it hasn't. A pixel either side of an exact fit is the browser's to round.
      const place = await posterRow();
      placed[face] = place;
      if (place.short <= -1) expect(place.beside, `${face}, the Poster row's buttons beside the poster`).toBe(true);
      if (place.short >= 1) expect(place.under, `${face}, the Poster row's buttons under the poster`).toBe(true);
    }
    await wideFont(page, false);
  }
  // Both ways are met: at 1440 the wider button has room beside the poster in either font, and at 320 in a wide one it hasn't.
  for (const face of ["1440px", "1440px in a wide font"]) expect(placed[face]?.short, `${face}: room beside the poster`).toBeLessThanOrEqual(-1);
  expect(placed["320px in a wide font"]?.short, "320px in a wide font: no room beside the poster").toBeGreaterThanOrEqual(1);
});

// The Captions row's name and its two buttons (VM Website's UP8). The buttons keep their line, so beside them a name
// had about twelve letters' room, and an editor's `my_new_video_final_cut_v2.vtt` was cut in three. A name that can't
// stand beside the buttons takes a line of its own and they go under it; one that can stands beside them, as before.
// The library's answers are stubbed here; the layout is the browser's own.
function clip(id: string, title: string, filename: string) {
  return {
    id,
    version: 1,
    title,
    src: `/media-fixture/${id}.webm`,
    content_type: "video/webm",
    bytes: 4_800_000,
    duration_ms: 192_000,
    width: 1920,
    height: 1080,
    filename,
    poster: { url: `/media-fixture/${id}.png`, srcset: `/media-fixture/${id}.png 1920w`, width: 1920, height: 1080 },
    poster_image_id: null,
    captions: `/media-fixture/${id}.vtt`,
    youtube_url: null,
    youtube_id: null,
    uploaded_by: { id: "44444444-4444-4444-8444-444444444444", name: "Pat" },
    created_at: "2026-11-21T12:00:00+00:00",
  };
}

test("a captions name that can't stand beside its buttons takes a line of its own, and they go under it (VM Website's UP8)", async ({ page }) => {
  test.setTimeout(120_000);
  const SHORT = clip("55555555-5555-4555-8555-555555555555", "A short name", "cut.webm");
  const EDITORS = clip("66666666-6666-4666-8666-666666666666", "An editor's name", "my_new_video_final_cut_v2.webm");
  const LONG = clip("77777777-7777-4777-8777-777777777777", "A long name", `${"long_name_".repeat(7)}final.webm`); // 75 letters, no space
  const clips = [SHORT, EDITORS, LONG];
  await page.route(
    (url) => url.pathname.startsWith("/media-fixture/"),
    (route) => route.fulfill({ contentType: "image/png", body: PNG }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/media/admin/videos"),
    (route) => {
      const one = clips.find((each) => new URL(route.request().url()).pathname.endsWith(`/${each.id}`));
      return route.fulfill({ json: one ? { ...one, used_in: [] } : { items: clips, next_cursor: null, no_captions: 0 } });
    },
  );
  const editor = await makeUser(page.request, "media-captions", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/media?tab=video");
  const panel = page.locator(".mf-media-panel");
  const captions = page.locator(".mf-media-captions");
  /** The row as it's drawn: what runs past the panel, the name's lines, where the buttons are, and the room the name needs. */
  const drawn = () =>
    captions.evaluate((line, within) => {
      const [name, actions] = [...line.children] as HTMLElement[];
      if (!name || !actions) throw new Error("the captions row has no name or no buttons");
      const [replace, remove] = [...line.querySelectorAll("button")].map((button) => button.getBoundingClientRect());
      const edge = line.closest(within)?.getBoundingClientRect().right ?? 0;
      const words = document.createRange();
      words.selectNodeContents(name);
      const lines = new Set([...words.getClientRects()].map((rect) => Math.round(rect.top))).size;
      // The name's width on one line, whatever room it has now.
      const copy = name.cloneNode(true) as HTMLElement;
      copy.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap";
      line.append(copy);
      const natural = copy.getBoundingClientRect().width;
      copy.remove();
      const room = line.getBoundingClientRect().width;
      const [named, acted] = [name.getBoundingClientRect(), actions.getBoundingClientRect()];
      return {
        past: Math.max(0, Math.round(line.getBoundingClientRect().right - edge), Math.round(acted.right - edge)),
        oneLine: replace?.top === remove?.top,
        lines,
        under: acted.top >= named.bottom - 0.5,
        // Over nothing: the name and the buttons fit on one line. Under nothing: the name fits on a line of its own.
        short: natural + (parseFloat(getComputedStyle(line).columnGap) || 0) + acted.width - room,
        spare: room - natural,
      };
    }, ".mf-media-panel");
  const seen: Record<string, Awaited<ReturnType<typeof drawn>>> = {};

  for (const one of clips) {
    await page.setViewportSize({ width: 1440, height: 844 });
    await page.getByRole("button", { name: new RegExp(`, ${one.title}$`) }).click();
    await expect(captions.getByText(one.filename.replace(/\.webm$/, ".vtt"))).toBeVisible();
    for (const width of [1440, 390, 360, 320]) {
      await page.setViewportSize({ width, height: 844 });
      for (const wide of [false, true]) {
        await wideFont(page, wide);
        const face = `${one.title} at ${String(width)}px${wide ? " in a wide font" : ""}`;
        const row = await drawn();
        seen[`${one.title} ${String(width)}${wide ? " wide" : ""}`] = row;
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${face}, the page`).toBeLessThanOrEqual(0);
        expect(await panel.evaluate((box) => box.scrollWidth - box.clientWidth), `${face}, nothing runs out of the panel`).toBeLessThanOrEqual(0);
        expect({ past: row.past, oneLine: row.oneLine }, `${face}, the row in its panel, its two buttons on a line`).toEqual({ past: 0, oneLine: true });
        // A pixel either side of an exact fit is the browser's to round.
        if (row.short <= -1) expect({ under: row.under, lines: row.lines }, `${face}, the name beside its buttons`).toEqual({ under: false, lines: 1 });
        if (row.short >= 1) expect(row.under, `${face}, the buttons under the name`).toBe(true);
        if (row.short >= 1 && row.spare >= 1) expect(row.lines, `${face}, the name on one line of its own`).toBe(1);
      }
      await wideFont(page, false);
    }
  }
  // Both ways are met: at 1440 the short name stands beside its buttons, and the editor's can't, in either font.
  expect(seen["A short name 1440"]?.short, "the short name has room beside its buttons at 1440").toBeLessThanOrEqual(-1);
  for (const face of ["An editor's name 1440", "An editor's name 1440 wide"]) {
    expect(seen[face]?.short, `${face}: no room beside the buttons`).toBeGreaterThanOrEqual(1);
    expect(seen[face], face).toMatchObject({ under: true, lines: 1 });
  }
  expect(seen["A long name 1440"]?.lines, "the long name breaks, in its panel").toBeGreaterThan(1);
});
// The page against its board (VM Website's AdminMedia, canvas version 82; media's rounds 2 and 3,
// `dev plans/done/2026-11-22-media-round-2.md` and `-round-3.md`). The library's
// answers and its pictures are stubbed here; the layout is the browser's own.

function picture(id: string, filename: string, alt: string | null) {
  return {
    id,
    url: `/media-fixture/${id}.png`,
    srcset: `/media-fixture/${id}.png 1000w`,
    width: 1000,
    height: 1000,
    bytes: 48_000,
    content_type: "image/png",
    filename,
    alt,
    decorative: false,
    uploaded_by: "Pat",
    created_at: "2026-11-21T12:00:00+00:00",
    version: 1,
  };
}

const HERO = picture("33333333-3333-4333-8333-333333333333", "catalyst-hero3.webp", null);
const COVER = picture("44444444-4444-4444-8444-444444444444", "catalyst-cover.webp", "Catalyst album cover");

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the page draws to its board: the panel level with the grid, the board's tiles, pill, box and words (${name})`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1229 });
    await page.route(
      (url) => url.pathname.startsWith("/media-fixture/"),
      (route) => route.fulfill({ contentType: "image/png", body: PNG }),
    );
    await page.route(
      (url) => url.pathname === "/api/media/admin/images",
      (route) => route.fulfill({ json: { items: [HERO, COVER], next_cursor: null, missing_alt: 1 } }),
    );
    await page.route(
      (url) => url.pathname === `/api/media/admin/images/${HERO.id}`,
      (route) => route.fulfill({ json: { ...HERO, uses: [{ label: "The Catalyst post", link: "/admin/blog" }] } }),
    );
    const editor = await makeUser(page.request, "media-board", { totp: true, roles: ["member", "editor"] });
    await signInTo(page, editor, "/admin/media");
    await theme(page, name, canvas);
    await page.getByRole("button", { name: "catalyst-hero3.webp, no alt text" }).click();
    await expect(page.getByRole("link", { name: "The Catalyst post" })).toBeVisible();

    const drawn = await page.evaluate(() => {
      const one = (selector: string) => {
        const found = document.querySelector(selector);
        if (!(found instanceof HTMLElement)) throw new Error(`nothing matches ${selector}`);
        return found;
      };
      const probe = document.createElement("span");
      probe.style.color = "var(--mf-color-info)";
      document.body.append(probe);
      const info = getComputedStyle(probe).color;
      probe.style.backgroundColor = "transparent";
      const clear = getComputedStyle(probe).backgroundColor;
      probe.remove();
      const tile = one(".mf-media-thumb");
      const tiled = getComputedStyle(tile);
      const pill = one(".mf-media-thumb .mf-pill");
      const decoration = getComputedStyle(one(".mf-media-describe .mf-switch-label"));
      const row = getComputedStyle(one(".mf-media-describe .mf-switch-row"));
      return {
        // Ask V4: the lead's words name the videos too. Ask V5: Only decoration is the board's plain row.
        lead: one(".mf-admin-page-lead").textContent,
        row: {
          display: row.display,
          justify: row.justifyContent,
          align: row.alignItems,
          gap: row.gap,
          padding: [row.paddingTop, row.paddingBottom],
          rule: row.borderTopWidth,
        },
        panelTop: one(".mf-media-panel").getBoundingClientRect().top,
        gridTop: one(".mf-media-grid").getBoundingClientRect().top,
        tileCorner: tiled.borderTopLeftRadius,
        tileInside: tile.getBoundingClientRect().width - 2 * parseFloat(tiled.borderLeftWidth) - 2 * parseFloat(tiled.paddingLeft),
        pillWidth: pill.getBoundingClientRect().width,
        pillSize: getComputedStyle(pill).fontSize,
        altHeight: one(".mf-media-alt").getBoundingClientRect().height,
        // Round 3: the board's box draws no resize handle, and its alert's "what" is 16px.
        altResize: getComputedStyle(one(".mf-media-alt")).resize,
        alertWhat: getComputedStyle(one(".mf-attention-what")).fontSize,
        hintWeight: getComputedStyle(one(".mf-media-hint")).fontWeight,
        decoration: { size: decoration.fontSize, weight: decoration.fontWeight },
        usedIn: getComputedStyle(one(".mf-media-uses a")).color,
        info,
        // The kit's items: the boards' normal line height on labels and leads, and a search box with no fill.
        lines: [".mf-admin-page-lead", ".mf-attention-why", ".mf-media-thumb-name", ".mf-media-facts", ".mf-media-muted"].map(
          (selector) => `${selector} ${getComputedStyle(one(selector)).lineHeight}`,
        ),
        searchFill: getComputedStyle(one(".mf-search")).backgroundColor,
        clear,
        searchSize: getComputedStyle(one(".mf-search-input")).fontSize,
      };
    });

    expect(Math.abs(drawn.panelTop - drawn.gridTop)).toBeLessThanOrEqual(1);
    expect(drawn.tileCorner).toBe("12px");
    expect(Math.abs(drawn.pillWidth - drawn.tileInside)).toBeLessThanOrEqual(1);
    expect(drawn.pillSize).toBe("12px");
    expect(drawn.altHeight).toBeCloseTo(64, 0);
    expect(drawn.altResize).toBe("none");
    expect(drawn.alertWhat).toBe("16px");
    expect(drawn.hintWeight).toBe("400");
    expect(drawn.decoration).toEqual({ size: "16px", weight: "400" });
    expect(drawn.lead).toBe("Every image and video the site uses. Upload once, use it anywhere.");
    expect(drawn.row).toEqual({
      display: "flex",
      justify: "space-between",
      align: "center",
      gap: "16px",
      padding: ["0px", "0px"],
      rule: "0px",
    });
    expect(drawn.usedIn).toBe(drawn.info);
    expect(drawn.lines).toEqual([
      ".mf-admin-page-lead normal",
      ".mf-attention-why normal",
      ".mf-media-thumb-name normal",
      ".mf-media-facts normal",
      ".mf-media-muted normal",
    ]);
    expect(drawn.searchFill).toBe(drawn.clear);
    expect(drawn.searchSize).toBe("14px");
    expect(await axe(page)).toEqual([]);
  });
}

// The image picker asks before it drops alt text that isn't saved, and its form is away while it
// asks: with the form still drawn, the question was scrolled out of sight above it.
test("the image picker shows its question alone, not over its form", async ({ page }) => {
  const editor = await makeUser(page.request, "media-asks", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/blog/new");
  await page.getByRole("button", { name: "Choose a cover" }).click();
  const picker = page.getByRole("dialog");
  await picker.getByLabel("Upload an image").setInputFiles({ name: "asks.png", mimeType: "image/png", buffer: await drawPng(page) });
  await picker.getByRole("textbox", { name: /Alt text/ }).fill("A red door");
  await picker.getByRole("button", { name: "Back to the library" }).click();
  await expect(picker.getByText("Your alt text isn't saved. Leave it?")).toBeInViewport();
  await expect(picker.getByRole("textbox", { name: /Alt text/ })).toBeHidden();
  await expect(picker.getByRole("button", { name: "Keep writing" })).toBeFocused();
  await picker.getByRole("button", { name: "Keep writing" }).click();
  await expect(picker.getByRole("textbox", { name: /Alt text/ })).toHaveValue("A red door");
  await expect(picker.getByRole("button", { name: "Back to the library" })).toBeFocused();
});
