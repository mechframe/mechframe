// review-requests in a browser (`dev plans/contracts/review-requests.md` §6): an owner
// adds a customer while it's off and nobody is emailed, fills in what's missing,
// switches it on past its question and asks one customer; the customer's own link says
// what it does, changes nothing opened, and stops for good pressed; and the three
// lists and the email's preview say so. Each screen has nothing serious for axe, and
// no sideways scroll, in both themes, at 1440 and a phone's 390.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, closeNotes, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// One site, with one switch: one theme after the other.
test.describe.configure({ mode: "serial" });

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

/** axe, and nothing wider than the screen, at each width. */
async function cleanAtEachWidth(page: Page): Promise<void> {
  for (const size of WIDTHS) {
    await page.setViewportSize(size);
    expect(await axe(page), `${String(size.width)}px`).toEqual([]);
    const wider = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(wider, `${String(size.width)}px`).toBeLessThanOrEqual(0);
  }
  await page.setViewportSize(WIDTHS[0]);
}

const ask = (page: Page) => ({ Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" });

/** As on a new site: off, with no link and no address. */
async function asNew(page: Page): Promise<void> {
  const headers = ask(page);
  const off = await page.request.put("/api/review-requests/admin/switch", { headers, data: { on: false } });
  expect(off.status(), await off.text()).toBe(200);
  const settings = "/api/kernel/admin/settings/review-requests";
  const { version } = (await (await page.request.get(settings)).json()) as { version: number };
  const saved = await page.request.put(settings, { headers, data: { version, changes: { google_link: "", postal_address: "" } } });
  expect(saved.status(), await saved.text()).toBe(200);
}

/** The words of the one email to `to` that asks for a review, once it's there. */
async function asked(page: Page, to: string): Promise<string> {
  let found: string[] = [];
  await expect
    .poll(
      async () => {
        const answer = await page.request.get(`/api/_test/mail?to=${encodeURIComponent(to)}`);
        found = ((await answer.json()) as { messages: { text: string }[] }).messages.map(({ text }) => text).filter((text) => text.includes("leave us a review?"));
        return found.length;
      },
      { timeout: 15_000 },
    )
    .toBe(1);
  return found[0] ?? "";
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an owner switches it on, asks a customer, and the customer stops it (${name})`, async ({ page, browser }) => {
    test.setTimeout(60_000);
    const owner = await makeUser(page.request, "reviews", { totp: true, roles: ["member", "owner"] });
    const tag = randomBytes(4).toString("hex");
    const customer = `Dana Whitfield-Montgomery ${tag}`;
    const email = `dana.whitfield.montgomery-${tag}@a-rather-long-address.example.org`;

    await signInTo(page, owner, "/admin/review-requests");
    await asNew(page);
    await page.reload();
    await theme(page, name, canvas);
    await expect(page.getByText("There's nowhere to send people yet")).toBeVisible();
    await expect(page.getByText("There's no postal address")).toBeVisible();
    await expect(page.getByRole("button", { name: "Switch on" })).toHaveCount(0);

    await page.getByRole("button", { name: "Add a customer" }).click();
    const adding = page.getByRole("dialog", { name: "Add a customer" });
    await adding.getByRole("button", { name: "Add them" }).click();
    await expect(adding.getByText("Enter their name.")).toBeVisible();
    await cleanAtEachWidth(page);
    await adding.getByLabel("Name").fill(customer);
    await adding.getByLabel("Email").fill(email);
    await adding.getByLabel("What you did").fill("Kitchen repaint, two coats, ceiling and trim");
    await page.keyboard.press("Enter");
    await expect(page.getByText(`${customer} is in the list. Nobody is asked until review requests are on.`)).toBeVisible();
    await closeNotes(page);
    const row = page.getByRole("row", { name: new RegExp(customer) });
    await expect(row).toContainText("Waiting");
    await expect(row.getByRole("button", { name: `Ask now: ${customer}` })).toHaveCount(0);
    await cleanAtEachWidth(page);

    // What's missing, filled in where the page says.
    await page.getByRole("link", { name: "Add the link" }).click();
    await page.getByLabel("Your Google review link").fill("https://g.page/r/CabcDEF/review");
    await page.getByLabel("Your postal address").fill("P.O. Box 12\nBoston, MA 02101");
    await theme(page, name, canvas);
    await cleanAtEachWidth(page);
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Settings saved.")).toBeVisible();

    await page.goto("/admin/review-requests");
    await theme(page, name, canvas);
    await page.getByRole("button", { name: "Switch on" }).click();
    const sure = page.getByRole("dialog", { name: "Switch on review requests?" });
    await expect(sure).toContainText("Each customer gets one email 3 days after the work was done. No reminder.");
    await cleanAtEachWidth(page);
    await sure.getByRole("button", { name: "Switch them on" }).click();
    await expect(page.getByRole("button", { name: "Switch off" })).toBeVisible();
    await closeNotes(page);
    await cleanAtEachWidth(page);

    await row.getByRole("button", { name: `Ask now: ${customer}` }).click();
    await page.getByRole("dialog", { name: `Ask ${customer} now?` }).getByRole("button", { name: "Ask now" }).click();
    await expect(page.getByText(`The email to ${customer} is on its way.`)).toBeVisible();
    await expect(row).toHaveCount(0);
    const words = await asked(page, email);
    expect(words).toContain("Review us on Google: https://g.page/r/CabcDEF/review");
    expect(words).toContain("P.O. Box 12, Boston, MA 02101");
    const link = /https?:\/\/[^/\s]+(\/review-requests\/stop\?token=\S+)/.exec(words)?.[1] ?? "";

    // The customer, who has no account.
    const visitor = await browser.newContext();
    const reader = await visitor.newPage();
    const opened = await reader.goto(link);
    expect(opened?.status()).toBe(200);
    await theme(reader, name, canvas);
    await expect(reader.getByRole("heading", { level: 1, name: "Stop review emails" })).toBeVisible();
    await expect(reader.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
    await cleanAtEachWidth(reader);
    await page.getByRole("tab", { name: "Asked" }).click();
    await expect(row).toContainText("Asked");
    await expect(row.getByRole("button", { name: `They reviewed: ${customer}` })).toBeVisible();
    await reader.getByRole("button", { name: "Stop", exact: true }).click();
    const done = reader.getByRole("status");
    await expect(done).toContainText("We won’t email d…@a-rather-long-address.example.org to ask for a review again.");
    await expect(done).toBeFocused();
    await cleanAtEachWidth(reader);
    await visitor.close();

    // Staff see it, on both lists, and can't undo it.
    await page.reload();
    await theme(page, name, canvas);
    await expect(row).toContainText("Stopped");
    await cleanAtEachWidth(page);
    await page.getByRole("tab", { name: "Don't ask" }).click();
    const stopped = page.getByRole("row", { name: new RegExp(email) });
    await expect(stopped).toContainText("They asked");
    await expect(stopped.getByRole("button")).toHaveCount(0);
    await page.getByRole("button", { name: "Never ask someone" }).click();
    await page.getByRole("dialog").getByLabel("Email").fill(`by-hand-${tag}@example.org`);
    await page.keyboard.press("Enter");
    const byHand = page.getByRole("row", { name: new RegExp(`by-hand-${tag}`) });
    await expect(byHand).toContainText("Added by staff");
    await cleanAtEachWidth(page);
    await byHand.getByRole("button", { name: "Take off the list" }).click();
    await expect(byHand).toHaveCount(0);
    await page.getByRole("button", { name: "Add a customer" }).click();
    await adding.getByLabel("Name").fill("Dana");
    await adding.getByLabel("Email").fill(email);
    await adding.getByRole("button", { name: "Add them" }).click();
    await expect(adding.getByText("They asked not to get these emails.")).toBeVisible();
    await adding.getByRole("button", { name: "Cancel" }).click();

    await page.getByRole("tab", { name: "The email" }).click();
    await expect(page.getByText("Hi Sam,")).toBeVisible();
    await closeNotes(page);
    await cleanAtEachWidth(page);
    await page.getByRole("button", { name: "Send me a test" }).click();
    expect(await asked(page, owner.email)).toContain("Hi Sam,");
    await page.getByRole("button", { name: "Switch off" }).click();
    await expect(page.getByText("Review requests are off. Nobody is emailed.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Switch on" })).toBeVisible();
  });
}
