// Invites (decision 0099) as Chromium draws them: an admin sends one from People's Invites tab, the
// person accepts it from their mail and signs in with the role already held; one is resent and taken
// back; the tab against VM Website's AdminPeople board at 1440 and 390; and axe on the tab and the
// invitee's page in both themes.
import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";

import { PASSWORD, THEMES, axe, makeUser, signInTo, theme, totp } from "./support";

const TAB = "/admin/people/invites";

async function signedInAdmin(page: Page, next = TAB): Promise<void> {
  const user = await makeUser(page.request, "inviter", { totp: true, roles: ["member", "admin"] });
  await signInTo(page, user, next);
}

const someone = () => `invitee-${randomBytes(5).toString("hex")}@mechframe.test`;

/** Every invite link mailed to `to`, oldest first, once `count` have arrived. */
async function links(request: APIRequestContext, to: string, count = 1): Promise<string[]> {
  let found: string[] = [];
  await expect
    .poll(async () => {
      const answer = await request.get(`/api/_test/mail?to=${encodeURIComponent(to)}`);
      found = [...(await answer.text()).matchAll(/\/auth\/invite\?token=[A-Za-z0-9_-]+/g)].map(([link]) => link);
      found = [...new Set(found)];
      return found.length;
    })
    .toBe(count);
  return found;
}

async function invite(page: Page, email: string, role = "Editor"): Promise<void> {
  const form = page.getByRole("region", { name: "Invite someone" });
  await form.getByRole("textbox", { name: "Email" }).fill(email);
  await form.getByRole("combobox", { name: "Role" }).selectOption({ label: role });
  await form.getByRole("button", { name: "Send invite" }).click();
  await expect(page.getByText(`Sent an invite to ${email}.`)).toBeVisible();
}

test("an admin invites someone, who accepts from their mail, sets up a second factor and reaches the admin", async ({ page, browser }) => {
  test.slow(); // two sign-ins' worth of password hashing beside the other tests
  await signedInAdmin(page, "/admin/people");
  await page.getByRole("link", { name: "Invite someone" }).click();
  await expect(page).toHaveURL(new RegExp(`${TAB}$`));
  const email = someone();
  await invite(page, email);
  const row = page.getByRole("row").filter({ hasText: email });
  await expect(row.getByText("Editor")).toBeVisible();

  const [link] = await links(page.request, email);
  const theirs = await browser.newContext();
  const visitor = await theirs.newPage();
  // Opened twice, as a mail scanner opens it first: only the button uses it up.
  for (let opens = 0; opens < 2; opens += 1) {
    await visitor.goto(link ?? "");
    await expect(visitor.getByRole("heading", { level: 1, name: "You're invited" })).toBeVisible();
    await expect(visitor).toHaveURL(/\/auth\/invite$/); // the token's out of the address
  }
  await expect(visitor.getByLabel("Email")).toHaveValue(email);
  await visitor.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await visitor.getByRole("button", { name: "Create account" }).click();
  await expect(visitor.getByRole("heading", { level: 1, name: "Your account is ready" })).toBeVisible();
  await visitor.getByRole("link", { name: "Sign in", exact: true }).click();
  await expect(visitor.getByLabel("Email")).toHaveValue(email);
  await visitor.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await visitor.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(visitor).toHaveURL(/\/$/);
  const session = (await (await visitor.request.get("/api/auth/session")).json()) as { user: { roles: string[]; verified: boolean } };
  expect(session.user.roles).toContain("editor");
  expect(session.user.verified).toBe(true);

  // Staff now, so the admin waits for a second factor, then opens.
  await visitor.goto("/account");
  const app = visitor.getByRole("region", { name: "Authenticator app" });
  await app.getByRole("button", { name: "Set up" }).click();
  const setting = visitor.getByRole("dialog", { name: "Set up an authenticator app" });
  const key = (await setting.getByLabel("Your key").innerText()).replace(/\s/g, "");
  await setting.getByLabel("Code from your app").fill(totp(key));
  await setting.getByRole("button", { name: "Turn it on" }).click();
  await visitor.getByRole("button", { name: "I've saved them" }).click();
  await visitor.goto("/admin");
  await expect(visitor.getByRole("heading", { level: 1, name: /^Good (morning|afternoon|evening)$/ })).toBeVisible();
  await theirs.close();

  // Used, so it's gone from the list, and its person is in People.
  await page.reload();
  await expect(page.getByRole("table", { name: "Invites, newest first" }).or(page.getByText("No invite is waiting."))).toBeVisible();
  await expect(row).toHaveCount(0);
});

