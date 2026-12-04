// Community in three browsers (`dev plans/contracts/community.md` §9): an editor opens a
// channel on Channels; a visitor reading it is asked to join; a member's message reaches the
// visitor's page through the live socket, with no reload, and so does its edit. The Channels
// screen, its dialog and both pages have nothing serious for axe, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page, type WebSocket } from "@playwright/test";

import { PASSWORD, THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

/** The page's live socket, once it has asked to watch `slug`. */
async function watching(page: Page, path: string, slug: string): Promise<WebSocket> {
  const opened = page.waitForEvent("websocket", { predicate: (socket) => socket.url().includes("/api/community/live") });
  await page.goto(path);
  const socket = await opened;
  await socket.waitForEvent("framesent", { predicate: (frame) => String(frame.payload).includes(`"watch":"${slug}"`) });
  return socket;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a member's message and its edit reach a visitor's page live (${name})`, async ({ page, browser }) => {
    const slug = `talk-${randomBytes(3).toString("hex")}`;
    const words = `Hello from ${randomBytes(3).toString("hex")}`;

    // An editor opens the channel on Channels.
    await page.goto("/");
    const editor = await makeUser(page.request, "community-editor", { totp: true, roles: ["member", "editor"] });
    await signInTo(page, editor, "/admin/community");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "Channels", level: 1 })).toBeVisible();
    await page.getByRole("button", { name: "New channel" }).click();
    const dialog = page.getByRole("dialog", { name: "New channel" });
    await dialog.getByRole("textbox", { name: "Name" }).fill(slug);
    await dialog.getByRole("textbox", { name: "Topic" }).fill("Say hello");
    expect(await axe(page)).toEqual([]);
    await dialog.getByRole("button", { name: "Open the channel" }).click();
    await expect(page.getByRole("list", { name: "Channels, in order" }).getByText(`#${slug}`)).toBeVisible();
    expect(await axe(page)).toEqual([]);

    // A visitor reads it in a browser of their own, and is asked to join.
    const visitors = await browser.newContext();
    const visitor = await visitors.newPage();
    await watching(visitor, `/community/${slug}`, slug);
    await theme(visitor, name, canvas);
    await expect(visitor.getByRole("heading", { name: `#${slug}` })).toBeVisible();
    await expect(visitor.getByText(`Join free to chat in #${slug}.`)).toBeVisible();
    await expect(visitor.getByText("No messages yet.")).toBeVisible();
    expect(await axe(visitor)).toEqual([]);

    // A member writes in a third; the visitor's page shows it as it's sent.
    const members = await browser.newContext();
    const member = await members.newPage();
    await member.goto("/");
    const made = await makeUser(member.request, "community-member");
    const headers = { Origin: new URL(member.url()).origin, "Sec-Fetch-Site": "same-origin" };
    const signed = await member.request.post("/api/auth/sign-in", { headers, data: { email: made.email, password: PASSWORD } });
    expect(signed.status(), await signed.text()).toBe(200);
    await watching(member, `/community/${slug}`, slug);
    await theme(member, name, canvas);
    const box = member.getByRole("combobox", { name: `Message #${slug}` });
    await box.fill(words);
    await box.press("Enter");
    await expect(member.getByText(words, { exact: true })).toBeVisible();
    await expect(box).toHaveValue("");
    await expect(visitor.getByText(words, { exact: true })).toBeVisible();
    expect(await axe(member)).toEqual([]);

    // The member edits it; the visitor's page has the new words, marked edited.
    const mine = member.getByRole("listitem").filter({ hasText: words });
    await mine.getByRole("button", { name: "Edit" }).click();
    await member.getByRole("textbox", { name: "Edit your message" }).fill(`${words}, edited`);
    await member.getByRole("button", { name: "Save" }).click();
    await expect(visitor.getByText(`${words}, edited`, { exact: true })).toBeVisible();
    await expect(visitor.getByText("(edited)")).toBeVisible();
    expect(await axe(visitor)).toEqual([]);

    await visitors.close();
    await members.close();
  });
}
