// The Moderation queue in a browser (decision 0078; `dev plans/contracts/moderation-queue.md`
// §7): a guest's comment, approved, is reported by a member; an editor finds it in the queue
// with the reason and the words, hides it at one click, and finds it on Handled with its line.
// The queue has nothing serious for axe, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { PASSWORD, THEMES, axe, makeUser, theme, totp } from "./support";

/** The kernel's bot check wants a form filled for three seconds (hook 5). */
const FILL_MS = 3_200;

function same(page: Page): Record<string, string> {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

async function signInEditor(page: Page): Promise<void> {
  await page.goto("/");
  const editor = await makeUser(page.request, "moderation-editor", { totp: true, roles: ["member", "editor"] });
  const signed = await page.request.post("/api/auth/sign-in", { headers: same(page), data: { email: editor.email, password: PASSWORD } });
  expect(signed.status(), await signed.text()).toBe(200);
  const { challenge } = (await signed.json()) as { challenge: string };
  const second = await page.request.post("/api/auth/sign-in/second-factor", { headers: same(page), data: { challenge, totp: totp(editor.totp) } });
  expect(second.status(), await second.text()).toBe(200);
}

/** A live post an editor publishes over the API: its path. The editor stays signed in. */
async function livePost(page: Page): Promise<string> {
  await signInEditor(page);
  const slug = `reported-${randomBytes(4).toString("hex")}`;
  const made = await page.request.post("/api/blog/admin/posts", { headers: same(page), data: { title: "Catalyst is out", slug, body: "Words." } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  const published = await page.request.post(`/api/blog/admin/posts/${id}/publish`, { headers: same(page), data: {} });
  expect(published.status(), await published.text()).toBe(200);
  return `/blog/${slug}`;
}

/** A member, signed in on a request context of their own, reports the comment. */
async function report(request: APIRequestContext, origin: string, id: string): Promise<void> {
  const member = await makeUser(request, "moderation-reporter");
  const headers = { Origin: origin, "Sec-Fetch-Site": "same-origin" };
  const signed = await request.post("/api/auth/sign-in", { headers, data: { email: member.email, password: PASSWORD } });
  expect(signed.status(), await signed.text()).toBe(200);
  const reported = await request.post("/api/kernel/moderation/reports", {
    headers,
    data: { target: { type: "comments.comment", id }, reason: "harassment" },
  });
  expect(reported.status(), await reported.text()).toBe(202);
}

/** Where an element sits, in CSS pixels. */
async function box(page: Page, selector: string): Promise<{ top: number; bottom: number }> {
  const found = await page.locator(selector).first().boundingBox();
  expect(found, selector).not.toBeNull();
  return { top: found?.y ?? 0, bottom: (found?.y ?? 0) + (found?.height ?? 0) };
}

/** VM Website's board check of #202 (Q5 to Q7), measured: 22px from the attention to the
 * tabs, the side column's top level with the tabs, a rule above each filter and each action,
 * and at 390 the reports' card 38px above Filters. */
async function boardSpacing(page: Page): Promise<void> {
  await page.setViewportSize({ width: 1440, height: 900 });
  const attention = await box(page, ".mf-moderation-page > .mf-attention");
  const tabs = await box(page, ".mf-moderation-main [role=tablist]");
  const filters = await box(page, ".mf-moderation-aside .mf-card");
  expect(Math.round(tabs.top - attention.bottom)).toBe(22);
  expect(Math.round(filters.top)).toBe(Math.round(tabs.top));
  for (const rows of [".mf-moderation-filters > div", ".mf-moderation-legend > div"]) {
    const widths = await page.locator(rows).evaluateAll((each) => each.map((row) => getComputedStyle(row).borderTopWidth));
    expect(widths.length).toBeGreaterThan(0);
    expect(new Set(widths)).toEqual(new Set(["1px"]));
  }
  await page.setViewportSize({ width: 390, height: 844 });
  const card = await box(page, ".mf-moderation-main .mf-card");
  const side = await box(page, ".mf-moderation-aside .mf-card");
  expect(Math.round(side.top - card.bottom)).toBe(38);
  await page.setViewportSize({ width: 1440, height: 900 });
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a reported comment is hidden from the Moderation queue (${name})`, async ({ page, playwright, baseURL }) => {
    const path = await livePost(page);
    await page.context().clearCookies();
    const words = `Rude words ${randomBytes(3).toString("hex")}`;
    await page.goto(path);
    const form = page.getByRole("region", { name: "Comments" }).getByRole("form", { name: "Add a comment" });
    await form.getByLabel("Your comment").fill(words);
    await form.getByLabel("Name").fill("Sam");
    await form.getByRole("textbox", { name: /^Email/ }).fill(`sam-${randomBytes(3).toString("hex")}@example.test`);
    await page.waitForTimeout(FILL_MS);
    await form.getByRole("button", { name: "Post comment" }).click();
    await expect(form.getByText("Thanks. Your comment shows once a moderator approves it.")).toBeVisible();

    await signInEditor(page);
    const waiting = await page.request.get("/api/comments/admin?status=waiting");
    const { items } = (await waiting.json()) as { items: { id: string; body: string }[] };
    const comment = items.find((item) => item.body === words);
    expect(comment).toBeDefined();
    const approved = await page.request.post(`/api/comments/admin/${comment?.id ?? ""}/approve`, { headers: same(page), data: {} });
    expect(approved.status(), await approved.text()).toBe(200);
    const reporter = await playwright.request.newContext(baseURL === undefined ? {} : { baseURL });
    await report(reporter, new URL(page.url()).origin, comment?.id ?? "");
    await reporter.dispose();

    await page.goto("/admin/moderation");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Moderation queue" })).toBeVisible();
    await expect(page.getByText("Reports are waiting")).toBeVisible();
    const row = page.getByRole("listitem").filter({ hasText: words });
    // comments 0.1.4 says what the comment is on, and names the guest who wrote it.
    await expect(row.getByRole("link", { name: "A comment on Catalyst is out" })).toBeVisible();
    await expect(row.getByText("Sam, a guest, No earlier reports")).toBeVisible();
    await expect(row.getByText("Harassment")).toBeVisible();
    await expect(row.getByText(/^Reported by 1 person,/)).toBeVisible();
    await expect(page.getByRole("region", { name: "What each action does" })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await boardSpacing(page);

    await row.getByRole("button", { name: "Hide" }).click();
    await expect(row.getByText("Hidden. The author can still see it.")).toBeVisible();
    await page.getByRole("tab", { name: /^Handled/ }).click();
    const handled = page.getByRole("listitem").filter({ hasText: words });
    await expect(handled.getByRole("status")).toContainText("Hidden. The author can still see it.");
    expect(await axe(page)).toEqual([]);

    await page.getByRole("link", { name: "Activity log" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Moderation log" })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Hid something reported" }).first()).toBeVisible();
    expect(await axe(page)).toEqual([]);
  });
}
