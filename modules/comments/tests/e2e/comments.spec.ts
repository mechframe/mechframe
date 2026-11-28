// Comments in a browser (`dev plans/contracts/comments.md` §7): a guest writes a comment
// under a live post and is told it waits; an editor approves it on Comments to approve,
// whose row says so; then the comment shows under the post with its heart. The section
// and the queue have nothing serious for axe, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { PASSWORD, THEMES, axe, makeUser, theme, totp } from "../../../../kernel/tests/e2e/support";

/** The kernel's bot check wants a form filled for three seconds (hook 5). */
const FILL_MS = 3_200;

async function signInEditor(page: Page): Promise<void> {
  await page.goto("/");
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const editor = await makeUser(page.request, "comments-editor", { totp: true, roles: ["member", "editor"] });
  const signed = await page.request.post("/api/auth/sign-in", { headers, data: { email: editor.email, password: PASSWORD } });
  expect(signed.status(), await signed.text()).toBe(200);
  const { challenge } = (await signed.json()) as { challenge: string };
  const second = await page.request.post("/api/auth/sign-in/second-factor", { headers, data: { challenge, totp: totp(editor.totp) } });
  expect(second.status(), await second.text()).toBe(200);
}

/** A post an editor writes and publishes over the API, the editor signed out after: its path. */
async function livePost(page: Page): Promise<string> {
  await signInEditor(page);
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const slug = `talk-${randomBytes(4).toString("hex")}`;
  const made = await page.request.post("/api/blog/admin/posts", { headers, data: { title: "Catalyst is out", slug, body: "Words." } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  const published = await page.request.post(`/api/blog/admin/posts/${id}/publish`, { headers, data: {} });
  expect(published.status(), await published.text()).toBe(200);
  await page.context().clearCookies();
  return `/blog/${slug}`;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a guest's comment waits, an editor approves it, and it shows (${name})`, async ({ page }) => {
    const path = await livePost(page);
    const words = `Loved it ${randomBytes(3).toString("hex")}`;
    await page.goto(path);
    await theme(page, name, canvas);
    const section = page.getByRole("region", { name: "Comments" });
    const form = section.getByRole("form", { name: "Add a comment" });
    await expect(form).toBeVisible();
    await expect(section.getByRole("group", { name: "Sort comments" }).getByRole("button", { name: "Top" })).toHaveAttribute("aria-pressed", "true");
    expect(await axe(page)).toEqual([]);

    await form.getByLabel("Your comment").fill(words);
    await form.getByLabel("Name").fill("Ama");
    await form.getByRole("textbox", { name: /^Email/ }).fill(`ama-${randomBytes(3).toString("hex")}@example.test`);
    await page.waitForTimeout(FILL_MS);
    await form.getByRole("button", { name: "Post comment" }).click();
    await expect(form.getByText("Thanks. Your comment shows once a moderator approves it.")).toBeVisible();
    await expect(section.getByText(words)).toHaveCount(0);

    await signInEditor(page);
    await page.goto("/admin/comments");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "Comments to approve" })).toBeVisible();
    await expect(page.getByText("Comments are waiting for approval")).toBeVisible();
    const row = page.getByRole("listitem").filter({ hasText: words });
    await expect(row.getByText("Guests always wait for approval")).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await row.getByRole("button", { name: "Approve" }).click();
    await expect(row.getByText("Approved. It shows on the page.")).toBeVisible();

    await page.context().clearCookies();
    await page.goto(path);
    await theme(page, name, canvas);
    const comment = page.getByRole("article", { name: "Ama's comment" }).filter({ hasText: words });
    await expect(comment).toBeVisible();
    await expect(comment.getByRole("button", { name: "Love, 0" })).toBeVisible();
    await expect(comment.getByRole("button", { name: "Reply" })).toBeVisible();
    await expect(comment.getByRole("button", { name: "Report" })).toBeVisible();
    expect(await axe(page)).toEqual([]);
  });
}
