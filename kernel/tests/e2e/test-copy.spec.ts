// What a test copy says of itself on every page (decision 0168), in a browser: over the foot of
// the page and moving nothing in it, inside a phone's screen, readable, and put away by Hide.
// The server's answer is made a copy's here; kernel/tests/test_copies.py has the real one.
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "./support";

/** The site as a test copy answers for itself. */
async function asACopy(page: Page, of = "studio.test") {
  await page.route("**/api/kernel/site", async (route) => {
    const answer = await route.fetch();
    const site = (await answer.json()) as Record<string, unknown>;
    await route.fulfill({ response: answer, json: { ...site, test_copy: { of, made_at: "2027-01-02T18:30:00+00:00" } } });
  });
}

const label = (page: Page) => page.getByRole("complementary", { name: "Test copy" });
const height = (page: Page) => page.evaluate(() => document.documentElement.scrollHeight);

for (const width of [1440, 390]) {
  test(`the label is at the foot of a page and moves nothing, at ${String(width)}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/sign-in");
    await expect(page.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
    await expect(label(page)).toHaveCount(0);
    const before = await height(page);

    await asACopy(page, "a-site-with-quite-a-long-name-of-its-own.studio.test");
    await page.reload();
    await expect(page.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
    await expect(label(page)).toContainText("made Jan 2, 2027. The people are made up, and no email, post or real payment leaves it.");
    await expect.poll(() => height(page)).toBe(before);
    const box = await label(page).boundingBox();
    expect(box).not.toBeNull();
    if (!box) return;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width);
    expect(box.y + box.height).toBeLessThanOrEqual(800);
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), name).toEqual([]);
    }

    await label(page).getByRole("button", { name: "Hide" }).click();
    await expect(label(page)).toHaveCount(0);
    await page.reload();
    await expect(label(page)).toBeVisible();
  });
}

test("the admin of a copy says so too", async ({ page, request }) => {
  const owner = await makeUser(request, "copied", { totp: true, roles: ["owner"] });
  await asACopy(page);
  await signInTo(page, owner, "/admin");
  await expect(page.getByRole("navigation", { name: "Admin" })).toBeVisible();
  await expect(label(page)).toContainText("Test copy of studio.test");
  expect(await axe(page)).toEqual([]);
});
