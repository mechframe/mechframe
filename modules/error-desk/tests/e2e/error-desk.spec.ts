// error-desk in a browser (`dev plans/contracts/error-desk.md` §9): a page of the built app
// that really breaks for a visitor is on staff's list, at its line in the source, and is worked
// through by keyboard; then the page at its worst, its answers given by the test, as a computer
// and a phone draw it. Nothing serious for axe, nothing wider than the screen, in both themes.
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { FaultOpened, FaultView } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const WHEN = "2029-12-27T08:40:00+00:00";
const LONG = "averylongnamewithnobreakinitanywhereatallsoithastobebrokensomewherebythepageitself";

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

test("a page that breaks for a visitor is on the list, at its line in the source", async ({ page, browser, request }) => {
  const visitor = await (await browser.newContext()).newPage();
  // What an extension of the visitor's own runs into isn't the site's.
  await visitor.goto("/blog");
  await expect(visitor.getByRole("heading", { level: 1, name: "Blog" })).toBeVisible();
  await visitor.evaluate(() => {
    setTimeout(() => {
      throw new RangeError("Not the site's.");
    });
  });
  // The blog's categories come back with nothing where one should be.
  await visitor.route("**/api/blog/categories", (route) => route.fulfill({ json: { items: [null] } }));
  const heard = visitor.waitForResponse((each) => each.url().endsWith("/api/kernel/page-errors") && (each.request().postData() ?? "").includes('"saw":"page"'));
  await visitor.goto("/blog");
  await expect(visitor.getByRole("heading", { level: 1, name: "Something went wrong" })).toBeVisible();
  expect((await heard).status()).toBe(204);
  await visitor.context().close();

  const admin = await makeUser(request, "desk-admin", { roles: ["member", "admin"], totp: true });
  await signInTo(page, admin, "/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Page errors", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Page errors" })).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: "In the module Blog" });
  await expect(row).toContainText("TypeError: Cannot read properties of null (reading 'posts')");
  await expect(row).toContainText(/Blog\.tsx, line \d+/);
  await expect(row).toContainText("The whole page failed");
  await expect(row).toContainText("/blog");
  await expect(row).toContainText(/Chrome \d+ on/);
  await expect(page.getByText("Not the site's.")).toHaveCount(0);

  await row.getByRole("button", { name: /^Open it/ }).press("Enter");
  const dialog = page.getByRole("dialog", { name: "An error in a visitor's browser" });
  await expect(dialog.getByText(/^modules\/blog\/web\/pages\/Blog\.tsx:\d+:\d+$/).first()).toBeVisible();
  await expect(dialog.locator(".mf-error-desk-line")).toContainText("each.posts > 0");
  await dialog.getByText("What led there").press("Enter");
  await expect(dialog.getByRole("listitem").filter({ hasText: "node_modules/react-dom" }).first()).toBeVisible();
  expect(await axe(page)).toEqual([]);
  await dialog.getByRole("button", { name: "Mark fixed" }).press("Enter");
  await expect(dialog).toBeHidden();
  await expect(row).toHaveCount(0);
  const open = page.getByRole("group", { name: "Show" }).getByRole("button", { name: /^Open/ });
  await expect(open).toBeFocused();

  // Open again, as the next run of this finds it.
  await page.getByRole("button", { name: /^Fixed/ }).press("Enter");
  await row.getByRole("button", { name: /^Open again/ }).press("Enter");
  await expect(page.getByText("It's open again.")).toBeVisible();
  await expect(row).toHaveCount(0);
});

test("a source map is never served", async ({ request }) => {
  const html = await (await request.get("/")).text();
  const script = /\/assets\/[\w.-]+\.js/.exec(html)?.[0] ?? "";
  expect((await request.get(script)).status()).toBe(200);
  expect((await request.get(`${script}.map`)).status()).toBe(404);
  expect(await (await request.get(script)).text()).not.toContain("sourceMappingURL");
});

const one = (id: number, more: Partial<FaultView> = {}): FaultView => ({
  id: String(id),
  state: "open",
  saw: "nothing",
  name: "TypeError",
  message: `Cannot read properties of undefined (reading 'field${String(id)}')`,
  part: "",
  file: "src/modules/shop/Cart.tsx",
  line: 88,
  column: 14,
  mapped: true,
  page: "/cart",
  more_pages: 0,
  browser: "Chrome 141 on Android",
  more_browsers: 0,
  times: 1,
  first_at: WHEN,
  last_at: WHEN,
  back_at: null,
  ...more,
});
const ERRORS: FaultView[] = [
  one(1, { saw: "page", name: LONG.slice(0, 60), message: `${LONG} `.repeat(3).trim(), file: `src/modules/${LONG}/${LONG}.tsx`, page: `/${LONG}`, more_pages: 1204, more_browsers: 19, times: 1204, back_at: WHEN }),
  one(2, { saw: "part" }),
  one(3, { file: `assets/${LONG}.js`, mapped: false, page: "" }),
  one(4, { file: "", line: null, column: null, mapped: false, page: "*" }),
];
const OPENED: FaultOpened = {
  ...(ERRORS[0] as FaultView),
  code: `${LONG}(${LONG});`,
  frames: [
    { file: `src/modules/${LONG}.tsx`, line: 88, column: 14, own: true },
    { file: `node_modules/${LONG}.js`, line: 1, column: 2, own: false },
  ],
  pages: [
    { which: `/${LONG}`, times: 1204 },
    { which: "", times: 1 },
  ],
  browsers: [{ which: "Samsung Internet 29 on Android", times: 1204 }],
  build: "index-CsO2uJtx.js",
  text: "One error.",
};

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the page and one error fit and read well in ${name}`, async ({ page, request }) => {
    const admin = await makeUser(request, "desk-look", { roles: ["member", "admin"], totp: true });
    await page.route("**/api/error-desk/admin/errors?*", (route) => route.fulfill({ json: { items: ERRORS, next_cursor: "more", counts: { open: 4, fixed: 0, ignored: 1204 } } }));
    await page.route("**/api/error-desk/admin/errors/1", (route) => route.fulfill({ json: OPENED }));
    await signInTo(page, admin, "/admin/errors");
    await expect(page.getByRole("button", { name: "Show more" })).toBeVisible();
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      expect(await axe(page)).toEqual([]);
      await fits(page);
      await page.getByRole("button", { name: /^Open it/ }).first().click();
      const dialog = page.getByRole("dialog");
      await dialog.getByText("What led there").click();
      await expect(dialog.getByRole("heading", { name: "Browsers" })).toBeVisible();
      expect(await axe(page)).toEqual([]);
      await fits(page);
      await dialog.getByRole("button", { name: "Close" }).click();
    }
  });
}
