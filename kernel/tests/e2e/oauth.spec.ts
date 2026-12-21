// Signing in with an outside provider, as Chromium does it (K2 step 9, decisions 0095 and 0111):
// through the harness's test provider and its own page (`harness.oauth_fake`), never a real one.
// A new account from Create an account; an account connected on Sign-in and security, then signed
// in to with it and its second step, then disconnected; an address the provider hasn't verified,
// sent to sign in first and on to the account (KS3); and a refusal, which is a page, never JSON
// (KS2). Then Google's button, the notices and the card measured against VM Website's Auth and
// Account boards, the list of providers answered with Google, at 1440 and at a phone's 390.
// A start is limited as a sign-in is, 10 a minute from one address: this file starts five.
import { expect, test, type Locator, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";

import { PASSWORD, THEMES, axe, makeUser, signInTo, theme, totp } from "./support";

const unique = (name: string) => `${name}-${randomBytes(5).toString("hex")}`;

/** At the test provider's page: who to sign in as, then back to the site. */
async function approve(page: Page, who: { subject: string; email: string; verified: boolean; name?: string }): Promise<void> {
  await expect(page.getByRole("heading", { name: "Sign in to the test provider" })).toBeVisible();
  await page.getByLabel("Subject").fill(who.subject);
  await page.getByLabel("Email", { exact: true }).fill(who.email);
  if (who.verified) await page.getByRole("checkbox").check();
  if (who.name) await page.getByLabel("Name", { exact: true }).fill(who.name);
  await page.getByRole("button", { name: "Continue" }).click();
}

const way = (page: Page) => page.getByRole("link", { name: "Continue with Test provider" });

test("makes an account from Create an account, with the provider's name, and goes on to next", async ({ page }) => {
  const email = `${unique("new")}@mechframe.test`;
  await page.goto("/sign-up?next=%2Faccount%2Fprofile");
  await way(page).click();
  await approve(page, { subject: unique("sub"), email, verified: true, name: "Nell Rivers" });
  await expect(page).toHaveURL(/\/account\/profile$/);
  await expect(page.getByText("Nell Rivers").first()).toBeVisible();
});

test("connects on the account page, signs in with its second step, then disconnects", async ({ page }) => {
  const user = await makeUser(page.request, "connects", { totp: true });
  const subject = unique("sub");
  await signInTo(page, user, "/account");
  const card = page.getByRole("region", { name: "Connected accounts" });
  await expect(card.getByText("Not connected")).toBeVisible();
  await card.getByRole("button", { name: "Connect Test provider" }).click();
  // Another address, unverified there: connecting is by who they are, not by address (14.3).
  await approve(page, { subject, email: `${unique("other")}@mechframe.test`, verified: false });
  await expect(page.getByText("Test provider is connected.")).toBeVisible();
  await expect(page).toHaveURL(/\/account$/);
  await expect(card.getByText(/^other-.+, connected .+, last used .+$/)).toBeVisible();

  await page.getByRole("button", { name: "Sign out", exact: true }).first().click();
  await expect(page).not.toHaveURL(/\/account$/);
  await page.goto("/sign-in?next=%2Faccount");
  await way(page).click();
  await approve(page, { subject, email: user.email, verified: true });
  await expect(page.getByRole("heading", { level: 1, name: "One more step" })).toBeVisible();
  // The challenge is read and gone from the address, history included.
  await expect(page).toHaveURL(/\/sign-in\?next=%2Faccount$/);
  // Each app code works once: this is the next one, which the server takes a step early.
  await page.getByLabel("Code from your app").fill(totp(user.totp, Date.now() + 30_000));
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(card.getByText(/last used/)).toBeVisible();

  await card.getByRole("button", { name: "Disconnect Test provider" }).click();
  const dialog = page.getByRole("dialog", { name: "Disconnect Test provider?" });
  await dialog.getByRole("button", { name: "Disconnect Test provider" }).click();
  await expect(page.getByText("Test provider is disconnected.")).toBeVisible();
  await expect(card.getByText("Not connected")).toBeVisible();
});

test("an address the provider hasn't verified signs in the usual way first, then lands on the account", async ({ page }) => {
  const user = await makeUser(page.request, "connect-first");
  await page.goto("/sign-in");
  await way(page).click();
  await approve(page, { subject: unique("sub"), email: user.email, verified: false });
  await expect(page.getByText("Test provider isn't connected to your account yet")).toBeVisible();
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByRole("button", { name: "Connect Test provider" })).toBeVisible();
});

