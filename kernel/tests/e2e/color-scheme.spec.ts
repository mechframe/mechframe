// Light and dark on one site (decision 0148), against the second server
// (`harness.e2e` with E2E_BOTH_THEMES): the right theme before anything is
// painted, the button on the site's header, the sign-in pages and the admin,
// the choice kept over a reload and in every tab, and axe in both. Then the
// ordinary server: a site that names one theme has none of it.
import { expect, test, type BrowserContext, type Page } from "@playwright/test";

import { axe, makeUser, signInTo } from "./support";

const BOTH = `http://localhost:${String(Number(process.env.E2E_PORT ?? "8765") + 1)}`;
const LIGHT = "rgb(236, 236, 234)";
const DARK = "rgb(23, 22, 20)";

const canvas = (page: Page) => page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
const shown = (page: Page) => page.locator("html").getAttribute("data-theme");

/** The page with the app's own scripts held back: what's painted before any of them runs. */
async function withoutTheApp(context: BrowserContext): Promise<Page> {
  await context.route("**/assets/*.js", (route) => route.abort());
  return context.newPage();
}

test.describe("a site that offers light and dark", () => {
  test.use({ baseURL: BOTH });

  for (const [asks, theme, colour] of [
    ["light", "machined-light", LIGHT],
    ["dark", "machined-dark", DARK],
  ] as const) {
    test(`a device that asks for ${asks} has it before the app runs`, async ({ context }) => {
      const page = await withoutTheApp(context);
      const refused: string[] = [];
      page.on("console", (message) => {
        if (message.text().includes("Content Security Policy")) refused.push(message.text());
      });
      await page.emulateMedia({ colorScheme: asks });
      await page.goto("/");
      expect(await shown(page)).toBe(theme);
      expect(await canvas(page)).toBe(colour);
      expect(refused).toEqual([]);
    });
  }

  test("without scripts it's the theme the site starts in", async ({ browser }) => {
    const context = await browser.newContext({ javaScriptEnabled: false, colorScheme: "dark", baseURL: BOTH });
    const page = await context.newPage();
    await page.goto("/");
    expect(await shown(page)).toBe("machined-light");
    await context.close();
  });

  test("a choice beats the device's, is kept over a reload and goes to the other tabs", async ({ context }) => {
    const page = await context.newPage();
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/");
    const other = await context.newPage();
    await other.emulateMedia({ colorScheme: "light" });
    await other.goto("/sign-in");
    await expect(other.getByRole("button", { name: "Switch to dark" })).toBeVisible();

    const button = page.getByRole("banner").getByRole("button", { name: "Switch to dark" });
    const box = await button.boundingBox();
    expect(box?.width).toBe(44);
    expect(box?.height).toBe(44);
    await button.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("button", { name: "Switch to light" })).toBeFocused();
    expect(await shown(page)).toBe("machined-dark");
    await expect(other.locator("html")).toHaveAttribute("data-theme", "machined-dark");
    await expect(other.getByRole("button", { name: "Switch to light" })).toBeVisible();

    // The next page has it before the app runs, though the device still asks for light.
    const next = await withoutTheApp(context);
    await next.emulateMedia({ colorScheme: "light" });
    await next.goto("/");
    expect(await canvas(next)).toBe(DARK);
    // Nothing of it is sent: it isn't in a cookie.
    expect((await context.cookies()).filter((each) => /scheme|theme/.test(each.name + each.value))).toEqual([]);
  });

  test("until a choice it goes with the device, as it changes", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Switch to dark" })).toBeVisible();
    await page.emulateMedia({ colorScheme: "dark" });
    await expect(page.getByRole("button", { name: "Switch to light" })).toBeVisible();
    await expect.poll(() => canvas(page)).toBe(DARK);
    // The browser's own parts go with it; a frame from elsewhere is told nothing.
    const schemes = await page.evaluate(() => {
      const frame = document.body.appendChild(document.createElement("iframe"));
      return [getComputedStyle(document.documentElement).colorScheme, getComputedStyle(frame).colorScheme];
    });
    expect(schemes).toEqual(["dark", "normal"]);
  });

  test("the home and sign-in pages pass axe in both, on a computer and a phone", async ({ page }) => {
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 844 });
      for (const scheme of ["light", "dark"] as const) {
        await page.emulateMedia({ colorScheme: scheme });
        for (const path of ["/", "/sign-in"]) {
          await page.goto(path);
          await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
          await expect(page.getByRole("banner").getByRole("button", { name: /^Switch to / })).toBeVisible();
          expect(await axe(page), `${path} in ${scheme} at ${String(width)}`).toEqual([]);
          const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
          expect(over, `${path} at ${String(width)} slides sideways`).toBeLessThanOrEqual(0);
        }
      }
    }
  });

  test("the admin has the button beside the bell, and passes axe in both", async ({ page, request }) => {
    const owner = await makeUser(request, "scheme", { totp: true, roles: ["owner"] });
    await page.emulateMedia({ colorScheme: "light" });
    await signInTo(page, owner, "/admin");
    for (const [name, theme] of [
      ["Switch to dark", "machined-dark"],
      ["Switch to light", "machined-light"],
    ] as const) {
      await page.getByRole("button", { name }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      expect(await axe(page), theme).toEqual([]);
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByRole("button", { name: "Switch to dark" })).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("button", { name: /^Notices/ })).toBeInViewport({ ratio: 1 });
  });
});

test("a site that names one theme has no button, no script and no other theme", async ({ page, request }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.addInitScript(() => {
    window.localStorage.setItem("mf-color-scheme", "dark");
  });
  const answer = await request.get("/");
  expect(answer.headers()["content-security-policy"]).not.toContain("sha256");
  expect(await answer.text()).not.toContain("<script>");
  for (const path of ["/", "/sign-in"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    expect(await shown(page)).toBe("machined-light");
    expect(await canvas(page)).toBe(LIGHT);
    expect(await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme)).toBe("normal");
    await expect(page.getByRole("button", { name: /^Switch to / })).toHaveCount(0);
  }
});
