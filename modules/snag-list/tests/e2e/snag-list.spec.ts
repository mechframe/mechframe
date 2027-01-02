// The snag list in a browser (`dev plans/contracts/snag-list.md` §6): an editor points at a
// link, a playing video from another site and a heading, by mouse, keys and a finger, and none
// of them hears it; each is found again after a reload, opened from the admin and seen to be
// good; a visitor and a member get none of it. Then, the answers given by the test, as a computer
// and a phone draw them: the words that are to be read whole, the theme named where a site has
// two, and the tool and the admin page at their worst: nothing serious for axe, nothing wider
// than the screen, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, closeNotes, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { SnagView } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;
const FILM = "https://www.youtube.com/watch?v=aBcDeFgHiJk";

/** A post with a link and a film in it, live. */
async function makePost(page: Page, mark: string): Promise<string> {
  const slug = `snags-${mark}`;
  await page.evaluate(
    async ([address, film]) => {
      const post = (path: string, body: unknown) =>
        fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).then((answer) => answer.json());
      const body = `Read [about the tour](/contact) first.\n\n[The spring tour](${film})\n`;
      const made = (await post("/api/blog/admin/posts", { title: "On tour", slug: address, body })) as { id: string };
      await post(`/api/blog/admin/posts/${made.id}/publish`, {});
    },
    [slug, FILM] as const,
  );
  return `/blog/${slug}`;
}

const tool = (page: Page) => page.getByRole("complementary", { name: "Snag list" });
const flag = (page: Page) => page.getByRole("button", { name: /^Snag list: / });
const save = async (page: Page, words: string) => {
  const box = tool(page).getByRole("textbox", { name: "What's wrong?" });
  await expect(box).toBeFocused();
  await box.fill(words);
  await tool(page).getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("It's on the list.").last()).toBeVisible();
  await expect(tool(page).getByRole("button", { name: "Point at it" })).toBeFocused();
  await closeNotes(page);
};