test("Resend ends the old link, and Revoke the new one", async ({ page, browser }) => {
  test.slow();
  await signedInAdmin(page);
  const email = someone();
  await invite(page, email, "Member");
  const [first] = await links(page.request, email);
  await page.getByRole("button", { name: `Resend the invite to ${email}` }).click();
  await expect(page.getByText(`Sent ${email} a new link.`, { exact: false })).toBeVisible();
  const second = (await links(page.request, email, 2)).find((each) => each !== first);

  const theirs = await browser.newContext();
  const visitor = await theirs.newPage();
  await visitor.goto(first ?? "");
  await expect(visitor.getByRole("heading", { level: 1, name: "This invite is over" })).toBeVisible();
  await visitor.goto(second ?? "");
  await expect(visitor.getByRole("heading", { level: 1, name: "You're invited" })).toBeVisible();
  await expect(visitor.getByLabel("Email")).toHaveValue(email);

  await page.getByRole("button", { name: `Revoke the invite to ${email}` }).click();
  await expect(page.getByText(`Revoked the invite to ${email}.`)).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: email })).toHaveCount(0);
  await visitor.goto(second ?? "");
  await expect(visitor.getByRole("heading", { level: 1, name: "This invite is over" })).toBeVisible();
  await theirs.close();
});

type Box = { x: number; y: number; width: number; height: number };
async function boxOf(locator: Locator, what: string): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}
const end = (box: Box) => box.x + box.width;
const foot = (box: Box) => box.y + box.height;

