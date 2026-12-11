// The account's pages measured against VM Website's Account and AccountProfile boards, the rows
// its parity record (2026-12-11-account-pages-parity.md) asks of the kernel: AC1, AC3, AC4, AC7
// and AC10, and AC11 from its Delete account record, at 1440 and at a phone's 390. Sizes the boards fix are compared as numbers, a gap as
// the space between two boxes, and a colour as the theme's token as the page computes it (the
// harness has no Geist, so no height that rides on the font). axe checks the words' contrast as
// drawn, the page and the name dialog, in both themes at both widths: the rendered-contrast gate
// can't sign in.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "./support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

type Box = { x: number; y: number; width: number; height: number };

async function boxOf(locator: Locator, what: string): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

async function styleOf(locator: Locator, names: string[]): Promise<Record<string, string>> {
  return locator.evaluate((node, wanted) => {
    const style = getComputedStyle(node);
    return Object.fromEntries(wanted.map((name) => [name, style.getPropertyValue(name)]));
  }, names);
}

/** `value` for `property` as the page computes it: a token's colour. */
async function computed(page: Page, property: string, value: string): Promise<string> {
  return page.evaluate(
    ([name, given]) => {
      const probe = document.createElement("span");
      probe.style.setProperty(name, given);
      document.body.append(probe);
      const got = getComputedStyle(probe).getPropertyValue(name);
      probe.remove();
      return got;
    },
    [property, value] as const,
  );
}

/** A computed colour, `rgb()`, `rgba()` or `color(srgb …)`, as 0 to 255 for each channel and 0 to 1 for alpha. */
function channels(colour: string): number[] {
  const srgb = /^color\(srgb ([\d.]+) ([\d.]+) ([\d.]+)(?: \/ ([\d.]+))?\)$/.exec(colour);
  if (srgb) return [...srgb.slice(1, 4).map((each) => Number(each) * 255), Number(srgb[4] ?? 1)];
  const rgb = /^rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)$/.exec(colour);
  if (rgb) return [...rgb.slice(1, 4).map(Number), Number(rgb[4] ?? 1)];
  throw new Error(`${colour} isn't a colour this spec reads`);
}

function expectColour(got: string, wanted: number[]): void {
  const [r, g, b, a] = channels(got);
  expect([Math.round(r ?? 0), Math.round(g ?? 0), Math.round(b ?? 0)]).toEqual(wanted.slice(0, 3));
  expect(a).toBeCloseTo(wanted[3] ?? 1, 3);
}

async function signedIn(page: Page, path: string): Promise<void> {
  const user = await makeUser(page.request, "board", { totp: true });
  await signInTo(page, user, path);
  await theme(page, "vibrant-mindz", THEMES["vibrant-mindz"]);
}

