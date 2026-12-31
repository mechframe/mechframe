// Old addresses in a browser (`dev plans/contracts/redirects.md` §6): somebody follows an old
// link and finds nothing, staff see it asked for and send it on, and it lands, opened from
// outside and from a link in a post; a list is pasted, read and saved; then the page and its
// dialogs at their worst, the answers given by the test, as a computer and a phone draw them.
// Nothing serious for axe, nothing wider than the screen, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { MissedView, PastedList, RedirectView } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const WHEN = "2029-12-27T08:40:00+00:00";
const LONG = "averylongaddresswithnobreakinitanywhereatallsoithastobebrokensomewherebythepage";
const redirect = (id: number, more: Partial<RedirectView> = {}): RedirectView => ({
  id: String(id),
  old: `/old-${String(id)}`,
  to: "/blog",
  under: false,
  rest: false,
  used: 0,
  used_at: null,
  version: 1,
  trouble: null,
  ...more,
});
const REDIRECTS: RedirectView[] = [
  redirect(1, { used: 12_214, used_at: WHEN }),
  redirect(2, { old: `/${LONG}`, to: `https://other.example/${LONG}?from=${LONG}`, under: true, rest: true, used: 1, used_at: WHEN }),
  redirect(3, { trouble: "nowhere" }),
  redirect(4, { trouble: "not_used", under: true }),
];
const MISSED: MissedView[] = [
  { path: `/${LONG}/${LONG}`, people: 1204, searches: 318, first_at: WHEN, last_at: WHEN },
  { path: "/menu", people: 1, searches: 0, first_at: WHEN, last_at: WHEN },
];
const READ: PastedList = {
  lines: [
    { number: 1, old: LONG, to: "", problem: "Start it with /, or paste the whole address." },
    ...Array.from({ length: 30 }, (_, n) => ({ number: n + 2, old: `/${LONG}-${String(n)}`, to: `/${LONG}`, problem: null })),
  ],
  good: 30,
  saved: 0,
};

/** The page is no wider than the screen, nor an open dialog's words than the dialog, whatever they hold. */
async function fits(page: Page): Promise<void> {
  const over = () => page.evaluate(() => [document.documentElement, ...document.querySelectorAll("dialog[open]")].map((box) => box.scrollWidth - box.clientWidth));
  const dialogs = await page.locator("dialog[open]").count();
  const none = Array.from({ length: 1 + dialogs }, () => 0);
  expect(await over()).toEqual(none);
  // And with the letters as far apart as WCAG 1.4.12 lets a reader set them, in the widest
  // face a machine draws them in: GitHub's, which isn't this one's.
  await page.evaluate(() => {
    const wider = new CSSStyleSheet();
    wider.replaceSync("* { font-family: 'DejaVu Sans' !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }");
    document.adoptedStyleSheets = [wider];
  });
  expect(await over(), "with wider letters").toEqual(none);
  await page.evaluate(() => {
    document.adoptedStyleSheets = [];
  });
}