for (const [width, height] of [
  [1440, 900],
  [390, 844],
] as const) {
  test(`the Invites tab is drawn to its board at ${String(width)}`, async ({ page }, info) => {
    await page.setViewportSize({ width, height });
    await signedInAdmin(page);
    const email = someone();
    await invite(page, email);
    await theme(page, "vibrant-mindz", THEMES["vibrant-mindz"]);
    const card = page.getByRole("region", { name: "Invite someone" });
    const form = await boxOf(card, "the form's card");
    const address = await boxOf(card.getByRole("textbox", { name: "Email" }), "the address");
    const role = await boxOf(card.getByRole("combobox", { name: "Role" }), "the role");
    const send = await boxOf(card.getByRole("button", { name: "Send invite" }), "Send invite");
    expect.soft(address.x - form.x).toBeCloseTo(22 + 1, 0);
    expect.soft(role.width).toBeCloseTo(200, 0);
    expect.soft(send.height).toBeCloseTo(40, 0);
    if (width === 1440) {
      // One row: the address takes what's left, 12px between each, all ending on one line.
      expect.soft(role.x - end(address)).toBeCloseTo(12, 0);
      expect.soft(send.x - end(role)).toBeCloseTo(12, 0);
      expect.soft(foot(send)).toBeCloseTo(foot(address), 0);
      expect.soft(foot(role)).toBeCloseTo(foot(address), 0);
      expect.soft(form.x + form.width - end(send)).toBeCloseTo(22 + 1, 0);
    } else {
      expect.soft(address.width).toBeCloseTo(form.width - 2 * (22 + 1), 0);
    }
    const table = page.getByRole("group", { name: "Invites" });
    expect.soft((await boxOf(table, "the list")).y - foot(form)).toBeCloseTo(16, 0);
    const note = page.getByText("Fans don't need an invite while sign-up is open", { exact: false });
    expect.soft((await boxOf(note, "the note")).y - foot(await boxOf(table, "the list"))).toBeCloseTo(14, 0);
    expect.soft(await note.evaluate((found) => getComputedStyle(found).fontSize)).toBe("13px");
    // The dates keep to two lines, and the table keeps its roles however its rows are drawn.
    const row = page.getByRole("row").filter({ hasText: email });
    const named = await boxOf(row.getByText(email), "the name");
    const pill = await boxOf(row.getByText("Editor"), "the role's pill");
    const dates = await boxOf(row.getByText(/^Sent /).first(), "the dates");
    expect.soft(dates.height).toBeLessThanOrEqual(44);
    expect.soft(await page.getByRole("columnheader").allInnerTexts()).toHaveLength(4);
    if (width === 1440) {
      // The address stands on the row's middle, as its pill does.
      expect.soft(named.y + named.height / 2 - (pill.y + pill.height / 2)).toBeCloseTo(0, 0);
    } else {
      // Each invite is a block (VM Website's IV11): who, with the role at its right; the dates; the
      // two buttons; 16px in, 14 above and below, 10 between; nothing out of sight to the side.
      const list = await boxOf(table, "the list");
      const block = await boxOf(row, "the invite");
      const who = await boxOf(row.getByRole("cell").first(), "who it's for");
      const resend = await boxOf(row.getByRole("button", { name: `Resend the invite to ${email}` }), "Resend");
      const revoke = await boxOf(row.getByRole("button", { name: `Revoke the invite to ${email}` }), "Revoke");
      expect.soft(named.x - block.x).toBeCloseTo(16, 0);
      expect.soft(end(block) - end(pill)).toBeCloseTo(16, 0);
      expect.soft(pill.height).toBeCloseTo(24, 0); // a short name on one line, as at 1440
      expect.soft(who.y - block.y).toBeGreaterThanOrEqual(14);
      expect.soft(who.y - block.y).toBeLessThanOrEqual(15); // the line between invites
      const given = await boxOf(row.getByRole("cell").nth(1), "the role's cell");
      const when = await boxOf(row.getByRole("cell").nth(2), "the dates' cell");
      // Under the taller of the two: this inviter has no name, so who it's for is one line.
      expect.soft(when.y - Math.max(foot(who), foot(given))).toBeCloseTo(10, 0);
      expect.soft(resend.y - foot(when)).toBeCloseTo(10, 0);
      expect.soft(foot(block) - foot(resend)).toBeCloseTo(14, 0);
      expect.soft(resend.x).toBeCloseTo(named.x, 0);
      expect.soft(revoke.y).toBeCloseTo(resend.y, 0);
      expect.soft(end(revoke)).toBeLessThan(end(list));
      expect.soft(await table.locator("thead").evaluate((found) => found.getBoundingClientRect().height)).toBeLessThanOrEqual(1);
      expect.soft(await table.locator(".mf-table-scroll").evaluate((found) => found.scrollWidth - found.clientWidth)).toBe(0);
    }
    expect.soft(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.screenshot({ path: info.outputPath(`invites-${String(width)}.png`), fullPage: true });
  });
}

test("a role's long name leaves the address its room on a phone", async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 });
  // As long as a role's name may be (120), with one word wider than half the card.
  const long = "Supercalifragilisticexpialidociousness ".repeat(4).slice(0, 120).trim();
  await page.route("**/api/auth/admin/roles", async (route) => {
    const answer = await route.fetch();
    const body = (await answer.json()) as { roles: { id: string; name: string }[] };
    await route.fulfill({ response: answer, json: { ...body, roles: body.roles.map((role) => (role.id === "editor" ? { ...role, name: long } : role)) } });
  });
  await signedInAdmin(page);
  const email = someone();
  await invite(page, email, long);
  const row = page.getByRole("row").filter({ hasText: email });
  const block = await boxOf(row, "the invite");
  const inside = block.width - 2 * 16;
  const who = await boxOf(row.getByRole("cell").first(), "who it's for");
  const pill = await boxOf(row.locator(".mf-pill"), "the role's pill");
  expect.soft(who.width).toBeGreaterThanOrEqual(inside / 2 - 12);
  expect.soft(pill.x).toBeGreaterThanOrEqual(end(who) + 12 - 1);
  expect.soft(end(block) - end(pill)).toBeGreaterThanOrEqual(16 - 1);
  // Its words all show: they wrap in the pill, and none runs out of it.
  expect.soft(await row.locator(".mf-pill").evaluate((found) => found.scrollWidth - found.clientWidth)).toBe(0);
  expect.soft(pill.height).toBeGreaterThan(24);
  expect.soft(await page.locator(".mf-table-scroll").evaluate((found) => found.scrollWidth - found.clientWidth)).toBe(0);
  await page.screenshot({ path: info.outputPath("invites-390-long-role.png"), fullPage: true });
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`axe finds nothing serious on the Invites tab and the invitee's page in ${name}`, async ({ page, browser }, info) => {
    test.slow();
    await signedInAdmin(page);
    const email = someone();
    await invite(page, email);
    await theme(page, name, canvas);
    expect(await axe(page), "the tab").toEqual([]);

    const [link] = await links(page.request, email);
    const theirs = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const visitor = await theirs.newPage();
    await visitor.goto(link ?? "");
    await expect(visitor.getByLabel("Password", { exact: true })).toBeVisible();
    await theme(visitor, name, canvas);
    expect(await axe(visitor), "the invitee's page").toEqual([]);
    expect(await visitor.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await visitor.screenshot({ path: info.outputPath(`accept-390-${name}.png`), fullPage: true });
    await visitor.setViewportSize({ width: 1440, height: 900 });
    await visitor.screenshot({ path: info.outputPath(`accept-1440-${name}.png`), fullPage: true });
    // Its address got an account since: the form gives way to a page of its own.
    await visitor.setViewportSize({ width: 390, height: 844 });
    await visitor.route("**/api/auth/invites/accept", (route) =>
      route.fulfill({ status: 409, contentType: "application/problem+json", json: { code: "auth.invite_has_account", status: 409, title: "Conflict", detail: "" } }),
    );
    await visitor.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await visitor.getByRole("button", { name: "Create account" }).click();
    await expect(visitor.getByRole("heading", { level: 1, name: "You have an account" })).toBeFocused();
    expect(await axe(visitor), "an address with an account").toEqual([]);
    expect.soft((await boxOf(visitor.getByRole("link", { name: "Sign in", exact: true }), "Sign in")).height).toBeGreaterThanOrEqual(44);
    await visitor.screenshot({ path: info.outputPath(`has-account-390-${name}.png`), fullPage: true });
    await visitor.goto("/auth/invite?token=old");
    await expect(visitor.getByRole("heading", { level: 1, name: "This invite is over" })).toBeVisible();
    await theme(visitor, name, canvas);
    expect(await axe(visitor), "an invite that's over").toEqual([]);
    await theirs.close();
  });
}
