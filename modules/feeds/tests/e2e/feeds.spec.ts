// Feeds in a browser (`dev plans/contracts/feeds.md` §6): a post goes live and is in the feed
// a page's head names, a link to the feed in a post opens it, and a switch takes the post out;
// then the page at its worst, the answers given by the test, as a computer and a phone draw
// it. Nothing serious for axe, nothing wider than the screen, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { FeedsView } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const LONG = "averylongnamewithnobreakinitanywhereatallsoithastobebrokensomewherebythepage";
const SITE = `https://${LONG.slice(0, 50)}.example`;
const WORST: FeedsView = {
  version: 1,
  url: `${SITE}/feed`,
  kinds: [
    { type: "blog.post", name: "Posts", module: "Blog", on: true, url: `${SITE}/feed/blog`, newest: { title: `${LONG}${LONG}`, url: `${SITE}/blog/a`, at: "2029-12-27T08:40:00+00:00" } },
    { type: "galleries.album", name: LONG, module: LONG, on: true, url: `${SITE}/feed/${LONG}`, newest: null },
    { type: "pages.page", name: "Pages", module: "Pages", on: false, url: `${SITE}/feed/pages`, newest: null },
  ],
  whole: true,
  most: 50,
};

/** The page is no wider than the screen, whatever it holds, nor with wider letters (WCAG 1.4.12). */
async function fits(page: Page): Promise<void> {
  const over = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(await over()).toBe(0);
  // In the widest face a machine draws them in: GitHub's, which isn't this one's.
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

test("a post that goes live reaches a reader, until its kind is taken out", async ({ page, browser, request }) => {
  const mark = randomBytes(4).toString("hex");
  const editor = await makeUser(request, "feeds-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/admin");
  await page.evaluate(
    async ([title, slug]) => {
      const post = (path: string, body: unknown) =>
        fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).then((answer) => answer.json());
      const made = (await post("/api/blog/admin/posts", { title, slug, body: "Follow [our feed](/feed/blog)." })) as { id: string };
      await post(`/api/blog/admin/posts/${made.id}/publish`, {});
    },
    [`Feeds & ${mark}`, `feeds-${mark}`] as const,
  );

  // A reader given a post's address finds the feed in its head.
  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto(`/blog/feeds-${mark}`);
  const named = await visitor.locator('link[rel="alternate"][type="application/rss+xml"]').first().getAttribute("href");
  expect(named).toMatch(/\/feed$/);
  const feed = await request.get(new URL(named ?? "", visitor.url()).pathname);
  expect(feed.headers()["content-type"]).toBe("application/rss+xml; charset=utf-8");
  expect(await feed.text()).toContain(`<title>Feeds &amp; ${mark}</title>`);

  // A link to it in the app: no page of the app's is there, so the browser asks the site.
  const opened = visitor.waitForResponse((answer) => new URL(answer.url()).pathname === "/feed/blog" && answer.request().isNavigationRequest());
  await visitor.getByRole("link", { name: "our feed" }).click();
  expect((await opened).headers()["content-type"]).toContain("application/rss+xml");
  await visitor.context().close();

  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Feeds", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Feeds" })).toBeVisible();
  const posts = page.getByRole("switch", { name: "Posts" });
  await posts.press("Enter");
  await expect(page.getByText("Posts: out of the feeds. What a reader has already, it keeps.")).toBeVisible();
  await expect(posts).not.toBeChecked();
  await expect(posts).toBeFocused();
  expect(await (await request.get("/feed")).text()).not.toContain(mark);
  expect((await request.get("/feed/blog")).status()).toBe(404);
  await posts.press("Enter");
  await expect(page.getByText("Posts: in the feeds from now on.")).toBeVisible();
  expect(await (await request.get("/feed/blog")).text()).toContain(mark);
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the page at its worst (${name})`, async ({ page, request }) => {
    const editor = await makeUser(request, "feeds-editor", { roles: ["member", "editor"], totp: true });
    await page.route("**/api/feeds/admin/feeds", (route) => route.fulfill({ json: WORST }));
    await signInTo(page, editor, "/admin/feeds");
    await expect(page.getByRole("switch", { name: "Posts" })).toBeVisible();
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page);
      expect(await axe(page), `at ${String(size.width)}`).toEqual([]);
    }
  });
}
