// Players measured against VM Website's AdminPlayers board (featured 0.2.0's board
// check: F1, F2 and F4) and the picker's upload rows it draws for 0.2.1 ("Add
// track" and "Uploading track"), in both themes at 1440 and at a phone's 390.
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
    (url) => url.pathname.startsWith("/api/featured/admin/slots") || url.pathname === "/api/discography/admin/singles",
    async (route) => {
      const url = new URL(route.request().url());
      if (url.pathname === "/api/discography/admin/singles") return;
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
      await settings.getByRole("button", { name: "Cancel" }).click();

      // The picker: Upload a track and its words above the search; a file's row on its way.
      await page.getByRole("button", { name: "Add track" }).click();
      const picker = page.getByRole("dialog", { name: "Add track" });
      const upload = picker.getByRole("button", { name: "Upload a track", exact: true });
      const hint = picker.getByText("Each one goes into Music as a single", { exact: false });
      expect.soft(await styleOf(hint), at).toEqual({ size: "14px", line: "normal" });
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