test("a refusal is a page: an old link back, and a link nobody signed in asked for", async ({ page }) => {
  const landed = await page.goto("/api/auth/oauth/test/callback?code=old&state=old");
  expect(landed?.headers()["content-type"]).toContain("text/html");
  await expect(page).toHaveURL(/\/sign-in\?oauth=failed$/);
  await expect(page.getByText("Signing in with Test provider didn't finish")).toBeVisible();
  await page.goto("/api/auth/oauth/test/start?link=1");
  await expect(page).toHaveURL(/\/sign-in\?next=%2Faccount$/);
  // Someone signed in meets the same refusal on their own account's page.
  const user = await makeUser(page.request, "refused");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/account$/);
  await page.goto("/api/auth/oauth/test/callback?code=old&state=old");
  await expect(page).toHaveURL(/\/account\?oauth=failed$/);
  await expect(page.getByText("Test provider wasn't connected")).toBeVisible();
});

// The keys are the one site's, and saving a real pair would put Google on every page another spec
// is reading, so the save is answered here. What it keeps is kernel/tests/test_oauth.py's.
test("the owner finds the address to register and saves Google's keys in Settings, Sign-in", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const owner = await makeUser(page.request, "keys", { totp: true, roles: ["member", "owner"] });
  await signInTo(page, owner, "/admin/settings/sign-in");
  // A card per provider the kernel has (Google, Discord and GitHub, decisions 0112 and 0113), each its own region.
  const card = page.getByRole("region", { name: "Google", exact: true });
  const discord = page.getByRole("region", { name: "Discord", exact: true });
  await expect(card.getByRole("status").filter({ hasText: "Google is off." })).toBeVisible();
  expect(new URL(await discord.getByLabel("Redirect address").inputValue()).pathname).toBe("/api/auth/oauth/discord/callback");
  const github = page.getByRole("region", { name: "GitHub", exact: true });
  expect(new URL(await github.getByLabel("Redirect address").inputValue()).pathname).toBe("/api/auth/oauth/github/callback");
  const address = await card.getByLabel("Redirect address").inputValue();
  expect(new URL(address).pathname).toBe("/api/auth/oauth/google/callback");
  await card.getByRole("button", { name: "Copy the address" }).click();
  await expect(page.getByText("The address is copied.")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(address);

  const google = { id: "google", name: "Google", unreadable: false, redirect_uri: address };
  const on = { providers: [{ ...google, source: "settings", client_id: "123.apps.test" }] };
  const off = { providers: [{ ...google, source: "none", client_id: "" }] };
  let removed = false;
  await page.route("**/api/kernel/admin/oauth/google", async (route) => {
    if (route.request().method() !== "DELETE") return route.fulfill({ json: on });
    removed = true;
    return route.fulfill({ status: 204 });
  });
  await page.route("**/api/kernel/admin/oauth", (route) => route.fulfill({ json: removed ? off : on }));
  await card.getByLabel("Client id").fill("123.apps.test");
  await card.getByLabel("Client secret").fill("typed-secret-e2e");
  await card.getByRole("button", { name: "Save the keys" }).click();
  await expect(card.getByText("Google is on, with the keys saved here.")).toBeVisible();
  await expect(card.getByLabel("Replace the client secret")).toHaveValue("");
  expect(await page.content()).not.toContain("typed-secret-e2e");
  for (const size of [
    { width: 1440, height: 900 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(size);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width);
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `${name} at ${String(size.width)}`).toEqual([]);
    }
  }
  await card.getByRole("button", { name: "Remove the saved keys" }).click();
  const asked = page.getByRole("dialog", { name: "Remove Google's keys?" });
  await expect(asked).toBeVisible();
  expect(await axe(page)).toEqual([]);
  await asked.getByRole("button", { name: "Remove the keys" }).click();
  await expect(page.getByText("Google's saved keys are removed.")).toBeVisible();
  await expect(asked).toBeHidden();
  await expect(card.getByRole("status").filter({ hasText: "Google is off." })).toBeVisible();
  await expect(card.getByLabel("Client id")).toHaveValue("");
  await expect(card.getByRole("button", { name: "Remove the saved keys" })).toBeHidden();
});

