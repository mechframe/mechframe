// Direct messages in two browsers (`dev plans/contracts/community-dms.md` §6): a member opens
// another's card from their name on a message in a channel and messages them; the other, on
// their inbox, sees the conversation arrive unread through the live socket with no reload,
// opens it and reads it. The inbox, the conversation and Community with its Messages button
// have nothing serious for axe, in both themes. And the v1.0 gate's row: `/community`'s first
// view, a visitor's and a member's, has nothing serious for axe either.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { PASSWORD, THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// Two or three browsers each, with a channel opened first: 4 to 11 seconds in CI, 10 to 26 on a PC,
// past the usual 30 on a busy one.
test.describe.configure({ timeout: 90_000 });

/** A member signed in through the API in `page`'s own browser. */
async function member(page: Page, name: string): Promise<void> {
  await page.goto("/");
  const made = await makeUser(page.request, name);
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const signed = await page.request.post("/api/auth/sign-in", { headers, data: { email: made.email, password: PASSWORD } });
  expect(signed.status(), await signed.text()).toBe(200);
}

/** A channel of its own, opened by an editor on Channels: the e2e database has none seeded. */
async function opened(page: Page): Promise<string> {
  const slug = `dm-${randomBytes(3).toString("hex")}`;
  await page.goto("/");
  const editor = await makeUser(page.request, "dm-editor", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/community");
  await page.getByRole("button", { name: "New channel" }).click();
  const form = page.getByRole("region", { name: "New channel" });
  await form.getByRole("textbox", { name: "Name" }).fill(slug);
  await form.getByRole("button", { name: "Open the channel" }).click();
  await expect(page.getByRole("list", { name: "Channels" }).getByText(`#${slug}`)).toBeVisible();
  return slug;
}

/** `path`, once its live socket is open. */
async function live(page: Page, path: string): Promise<void> {
  const opened = page.waitForEvent("websocket", { predicate: (socket) => socket.url().includes("/api/community/live") });
  await page.goto(path);
  await opened;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`/community's first view has nothing serious for axe (${name})`, async ({ page, browser }) => {
    await page.goto("/community");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "Community", level: 1 })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Channels" })).toBeVisible();
    expect(await axe(page)).toEqual([]);

    const members = await browser.newContext();
    const signedIn = await members.newPage();
    await member(signedIn, "community-first-view");
    await live(signedIn, "/community");
    await theme(signedIn, name, canvas);
    await expect(signedIn.getByRole("link", { name: "Messages" })).toBeVisible();
    expect(await axe(signedIn)).toEqual([]);
    await members.close();
  });

  test(`a direct message reaches the other's inbox live (${name})`, async ({ page, browser }) => {
    const slug = await opened(page);
    const said = `Hello from ${randomBytes(3).toString("hex")}`;
    const words = `Just you and me ${randomBytes(3).toString("hex")}`;

    // The one to be messaged says something in the channel, then waits on their inbox.
    const theirs = await browser.newContext();
    const other = await theirs.newPage();
    await member(other, "dm-other");
    await live(other, `/community/${slug}`);
    const box = other.getByRole("textbox", { name: `Message #${slug}` });
    await box.fill(said);
    await box.press("Enter");
    await expect(other.getByText(said, { exact: true })).toBeVisible();
    await live(other, "/community/messages");
    await theme(other, name, canvas);
    await expect(other.getByText(/No messages yet\. Message someone from their name in/)).toBeVisible();
    expect(await axe(other)).toEqual([]);

    // A member opens their card from their name on that message, and messages them.
    const mine = await browser.newContext();
    const writer = await mine.newPage();
    await member(writer, "dm-writer");
    await live(writer, `/community/${slug}`);
    await theme(writer, name, canvas);
    const message = writer.getByRole("listitem").filter({ hasText: said });
    const theirName = message.locator(".mf-community-name-button");
    await theirName.click();
    await expect(theirName).toHaveAttribute("aria-expanded", "true");
    const card = message.locator(".mf-community-person-card");
    await expect(card).toBeVisible();
    expect(await axe(writer)).toEqual([]);
    await card.getByRole("button", { name: "Message" }).click();
    await expect(writer).toHaveURL(/\/community\/messages\/[0-9a-f-]{36}$/);
    const write = writer.getByRole("textbox", { name: /^Message / });
    await write.fill(words);
    await write.press("Enter");
    await expect(writer.getByText(words, { exact: true })).toBeVisible();
    await expect(write).toHaveValue("");
    expect(await axe(writer)).toEqual([]);

    // The other's inbox has it, unread, with no reload; opened, it's read.
    const row = other.getByRole("navigation", { name: "Conversations" }).getByRole("link", { name: /, unread/ });
    await expect(row).toContainText(words);
    expect(await axe(other)).toEqual([]);
    await row.click();
    await expect(other.getByRole("list", { name: /^Messages with / }).getByText(words, { exact: true })).toBeVisible();
    await expect(other.getByRole("navigation", { name: "Conversations" }).getByRole("link", { name: /, unread/ })).toHaveCount(0);
    expect(await axe(other)).toEqual([]);

    await theirs.close();
    await mine.close();
  });
}