for (const size of WIDTHS) {
  test.describe(`at ${String(size.width)}`, () => {
    test.use({ viewport: size });

    test("AC1, AC3 and AC4: the page's width, the space above and below, the cards' padding", async ({ page }) => {
      await signedIn(page, "/account");
      await expect(page.getByRole("region", { name: "Signed-in devices" }).getByText("Now", { exact: true })).toBeVisible();
      const head = await boxOf(page.locator(".mf-account-head"), "The account's head");
      // AC1: the board's 1360 of content from x 40 at 1440; at 390 the phone's 350 from x 20.
      expect(head.x).toBeCloseTo(size.width === 1440 ? 40 : 20, 1);
      expect(head.width).toBeCloseTo(size.width === 1440 ? 1360 : 350, 1);

      // AC3: 56 from the header to "Signed in as", 120 from the last card to the footer, at every width.
      const header = await boxOf(page.locator(".mf-site > header"), "The header");
      const who = await boxOf(page.locator(".mf-account-who"), "Signed in as");
      expect(who.y - (header.y + header.height)).toBeCloseTo(56, 1);
      // Measured at once, and again until it holds: a module's card (downloads') draws its body as it loads.
      const below = () =>
        page.evaluate(() => {
          const bottom = Math.max(...[...document.querySelectorAll(".mf-account .mf-card")].map((card) => card.getBoundingClientRect().bottom));
          const footer = document.querySelector(".mf-site > footer");
          return footer ? footer.getBoundingClientRect().top - bottom : Number.NaN;
        });
      await expect.poll(below).toBeCloseTo(120, 1);
      const cards = page.locator(".mf-account .mf-card");

      // AC4: every card padded 28 on every side.
      const count = await cards.count();
      expect(count).toBeGreaterThan(4);
      for (let at = 0; at < count; at += 1) {
        expect(await styleOf(cards.nth(at), ["padding-top", "padding-right", "padding-bottom", "padding-left"])).toEqual({
          "padding-top": "28px",
          "padding-right": "28px",
          "padding-bottom": "28px",
          "padding-left": "28px",
        });
      }
    });

    test("AC10: the name dialog's field in the site's look, its hint above and its error below", async ({ page }) => {
      await signedIn(page, "/account/profile");
      await page.getByRole("button", { name: /^(Change|Add) a? ?name$/ }).click();
      const dialog = page.getByRole("dialog", { name: "Your name" });
      await expect(dialog).toBeVisible();
      const strong = await computed(page, "color", "var(--mf-color-text-strong)");
      const label = dialog.locator(".mf-field-label");
      const hint = dialog.locator(".mf-field-hint");
      const input = dialog.getByRole("textbox", { name: "Name" });
      expect(await styleOf(label, ["font-size", "font-weight", "color"])).toEqual({ "font-size": "17px", "font-weight": "600", color: strong });
      expect(await styleOf(hint, ["font-size"])).toEqual({ "font-size": "15px" });
      expect(await styleOf(input, ["font-size", "border-top-left-radius", "padding-left", "padding-right"])).toEqual({
        "font-size": "17px",
        "border-top-left-radius": "14px",
        "padding-left": "18px",
        "padding-right": "18px",
      });
      const field = await boxOf(input, "The name's field");
      expect(field.height).toBeCloseTo(54, 1);
      expect((await boxOf(hint, "The hint")).y + (await boxOf(hint, "The hint")).height).toBeLessThanOrEqual(field.y);
      expect(await styleOf(dialog.locator(".mf-dialog-title"), ["line-height"])).toEqual({ "line-height": "24.8px" });

      await input.fill("n".repeat(130));
      await dialog.getByRole("button", { name: "Save" }).click();
      const error = dialog.locator(".mf-field-error");
      await expect(error).toHaveText("A name is up to 120 characters, on one line.");
      expect(await styleOf(error, ["font-size", "font-weight"])).toEqual({ "font-size": "15px", "font-weight": "400" });
      // The dialog is centred, so it moves as the error grows it: the field is measured again.
      const after = await boxOf(input, "The name's field");
      expect((await boxOf(error, "The error")).y).toBeGreaterThanOrEqual(after.y + after.height);
    });

    test("AC11: the dialogs 32rem wide, or 16 from each edge on a phone", async ({ page }) => {
      const wide = size.width === 1440 ? 512 : 358;
      await signedIn(page, "/account/profile");
      await page.getByRole("button", { name: /^(Change|Add) a? ?name$/ }).click();
      const named = await boxOf(page.getByRole("dialog", { name: "Your name" }), "The name dialog");
      expect(named.width).toBeCloseTo(wide, 1);
      expect(named.x).toBeCloseTo((size.width - wide) / 2, 1);
      await page.goto("/account");
      await page.getByRole("region", { name: "Delete account" }).getByRole("button", { name: "Delete account" }).click();
      const deleting = await boxOf(page.getByRole("dialog", { name: "Delete your account?" }), "The delete dialog");
      expect(deleting.width).toBeCloseTo(wide, 1);
      expect(deleting.x).toBeCloseTo((size.width - wide) / 2, 1);
    });

    test("axe finds no serious problem on the account page and the name dialog, in both themes", async ({ page }) => {
      await signedIn(page, "/account");
      await expect(page.getByRole("region", { name: "Signed-in devices" }).getByText("Now", { exact: true })).toBeVisible();
      for (const [themeName, canvas] of Object.entries(THEMES)) {
        await theme(page, themeName, canvas);
        expect(await axe(page), `/account in ${themeName}`).toEqual([]);
      }
      await page.goto("/account/profile");
      await page.getByRole("button", { name: /^(Change|Add) a? ?name$/ }).click();
      const dialog = page.getByRole("dialog", { name: "Your name" });
      await dialog.getByRole("textbox", { name: "Name" }).fill("n".repeat(130));
      await dialog.getByRole("button", { name: "Save" }).click();
      await expect(dialog.locator(".mf-field-error")).toBeVisible();
      for (const [themeName, canvas] of Object.entries(THEMES)) {
        await theme(page, themeName, canvas);
        expect(await axe(page), `the name dialog in ${themeName}`).toEqual([]);
      }
    });
  });
}

test("AC7: On and Now are neutral pills, the tone only in the dot, at line height normal", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await signedIn(page, "/account");
  const on = page.getByRole("region", { name: "Authenticator app" }).locator(".mf-pill", { hasText: "On" });
  const now = page.getByRole("region", { name: "Signed-in devices" }).locator(".mf-pill", { hasText: "Now" });
  await expect(now).toBeVisible();
  await expect(on).toBeVisible();
  for (const [themeName, canvas] of Object.entries(THEMES)) {
    await theme(page, themeName, canvas);
    const neutral = await computed(page, "background-color", "color-mix(in srgb, var(--mf-color-text-strong) 7%, transparent)");
    const strong = await computed(page, "color", "var(--mf-color-text-strong)");
    for (const pill of [on, now]) {
      expect(await styleOf(pill, ["background-color", "color", "line-height"])).toEqual({ "background-color": neutral, color: strong, "line-height": "normal" });
    }
    expect((await styleOf(on.locator(".mf-pill-dot"), ["background-color"]))["background-color"]).toBe(await computed(page, "background-color", "var(--mf-color-info)"));
    expect((await styleOf(now.locator(".mf-pill-dot"), ["background-color"]))["background-color"]).toBe(await computed(page, "background-color", "var(--mf-color-accent)"));
    if (themeName === "vibrant-mindz") {
      // The board's own: the pill rgba(242, 239, 232, .07), On's dot VOLT, Now's FIRE.
      expectColour((await styleOf(on, ["background-color"]))["background-color"] ?? "", [242, 239, 232, 0.07]);
      expectColour((await styleOf(on.locator(".mf-pill-dot"), ["background-color"]))["background-color"] ?? "", [0x36, 0xb4, 0xff, 1]);
      expectColour((await styleOf(now.locator(".mf-pill-dot"), ["background-color"]))["background-color"] ?? "", [0xff, 0x7a, 0x1f, 1]);
    }
  }
});