test("what's pressed is picked and never pressed, found again, and seen to be good", async ({ page, browser, request, baseURL }) => {
  let played = 0;
  const film = '<body style="margin:0"><button style="position:fixed;inset:0;width:100%" onclick="fetch(\'https://www.youtube-nocookie.com/pressed\')">Film</button></body>';
  await page.context().route("https://www.youtube-nocookie.com/**", (route) => {
    if (route.request().url().endsWith("/pressed")) played += 1;
    return route.fulfill({ contentType: "text/html", body: film });
  });
  const editor = await makeUser(request, "snag-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/account");
  const address = await makePost(page, randomBytes(4).toString("hex"));
  await page.goto(address);
  await page.getByRole("button", { name: "Play: The spring tour" }).click();
  const player = page.getByTitle("YouTube player: The spring tour");
  await expect(player.contentFrame().getByRole("button", { name: "Film" })).toBeVisible();

  // By mouse: a link, then the film while it's on.
  await flag(page).click();
  await tool(page).getByRole("button", { name: "Point at it" }).click();
  const middle = async (of: ReturnType<Page["getByRole"]>) => {
    const box = await of.boundingBox();
    if (!box) throw new Error("It isn't drawn.");
    return [box.x + box.width / 2, box.y + box.height / 2] as const;
  };
  const link = page.getByRole("link", { name: "about the tour" });
  await page.mouse.move(...(await middle(link)));
  await expect(tool(page).getByText("Link “about the tour”").first()).toBeVisible();
  await page.mouse.click(...(await middle(link)));
  await save(page, "It goes to the wrong page.");
  await tool(page).getByRole("button", { name: "Point at it" }).click();
  await player.scrollIntoViewIfNeeded();
  await page.mouse.click(...(await middle(player)));
  await expect(tool(page).getByText("Player “YouTube player: The spring tour”")).toBeVisible();
  await save(page, "It's the old cut.");

  // By keys: the first thing, then on to the heading. Tab stays off the page's own links.
  await page.keyboard.press("Enter");
  const glass = page.getByRole("application", { name: "Point at what's wrong" });
  await expect(glass).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(tool(page).getByRole("button", { name: "Move this up" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(glass).toBeFocused();
  await page.keyboard.press("Home");
  const over = tool(page).getByRole("status");
  for (let presses = 0; presses < 60 && !(await over.textContent())?.includes("Heading “On tour”"); presses += 1) await page.keyboard.press("ArrowDown");
  await expect(over).toHaveText("Heading “On tour”");
  await page.keyboard.press("Enter");
  await save(page, "It wants a date.");
  expect(new URL(page.url()).pathname).toBe(address);
  expect(played).toBe(0);

  // After a reload each is where it was.
  await page.reload();
  await expect(flag(page)).toHaveAccessibleName("Snag list: 3 things open on this page");
  await flag(page).click();
  const items = tool(page).getByRole("list", { name: "On this page" }).getByRole("listitem");
  await expect(items).toHaveCount(3);
  await expect(tool(page).getByText(/isn't here now/)).toHaveCount(0);
  const pin = page.locator(".mf-snag-pin").filter({ hasText: "1" });
  await expect(pin).toBeVisible();
  const [x, y] = await middle(link);
  const [pinX, pinY] = await middle(pin);
  expect(Math.abs(pinX - x) + Math.abs(pinY - y)).toBeLessThan(4);

  // From the admin: opened where it is, marked fixed there, and seen to be good.
  await page.goto("/admin/snags");
  const opened = page.waitForEvent("popup");
  await page.getByRole("link", { name: "See it there: It goes to the wrong page." }).first().click();
  const there = await opened;
  await expect(tool(there).getByRole("button", { name: "1 It goes to the wrong page." })).toHaveAttribute("aria-current", "true");
  await tool(there).getByRole("button", { name: "Mark fixed: It goes to the wrong page." }).click();
  await tool(there).getByRole("button", { name: "It's good: It goes to the wrong page." }).click();
  await expect(tool(there).getByRole("listitem")).toHaveCount(2);
  await there.close();

  // Taken off in the admin, the focus lands on the list it was in, and a dialog only looked at gives it back.
  const row = page.getByRole("button", { name: "Change it: It wants a date." });
  await row.click();
  await page.getByRole("button", { name: "Take it off the list" }).click();
  await page.getByRole("button", { name: "Keep it" }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(row).toBeFocused();
  await row.click();
  await page.getByRole("button", { name: "Take it off the list" }).click();
  await page.getByRole("button", { name: "Take it off", exact: true }).click();
  await expect(row).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^To fix/ })).toBeFocused();

  // Nobody else has any of it.
  const visitor = await (await browser.newContext({ baseURL: baseURL ?? "" })).newPage();
  const asked: string[] = [];
  visitor.on("request", (each) => asked.push(each.url()));
  await visitor.goto(address);
  await expect(visitor.getByRole("heading", { level: 1, name: "On tour" })).toBeVisible();
  await visitor.waitForLoadState("networkidle");
  expect(asked.filter((url) => /SnagTool|snag-list/.test(url))).toEqual([]);
  await expect(tool(visitor)).toHaveCount(0);
  await visitor.context().close();
});

test("a finger picks as it scrolls the page, and the flag can be put away", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ viewport: WIDTHS[1], hasTouch: true, isMobile: true, baseURL: baseURL ?? "" });
  const page = await context.newPage();
  const editor = await makeUser(context.request, "snag-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/account");
  const address = await makePost(page, randomBytes(4).toString("hex"));
  await page.goto(address);
  await flag(page).tap();
  await tool(page).getByRole("button", { name: "Point at it" }).tap();
  // A drag over the glass scrolls the page under it, and picks nothing.
  const finger = await context.newCDPSession(page);
  await finger.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: 195, y: 500 }] });
  for (let y = 490; y >= 300; y -= 10) await finger.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: 195, y }] });
  await finger.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(100);
  await expect(page.getByRole("application", { name: "Point at what's wrong" })).toBeVisible();
  // It can go on moving once the finger's up, and a tap meanwhile misses the link.
  let before = -1;
  await expect
    .poll(async () => {
      const [was, now] = [before, await page.evaluate(() => window.scrollY)];
      before = now;
      return now === was;
    }, { intervals: [100] })
    .toBe(true);
  const link = page.getByRole("link", { name: "about the tour" });
  await link.scrollIntoViewIfNeeded();
  const box = await link.boundingBox();
  if (!box) throw new Error("The link isn't drawn.");
  await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
  await expect(tool(page).getByText("Link “about the tour”")).toBeVisible();
  // The panel is over the half the link isn't in.
  const panel = await page.getByRole("dialog", { name: "What's wrong here?" }).boundingBox();
  if (!panel) throw new Error("The panel isn't drawn.");
  expect(panel.y >= box.y + box.height || panel.y + panel.height <= box.y).toBe(true);
  await save(page, "Hard to press.");
  expect(new URL(page.url()).pathname).toBe(address);

  await tool(page).getByRole("button", { name: "Hide the flag" }).tap();
  await expect(flag(page)).toHaveCount(0);
  await page.goto("/admin/snags");
  await page.getByRole("button", { name: "Show it again" }).tap();
  await page.goto(address);
  await expect(flag(page)).toHaveAccessibleName("Snag list: 1 thing open on this page");
  await context.close();
});

