// The sign-in pages' frame measured against VM Website's Auth board, the rows its parity record
// (2026-12-12-signin-pages-parity.md) asks of the kernel: SI1 to SI11, at 1440 and at a phone's
// 390. Sizes the board fixes are compared as numbers, a gap as the space between two boxes, and a
// colour as the theme's token as the page computes it (the harness has no Geist, so no height that
// rides on the font). The site's answer is given a logo, which is what draws the mark and the art.
// SI16, SI17 and SI21 are Create an account's name and news box, and Send it again (decision 0104).
// Then SI12 to SI15, a site's own mark, art and words (decision 0103), on the harness's frame page,
// whose site gives them.
// axe reads these pages in parity.spec.ts and invites.spec.ts.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, theme } from "./support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const LOGO = `data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="5"/></svg>')}`;

type Box = { x: number; y: number; width: number; height: number };

async function boxOf(locator: Locator, what: string): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

async function styleOf(locator: Locator, names: string[], pseudo?: string): Promise<Record<string, string>> {
  return locator.evaluate(
    (node, [wanted, part]) => {
      const style = getComputedStyle(node, part);
      return Object.fromEntries(wanted.map((name) => [name, style.getPropertyValue(name)]));
    },
    [names, pseudo] as const,
  );
}

/** `value` for `property` as the page computes it. */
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

/** The site as it answers, with the logo given. */
async function withLogo(page: Page, logo: string): Promise<void> {
  await page.route("**/api/kernel/site", async (route) => {
    const answer = await route.fetch();
    await route.fulfill({ response: answer, json: { ...((await answer.json()) as object), logo } });
  });
}

async function open(page: Page, path: string, heading: string, logo = ""): Promise<void> {
  await withLogo(page, logo);
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  await theme(page, "vibrant-mindz", THEMES["vibrant-mindz"]);
}

/** An invite's page, its answers given: what it offers, then an address that has an account. */
async function openInvite(page: Page, signedInAs?: string): Promise<void> {
  await page.route("**/api/auth/invites/read", (route) =>
    route.fulfill({ json: { email: "ann@mechframe.test", role: "editor", role_name: "Editor", ends_at: "2027-01-02T12:00:00Z" } }),
  );
  await page.route("**/api/auth/invites/accept", (route) =>
    route.fulfill({ status: 409, contentType: "application/problem+json", json: { code: "auth.invite_has_account", status: 409, title: "Conflict", detail: "" } }),
  );
  if (signedInAs) {
    const user = { id: "00000000-0000-4000-8000-000000000001", email: signedInAs, roles: ["member"], permissions: [], verified: true, second_factor: false };
    await page.route("**/api/auth/session", (route) => route.fulfill({ json: { user } }));
  }
  await open(page, "/auth/invite?token=given", "You're invited");
}

