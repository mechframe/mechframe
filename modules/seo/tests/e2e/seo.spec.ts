// SEO in a browser (`dev plans/contracts/seo.md` §6): staff open it from the sidebar, look at
// the site as it really is, make a page's picture and see it in that page's own head; then
// every fault a page may have and the whole page's states, its answers given by the test, as
// a computer and a phone draw them. Nothing serious for axe, nothing wider than the screen, in
// both themes. What's found, and when, is the module's own tests' (`modules/seo/tests/`).
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { PageView, Site } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

// What the API says it drew in, not a colour of the page.
// eslint-disable-next-line no-restricted-syntax
const COLOURS = { ground: "#f3f3f1", ink: "#2c2b28", accent: "#c93a0c" };
const READY: PageView = {
  path: "/blog/slow-bread",
  url: "https://studio.example/blog/slow-bread",
  owner: "blog",
  owner_name: "Blog",
  kind: "page",
  status: 200,
  moved_to: null,
  title: "Slow bread, and why it's worth the wait · Example Studio",
  description: "Two days, four ingredients and almost no work: the loaf we bake every week.",
  image: null,
  image_from: null,
  words: 812,
  unsaid: 0,
  faults: [],
  same_title_as: [],
  same_description_as: [],
  editor: "/admin/blog/1",
  drawable: true,
  looked_at: "2029-12-30T07:40:00+00:00",
};
const CLOSED: PageView = { ...READY, path: "/blog/gone", url: null, kind: "none", status: 404, title: null, description: null, words: 0, editor: null, faults: ["closed"], drawable: false };
const LONG = "a-very-long-address-with-no-break-in-it-anywhere-at-all-so-it-has-to-be-broken-somewhere-by-the-page";
const ALL: PageView = {
  ...READY,
  path: `/shop/${LONG}`,
  url: `https://studio.example/shop/${LONG}`,
  owner_name: "Shop",
  title: "A title that goes on for a good deal longer than anybody searching would ever read, Example Studio",
  description: "The same words. ".repeat(12).trim(),
  unsaid: 3,
  editor: null,
  faults: ["same_title", "hidden", "heading", "words", "same_description", "picture", "alt", "long_title", "long_description"],
  same_title_as: ["/shop/mug", "/shop/cup", "/shop/bowl"],
  same_description_as: ["/shop/mug"],
};
const BARE: PageView = { ...READY, path: "/about", url: "https://studio.example/about", owner: "site", owner_name: "site", title: null, description: null, editor: null, faults: ["title", "description"], drawable: false };
const PAGES = [CLOSED, ALL, BARE, READY];
const SITE: Site = {
  name: "Example Studio",
  url: "https://studio.example",
  looked: { at: "2029-12-30T07:40:00+00:00", running: false, failed: "not_served", left_out: 12 },
  pages: 42,
  ready: 36,
  faults: { closed: 1, title: 1, description: 1 },
  hidden: true,
  description: null,
  card_image: null,
  logo: null,
  crawlers: false,
  pictures: { on: true, colours: COLOURS, made: 3, waiting: 0, can: true },
};

/** The page is no wider than the screen, whatever its rows hold. */
async function fits(page: Page): Promise<void> {
  const over = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(await over()).toBe(0);
  // And with the letters as far apart as WCAG 1.4.12 lets a reader set them, in the widest
  // face a machine draws them in: GitHub's, which isn't this one's.
  await page.evaluate(() => {
    const wider = new CSSStyleSheet();
    wider.replaceSync("* { font-family: 'DejaVu Sans' !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }");
    document.adoptedStyleSheets = [wider];
  });
  expect(await over(), "with wider letters").toBe(0);
  await page.evaluate(() => {
    document.adoptedStyleSheets = [];
  });
}

test("staff look at the site as it is, and make a page its picture", async ({ page, request }) => {
  const editor = await makeUser(request, "seo-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "SEO" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "SEO" })).toBeVisible();
  // Another test's change to the site asks for a look too, and until the jobs run the button says
  // "Looking…": so they run until it can be pressed.
  await expect(async () => {
    expect((await request.post("/api/_test/jobs/run")).status()).toBe(204);
    await page.getByRole("button", { name: /^Look (at the site|again)$/ }).click({ timeout: 4_000 });
  }).toPass({ timeout: 20_000 });
  await expect(page.getByRole("button", { name: "Looking…" })).toBeVisible();
  const ran = await request.post("/api/_test/jobs/run");
  expect(ran.status(), await ran.text()).toBe(204);

  const box = page.getByRole("searchbox", { name: "Search by title or address" });
  await box.fill("/contact");
  await box.press("Enter");
  const table = page.getByRole("table", { name: /^The site's pages/ });
  const row = table.getByRole("row").filter({ has: page.getByText("/contact", { exact: true }) });
  await expect(row).toHaveCount(1, { timeout: 20_000 });
  await row.getByRole("button", { name: /^See how it looks/ }).press("Enter");
  const dialog = page.getByRole("dialog", { name: /Contact/ });
  await expect(dialog.getByText("On Google, about like this")).toBeVisible();

  await dialog.getByRole("button", { name: "Make a picture" }).click();
  await expect(dialog.getByText("Made here, from its title.")).toBeVisible();
  const made = await dialog.getByRole("img", { name: "The picture it's shared with" }).getAttribute("src");
  expect(made).toMatch(/\/seo\/[0-9a-f]{32}\.png$/);
  const kept = await request.get(made ?? "");
  expect(kept.headers()["content-type"]).toBe("image/png");
  expect(await (await request.get("/contact")).text()).toContain(`<meta property="og:image" content="${made ?? ""}" data-made`);

  await dialog.getByRole("button", { name: "Take the picture off" }).click();
  await expect(dialog.getByText("It's off. Links already shared may show it a while longer.")).toBeVisible();
  expect(await (await request.get("/contact")).text()).not.toContain("data-made");
  // Escape closes it, and the focus goes back to the row it was opened from.
  await page.keyboard.press("Escape");
  await expect(row.getByRole("button", { name: /^See how it looks/ })).toBeFocused();
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`every fault, and the site at its worst (${name})`, async ({ page, request }) => {
    const editor = await makeUser(request, "seo-editor", { roles: ["member", "editor"], totp: true });
    await page.route("**/api/seo/admin/site", (route) => route.fulfill({ json: SITE }));
    await page.route(/\/api\/seo\/admin\/pages(\?.*)?$/, (route) => route.fulfill({ json: { items: PAGES, next_cursor: null } }));
    await signInTo(page, editor, "/admin/seo");
    const main = page.getByRole("main");
    await expect(main.getByText("36 of 42 pages are ready. 6 need a look.")).toBeVisible();
    await expect(main.getByText("The site's jobs can't read its pages")).toBeVisible();
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page);
      expect(await axe(page), `the page at ${String(size.width)}`).toEqual([]);
    }
    for (const each of PAGES) {
      const button = main.getByRole("button", { name: `See how it looks: ${each.title ?? each.path}` });
      await button.click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByRole("listitem")).toHaveCount(each.faults.length);
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await dialog.evaluate((box) => box.scrollWidth - box.clientWidth)).toBe(0);
        expect(await axe(page), `${each.path} at ${String(size.width)}`).toEqual([]);
      }
      await dialog.getByRole("button", { name: "Done" }).click();
    }
  });
}