test("an old link that found nothing lands once staff send it on", async ({ page, browser, request }) => {
  const mark = randomBytes(4).toString("hex");
  const visitor = await (await browser.newContext()).newPage();
  const lost = await visitor.goto(`/Our-Story-${mark}?from=mail`);
  expect(lost?.status()).toBe(404);
  await expect(visitor.getByRole("heading", { level: 1 })).toHaveText(/not found/i);

  const editor = await makeUser(request, "redirects-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Old addresses", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Old addresses" })).toBeVisible();
  const send = page.getByRole("button", { name: `Send it on: /our-story-${mark}` });
  await send.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Add an old address" });
  await expect(dialog.getByRole("textbox", { name: "Old address" })).toHaveValue(`/our-story-${mark}`);
  // What can't be used is said at its field, and the focus goes there.
  const to = dialog.getByRole("textbox", { name: "Where it goes" });
  await to.fill("blog");
  await to.press("Enter");
  await expect(dialog.getByText("Start it with / for a page here, or with https:// for another site.")).toBeVisible();
  await expect(to).toBeFocused();
  await to.fill("/blog");
  await to.press("Enter");
  await expect(page.getByText("It's on. Old links to it land from now on.")).toBeVisible();
  await expect(dialog).toBeHidden();
  await expect(send).toHaveCount(0);

  await visitor.goto(`/Our-Story-${mark}?from=mail`);
  await expect(visitor).toHaveURL(/\/blog\?from=mail$/);

  // A post that still links to it: the app has no page for it, so it asks the site.
  const slug = `old-links-${mark}`;
  await page.evaluate(
    async ([address, old]) => {
      const post = (path: string, body: unknown) =>
        fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).then((answer) => answer.json());
      const made = (await post("/api/blog/admin/posts", { title: "Old links", slug: address, body: `Read [our story](${old}).` })) as { id: string };
      await post(`/api/blog/admin/posts/${made.id}/publish`, {});
    },
    [slug, `/our-story-${mark}`] as const,
  );
  await visitor.goto(`/blog/${slug}`);
  await visitor.getByRole("link", { name: "our story" }).click();
  await expect(visitor).toHaveURL(/\/blog$/);
  await expect(visitor.getByRole("heading", { level: 1 })).not.toHaveText(/not found/i);

  // And taken away again, it's nowhere once more.
  await page.reload();
  const row = page.getByRole("table", { name: /^Old addresses/ }).getByRole("row").filter({ hasText: `/our-story-${mark}` });
  await expect(row.getByText("2 times")).toBeVisible();
  await row.getByRole("button", { name: /^Change it/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Take it away" }).click();
  await page.getByRole("dialog", { name: `Take /our-story-${mark} away?` }).getByRole("button", { name: "Take it away" }).click();
  await expect(page.getByText("It's off the list.")).toBeVisible();
  await expect(row).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Add one" })).toBeFocused();
  await visitor.context().close();
});

test("a pasted list is read first, and saved after", async ({ page, request }) => {
  const mark = randomBytes(4).toString("hex");
  const editor = await makeUser(request, "redirects-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/admin/redirects");
  await page.getByRole("button", { name: "Add a list" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("textbox", { name: "The list" }).fill(`/one-${mark}, /blog\nhttps://old.example/two-${mark}/\t/\nthree, /blog`);
  await dialog.getByRole("button", { name: "Read it" }).click();
  await expect(dialog.getByRole("heading", { name: "Look it over" })).toBeFocused();
  await expect(dialog.getByRole("list", { name: "1 line can't be used" })).toContainText("Line 3: three");
  await dialog.getByRole("button", { name: "Add all 2" }).click();
  await expect(page.getByText("2 old addresses added.")).toBeVisible();
  await expect(dialog.getByRole("textbox", { name: "The lines that weren't added" })).toHaveValue("three, /blog");
  await dialog.getByRole("button", { name: "Done" }).click();
  const box = page.getByRole("searchbox", { name: "Search by either address" });
  await box.fill(mark);
  await box.press("Enter");
  const rows = page.getByRole("table", { name: /^Old addresses/ }).getByRole("button", { name: /^Change it/ });
  await expect(rows).toHaveCount(2);
  const answer = await request.get(`/two-${mark}`, { maxRedirects: 0 });
  expect([answer.status(), answer.headers().location]).toEqual([301, "/"]);
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the page and its dialogs at their worst (${name})`, async ({ page, request }) => {
    const editor = await makeUser(request, "redirects-editor", { roles: ["member", "editor"], totp: true });
    await page.route(/\/api\/redirects\/admin\/redirects(\?.*)?$/, (route) =>
      route.request().method() === "POST"
        ? route.fulfill({
            status: 422,
            contentType: "application/problem+json",
            json: { type: "", title: "Refused", status: 422, detail: "", code: "redirects.not_usable", errors: { old: ["That old address is on the list already."] } },
          })
        : route.fulfill({ json: { items: REDIRECTS, next_cursor: "more" } }),
    );
    await page.route("**/api/redirects/admin/missed", (route) => route.fulfill({ json: { items: MISSED } }));
    await page.route("**/api/redirects/admin/list", (route) => route.fulfill({ json: READ }));
    await signInTo(page, editor, "/admin/redirects");
    const main = page.getByRole("main");
    await expect(main.getByText("Goes nowhere: there's no page there")).toBeVisible();
    await expect(main.getByText("1,204 times by people, 318 times by search engines")).toBeVisible();
    await theme(page, name, canvas);
    const dialog = page.getByRole("dialog");
    const check = async (what: string) => {
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await axe(page), `${what} at ${String(size.width)}`).toEqual([]);
      }
    };
    await check("the page");
    await main.getByRole("button", { name: "Change it: /old-4" }).click();
    await check("one opened");
    await page.keyboard.press("Escape");
    await main.getByRole("button", { name: `Change it: /${LONG}` }).click();
    await check("a long one opened");
    await dialog.getByRole("button", { name: "Take it away" }).click();
    await check("one taken away");
    await page.keyboard.press("Escape");
    await main.getByRole("button", { name: "Add one" }).click();
    await dialog.getByRole("textbox", { name: "Old address" }).fill(`/${LONG}`);
    await dialog.getByRole("switch", { name: "Everything under it too" }).click();
    await dialog.getByRole("button", { name: "Add it" }).click();
    await expect(dialog.getByText("That old address is on the list already.")).toBeVisible();
    await check("one refused");
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await main.getByRole("button", { name: "Add a list" }).click();
    await dialog.getByRole("textbox", { name: "The list" }).fill(`/${LONG}, /${LONG}`);
    await check("a list");
    await dialog.getByRole("button", { name: "Read it" }).click();
    await expect(dialog.getByRole("heading", { name: "Look it over" })).toBeVisible();
    await check("a list read");
  });
}
