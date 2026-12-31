// Players measured against VM Website's AdminPlayers board (featured 0.2.0's board
// check: F1, F2 and F4) and the picker's upload rows it draws for 0.2.1 ("Add
// track" and "Uploading track"), and 0.2.2's pictures (F5 and F6: the mark 78 by 44 with its
// border inside, 8px corners, the fill night), and 0.2.6's pop-ups (F7: 16px between their
// parts, Upload and Search 38px), in both themes at 1440 and at a phone's 390.
// featured's admin reads are answered here with the board's own rows, so nothing is
// seeded; the upload is left on its way. Sizes the boards fix in code are compared
// as numbers; a height that rides on the font is its own line (the harness has no
// Geist).
import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const ID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const TRACK = "discography.track";

const ref = (n: number, title: string, line: string) => ({ type: TRACK, id: ID(n), title, line, image: null, path: `/music/${String(n)}`, kind: null, live: true });
const placed = (n: number, title: string, line: string) => ({ id: ID(100 + n), item: { type: TRACK, id: ID(n) }, ref: ref(n, title, line), removed: false, link: null, starts_at: null, ends_at: null, state: "live" });

const SPOT = [placed(1, "Catalyst (full album)", "Catalyst, petro and J Tone"), placed(2, "Gather Around", "Unified Vibration, Vibrant Mindz"), placed(3, "Hook It Up", "Unified Vibration, Vibrant Mindz")];
const slot = (key: string, label: string, accepts: string[], showsOn: string, count: number) => ({
  key,
  label,
  accepts,
  kinds: [],
  on_dashboard: key === "spotlight",
  shows_on: showsOn,
  version: 1,
  counts: { live: count, scheduled: 0 },
  now: count ? { title: "Catalyst (full album)", starts_at: null, ends_at: null } : null,
});
const SPOTLIGHT = slot("spotlight", "Spotlight", [TRACK], "the homepage, in the Spotlight bar", 3);

/** featured's reads answered with the board's rows; an upload is never answered. */
async function standIns(page: Page): Promise<void> {
  await page.route(
    (url) => url.pathname.startsWith("/api/featured/admin/slots") || url.pathname === "/api/discography/admin/uploads",
    async (route) => {
      const url = new URL(route.request().url());
      if (url.pathname === "/api/discography/admin/uploads") return;
      if (route.request().method() !== "GET") {
        await route.fallback();
        return;
      }
      if (url.pathname.endsWith("/pick")) {
        await route.fulfill({ json: { items: [...SPOT.map((each) => each.ref), ref(4, "[Track title]", "Unified Vibration, Vibrant Mindz")], next_cursor: null } });
      } else if (url.pathname.endsWith("/spotlight")) {
        await route.fulfill({ json: { ...SPOTLIGHT, items: SPOT } });
      } else {
        await route.fulfill({ json: { items: [SPOTLIGHT], types: [{ type: TRACK, label: "Tracks" }], site_names: true } });
      }
    },
  );
}

// featured 0.2.2's board check (F5 and F6): a video player's rows, each picture the board draws.
const VIDEO = "media.video";
const COVER = "/stand-in/cover.png";
const VIDEO_TITLE = "[Video title]";
const film = (n: number, title: string, image: string | null) => ({ type: VIDEO, id: ID(n), title, line: "Video", image, path: `/videos/${String(n)}`, kind: null, live: true });
const filmed = (n: number, title: string, image: string | null) => ({ ...placed(n, title, ""), item: { type: VIDEO, id: ID(n) }, ref: film(n, title, image) });
const VIDEO_ROWS = [
  { ...placed(10, VIDEO_TITLE, ""), item: null, ref: null, link: { url: "https://youtu.be/aaaaaaaaaaa", video_id: "aaaaaaaaaaa", title: VIDEO_TITLE, kind: null } },
  filmed(11, "[Video with a poster]", COVER),
  filmed(12, "[Video with no poster]", null),
  { ...placed(13, "[Track with a cover]", "Unified Vibration, Vibrant Mindz"), ref: { ...ref(13, "[Track with a cover]", "Unified Vibration, Vibrant Mindz"), image: COVER } },
];
const VIDEOS = slot("videos", "Videos", [VIDEO, TRACK, "youtube"], "the homepage, in the Videos bar", VIDEO_ROWS.length);

