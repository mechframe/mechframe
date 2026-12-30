// docs in a browser (`dev plans/contracts/docs.md` §2), on the harness's own guides
// (`harness/guides/`): a reader follows the menu, copies a command, picks a tab,
// searches, and follows an old address. Each screen has nothing serious for axe, and
// no sideways scroll, in both themes, at 1440 and a phone's 390.
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, theme } from "../../../../kernel/tests/e2e/support";

const DESK = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };

/** axe, and nothing wider than the screen, at each width. */
async function cleanAtEachWidth(page: Page): Promise<void> {
  for (const size of [DESK, PHONE]) {
    await page.setViewportSize(size);
    expect(await axe(page), `${String(size.width)}px`).toEqual([]);
    const wider = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(wider, `${String(size.width)}px`).toBeLessThanOrEqual(0);
  }
  await page.setViewportSize(DESK);
}

/** The menu beside the guide; the phone's own waits in "All docs pages". */
const beside = (page: Page) => page.locator(".mf-docs-menu");

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a reader finds their way through the guides (${name})`, async ({ page, context }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    const answer = await page.goto("/docs/install");
    expect(answer?.status()).toBe(200);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Install Kettle" })).toBeVisible();
    await expect(beside(page).getByRole("link", { name: "Install" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("link", { name: "Suggest a change to this page" })).toHaveAttribute(
      "href",
      "https://example.com/kettle/kettle/edit/main/guides/install.md",
    );
    await cleanAtEachWidth(page);

    // The command, as it's written.
    const command = page.locator(".mf-docs-code").filter({ hasText: "pip install" });
    await command.getByRole("button", { name: "Copy" }).click();
    await expect(command.getByRole("button", { name: "Copied" })).toBeVisible();
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('python -m pip install "kettle[usb] @ git+https://example.com/kettle/kettle"');

    await page.getByRole("tab", { name: "Mac or Linux" }).click();
    await expect(page.getByRole("tabpanel", { name: "Mac or Linux" })).toContainText('"port": "/dev/ttyUSB0"');
    await cleanAtEachWidth(page);

    // A place on the page, then the guide after it.
    await page.getByRole("navigation", { name: "On this page" }).getByRole("link", { name: "Ask for a cup" }).click();
    await expect(page).toHaveURL(/\/docs\/install#ask-for-a-cup$/);
    await expect(page.getByRole("heading", { level: 2, name: "3. Ask for a cup" })).toBeInViewport();
    await page.getByRole("link", { name: "Next: Your first cup" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Your first cup" })).toBeInViewport();
    await cleanAtEachWidth(page);

    // Into a folder: its guides join the menu.
    await expect(beside(page).getByRole("link", { name: "Whistle" })).toHaveCount(0);
    await beside(page).getByRole("link", { name: "All the parts" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Parts" })).toBeVisible();
    await cleanAtEachWidth(page);
    await beside(page).getByRole("link", { name: "Whistle" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Whistle" })).toBeVisible();
    await expect(page.getByText("Version 0.1.14")).toBeVisible();
    const drawn = page.getByRole("img", { name: "A bowl of broth, seen from the side" });
    await drawn.scrollIntoViewIfNeeded();
    await expect.poll(() => drawn.evaluate((picture: HTMLImageElement) => picture.naturalWidth)).toBeGreaterThan(0);
    await cleanAtEachWidth(page);
  });

  test(`a reader searches the guides (${name})`, async ({ page }) => {
    // The site's worker does this every five minutes; here it's now.
    expect((await page.request.post("/api/_test/jobs", { data: { name: "docs.sync" } })).ok()).toBe(true);
    expect((await page.request.post("/api/_test/jobs/run")).ok()).toBe(true);

    await page.goto("/docs/install");
    await theme(page, name, canvas);
    const box = page.getByRole("searchbox", { name: "Search the docs" });
    await box.fill("oolong");
    const found = page.locator(".mf-docs-found").getByRole("link");
    await expect(found).toHaveCount(1);
    await expect(found).toContainText("Your first cup");
    await expect(page.getByText("1 guide")).toBeVisible();
    await cleanAtEachWidth(page);
    await found.click();
    await expect(page).toHaveURL(/\/docs\/first-cup$/);
    await expect(box).toHaveValue("");
    await expect(beside(page)).toBeVisible();

    await box.fill("whistle");
    await expect(found.first()).toContainText("Whistle");
    await box.press("Enter");
    await expect(page).toHaveURL(/\/docs\/parts\/whistle$/);
  });
}

test("on a phone the menu waits behind one press, and closes when it's used", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/docs/install");
  const all = page.getByText("All docs pages");
  const link = page.locator(".mf-docs-all").getByRole("link", { name: "Your first cup" });
  await expect(link).toBeHidden();
  await expect(beside(page)).toBeHidden();
  await all.click();
  await expect(link).toBeVisible();
  expect(await axe(page)).toEqual([]);
  await link.click();
  await expect(page.getByRole("heading", { level: 1, name: "Your first cup" })).toBeVisible();
  await expect(link).toBeHidden();
});

test("the menu, the guide and what's on it stay side by side in a narrower window", async ({ page }) => {
  await page.goto("/docs/install");
  const contents = page.locator(".mf-docs-contents");
  await expect(contents).toBeVisible();
  const top = async (part: string) => (await page.locator(part).boundingBox())?.y;
  for (const width of [1120, 1090, 1081]) {
    await page.setViewportSize({ width, height: 900 });
    const side = await top(".mf-docs-side");
    expect(side).toBeGreaterThan(0);
    expect([await top(".mf-docs-guide"), await top(".mf-docs-contents")], `${String(width)}px`).toEqual([side, side]);
  }
  // Then what's on it goes, and the guide keeps its place beside the menu.
  for (const width of [1080, 880, 861]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(contents).toBeHidden();
    expect(await top(".mf-docs-guide"), `${String(width)}px`).toBe(await top(".mf-docs-side"));
  }
});

test("an old address, the guides' own and one with none", async ({ page }) => {
  await page.goto("/docs/setup#need");
  await expect(page).toHaveURL(/\/docs\/install#need$/);
  await page.goto("/docs/parts/flute");
  await expect(page).toHaveURL(/\/docs\/parts\/whistle$/);
  await page.goto("/docs");
  await expect(page).toHaveURL(/\/docs\/install$/);
  const none = await page.goto("/docs/nothing");
  expect(none?.status()).toBe(404);
});

/** The words in `within` a reader can see, block by block. */
async function words(page: Page, within: string): Promise<string[]> {
  const found = await page.locator(`${within} :is(h1, h2, h3, p, li, th, td, dt, figcaption, pre)`).filter({ visible: true }).allInnerTexts();
  return found.map((each) => each.replace(/\s+/g, " ").trim()).filter(Boolean);
}

test("the server's copy says what the page says", async ({ page, browser }) => {
  const plain = await browser.newContext({ javaScriptEnabled: false });
  const copy = await plain.newPage();
  // The badge and the words beside it are one line of the copy.
  for (const [address, standing] of [
    ["/docs/first-cup", []],
    ["/docs/parts/whistle", ["Stable · Version 0.1.14"]],
  ] as const) {
    await copy.goto(address);
    await page.goto(address);
    await expect(page.locator(".mf-docs-parts").first()).toBeVisible();
    const said = await words(copy, "[data-server-copy]");
    const shown = [...(await words(page, ".mf-docs-guide")), ...standing];
    expect(shown.length, address).toBeGreaterThan(5);
    for (const each of shown) expect(said, address).toContain(each);
    for (const each of said) expect(shown, address).toContain(each);
  }
  await plain.close();
});