// --- the boards ---------------------------------------------------------------

type Box = { x: number; y: number; width: number; height: number };

async function boxOf(locator: Locator, what: string): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

const styleOf = (locator: Locator, names: string[]): Promise<Record<string, string>> =>
  locator.evaluate((node, wanted) => Object.fromEntries(wanted.map((name) => [name, getComputedStyle(node).getPropertyValue(name)])), names);

/** The gap between two boxes, the first above the second. */
const gap = (above: Box, below: Box) => below.y - (above.y + above.height);

/** Google alone on, as the boards draw it, and what the account has connected. */
async function withGoogle(page: Page, identities: object[] = []): Promise<void> {
  await page.route("**/api/auth/oauth/providers", (route) => route.fulfill({ json: { providers: [{ id: "google", name: "Google" }] } }));
  await page.route("**/api/auth/identities", (route) => route.fulfill({ json: { items: identities } }));
}

for (const size of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
]) {
  test.describe(`at ${String(size.width)}`, () => {
    test.use({ viewport: size });

    test("Google's button: its own colours and its own G, under the passkey's, over or", async ({ page }) => {
      await withGoogle(page);
      await page.goto("/sign-in");
      const google = page.getByRole("link", { name: "Continue with Google" });
      await expect(google).toBeVisible();
      for (const [name, canvas] of Object.entries(THEMES)) {
        await theme(page, name, canvas);
        expect(await styleOf(google, ["background-color", "border-top-color", "border-top-width", "color", "font-size", "font-weight", "column-gap"]), name).toEqual({
          "background-color": "rgb(19, 19, 20)",
          "border-top-color": "rgb(142, 145, 143)",
          "border-top-width": "1px",
          color: "rgb(227, 227, 227)",
          "font-size": "17px",
          "font-weight": "600",
          "column-gap": "10px",
        });
        expect(await axe(page), name).toEqual([]);
      }
      const passkey = await boxOf(page.getByRole("button", { name: "Sign in with a passkey" }), "The passkey's button");
      const button = await boxOf(google, "Google's button");
      expect(button.height).toBeCloseTo(54, 1);
      expect(button.width).toBeCloseTo(passkey.width, 1);
      expect(gap(passkey, button)).toBeCloseTo(12, 1);
      const mark = google.locator("img");
      expect(await mark.evaluate((image: HTMLImageElement) => [image.complete, image.naturalWidth])).toEqual([true, 80]);
      expect((await boxOf(mark, "The G")).width).toBe(20);
      expect(gap(button, await boxOf(page.locator(".mf-or"), "or"))).toBeCloseTo(22, 1);

      // KS1: over Create an account's form too.
      await page.goto("/sign-up");
      await expect(google).toBeVisible();
      const over = await boxOf(google, "Google's button over the form");
      expect(over.height).toBeCloseTo(54, 1);
      expect(gap(over, await boxOf(page.locator(".mf-or"), "or"))).toBeCloseTo(22, 1);
      expect((await boxOf(page.locator(".mf-auth-form"), "The form")).y).toBeGreaterThan(over.y);
    });

    test("Discord's button: its Blurple and its own white Symbol, under Google's (KS12)", async ({ page }) => {
      await page.route("**/api/auth/oauth/providers", (route) =>
        route.fulfill({ json: { providers: [{ id: "google", name: "Google" }, { id: "discord", name: "Discord" }] } }),
      );
      await page.goto("/sign-in");
      const google = page.getByRole("link", { name: "Continue with Google" });
      const discord = page.getByRole("link", { name: "Continue with Discord" });
      await expect(discord).toBeVisible();
      for (const [name, canvas] of Object.entries(THEMES)) {
        await theme(page, name, canvas);
        for (const state of ["at rest", "hovered"]) {
          if (state === "hovered") await discord.hover();
          expect(await styleOf(discord, ["background-color", "border-top-color", "border-top-width", "color", "font-size", "font-weight", "column-gap"]), `${name}, ${state}`).toEqual({
            "background-color": "rgb(88, 101, 242)",
            "border-top-color": "rgb(88, 101, 242)",
            "border-top-width": "1px",
            color: "rgb(255, 255, 255)",
            "font-size": "17px",
            "font-weight": "600",
            "column-gap": "10px",
          });
        }
        await page.mouse.move(0, 0);
        expect(await axe(page), name).toEqual([]);
      }
      const above = await boxOf(google, "Google's button");
      const button = await boxOf(discord, "Discord's button");
      expect(button.height).toBeCloseTo(54, 1);
      expect(button.width).toBeCloseTo(above.width, 1);
      expect(gap(above, button)).toBeCloseTo(12, 1);
      const mark = discord.locator("img");
      expect(await mark.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true);
      const symbol = await boxOf(mark, "Discord's Symbol");
      expect([symbol.width, symbol.height]).toEqual([20, 20]);
      expect(gap(button, await boxOf(page.locator(".mf-or"), "or"))).toBeCloseTo(22, 1);
    });

    test("a notice in the site's type, over the ways in", async ({ page }) => {
      await withGoogle(page);
      for (const [query, words] of [
        ["link=google", "Google isn't connected to your account yet"],
        ["oauth=failed", "Signing in with Google didn't finish"],
      ] as const) {
        await page.goto(`/sign-in?${query}`);
        const notice = page.locator(".mf-auth-panel .mf-attention");
        await expect(notice.getByText(words)).toBeVisible();
        await theme(page, "vibrant-mindz", THEMES["vibrant-mindz"]);
        expect(await styleOf(notice, ["padding-top", "padding-left", "column-gap", "border-left-width"])).toEqual({
          "padding-top": "16px",
          "padding-left": "18px",
          "column-gap": "14px",
          "border-left-width": "3px",
        });
        expect(await styleOf(notice.locator(".mf-attention-what"), ["font-size", "font-weight"])).toEqual({ "font-size": "17px", "font-weight": "600" });
        expect(await styleOf(notice.locator(".mf-attention-why"), ["font-size"])).toEqual({ "font-size": "15px" });
        const icon = await boxOf(notice.locator(".mf-attention-icon"), "The notice's icon");
        expect([icon.width, icon.height]).toEqual([18, 18]);
        const first = await boxOf(page.getByRole("button", { name: "Sign in with a passkey" }), "The passkey's button");
        expect(gap(await boxOf(notice, "The notice"), first)).toBeCloseTo(22, 1);
        expect(await axe(page)).toEqual([]);
      }
    });

    test("the Connected accounts card after Password, its notice over the cards and its dialog", async ({ page }) => {
      const identity = {
        id: "00000000-0000-4000-8000-00000000000a",
        provider: "google",
        email: "ann@gmail.test",
        created_at: "2026-11-01T12:00:00Z",
        last_used_at: "2026-12-01T12:00:00Z",
      };
      await withGoogle(page, [identity]);
      const user = await makeUser(page.request, "card");
      await page.goto("/sign-in?next=%2Faccount%3Foauth%3Dtaken");
      await page.getByLabel("Email").fill(user.email);
      await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
      await page.getByRole("button", { name: "Sign in", exact: true }).click();
      const card = page.getByRole("region", { name: "Connected accounts" });
      await expect(card.getByText("ann@gmail.test, connected Nov 1, 2026, last used Dec 1, 2026")).toBeVisible();
      const names = await page.locator(".mf-account .mf-card h2").allTextContents();
      expect(names[names.indexOf("Password") + 1]).toBe("Connected accounts");

      const notice = page.locator(".mf-account > .mf-attention").filter({ hasText: "That Google account is connected to another account here" });
      await expect(notice).toBeVisible();
      expect(gap(await boxOf(notice, "The notice"), await boxOf(page.locator(".mf-account-grid"), "The cards"))).toBeCloseTo(24, 1);

      const disconnect = card.getByRole("button", { name: "Disconnect Google" });
      expect((await boxOf(disconnect, "Disconnect")).height).toBeCloseTo(44, 1);
      for (const [name, canvas] of Object.entries(THEMES)) {
        await theme(page, name, canvas);
        expect(await axe(page), name).toEqual([]);
      }
      await disconnect.click();
      const dialog = page.getByRole("dialog", { name: "Disconnect Google?" });
      await expect(dialog.getByText("You won't be able to sign in with Google any more. You can connect it again at any time.")).toBeVisible();
      expect(await axe(page)).toEqual([]);
    });
  });
}