/** A video player's reads answered with the board's rows, and its pictures with one PNG. */
async function videoStandIns(page: Page): Promise<void> {
  await page.route(`**${COVER}`, (route) => route.fulfill({ contentType: "image/png", body: Buffer.from(PNG, "base64") }));
  await page.route(
    (url) => url.pathname.startsWith("/api/featured/admin/slots"),
    async (route) => {
      if (route.request().method() !== "GET") {
        await route.fallback();
        return;
      }
      if (new URL(route.request().url()).pathname.endsWith("/videos")) await route.fulfill({ json: { ...VIDEOS, items: VIDEO_ROWS } });
      else await route.fulfill({ json: { items: [VIDEOS], types: [{ type: VIDEO, label: "Videos" }, { type: TRACK, label: "Tracks" }], site_names: true } });
    },
  );
}

/** A 1 by 1 PNG. */
const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";

/** `value` for `property` as the page computes it: a token's colour. */
async function computed(page: Page, property: string, value: string): Promise<string> {
  return page.evaluate(
    ([name, given]) => {
      const probe = document.createElement("span");
      probe.style.setProperty(name, given);
      document.body.append(probe);
      const got = getComputedStyle(probe).getPropertyValue(name);
      probe.remove();
      return got;
    },
    [property, value] as const,
  );
}

/** The board's picture fill in each theme: night where the theme has it (Vibrant Mindz), else the well. */
const FILL: Record<keyof typeof THEMES, string> = {
  "vibrant-mindz": "var(--mf-color-palette-night)",
  "machined-light": "var(--mf-color-well)",
};

const pictureOf = (locator: Locator) =>
  locator.evaluate((node) => {
    const style = getComputedStyle(node);
    const box = node.getBoundingClientRect();
    return { width: box.width, height: box.height, corners: style.borderRadius };
  });

const styleOf = (locator: Locator) =>
  locator.evaluate((node) => {
    const style = getComputedStyle(node);
    return { size: style.fontSize, line: style.lineHeight };
  });

async function boxOf(locator: Locator, what: string): Promise<{ x: number; y: number; width: number; height: number }> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

/** A row's title is over the line under it, neither on top of the other. The picker's rows are the kit's. */
async function titleOverLine(row: Locator, what: string): Promise<void> {
  const title = await boxOf(row.locator(".mf-featured-title, .mf-items-title"), `${what}'s title`);
  const line = await boxOf(row.locator(".mf-featured-line, .mf-items-line"), `${what}'s line`);
  expect.soft(line.y, `${what}'s line is under its title`).toBeGreaterThanOrEqual(title.y + title.height);
}

/** The space between each part of a pop-up and the next, all read at once: a dialog moves as it grows. */
const gapsIn = (dialog: Locator) => gapsOf(dialog.locator(".mf-featured-stack"));

/** The kit's picker is a dialog's own parts, its title first; the search and what it finds stand as far apart. */
async function gapsInPicker(picker: Locator): Promise<number[]> {
  return [...(await gapsOf(picker)), ...(await gapsOf(picker.locator(".mf-items")))];
}

