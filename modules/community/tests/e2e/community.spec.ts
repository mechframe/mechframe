// Community in three browsers (`dev plans/contracts/community.md` §9): an editor opens a
// channel on Channels; a visitor reading it is asked to join; a member's message reaches the
// visitor's page through the live socket, with no reload, and so does its edit. The Channels
// screen, its New channel card and both pages have nothing serious for axe, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { PASSWORD, THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// Three browsers, an admin's sign-in and five axe runs: 10 seconds in CI, 24 on a PC, past the usual 30 on a busy one.
test.describe.configure({ timeout: 90_000 });

/** `path`, once its live socket has asked to watch `slug`. The frame is listened for from the socket's
 * first moment: the page can send it before it has finished loading, and one waited for after was
 * missed for good. */
async function watching(page: Page, path: string, slug: string): Promise<void> {
  let asked = false;
  page.on("websocket", (socket) => {
    if (!socket.url().includes("/api/community/live")) return;
    socket.on("framesent", (frame) => {
      if (String(frame.payload).includes(`"watch":"${slug}"`)) asked = true;
    });
  });
  await page.goto(path);
  await expect.poll(() => asked, { message: `the live socket watches #${slug}`, timeout: 15_000 }).toBe(true);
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
    const form = page.getByRole("region", { name: "New channel" });
    await form.getByRole("textbox", { name: "Name" }).fill(slug);
    await form.getByRole("textbox", { name: "Topic" }).fill("Say hello");
    expect(await axe(page)).toEqual([]);
    await form.getByRole("button", { name: "Open the channel" }).click();
    await expect(page.getByRole("list", { name: "Channels" }).getByText(`#${slug}`)).toBeVisible();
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
    const box = member.getByRole("textbox", { name: `Message #${slug}` });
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