const WHEN = "2029-12-27T08:40:00+00:00";
const LONG = "averylongwordwithnobreakinitanywhereatallsoithastobebrokensomewherebythepage";
const snag = (id: number, more: Partial<SnagView> = {}): SnagView => ({
  id: `00000000-0000-4000-8000-00000000000${String(id)}`,
  state: "fix",
  words: "The line is too close to the picture.",
  path: "/contact",
  query: "",
  title: "Contact",
  selector: "#main h1",
  thing: "heading",
  says: "Contact",
  at_x: 0.5,
  at_y: 0.5,
  width: 390,
  height: 844,
  theme: "machined-light",
  device: "Safari on iPhone",
  by: "Ana",
  made_at: WHEN,
  moved_at: WHEN,
  version: 1,
  ...more,
});
const SNAGS: SnagView[] = [
  snag(1),
  snag(2, { state: "check", selector: "#main form", thing: "part", says: `${LONG} ${LONG}`, words: `${LONG}\n${LONG}` }),
  snag(3, { selector: "#gone", path: `/${LONG}`, query: `?${LONG}`, title: LONG, by: LONG, device: "Samsung Internet on Android", width: 5120, height: 2880 }),
  snag(4, { selector: null, thing: "page", says: "", at_x: null, at_y: null, words: Array.from({ length: 20 }, () => "It moves as it loads.").join(" ") }),
];
const COUNTS = { fix: 1000, check: 1204, done: 12_214 };