const gapsOf = (parts: Locator) =>
  parts.evaluate((node) => {
    const parts = [...node.children].filter((part) => !["absolute", "fixed"].includes(getComputedStyle(part).position)).map((part) => part.getBoundingClientRect());
    return parts.slice(1).map((part, at) => Math.round((part.top - (parts[at]?.bottom ?? 0)) * 10) / 10);
  });

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Players, its settings and its picker's uploads sit as VM Website's board draws them (${name})`, async ({ page }) => {
    const admin = await makeUser(page.request, "players-boards", { totp: true, roles: ["member", "admin"] });
    await standIns(page);
    await signInTo(page, admin, "/admin/featured");

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/admin/featured");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const list = page.getByRole("list", { name: "The Spotlight, in order" });
      await expect(list.getByText("Hook It Up")).toBeVisible();

      // F1: the strip's words 16px, at the font's own line.
      expect.soft(await styleOf(page.locator(".mf-featured-strip")), at).toEqual({ size: "16px", line: "normal" });
      // F2: the card head's lines and a row's line at 14px, at the font's own line.
      for (const [what, part] of [
        ["where it shows", page.locator(".mf-featured-shows")],
        ["what it takes", page.locator(".mf-featured-intro")],
        ["a row's line", list.getByText("Catalyst, petro and J Tone")],
      ] as const) {
        expect.soft(await styleOf(part), `${what} ${at}`).toEqual({ size: "14px", line: "normal" });
      }
      await titleOverLine(list.getByRole("listitem").filter({ hasText: "Hook It Up" }), `Hook It Up ${at}`);

      // F2 and F4: the settings' facts and note, and the foot right under the switch's row.
      await page.getByRole("button", { name: "Spotlight settings" }).click();
      const settings = page.getByRole("dialog", { name: "Spotlight settings" });
      for (const words of ["The homepage, in the Spotlight bar", "Tracks"]) {
        expect.soft(await styleOf(settings.getByText(words, { exact: true })), `${words} ${at}`).toEqual({ size: "14px", line: "normal" });
      }
      expect.soft(await styleOf(settings.getByText("The site's code sets where a player shows", { exact: false })), at).toEqual({ size: "14px", line: "normal" });
      const under = await boxOf(settings.getByText("Its card shows what plays now."), "the switch's words");
      const cancel = await boxOf(settings.getByRole("button", { name: "Cancel" }), "Cancel");
      expect.soft(cancel.y - (under.y + under.height), `the foot ${at}`).toBeCloseTo(16, 0);
      expect.soft(await gapsIn(settings), `Spotlight settings ${at}`).toEqual([16, 16, 16, 16, 16]);
      await settings.getByRole("button", { name: "Cancel" }).click();

      // The picker: Upload a track and its words above the search; a file's row on its way.
      await page.getByRole("button", { name: "Add track" }).click();
      const picker = page.getByRole("dialog", { name: "Add track" });
      const upload = picker.getByRole("button", { name: "Upload a track", exact: true });
      const hint = picker.getByText("Each one goes into Music as a single", { exact: false });
      expect.soft(await styleOf(hint), at).toEqual({ size: "14px", line: "normal" });
      // Its list first: the dialog grows and moves up as that comes, between one place read and the next.
      await expect(picker.getByText("[Track title]")).toBeVisible();
      await titleOverLine(picker.getByRole("listitem").filter({ hasText: "[Track title]" }), `[Track title] ${at}`);
      expect.soft([...new Set(await gapsInPicker(picker))], `Add track ${at}`).toEqual([16]);
      expect.soft(await styleOf(picker.getByText("What you add isn't in the site's player", { exact: false })), `its words on saving ${at}`).toEqual({ size: "14px", line: "normal" });
      expect.soft((await boxOf(upload, "Upload a track")).height, `Upload a track ${at}`).toBeCloseTo(38, 0);
      expect.soft((await boxOf(upload, "Upload a track")).y, at).toBeLessThan((await boxOf(picker.getByRole("searchbox"), "the search")).y);
      await picker.getByLabel("Upload a track: choose files").setInputFiles({ name: "[file name 2].wav", mimeType: "audio/wav", buffer: Buffer.alloc(2048) });
      const going = picker.getByRole("listitem").filter({ hasText: "[file name 2].wav" });
      const words = going.getByText("It's added to the list and to Music when it's in.", { exact: false });
      await expect(words).toBeVisible();
      expect.soft(await styleOf(words), at).toEqual({ size: "14px", line: "normal" });
      expect.soft((await boxOf(going.getByRole("progressbar"), "the progress")).height, at).toBeCloseTo(6, 0);
      await expect(going.getByRole("button", { name: "Cancel the upload of [file name 2].wav" })).toBeVisible();
      expect(await axe(page), `axe ${at}`).toEqual([]);
      const sideways = await picker.evaluate((node) => node.scrollWidth - node.clientWidth);
      expect.soft(sideways, `sideways in the picker ${at}`).toBeLessThanOrEqual(0);
      await going.getByRole("button", { name: "Cancel the upload of [file name 2].wav" }).click();
      await picker.getByRole("button", { name: "Done" }).click();
    }
  });
}

// featured 0.2.6's board check (F7): a player of videos and links, its pop-ups open. The owner made it, so
// it can be removed, and another made beside it: three of the pop-ups have no board, and take the same 16px.
const FILMS = { ...slot("films", "Films", [VIDEO, "youtube"], "", 1), items: [filmed(21, "[Video with no poster]", null)] };

async function popupStandIns(page: Page): Promise<void> {
  await page.route(
    (url) => url.pathname.startsWith("/api/featured/admin/slots"),
    async (route) => {
      const path = new URL(route.request().url()).pathname;
      if (route.request().method() !== "GET") await route.fallback();
      else if (path.endsWith("/pick")) await route.fulfill({ json: { items: [film(22, VIDEO_TITLE, null), film(23, "[Video with a poster]", null)], next_cursor: null } });
      else if (path.endsWith("/films")) await route.fulfill({ json: FILMS });
      else await route.fulfill({ json: { items: [FILMS], types: [{ type: VIDEO, label: "Videos" }], site_names: false } });
    },
  );
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Players' pop-ups have the board's 16px between their parts, Upload and Search 38px and the rest 34 (${name})`, async ({ page }) => {
    const admin = await makeUser(page.request, "players-popups", { totp: true, roles: ["member", "admin"] });
    await popupStandIns(page);
    await signInTo(page, admin, "/admin/featured");

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/admin/featured");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const tall = async (dialog: Locator, button: string) => (await boxOf(dialog.getByRole("button", { name: button, exact: true }), button)).height;

      // Over the words on saving, over the search, over the list and over Done.
      await page.getByRole("button", { name: "Add video" }).click();
      const picker = page.getByRole("dialog", { name: "Add video" });
      await expect(picker.getByText(VIDEO_TITLE)).toBeVisible();
      expect.soft([...new Set(await gapsInPicker(picker))], `Add video ${at}`).toEqual([16]);
      for (const [button, height] of [
        ["Upload a video", 38],
        // A thumb's room on a phone, as the kit's picker gives it (decision 0155).
        [`Add ${VIDEO_TITLE}`, size.width < 768 ? 44 : 34],
        ["Done", 34],
      ] as const) {
        expect.soft(await tall(picker, button), `${button} ${at}`).toBeCloseTo(height, 0);
      }
      expect.soft((await boxOf(picker.locator(".mf-search"), "the search")).height, `Search ${at}`).toBeCloseTo(size.width < 768 ? 46 : 38, 0);
      expect.soft(await picker.evaluate((node) => node.scrollWidth - node.clientWidth), `sideways ${at}`).toBeLessThanOrEqual(0);
      expect(await axe(page), `axe ${at}`).toEqual([]);
      await picker.getByRole("button", { name: "Done" }).click();

      // Over Cancel and Read the links.
      await page.getByRole("button", { name: "Paste links" }).click();
      const paste = page.getByRole("dialog", { name: "Paste links" });
      await expect(paste.getByRole("textbox", { name: "YouTube links" })).toBeVisible();
      expect.soft(await gapsIn(paste), `Paste links ${at}`).toEqual([16]);
      for (const button of ["Cancel", "Read the links"]) expect.soft(await tall(paste, button), `${button} ${at}`).toBeCloseTo(34, 0);
      await paste.getByRole("button", { name: "Cancel" }).click();

      // The hint, the two dates and the foot.
      await page.getByRole("button", { name: /^Dates of/ }).click();
      const dates = page.getByRole("dialog", { name: /^Dates of/ });
      await expect(dates.getByLabel("Ends")).toBeVisible();
      expect.soft(await gapsIn(dates), `Dates ${at}`).toEqual([16, 16, 16]);
      for (const button of ["Clear both", "Cancel", "Set the dates"]) expect.soft(await tall(dates, button), `${button} ${at}`).toBeCloseTo(34, 0);
      await dates.getByRole("button", { name: "Cancel" }).click();

      // The name and key, what it plays, the switch and the foot.
      await page.getByRole("button", { name: "New player" }).click();
      const made = page.getByRole("dialog", { name: "New player" });
      await expect(made.getByLabel("Key")).toBeVisible();
      expect.soft(await gapsIn(made), `New player ${at}`).toEqual([16, 16, 16]);
      for (const button of ["Cancel", "Make the player"]) expect.soft(await tall(made, button), `${button} ${at}`).toBeCloseTo(34, 0);
      await made.getByRole("button", { name: "Cancel" }).click();

      // What goes with it, and the foot.
      await page.getByRole("button", { name: "Films settings" }).click();
      await page.getByRole("dialog", { name: "Films settings" }).getByRole("button", { name: "Remove the player" }).click();
      const gone = page.getByRole("dialog", { name: "Remove the Films player?" });
      await expect(gone.getByRole("button", { name: "Keep it" })).toBeVisible();
      expect.soft(await gapsIn(gone), `Remove ${at}`).toEqual([16]);
      for (const button of ["Keep it", "Remove the player"]) expect.soft(await tall(gone, button), `${button} ${at}`).toBeCloseTo(34, 0);
      await page.keyboard.press("Escape");
      await expect(gone).toBeHidden();
    }
  });
}

