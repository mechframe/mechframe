// Links in a browser (`dev plans/contracts/link-check.md` §6): staff open them from the
// sidebar, find a post's link to a page that isn't there, see where it is by keyboard, and
// see it gone once the post is put right; then every kind of trouble and the page at its
// worst, its answers given by the test, as a computer and a phone draw them. Nothing serious
// for axe, nothing wider than the screen, in both themes. The rest of the internet is
// `harness/fake_outside.py`'s, so nothing leaves the machine.
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { LinkOpened, LinkView, Summary, Why } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const WHEN = "2029-12-27T08:40:00+00:00";
const LONG = "a-very-long-address-with-no-break-in-it-anywhere-at-all-so-it-has-to-be-broken-somewhere-by-the-page";
const PLAYER = "https://www.youtube.com/watch?v=abcdefghijk";
const link = (id: number, why: Why | null, more: Partial<LinkView> = {}): LinkView => ({
  id: String(id),
  address: `https://flour-${String(id)}.example/`,
  inside: false,
  state: why === null ? "good" : "broken",
  why,
  status: null,
  since: why === null ? null : WHEN,
  asked_at: WHEN,
  fine: false,
  pages: 1,
  on: "Slow bread, and why it's worth the wait",
  kind: "link",
  says: "the mill we buy from",
  ...more,
});
const LINKS: LinkView[] = [
  link(1, "no_page", { address: `/shop/${LONG}`, inside: true, pages: 41 }),
  link(2, "breaks", { address: "/art/loaves", inside: true }),
  link(3, "not_picture", { kind: "picture", says: "" }),
  link(4, "gone", { address: `https://mill.example/${LONG}?from=${LONG}` }),
  link(5, "unplayable", { address: PLAYER }),
  link(6, "kept", { address: PLAYER.replace("abc", "xyz") }),
  ...(["loops", "no_site", "certificate", "private", "down"] as const).map((why, n) => link(10 + n, why)),
  ...(["turned_away", "their_trouble", "unclear"] as const).map((why, n) => link(20 + n, why, { state: "unsure" })),
  link(30, "gone", { fine: true }),
  link(31, null),
];
/** The ones whose dialogs differ by more than their words: `tests/web/` has every word. */
const OPENED = new Set(["1", "4", "5", "20", "30", "31"]);
const SUMMARY: Summary = {
  pages: 5000,
  links: 12_214,
  broken: 11,
  unsure: 3,
  fine: 1,
  waiting: 0,
  looked: { at: WHEN, running: false, failed: "not_served", pages_over: 12, links_over: 1 },
};

const opened = (one: LinkView): LinkOpened => ({
  ...one,
  uses: [
    { path: "/blog/slow-bread", title: one.on, owner_name: "Blog", kind: one.kind, says: one.says, editor: "/admin/blog/1" },
    { path: `/shop/${LONG}`, title: LONG, owner_name: "Shop", kind: "share", says: "", editor: null },
  ],
});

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

test("staff find a link that goes nowhere, and it's gone once the post is put right", async ({ page, request }) => {
  const editor = await makeUser(request, "links-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/admin");
  const mark = `mill-${String(Date.now())}`;
  const posts = "/api/blog/admin/posts";
  const made = await page.evaluate(
    async ([where, slug]) => {
      const send = (path: string, body: unknown) =>
        fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).then((answer) => answer.json());
      const post = (await send(where, { title: "Slow bread", slug, body: `We buy from [the mill](/blog/${slug}-gone).` })) as { id: string };
      return (await send(`${where}/${post.id}/publish`, {})) as { id: string; version: number };
    },
    [posts, mark] as const,
  );

  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Links", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Links" })).toBeVisible();
  // Another test's change to the site asks for a check too, and until the jobs run the button says
  // "Checking…": so they run until it can be pressed, and the site has taken it.
  await expect(async () => {
    expect((await request.post("/api/_test/jobs/run")).status()).toBe(204);
    await page.getByRole("button", { name: /^Check (the links|now)$/ }).click({ timeout: 4_000 });
  }).toPass({ timeout: 20_000 });
  await expect(page.getByRole("button", { name: "Checking…" })).toBeVisible();
  const ran = await request.post("/api/_test/jobs/run");
  expect(ran.status(), await ran.text()).toBe(204);

  const box = page.getByRole("searchbox", { name: "Search by address" });
  await box.fill(mark);
  await box.press("Enter");
  const row = page.getByRole("table", { name: /^The site's links/ }).getByRole("row").filter({ hasText: `/blog/${mark}-gone` });
  await expect(row).toHaveCount(1, { timeout: 20_000 });
  await expect(row.getByText("Nothing there")).toBeVisible();
  const see = row.getByRole("button", { name: /^See where it is/ });
  await see.press("Enter");
  const dialog = page.getByRole("dialog", { name: `/blog/${mark}-gone` });
  await expect(dialog.getByText("A link: “the mill”")).toBeVisible();
  await expect(dialog.getByRole("link", { name: "Edit the page: Slow bread" })).toHaveAttribute("href", `/admin/blog/${made.id}`);
  // Escape closes it, and the focus goes back to the row it was opened from.
  await page.keyboard.press("Escape");
  await expect(see).toBeFocused();

  const fixed = await page.evaluate(
    async ([where, version]) =>
      (await fetch(where, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify({ version, body: "We mill our own." }) })).status,
    [`${posts}/${made.id}`, made.version] as const,
  );
  expect(fixed).toBe(200);
  await see.press("Enter");
  await dialog.getByRole("button", { name: "Check again" }).click();
  await expect(page.getByText("It's off every page now, so it's off the list.")).toBeVisible();
  await expect(dialog).toBeHidden();
  await expect(row).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 2, name: "The links", exact: true })).toBeFocused();
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`every kind of trouble, and the page at its worst (${name})`, async ({ page, request }) => {
    const editor = await makeUser(request, "links-editor", { roles: ["member", "editor"], totp: true });
    await page.route("**/api/link-check/admin/summary", (route) => route.fulfill({ json: SUMMARY }));
    await page.route(/\/api\/link-check\/admin\/links(\?.*)?$/, (route) => route.fulfill({ json: { items: LINKS, next_cursor: null } }));
    await page.route(/\/api\/link-check\/admin\/links\/\d+$/, (route) => {
      const one = LINKS.find((each) => each.id === new URL(route.request().url()).pathname.split("/").at(-1));
      return one ? route.fulfill({ json: opened(one) }) : route.abort();
    });
    await signInTo(page, editor, "/admin/links");
    const main = page.getByRole("main");
    await expect(main.getByText("11 links go nowhere.")).toBeVisible();
    await expect(main.getByText("The site's jobs can't read its pages")).toBeVisible();
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page);
      expect(await axe(page), `the page at ${String(size.width)}`).toEqual([]);
    }
    for (const each of LINKS.filter(({ id }) => OPENED.has(id))) {
      await main.getByRole("button", { name: `See where it is: ${each.address}`, exact: true }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByRole("listitem")).toHaveCount(2);
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await axe(page), `${each.address} at ${String(size.width)}`).toEqual([]);
      }
      await dialog.getByRole("button", { name: "Done" }).click();
    }
  });
}
