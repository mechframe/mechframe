// Community in three browsers (`dev plans/contracts/community.md` §9): an editor opens a
// channel on Channels; a visitor reading it is asked to join; a member's message reaches the
// visitor's page through the live socket, with no reload, and so does its edit. The Channels
// screen, its New channel card and both pages have nothing serious for axe, in both themes.
// Then one member with two tabs (`community-unread.md` §7): what another writes in a channel
// neither shows is counted in both, and read in one it's read in the other.
// Then pins (`community-pins.md` §7): an artist pins in the channel only artists post in, and a
// visitor's page has the button and the list as it's pinned, and as it's taken off.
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

  test(`a channel's unread count grows live and goes in every tab once it's read (${name})`, async ({ page, browser }) => {
    const [talk, art] = [`talk-${randomBytes(3).toString("hex")}`, `art-${randomBytes(3).toString("hex")}`];
    await page.goto("/");
    const editor = await makeUser(page.request, "community-editor", { totp: true, roles: ["member", "editor"] });
    await signInTo(page, editor, "/admin/community");
    const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
    const write = async (path: string, data: object) => {
      const answer = await page.request.post(`/api/community${path}`, { headers, data });
      expect(answer.status(), await answer.text()).toBe(201);
      return (await answer.json()) as { id: string };
    };
    for (const slug of [talk, art]) await write("/admin/channels", { slug });
    const root = await write(`/channels/${talk}/messages`, { body: "Before they came" });

    const members = await browser.newContext();
    const first = await members.newPage();
    await first.goto("/");
    const made = await makeUser(first.request, "community-reader");
    const signed = await first.request.post("/api/auth/sign-in", { headers, data: { email: made.email, password: PASSWORD } });
    expect(signed.status(), await signed.text()).toBe(200);
    // Chrome puts a space between a flex row's parts, so before the comma too.
    const row = (tab: Page, accessible: string) =>
      tab.getByRole("navigation", { name: "Channels" }).getByRole("link", { name: new RegExp(`^${accessible.replace(",", " ?,")}$`) });

    // They open #talk for the first time, which counts nothing, then leave it for #art in two tabs.
    const opened = first.waitForResponse((answer) => answer.url().endsWith(`/channels/${talk}/read`));
    await first.goto(`/community/${talk}`);
    expect((await opened).status()).toBe(204);
    await watching(first, `/community/${art}`, art);
    const second = await members.newPage();
    await watching(second, `/community/${art}`, art);
    for (const tab of [first, second]) await expect(row(tab, talk)).toBeVisible();

    // Two messages there are counted in both tabs as they're sent; a thread's reply isn't.
    await write(`/channels/${talk}/messages`, { body: "One" });
    await write(`/channels/${talk}/messages`, { body: "In the thread", thread: root.id });
    await write(`/channels/${talk}/messages`, { body: "Two" });
    for (const tab of [first, second]) await expect(row(tab, `${talk}, 2 unread`)).toBeVisible();
    await theme(first, name, canvas);
    expect(await axe(first)).toEqual([]);

    // A third, deleted before they see it, is taken off the count.
    const third = await write(`/channels/${talk}/messages`, { body: "Three" });
    for (const tab of [first, second]) await expect(row(tab, `${talk}, 3 unread`)).toBeVisible();
    expect((await page.request.delete(`/api/community/messages/${third.id}`, { headers })).status()).toBe(204);
    for (const tab of [first, second]) await expect(row(tab, `${talk}, 2 unread`)).toBeVisible();

    // Opened in a window too short to show its newest message, it isn't read yet.
    const usual = first.viewportSize() ?? { width: 1280, height: 720 };
    await first.setViewportSize({ width: usual.width, height: 480 });
    await row(first, `${talk}, 2 unread`).click();
    const feed = first.getByRole("list", { name: `Messages in #${talk}` }).getByRole("listitem");
    await expect(feed).toHaveText([/Before they came/, /^New$/, /One/, /Two/]);
    await expect(feed.last()).not.toBeInViewport();
    await expect(row(first, `${talk}, 2 unread`)).toBeVisible();

    // Once it shows, it's read in both tabs; "New" is over the first they hadn't read.
    await feed.last().scrollIntoViewIfNeeded();
    for (const tab of [first, second]) await expect(row(tab, talk)).toBeVisible();
    await first.setViewportSize(usual);
    expect(await axe(first)).toEqual([]);

    // It stays read: another visit has no count and no line.
    await first.reload();
    await expect(feed).toHaveText([/Before they came/, /One/, /Two/]);
    await expect(row(first, talk)).toBeVisible();
    await members.close();
  });

  test(`an artist's pin reaches a visitor's page live, and goes as it's taken off (${name})`, async ({ page, browser }) => {
    const slug = `news-${randomBytes(3).toString("hex")}`;
    const role = `artist-${randomBytes(3).toString("hex")}`;
    const words = `Doors at 8, ${randomBytes(3).toString("hex")}`;

    // An admin makes the role and the channel only its holders post in.
    await page.goto("/");
    const admin = await makeUser(page.request, "community-admin", { totp: true, roles: ["member", "admin"] });
    await signInTo(page, admin, "/admin/community");
    const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
    for (const [path, data] of [
      ["/api/auth/admin/roles", { id: role, name: role, permissions: [] }],
      ["/api/community/admin/channels", { slug, post: "roles", post_roles: [role] }],
    ] as const) {
      const made = await page.request.post(path, { headers, data });
      expect(made.status(), await made.text()).toBe(201);
    }

    // An artist writes in it, and a visitor reads it with nothing pinned.
    const artists = await browser.newContext();
    const artist = await artists.newPage();
    await artist.goto("/");
    const made = await makeUser(artist.request, "community-artist", { roles: ["member", role] });
    const signed = await artist.request.post("/api/auth/sign-in", { headers, data: { email: made.email, password: PASSWORD } });
    expect(signed.status(), await signed.text()).toBe(200);
    await watching(artist, `/community/${slug}`, slug);
    await theme(artist, name, canvas);
    const box = artist.getByRole("textbox", { name: `Message #${slug}` });
    await box.fill(words);
    await box.press("Enter");
    const mine = artist.getByRole("list", { name: `Messages in #${slug}` }).getByRole("listitem").filter({ hasText: words });
    await expect(mine).toBeVisible();

    const visitors = await browser.newContext();
    const visitor = await visitors.newPage();
    await watching(visitor, `/community/${slug}`, slug);
    await theme(visitor, name, canvas);
    const theirs = visitor.getByRole("list", { name: `Messages in #${slug}` }).getByRole("listitem").filter({ hasText: words });
    await expect(theirs).toBeVisible();
    const button = (tab: Page) => tab.getByRole("button", { name: /^Pinned ?, 1 message$/ });
    const list = (tab: Page) => tab.getByRole("region", { name: "Pinned messages" });
    await expect(button(visitor)).toHaveCount(0);
    await expect(theirs.getByRole("button", { name: "Pin" })).toHaveCount(0);

    // Pinned: the visitor's page has the button and the mark with no reload, and the list has it.
    await mine.getByRole("button", { name: "Pin", exact: true }).click();
    await expect(mine.getByRole("button", { name: "Unpin" })).toBeVisible();
    await expect(button(artist)).toBeVisible();
    await expect(button(visitor)).toBeVisible();
    await expect(theirs.getByText("Pinned", { exact: true })).toBeVisible();
    await button(visitor).click();
    await expect(list(visitor).getByRole("heading", { name: "Pinned messages" })).toBeFocused();
    await expect(list(visitor).getByRole("listitem")).toHaveText([new RegExp(words)]);
    expect(await axe(visitor)).toEqual([]);
    await list(visitor).getByRole("button", { name: "Show in the channel" }).click();
    await expect(list(visitor)).toHaveCount(0);
    await expect(theirs).toBeFocused();
    await button(visitor).click();

    // The artist takes it off in their own list: the visitor's open list empties, still open.
    await button(artist).click();
    expect(await axe(artist)).toEqual([]);
    await list(artist).getByRole("button", { name: "Unpin" }).click();
    for (const tab of [artist, visitor]) await expect(list(tab).getByText("Nothing is pinned here now.")).toBeVisible();
    await expect(theirs.getByText("Pinned", { exact: true })).toHaveCount(0);
    expect(await axe(visitor)).toEqual([]);
    await artist.keyboard.press("Escape");
    await expect(box).toBeFocused();
    await expect(artist.getByRole("button", { name: /^Pinned/ })).toHaveCount(0);

    await artists.close();
    await visitors.close();
  });
}