// featured 0.2.8's UP9: the window scrolls once its list is long, so what it says about saving is at its top.
test("Add track says the list has to be saved in view as it opens, however long its list", async ({ page }) => {
  const admin = await makeUser(page.request, "players-saying", { totp: true, roles: ["member", "admin"] });
  const LAST = "[Track 24]";
  await page.route(
    (url) => url.pathname.startsWith("/api/featured/admin/slots"),
    async (route) => {
      const path = new URL(route.request().url()).pathname;
      if (route.request().method() !== "GET") await route.fallback();
      else if (path.endsWith("/pick")) await route.fulfill({ json: { items: Array.from({ length: 24 }, (_, at) => ref(40 + at, `[Track ${String(at + 1)}]`, "Unified Vibration")), next_cursor: null } });
      else if (path.endsWith("/spotlight")) await route.fulfill({ json: { ...SPOTLIGHT, items: SPOT } });
      else await route.fulfill({ json: { items: [SPOTLIGHT], types: [{ type: TRACK, label: "Tracks" }], site_names: true } });
    },
  );
  await signInTo(page, admin, "/admin/featured");
  for (const size of [...WIDTHS, { width: 768, height: 1024 }, { width: 320, height: 568 }]) {
    await page.setViewportSize(size);
    await page.goto("/admin/featured");
    const at = `${String(size.width)}px`;
    await page.getByRole("button", { name: "Add track" }).click();
    const picker = page.getByRole("dialog", { name: "Add track" });
    await expect(picker.getByText(LAST, { exact: true })).toBeAttached();
    // It does scroll, or this proves nothing.
    await expect(picker.getByRole("button", { name: "Done" }), `Done ${at}`).not.toBeInViewport();
    await expect.soft(picker.getByText("What you add isn't in the site's player", { exact: false }), `what it says ${at}`).toBeInViewport({ ratio: 1 });
    await page.keyboard.press("Escape");
    await expect(picker).toBeHidden();
  }
});