/** The page is no wider than the screen, nor what's open over it than its own box, whatever they hold. */
async function fits(page: Page): Promise<void> {
  const boxes = "dialog[open], .mf-snag-panel, .mf-snag-bar";
  const over = () => page.evaluate((each) => [document.documentElement, ...document.querySelectorAll(each)].map((box) => box.scrollWidth - box.clientWidth), boxes);
  const none = Array.from({ length: 1 + (await page.locator(boxes).count()) }, () => 0);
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

/** The theme's words in the list's rows, read on the site at `address`. */
async function themesNamed(page: Page, address: string): Promise<number> {
  const editor = await makeUser(page.request, "snag-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, address);
  await expect(page.getByRole("main").getByText("390 by 844, Safari on iPhone").first()).toBeVisible();
  return page.getByRole("main").getByText("Machined light").count();
}

test("what's to be read is read whole: the bar's words, and a page's address", async ({ page, request }) => {
  const editor = await makeUser(request, "snag-editor", { roles: ["member", "editor"], totp: true });
  await page.route(/\/api\/snag-list\/admin\/here\?/, (route) => route.fulfill({ json: { items: [] } }));
  await signInTo(page, editor, "/contact");
  await flag(page).click();
  await tool(page).getByRole("button", { name: "Point at it" }).click();
  const hint = tool(page).getByText("Links and buttons do nothing while you point.");
  for (const width of [1440, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(hint).toBeVisible();
    expect(await hint.evaluate((words) => words.scrollWidth - words.clientWidth), `cut off at ${String(width)}`).toBe(0);
  }

  // The words beside them long, as they squeeze the addresses most.
  const words = "The prices sit too close to the pictures, and on the last row they run into the line under it.";
  const long = { words, says: "Spring tour T-shirt in black, size medium, from the 2026 collection", device: "Chrome on Windows" };
  let items: SnagView[] = [];
  await page.route(/\/api\/snag-list\/admin\/snags(\?.*)?$/, (route) => route.fulfill({ json: { items, next_cursor: null, counts: COUNTS } }));
  // Too long for one line on a phone, an address goes on at its next part.
  for (const [path, piece] of [
    ["/marketplace", "/marketplace"],
    ["/collective/margaret-example", "margaret"],
  ] as const) {
    items = [snag(1, { ...long, path, title: "" }), snag(2, { ...long, path: "/", title: "" })];
    await page.goto("/admin/snags");
    const cell = page.getByRole("cell", { name: path });
    await expect(cell).toBeVisible();
    for (const width of [1440, 1024, 768, 390]) {
      await page.setViewportSize({ width, height: 900 });
      const lines = await cell.evaluate((each, looked) => {
        const walk = document.createTreeWalker(each, NodeFilter.SHOW_TEXT, (node) => (node.nodeValue?.includes(looked) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP));
        const node = walk.nextNode() as Text;
        const drawn = document.createRange();
        drawn.setStart(node, node.data.indexOf(looked));
        drawn.setEnd(node, node.data.indexOf(looked) + looked.length);
        return drawn.getClientRects().length; // one for each line it's on
      }, piece);
      expect(lines, `${piece} at ${String(width)}`).toBe(1);
    }
  }
});

test("a row names its theme on a site that offers two, and not on a site with one", async ({ page, browser, baseURL }) => {
  const site = new URL(baseURL ?? "");
  site.port = String(Number(site.port) + 1); // the one that offers light and dark (playwright.config.ts)
  const two = await (await browser.newContext({ baseURL: site.origin })).newPage();
  for (const each of [page, two]) {
    await each.route(/\/api\/snag-list\/admin\/snags(\?.*)?$/, (route) => route.fulfill({ json: { items: [snag(1), snag(2)], next_cursor: null, counts: COUNTS } }));
  }
  expect(await themesNamed(page, "/admin/snags")).toBe(0);
  expect(await themesNamed(two, "/admin/snags")).toBe(2);
  await two.context().close();
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the tool and the admin page at their worst (${name})`, async ({ page, request }) => {
    test.slow();
    const editor = await makeUser(request, "snag-editor", { roles: ["member", "editor"], totp: true });
    await page.route(/\/api\/snag-list\/admin\/here\?/, (route) => route.fulfill({ json: { items: SNAGS } }));
    await page.route(/\/api\/snag-list\/admin\/snags(\?.*)?$/, (route) =>
      route.request().method() === "POST"
        ? route.fulfill({
            status: 409,
            contentType: "application/problem+json",
            json: { type: "", title: "Refused", status: 409, detail: "The list is full. Work through some of it first.", code: "snag-list.full" },
          })
        : route.fulfill({ json: { items: SNAGS, next_cursor: "more", counts: COUNTS } }),
    );
    await page.route("**/api/snag-list/admin/text", (route) => route.fulfill({ json: { text: `1. /${LONG}\n`.repeat(200), count: 200, total: 1000 } }));
    const check = async (what: string) => {
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await axe(page), `${what} at ${String(size.width)}`).toEqual([]);
      }
    };
    await signInTo(page, editor, "/contact");
    await expect(flag(page)).toHaveAccessibleName("Snag list: 4 things open on this page");
    await theme(page, name, canvas);
    await check("the flag");
    await flag(page).click();
    await expect(tool(page).getByRole("listitem")).toHaveCount(4);
    await expect(page.locator(".mf-snag-pin")).toHaveCount(2);
    await expect(tool(page).getByText("The spot isn't here now.")).toHaveCount(1);
    await check("the panel");
    await tool(page).getByRole("button", { name: /^2/ }).click();
    await expect(page.locator(".mf-snag-outline")).toBeVisible();
    await check("one shown");
    await tool(page).getByRole("button", { name: "Point at it" }).click();
    await page.keyboard.press("End");
    await check("pointing");
    await page.keyboard.press("Enter");
    await tool(page).getByRole("textbox", { name: "What's wrong?" }).fill(LONG);
    await tool(page).getByRole("button", { name: "Save", exact: true }).click();
    await expect(tool(page).getByText("The list is full. Work through some of it first.")).toBeVisible();
    await check("one refused");

    await page.goto("/admin/snags");
    const main = page.getByRole("main");
    await expect(main.getByRole("button", { name: "Done 12,214" })).toBeVisible();
    await theme(page, name, canvas);
    await check("the page");
    await main.getByRole("button", { name: `Change it: ${LONG} ${LONG}` }).click();
    await check("one opened");
    await page.getByRole("dialog").getByRole("button", { name: "Take it off the list" }).click();
    await check("one taken off");
    await page.keyboard.press("Escape");
    await main.getByRole("button", { name: "Copy as text" }).click();
    await expect(page.getByRole("dialog").getByRole("textbox", { name: "The first 200 of 1,000 things" })).toBeVisible();
    await check("the text");
  });
}
