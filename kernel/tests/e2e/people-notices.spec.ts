// The People page's two notices in Chromium: a reminder reaches a person's mail only once it's
// sent from the dialog that names them, its link leads to where a second factor is set up, and
// "See who" lands on the list of people who never confirmed their email. The database is shared,
// so the counts are whatever the other specs' accounts make them.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { randomBytes } from "node:crypto";

import { PASSWORD, THEMES, axe, closeNotes, makeUser, signInTo, theme } from "./support";

async function mailed(request: APIRequestContext, to: string): Promise<string[]> {
  const answer = await request.get(`/api/_test/mail?to=${encodeURIComponent(to)}`);
  return ((await answer.json()) as { messages: { text: string }[] }).messages.map((message) => message.text);
}

test("a reminder is sent only from the dialog that names who gets it, and its link leads to the setup", async ({ page, browser }) => {
  const admin = await makeUser(page.request, "notices", { totp: true, roles: ["member", "admin"] });
  const editor = await makeUser(page.request, "unfinished", { roles: ["member", "editor"] });
  await signInTo(page, admin, "/admin/people");
  const send = page.getByRole("button", { name: "Send a reminder" });
  await expect(page.getByText(/of your staff (hasn't|haven't) set up a second factor/)).toBeVisible();
  await send.click();
  const dialog = page.getByRole("dialog", { name: "Send a reminder" });
  await expect(dialog.getByText(editor.email)).toBeVisible();
  for (const [name, canvas] of Object.entries(THEMES)) {
    await theme(page, name, canvas);
    expect(await axe(page), name).toEqual([]);
  }
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(send).toBeFocused();
  expect(await mailed(page.request, editor.email)).toEqual([]);

  await send.click();
  await dialog.getByRole("button", { name: /^Send \d+ emails?$/ }).click();
  await expect(page.getByText(/^Sent \d+ reminders?\.$/)).toBeVisible();
  await expect.poll(async () => (await mailed(page.request, editor.email)).length).toBe(1);
  const [text = ""] = await mailed(page.request, editor.email);
  const link = /https?:\S+/.exec(text)?.[0] ?? "";

  const theirs = await (await browser.newContext()).newPage();
  await theirs.goto(link);
  await theirs.getByLabel("Email").fill(editor.email);
  await theirs.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await theirs.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(theirs).toHaveURL(/\/account\?needs=second-factor$/);
  await expect(theirs.getByText(/second factor/).first()).toBeVisible();
  await expect(theirs.getByRole("button", { name: /passkey/i }).first()).toBeVisible();
});

test("See who lists only the people who never confirmed, and Show everyone goes back", async ({ page }) => {
  const admin = await makeUser(page.request, "notices", { totp: true, roles: ["member", "admin"] });
  const email = `unconfirmed-${randomBytes(5).toString("hex")}@mechframe.test`;
  const made = await page.request.post("/api/_test/users", { data: { email, password: PASSWORD, verified: false } });
  expect(made.status()).toBe(201);
  await signInTo(page, admin, "/admin/people");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("link", { name: "See who" }).click();
  const line = page.locator("#unconfirmed");
  await expect(line).toBeFocused();
  await expect(line).toBeInViewport();
  const table = page.getByRole("table", { name: "People who haven't confirmed their email, newest first" });
  await expect(table.getByText(email)).toBeVisible();
  await expect(table.getByText(admin.email)).toHaveCount(0);
  await closeNotes(page);
  for (const [name, canvas] of Object.entries(THEMES)) {
    await theme(page, name, canvas);
    expect(await axe(page), name).toEqual([]);
  }
  await page.getByRole("button", { name: "Show everyone" }).click();
  await expect(page.getByRole("table", { name: "People, newest first" }).getByText(admin.email)).toBeVisible();
  await expect(page.getByRole("searchbox", { name: "Search by name or email" })).toBeFocused();
});