// featured 0.2.6's F8: a line kept on one line is cut short, and never widens what it's in. A tablet's
// width, a phone's, and 320, the narrowest a page has to fit (WCAG 1.4.10).
const LONG = "Unified Vibration, Vibrant Mindz, Catalyst, petro, J Tone, everyone else on the record, and everyone who played, sang, mixed, mastered or drew the cover of it";
const LONG_ROWS = [
  { ...placed(31, "[A track with a title that is far too long for a phone's one line]", LONG), state: "hidden" },
  placed(32, "[Track title]", LONG),
];
const AHEAD = "[Track to come]";

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`A long line never widens a player's list or its picker on a tablet or a phone (${name})`, async ({ page }) => {
    const admin = await makeUser(page.request, "players-long", { totp: true, roles: ["member", "admin"] });
    await page.route(
      (url) => url.pathname.startsWith("/api/featured/admin/slots"),
      async (route) => {
        const path = new URL(route.request().url()).pathname;
        if (route.request().method() !== "GET") await route.fallback();
        else if (path.endsWith("/pick")) await route.fulfill({ json: { items: [{ ...ref(33, AHEAD, LONG), live: false }, ref(34, "[Track title]", LONG)], next_cursor: null } });
        else if (path.endsWith("/spotlight")) await route.fulfill({ json: { ...SPOTLIGHT, items: LONG_ROWS } });
        else await route.fulfill({ json: { items: [SPOTLIGHT], types: [{ type: TRACK, label: "Tracks" }], site_names: true } });
      },
    );
    await signInTo(page, admin, "/admin/featured");

    for (const width of [768, 390, 320]) {
      await page.setViewportSize({ width, height: 844 });
      await page.goto("/admin/featured");
      await theme(page, name, canvas);
      const at = `${String(width)}px`;
      /** How far a part's widest content, and each of its buttons, run past its own right edge. */
      const past = (part: Locator) =>
        part.evaluate((node) => {
          const edge = node.getBoundingClientRect().right;
          const buttons = [...node.querySelectorAll("button")].filter((each) => each.getBoundingClientRect().right > edge + 0.5);
          return { sideways: Math.max(0, node.scrollWidth - node.clientWidth), buttons: buttons.map((each) => each.getAttribute("aria-label") ?? each.textContent) };
        });

      /** A line kept on one line, more of it than there's room for: cut short, not wrapped. */
      const cut = (line: Locator) =>
        line.evaluate((node) => {
          const words = document.createRange();
          words.selectNodeContents(node);
          // By their tops: the browser gives a cut line as two boxes, side by side.
          const tops = new Set([...words.getClientRects()].map((box) => Math.round(box.top)));
          return { lines: tops.size, ends: getComputedStyle(node).textOverflow, more: node.scrollWidth > node.clientWidth };
        });
      const SHORT = { lines: 1, ends: "ellipsis", more: true };

      const list = page.getByRole("list", { name: "The Spotlight, in order" });
      await expect(list.getByText("[Track title]")).toBeVisible();
      for (const line of await list.locator(".mf-featured-line").all()) expect.soft(await cut(line), `a row's line ${at}`).toEqual(SHORT);
      expect.soft(await past(page.locator(".mf-featured-panel")), `the player's list ${at}`).toEqual({ sideways: 0, buttons: [] });
      expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `the page ${at}`).toBeLessThanOrEqual(0);

      await page.getByRole("button", { name: "Add track" }).click();
      const picker = page.getByRole("dialog", { name: "Add track" });
      await expect(picker.getByText("Not on the site yet", { exact: false })).toBeVisible();
      expect.soft(await past(picker), `Add track ${at}`).toEqual({ sideways: 0, buttons: [] });
      for (const line of await picker.locator(".mf-featured-line").all()) expect.soft(await cut(line), `a choice's line ${at}`).toEqual(SHORT);
      await picker.getByRole("button", { name: "Done" }).click();
    }
  });
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`A video player's pictures sit as VM Website's board draws them: 8px corners, the mark 78 by 44 (${name})`, async ({ page }) => {
    const admin = await makeUser(page.request, "players-pictures", { totp: true, roles: ["member", "admin"] });
    await videoStandIns(page);
    await signInTo(page, admin, "/admin/featured");

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/admin/featured");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const list = page.getByRole("list", { name: "The Videos, in order" });
      await expect(list.getByText("[Track with a cover]")).toBeVisible();
      const fill = await computed(page, "background-color", FILL[name as keyof typeof THEMES]);

      // F5: YouTube's mark 78 by 44 with its border inside, so a video row is the board's 69 at 1440.
      // F6: the mark's corners 8px, and its fill the board's night (the well where there's no night).
      const mark = list.getByRole("img", { name: "YouTube" });
      expect.soft(await pictureOf(mark), `the mark ${at}`).toEqual({ width: 78, height: 44, corners: "8px" });
      expect.soft(await mark.evaluate((node) => getComputedStyle(node).backgroundColor), `the mark's fill ${at}`).toBe(fill);
      if (size.width === 1440) {
        const row = list.getByRole("listitem").filter({ hasText: VIDEO_TITLE });
        expect.soft((await boxOf(row, "the video's row")).height, `the video's row ${at}`).toBeCloseTo(69, 0);
      }

      // F6: a poster, a video with none, and a cover, each at 8px; the one with no poster filled as the mark.
      const pictures = list.locator(".mf-featured-cover");
      expect.soft(await pictureOf(pictures.nth(0)), `the poster ${at}`).toEqual({ width: 78, height: 44, corners: "8px" });
      expect.soft(await pictureOf(pictures.nth(1)), `no poster ${at}`).toEqual({ width: 78, height: 44, corners: "8px" });
      expect.soft(await pictures.nth(1).evaluate((node) => getComputedStyle(node).backgroundColor), `no poster's fill ${at}`).toBe(fill);
      expect.soft(await pictureOf(pictures.nth(2)), `the cover ${at}`).toEqual({ width: 44, height: 44, corners: "8px" });
    }
  });
}