for (const size of WIDTHS) {
  const phone = size.width === 390;
  const edge = phone ? 20 : 40;

  test.describe(`at ${String(size.width)}`, () => {
    test.use({ viewport: size });

    test("SI1, SI2 and SI3: the form from the top at the site's width, the footer right after it", async ({ page }) => {
      for (const height of [size.height, 1600]) {
        await page.setViewportSize({ width: size.width, height });
        await open(page, "/forgot-password", "Reset password");
        const header = await boxOf(page.locator(".mf-auth-header"), "The header");
        const panel = await boxOf(page.locator(".mf-auth-panel"), "The form");
        const footer = await boxOf(page.locator(".mf-auth-footer"), "The footer");
        expect.soft(panel.y - (header.y + header.height), `above, ${String(height)} tall`).toBeCloseTo(72, 1);
        expect.soft(footer.y - (panel.y + panel.height), `below, ${String(height)} tall`).toBeCloseTo(96, 1);
        const name = await boxOf(page.locator(".mf-auth-name"), "The site's name");
        const back = await boxOf(page.getByRole("link", { name: "Back to the site" }), "Back to the site");
        const foot = await boxOf(page.locator(".mf-auth-footer span"), "The footer's words");
        for (const [what, at] of [["name", name.x], ["form", panel.x], ["footer", foot.x]] as const) expect.soft(at, what).toBeCloseTo(edge, 1);
        if (!phone) expect.soft(back.x + back.width).toBeCloseTo(size.width - edge, 1);
        expect.soft(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width);
      }
    });

    test("SI2 and SI8: wider than the content, it's centred at 1360, and the name's line is 1.55", async ({ page }) => {
      await open(page, "/forgot-password", "Reset password", LOGO);
      const name = await styleOf(page.locator(".mf-auth-name"), ["font-size", "line-height"]);
      expect(name).toEqual(phone ? { "font-size": "22px", "line-height": "34.1px" } : { "font-size": "27px", "line-height": "41.85px" });
      const header = await boxOf(page.locator(".mf-auth-header"), "The header");
      if (!phone) {
        expect(header.height).toBeCloseTo(74.85, 1); // the name's 41.85, 16 above and below, the line
        await page.setViewportSize({ width: 1800, height: 900 });
        expect((await boxOf(page.locator(".mf-auth-name"), "The site's name")).x).toBeCloseTo(220, 1);
        const art = await boxOf(page.locator(".mf-auth-art-frame"), "The art");
        expect(art.width).toBeCloseTo(520, 1);
      }
    });

    test("SI4, SI5 and SI6: Forgot password?, the notes' links and the hint", async ({ page }) => {
      await open(page, "/sign-in", "Sign in");
      expect(await styleOf(page.getByRole("link", { name: "Forgot password?" }), ["font-size", "padding-top"])).toEqual({ "font-size": "15px", "padding-top": "0px" });
      const alone = { display: "inline-block", "font-size": "16px", "line-height": "normal", "padding-top": "10px", "padding-bottom": "10px", "padding-left": "0px" };
      const link = page.getByRole("link", { name: "Create an account" });
      expect(await styleOf(link, Object.keys(alone))).toEqual(alone);
      // A button drawn as a link, in the same note's place.
      await page.route("**/api/auth/code", (route) => route.fulfill({ status: 202, json: { status: "check_email" } }));
      await page.getByLabel("Email").fill("ann@mechframe.test");
      await page.getByRole("button", { name: "Email me a code instead" }).click();
      expect(await styleOf(page.getByRole("button", { name: "Back to sign in" }), Object.keys(alone))).toEqual(alone);
      await open(page, "/sign-up", "Create an account");
      const hint = await styleOf(page.getByText("At least 12 characters."), ["font-size", "font-weight", "line-height"]);
      expect(hint).toEqual({ "font-size": "15px", "font-weight": "400", "line-height": "23.25px" });
    });

    test("SI5: a link inside its sentence keeps the sentence's line", async ({ page }) => {
      await openInvite(page, "someone.else@mechframe.test");
      await page.getByLabel("Password", { exact: true }).fill("quiet orbit lantern 4471 marsh");
      await page.getByRole("button", { name: "Create account" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "You have an account" })).toBeVisible();
      const link = page.getByRole("link", { name: "Sign out of it first" });
      expect(await styleOf(link, ["display", "font-size", "line-height", "padding-top"])).toEqual({
        display: "inline",
        "font-size": "17px",
        "line-height": "26.35px",
        "padding-top": "0px",
      });
      // The note is as tall as its lines: the link adds nothing to the one it's on.
      const note = await boxOf(page.locator(".mf-auth-note"), "The note");
      const lines = note.height / 26.35;
      expect(lines).toBeCloseTo(Math.round(lines), 1);
    });

    test("SI7, SI10: a large button's icon, a filled button's edge, a large box's line, the recovery code's gap", async ({ page }) => {
      await open(page, "/sign-in", "Sign in");
      const mail = page.getByRole("button", { name: "Email me a code instead" });
      expect(await styleOf(mail, ["column-gap"])).toEqual({ "column-gap": "10px" });
      // No edge of its own: the fill runs to the button's end. It keeps its width, so a browser
      // that draws its own colours (forced-colors) still outlines the button.
      const bare = { "border-top-color": "rgba(0, 0, 0, 0)", "border-top-width": "1px", "background-clip": "border-box" };
      const passkey = page.getByRole("button", { name: "Sign in with a passkey" });
      const submit = page.getByRole("button", { name: "Sign in", exact: true });
      for (const filled of [passkey, submit]) {
        expect(await styleOf(filled, Object.keys(bare))).toEqual(bare);
        await filled.hover();
        await expect(filled).toHaveCSS("border-top-color", bare["border-top-color"]);
        expect((await boxOf(filled, "A filled button")).height).toBeCloseTo(54, 1);
      }
      expect((await styleOf(mail, ["border-top-color"]))["border-top-color"]).toBe(await computed(page, "border-top-color", "var(--mf-color-border-strong)"));
      expect(await styleOf(page.getByLabel("Email"), ["line-height", "font-size"])).toEqual({ "line-height": "normal", "font-size": "17px" });

      await page.route("**/api/auth/sign-in", (route) =>
        route.fulfill({ json: { status: "second_factor", challenge: "given", methods: ["totp", "recovery_code"] } }),
      );
      await page.getByLabel("Email").fill("ann@mechframe.test");
      await page.getByLabel("Password", { exact: true }).fill("quiet orbit lantern 4471 marsh");
      await submit.click();
      await page.getByText("Can't use either?").click();
      const recovery = page.locator(".mf-auth-more form");
      const hint = await boxOf(recovery.getByText("Each recovery code works once."), "The hint");
      const use = await boxOf(recovery.getByRole("button", { name: "Use recovery code" }), "Use recovery code");
      expect(use.y - (hint.y + hint.height)).toBeCloseTo(14, 1);
    });

    test("SI9 and SI11: the header's line, and the glow behind the art", async ({ page }) => {
      await open(page, "/sign-in", "Sign in", LOGO);
      const line = (await styleOf(page.locator(".mf-auth-header"), ["border-bottom-color"]))["border-bottom-color"];
      expect(line).toBe(await computed(page, "border-bottom-color", "color-mix(in srgb, var(--mf-color-border-strong) 55%, transparent)"));
      const art = page.locator(".mf-auth-art");
      if (phone) {
        await expect(art).toBeHidden();
        return;
      }
      const glow = (await styleOf(page.locator(".mf-auth-art-frame"), ["background-image"], "::before"))["background-image"];
      expect(glow).toBe("radial-gradient(closest-side, rgba(186, 92, 255, 0.26), rgba(54, 180, 255, 0.1) 60%, rgba(0, 0, 0, 0))");
      // A theme that names no glow keeps its own focus colour.
      await theme(page, "machined-light", THEMES["machined-light"]);
      const own = (await styleOf(page.locator(".mf-auth-art-frame"), ["background-image"], "::before"))["background-image"];
      expect(own).toContain(await computed(page, "color", "color-mix(in srgb, var(--mf-color-focus) 26%, transparent)"));
    });

    test("SI16, SI17 and SI21: the name first, the news box under the password, and Send it again", async ({ page }) => {
      await open(page, "/sign-up", "Create an account");
      const form = page.locator(".mf-auth-form");
      const box = form.getByRole("checkbox", { name: "Send me news and releases" });
      await expect(box).not.toBeChecked();
      const fields = ["Name", "Email", "Password"].map((label) => form.getByLabel(label, { exact: true }));
      const tops = await Promise.all([...fields, box, form.getByRole("button", { name: "Create account" })].map(async (each, at) => (await boxOf(each, `Part ${String(at)}`)).y));
      expect(tops).toEqual([...tops].sort((a, b) => a - b));
      for (const field of fields) expect((await boxOf(field, "A field")).height).toBeCloseTo(54, 1);
      const drawn = await boxOf(box, "The box");
      expect([drawn.width, drawn.height]).toEqual([20, 20]);
      const label = form.locator("label", { has: page.getByRole("checkbox") });
      expect(await styleOf(label, ["column-gap", "color"])).toEqual({ "column-gap": "12px", color: await computed(page, "color", "var(--mf-color-text)") });
      const hint = await boxOf(form.getByText("At least 12 characters."), "The password's hint");
      const line = await boxOf(label, "The news box's line");
      const submit = await boxOf(form.getByRole("button", { name: "Create account" }), "Create account");
      expect(line.y - (hint.y + hint.height)).toBeCloseTo(18, 1);
      expect(submit.y - (line.y + line.height)).toBeCloseTo(18, 1);
      expect(await axe(page)).toEqual([]);

      await page.route("**/api/auth/sign-up", (route) => route.fulfill({ status: 202, json: { status: "check_email" } }));
      await fields[1]?.fill("ann@mechframe.test");
      await fields[2]?.fill("quiet orbit lantern 4471 marsh");
      await form.getByRole("button", { name: "Create account" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "Check your email" })).toBeVisible();
      const again = page.getByRole("button", { name: "Send it again" });
      expect((await boxOf(again, "Send it again")).height).toBeCloseTo(54, 1);
      const lead = await boxOf(page.locator(".mf-auth-lead"), "The lead");
      expect((await boxOf(again, "Send it again")).y - (lead.y + lead.height)).toBeCloseTo(22, 1);
      await again.click();
      await expect(page.getByText("Another link is on its way.")).toBeVisible();
      expect(await axe(page)).toEqual([]);
    });

    test("SI22: no width scrolls sideways, the glow's included", async ({ page }) => {
      test.skip(phone, "one run steps through every width");
      await open(page, "/sign-in", "Sign in", LOGO);
      for (const width of [320, 390, 768, 900, 985, 1024, 1100, 1200, 1275, 1360, 1440, 1920]) {
        await page.setViewportSize({ width, height: 900 });
        expect.soft(await page.evaluate(() => document.documentElement.scrollWidth), `at ${String(width)}`).toBeLessThanOrEqual(width);
      }
    });

    test("SI12 to SI15: the site's own mark, art and its line, Create an account's words and the footer's", async ({ page }) => {
      // The frame page's app draws the sign-in pages while no page is loaded again: links only.
      await page.goto("/frame.html");
      await page.getByRole("link", { name: "Sign in" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
      await theme(page, "vibrant-mindz", THEMES["vibrant-mindz"]);

      const name = page.locator(".mf-auth-name");
      const mark = await boxOf(name.locator("svg"), "The mark");
      expect(mark.x).toBeCloseTo(edge, 1);
      expect([mark.width, mark.height]).toEqual([36, 36]);
      expect(await styleOf(name, ["column-gap"])).toEqual({ "column-gap": "12px" });
      const year = String(new Date().getFullYear());
      await expect(page.locator(".mf-auth-footer span")).toHaveText(`\u00a9 ${year} The Site and Its Label LLC`);

      const words = page.getByText("A line under the art");
      if (phone) {
        await expect(words).toBeHidden();
        await expect(page.locator(".mf-auth-art")).toBeHidden();
      } else {
        const art = await boxOf(page.locator(".mf-auth-art img"), "The art");
        expect([art.width, art.height]).toEqual([520, 520]);
        const line = await boxOf(words, "The line under the art");
        expect(line.y - (art.y + art.height)).toBeCloseTo(18, 1);
        expect(line.x + line.width / 2).toBeCloseTo(art.x + art.width / 2, 0);
        expect(await styleOf(words, ["font-size", "font-weight", "line-height", "text-transform", "position", "color"])).toEqual({
          "font-size": "34px",
          "font-weight": "800",
          "line-height": "52.7px",
          "text-transform": "uppercase",
          position: "relative",
          color: await computed(page, "color", "var(--mf-color-text-strong)"),
        });
      }
      expect(await axe(page), "Sign in").toEqual([]);

      await page.getByRole("link", { name: "Create an account" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "Join the site" })).toBeVisible();
      await expect(page.getByText("A lead of the site's own.")).toBeVisible();
      await theme(page, "machined-light", THEMES["machined-light"]);
      expect(await axe(page), "Create an account").toEqual([]);
    });
  });
}
