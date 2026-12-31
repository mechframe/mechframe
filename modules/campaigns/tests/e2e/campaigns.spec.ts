// The newsletter in a browser (`dev plans/contracts/campaigns.md` §7): a person who
// signed up confirms from the email's link, then unsubscribes from the page every
// newsletter links to; an admin sets the postal address, writes an email, sends
// themselves a test and finds it on the Newsletter page's tabs. Each page has nothing
// serious for axe, in both themes. NewsletterSignup is drawn by a site's own
// sections, so its states are the web tests'.
import { randomBytes } from "node:crypto";

import { expect, test, type APIRequestContext } from "@playwright/test";

import { THEMES, axe, closeNotes, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// The kernel's bot check holds a form sent faster than this (hook 5).
const PERSON = { website: "", elapsed_ms: 5_000 };

/** The newest mail to `to` holding `link`, waiting for it to be sent: its words, and the link's path and query. */
async function mailedWith(request: APIRequestContext, to: string, link: RegExp): Promise<{ text: string; found: string }> {
  let mail = { text: "", found: "" };
  await expect
    .poll(
      async () => {
        const answer = await request.get(`/api/_test/mail?to=${encodeURIComponent(to)}`);
        const { messages } = (await answer.json()) as { messages: { text: string }[] };
        mail = messages.map(({ text }) => ({ text, found: link.exec(text)?.[1] ?? "" })).filter((each) => each.found).at(-1) ?? mail;
        return mail.found !== "";
      },
      { timeout: 10_000 },
    )
    .toBe(true);
  return mail;
}

/** The newest newsletter confirm link mailed to `to`, its path and query. */
async function confirmLink(request: APIRequestContext, to: string): Promise<string> {
  return (await mailedWith(request, to, /https?:\/\/[^/\s]+(\/newsletter\/confirm\?token=\S+)/)).found;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a sign-up confirms, then unsubscribes from the link (${name})`, async ({ browser }) => {
    const address = `fan-${randomBytes(4).toString("hex")}@example.com`;
    const visitor = await browser.newContext();
    const page = await visitor.newPage();
    const signed = await page.request.post("/api/campaigns/subscribe", { data: { email: address, bot: PERSON } });
    expect(signed.status()).toBe(202);
    const confirm = await confirmLink(page.request, address);

    await page.goto(confirm);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Confirm your subscription" })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await page.getByRole("button", { name: "Confirm" }).click();
    const done = page.getByRole("status");
    await expect(done.getByRole("heading", { name: "You're subscribed" })).toBeVisible();
    await expect(done).toBeFocused();
    expect(await axe(page)).toEqual([]);

    await page.goto(confirm.replace("/newsletter/confirm", "/newsletter/unsubscribe"));
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Unsubscribe from the newsletter" })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await page.getByRole("button", { name: "Unsubscribe" }).click();
    await expect(page.getByRole("heading", { name: "You're unsubscribed" })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await visitor.close();
  });

  test(`the unsubscribe page works while the newsletter is switched off (${name})`, async ({ browser }) => {
    const address = `left-${randomBytes(4).toString("hex")}@example.com`;
    const visitor = await browser.newContext();
    const page = await visitor.newPage();
    const signed = await page.request.post("/api/campaigns/subscribe", { data: { email: address, bot: PERSON } });
    expect(signed.status()).toBe(202);
    const confirm = await confirmLink(page.request, address);
    // Off for this browser alone: the specs share one site. tests/test_ways_out.py switches it off for real.
    await page.route("**/api/kernel/modules", async (route) => {
      const answer = await route.fetch();
      const { on, ...rest } = (await answer.json()) as { on: string[] };
      expect(on).toContain("campaigns");
      await route.fulfill({ response: answer, json: { ...rest, on: on.filter((id) => id !== "campaigns") } });
    });

    await page.goto(confirm);
    await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();

    await page.goto(confirm.replace("/newsletter/confirm", "/newsletter/unsubscribe"));
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Unsubscribe from the newsletter" })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await page.getByRole("button", { name: "Unsubscribe" }).click();
    await expect(page.getByRole("heading", { name: "You're unsubscribed" })).toBeVisible();
    await visitor.close();
  });

  test(`someone making an account ticks the news box, and one link does both (${name})`, async ({ browser }) => {
    const address = `new-${randomBytes(4).toString("hex")}@example.com`;
    const visitor = await browser.newContext();
    const page = await visitor.newPage();
    await page.goto("/sign-up");
    await theme(page, name, canvas);
    await page.getByLabel("Name", { exact: true }).fill("Ann Lee");
    await page.getByLabel("Email").fill(address);
    await page.getByLabel("Password").fill("quiet orbit lantern 4471 marsh");
    await page.getByRole("checkbox", { name: "Send me news and releases" }).check();
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Check your email" })).toBeVisible();
    const mail = await mailedWith(page.request, address, /https?:\/\/[^/\s]+(\/auth\/verify[?#]token=\S+)/);
    expect(mail.text).toContain("Confirming also signs you up for our news.");
    await page.goto(mail.found);
    await page.getByRole("button", { name: "Confirm my email" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Email confirmed" })).toBeVisible();
    // The harness runs the queue when it's asked: the account's yes is delivered to campaigns.
    expect((await page.request.post("/api/_test/jobs/run")).status()).toBe(204);
    await visitor.close();

    // On the Subscribers tab, from the account, with no second email to press.
    const staff = await browser.newContext();
    const desk = await staff.newPage();
    const admin = await makeUser(desk.request, "campaigns", { totp: true, roles: ["member", "admin"] });
    await signInTo(desk, admin, "/admin/campaigns?tab=subscribers");
    const row = desk.getByRole("row").filter({ hasText: address });
    await expect(row).toContainText("Creating an account");
    const { messages } = (await (await desk.request.get(`/api/_test/mail?to=${encodeURIComponent(address)}`)).json()) as { messages: unknown[] };
    expect(messages).toHaveLength(1);
    await staff.close();
  });

  test(`an admin writes an email, tests it and finds it on the Newsletter page (${name})`, async ({ page }) => {
    const tag = randomBytes(4).toString("hex");
    const admin = await makeUser(page.request, "campaigns", { totp: true, roles: ["member", "admin"] });
    await signInTo(page, admin, "/admin/campaigns");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Newsletter" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Newsletter" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Subscribed" })).toBeVisible();
    expect(await axe(page)).toEqual([]);

    await page.getByRole("link", { name: "New email" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "New email" })).toBeVisible();
    await page.getByRole("textbox", { name: "Subject" }).fill(`Winter shows ${tag}`);
    await page.getByRole("textbox", { name: "Preview text" }).fill("Three nights in December");
    await page.getByRole("textbox", { name: "Email body" }).fill("Three nights in **December**.");
    expect(await axe(page)).toEqual([]);
    await page.getByRole("button", { name: "Save draft" }).click();
    await expect(page).toHaveURL(/\/admin\/campaigns\/[0-9a-f-]{36}$/);
    await page.getByRole("tab", { name: "Preview" }).click();
    await expect(page.getByText("December", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Send a test to me" }).click();
    await expect(page.getByText(`A test is on its way to ${admin.email}.`)).toBeVisible();
    expect(await axe(page)).toEqual([]);

    await page.goto("/admin/campaigns");
    await theme(page, name, canvas);
    await expect(page.getByRole("table").getByText(`Winter shows ${tag}`)).toBeVisible();
    for (const tab of ["Subscribers", "Set aside"]) {
      await page.getByRole("tab", { name: tab }).click();
      await expect(page.getByRole("tab", { name: tab })).toHaveAttribute("aria-selected", "true");
      expect(await axe(page)).toEqual([]);
    }
  });
}

// Named exactly: `review-requests` asks for "Your postal address" on the same page.
test("the Settings section saves the postal address", async ({ page }) => {
  const owner = await makeUser(page.request, "campaigns-owner", { totp: true, roles: ["member", "owner"] });
  await signInTo(page, owner, "/admin/settings");
  const address = page.getByRole("textbox", { name: "Postal address", exact: true });
  await expect(address).toBeVisible();
  const typed = `P.O. Box ${String(Date.now() % 10_000)}\nBoston, MA 02101`;
  await address.fill(typed);
  expect(await axe(page)).toEqual([]);
  // Saved and read back, not only typed (CodeRabbit on #134).
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Settings saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("textbox", { name: "Postal address", exact: true })).toHaveValue(typed);
});

// What's written of an unsent email is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md`
// §7): its words from before the last save, brought back from its History; then the draft deleted, and
// undone from the note.
for (const size of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
  test(`an earlier version of an email comes back, and so does the email from the trash, at ${String(size.width)} px`, async ({ page }) => {
    await page.setViewportSize(size);
    const tag = randomBytes(4).toString("hex");
    const writer = await makeUser(page.request, "campaigns-history", { totp: true, roles: ["member", "admin"] });
    await signInTo(page, writer, "/admin/campaigns/new");
    const subject = page.getByRole("textbox", { name: "Subject" });
    const words = page.getByRole("textbox", { name: "Email body" });
    await subject.fill(`Winter shows ${tag}`);
    await words.fill("Three nights in December.");
    await page.getByRole("button", { name: "Save draft" }).click();
    await expect(page).toHaveURL(/\/admin\/campaigns\/[0-9a-f-]{36}$/);
    const editing = page.url();
    // One person's saves within ten minutes are one version: a second person makes the next.
    const other = await makeUser(page.request, "campaigns-second", { totp: true, roles: ["member", "admin"] });
    await closeNotes(page);
    await page.context().clearCookies();
    await signInTo(page, other, new URL(editing).pathname);
    await subject.fill(`Spring shows ${tag}`);
    await words.fill("Two nights in April.");
    await page.getByRole("button", { name: "Save draft" }).click();
    await expect(page.getByText("Saved.")).toBeVisible();
    await closeNotes(page);

    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    await list.getByRole("listitem").nth(1).getByRole("button").click();
    const version = page.getByRole("dialog", { name: /^Version from / });
    await expect(version.getByRole("region", { name: "Subject" }).locator("ins")).toHaveText(["Winter"]);
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `a version in ${name}`).toEqual([]);
    }
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(subject).toHaveValue(`Winter shows ${tag}`);
    await expect(words).toHaveValue("Three nights in December.");
    await closeNotes(page);

    await page.getByRole("button", { name: "Delete", exact: true }).click();
    const asked = page.getByRole("dialog", { name: "Delete this draft?" });
    await expect(asked).toContainText("It goes to Trash for 30 days, and can be brought back from there.");
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `the delete's question in ${name}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete it" }).click();
    await expect(page).toHaveURL(/\/admin\/campaigns$/);
    await expect(page.getByText(`“Winter shows ${tag}” moved to Trash.`)).toBeVisible();
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“Winter shows ${tag}” is back, as a draft.`)).toBeVisible();
    await expect(page.getByRole("row", { name: new RegExp(`Winter shows ${tag}`) })).toContainText("Draft");
    await page.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(editing);
    await expect(words).toHaveValue("Three nights in December.");
  });
}
