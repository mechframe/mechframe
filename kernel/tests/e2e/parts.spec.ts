// The parts modules share, as Chromium draws and works them (harness/web/kit.html,
// `harness/web/src/parts.tsx`; decisions 0155 on): each used by keyboard and by
// touch, clean for axe in every theme at a computer's width and a phone's, with
// nothing wider than the phone, and big enough there for a thumb.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page } from "@playwright/test";

const THEMES = ["machined-dark", "machined-light", "new-release", "vibrant-mindz"] as const;
const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

async function open(page: Page, theme: string): Promise<void> {
  await page.goto("/kit.html");
  await expect(page.getByRole("heading", { level: 1, name: "UI kit" })).toBeVisible();
  await page.evaluate(async (name) => {
    document.documentElement.dataset.theme = name;
    document.body.getBoundingClientRect();
    await Promise.all(document.getAnimations().map((animation) => animation.finished.catch(() => undefined)));
  }, theme);
}

/** Clean at each width: no serious or critical fault, and nothing past the part's edge. */
async function clean(page: Page, part: Locator, what: string): Promise<void> {
  for (const size of WIDTHS) {
    await page.setViewportSize(size);
    const at = `${what} at ${String(size.width)}`;
    const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    expect.soft(violations.filter((each) => each.impact === "serious" || each.impact === "critical").map((each) => `${each.id}: ${each.help}`), at).toEqual([]);
    expect.soft(await part.evaluate((node) => node.scrollWidth - node.clientWidth), `${at}, sideways`).toBeLessThanOrEqual(0);
  }
}

/** The part's own controls that are smaller than a thumb needs, either way. */
const small = (part: Locator) =>
  part.evaluate((node) =>
    [...node.querySelectorAll<HTMLElement>('button, input:not([type="file"])')]
      .filter((each) => each.getClientRects().length > 0)
      .map((each) => ({ name: each.getAttribute("aria-label") ?? each.textContent, ...each.getBoundingClientRect().toJSON() }) as { name: string; width: number; height: number })
      .filter((each) => each.height < 44 || each.width < 44)
      .map((each) => `${each.name}: ${String(Math.round(each.width))} by ${String(Math.round(each.height))}`),
  );

test.describe("finding a thing and putting it in", () => {
  for (const theme of THEMES) {
    test(`it's clean open on every kind, on one, and with nothing found (${theme})`, async ({ page }) => {
      await open(page, theme);
      await page.getByRole("button", { name: "Choose what it's about" }).click();
      const picker = page.getByRole("dialog", { name: "What's it about?" });
      await expect(picker.getByRole("list", { name: "Songs" }).getByRole("listitem")).toHaveCount(5);
      await clean(page, picker, "every kind");
      expect.soft(await small(picker.locator(".mf-items"))).toEqual([]);
      await picker.getByRole("button", { name: "More songs" }).click();
      await expect(picker.getByRole("button", { name: "Load more" })).toBeVisible();
      await clean(page, picker, "one kind");
      await picker.getByRole("searchbox").fill("zzz");
      await expect(picker.getByText("Nothing in songs matches “zzz”.")).toBeVisible();
      await clean(page, picker, "nothing found");
    });
  }

  test("a thing is found across kinds and put in, with the keyboard alone", async ({ page }) => {
    await open(page, "machined-light");
    await page.getByRole("button", { name: "Choose what it's about" }).focus();
    await page.keyboard.press("Enter");
    const picker = page.getByRole("dialog", { name: "What's it about?" });
    await expect(picker.getByRole("heading", { name: "What's it about?" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(picker.getByRole("searchbox", { name: "Search everything" })).toBeFocused();
    await page.keyboard.type("harbour");
    await expect(picker.getByRole("button", { name: "Choose Harbour T-shirt" })).toBeVisible();
    await expect(picker.getByRole("listitem")).toHaveCount(5); // two songs, two products and a post
    const shirt = picker.getByRole("button", { name: "Choose Harbour T-shirt" });
    for (let presses = 0; presses < 12 && !(await shirt.evaluate((each) => each === document.activeElement)); presses += 1) await page.keyboard.press("Tab");
    await expect(shirt).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(picker).toBeHidden();
    await expect(page.getByText("About: Harbour T-shirt.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Choose what it's about" })).toBeFocused();
  });

  test("a list takes several, each said as it goes in, until it's full", async ({ page }) => {
    await open(page, "machined-light");
    await page.getByRole("button", { name: "Add to the list" }).click();
    const picker = page.getByRole("dialog", { name: "Add to the list" });
    for (const title of ["Harbour lights", "Slow tide", "Night ferry"]) {
      await picker.getByRole("button", { name: `Add ${title}` }).click();
      await expect(picker.getByRole("button", { name: `Added: ${title}` })).toBeFocused();
    }
    await expect(picker.getByText("The list holds 3: take one out to add another.")).toBeVisible();
    await picker.getByRole("button", { name: "Add Paper boats" }).click({ force: true });
    await picker.getByRole("button", { name: "Done" }).click();
    await expect(page.getByText("In the list: Harbour lights, Slow tide, Night ferry.")).toBeVisible();
  });
});
