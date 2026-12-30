// Email log in a browser (`dev plans/contracts/mail-log.md` §7): the owner opens it from the
// sidebar, finds an email the site really sent, by its address, and opens its steps; then
// every way an email can stand, its answers given by the test, as a computer and a phone
// draw them. Nothing serious for axe, nothing wider than the screen, in both themes. What's
// recorded, and that sending again uses the same row, is the module's own tests'
// (`modules/mail-log/tests/`, `tests/test_mail_log_site.py`).
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { Mail, Summary } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const STANDINGS = ["Waiting", "Sent", "Delivered", "Bounced", "Marked as spam", "Failed", "Not sent on purpose", "Mail isn't set up"];
const KINDS = [
  { kind: "campaigns.confirm", label: "Newsletter confirmation", newsletter: false },
  { kind: "shop.receipt", label: "Order receipt", newsletter: false },
  { kind: "campaigns.newsletter", label: "Newsletter", newsletter: true },
];
const SENT: Mail = {
  id: "11111111-1111-4111-8111-111111111111",
  kind: "shop.receipt",
  label: "Order receipt",
  address: "ana@example.org",
  state: "sent",
  why: null,
  tries: 1,
  asked_at: "2029-12-29T20:47:00+00:00",
  ended_at: "2029-12-29T20:47:02+00:00",
  outcome_at: null,
  next_at: null,
  again: null,
};
const REFUSED = "The mail server refused the site's sign-in. Check the mail variables on the host.";
const MAILS: Mail[] = [
  { ...SENT, id: "1", state: "waiting", tries: 0, ended_at: null },
  { ...SENT, id: "2", state: "waiting", tries: 2, ended_at: null, next_at: "2029-12-29T21:20:00+00:00" },
  { ...SENT, id: "3", state: "failed", tries: 8, why: REFUSED, again: "yes" },
  { ...SENT, id: "4", kind: "kernel.password_reset", label: "Password reset link", state: "failed", tries: 8, why: REFUSED, again: "run_out" },
  { ...SENT, id: "5", state: "failed", why: REFUSED, address: null, again: "gone" },
  { ...SENT, id: "6", kind: "campaigns.confirm", label: "Newsletter confirmation", state: "skipped", tries: 0, ended_at: null, why: "This address is already on the newsletter's list." },
  { ...SENT, id: "7", state: "bounced", address: "a-very-long-name-that-has-no-break-in-it-anywhere-at-all@a-long-host-name.example.org", outcome_at: "2029-12-30T01:12:00+00:00" },
  { ...SENT, id: "8", state: "complained", outcome_at: "2029-12-30T01:12:00+00:00" },
  { ...SENT, id: "9", state: "unset", tries: 0 },
  { ...SENT, id: "10", state: "delivered", outcome_at: "2029-12-29T20:48:00+00:00" },
  { ...SENT, id: "11" },
];
const SUMMARY: Summary = {
  set_up: false,
  week: { sent: 1212, not_delivered: 3, skipped: 5, stopped: 14, newsletters: 2380 },
  waiting: 2,
  months: [
    { month: "2029-12", sent: 4210, not_delivered: 9, skipped: 31, stopped: 14, newsletters: 9520 },
    { month: "2029-11", sent: 3987, not_delivered: 12, skipped: 18, stopped: 0, newsletters: 9410 },
  ],
  kinds: KINDS,
  keep_days: 30,
};

/** The page is no wider than the screen, whatever its rows hold. */
async function fits(page: Page): Promise<void> {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the owner finds an email the site sent, from the sidebar (${name})`, async ({ page, request }) => {
    const [owner, person] = [
      await makeUser(request, "mail-log-owner", { roles: ["member", "owner"], totp: true }),
      await makeUser(request, "mail-log-person"),
    ];
    await signInTo(page, owner, "/admin");
    const asked = await page.request.post("/api/auth/password/reset-request", { data: { email: person.email } });
    expect(asked.ok(), await asked.text()).toBe(true);

    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Email log" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Email log" })).toBeVisible();
    const box = page.getByRole("searchbox", { name: "Search by address" });
    await box.fill(person.email);
    await box.press("Enter");
    const rows = page.getByRole("table", { name: "The emails, newest first" }).getByRole("rowheader");
    await expect(rows).toHaveCount(1);
    await expect(rows).toHaveText(person.email);
    // An address someone looked for isn't left in the browser's history.
    expect(page.url()).not.toContain("mail-log-person");
    await page.getByRole("button", { name: `Steps: Password reset link to ${person.email}` }).click();
    await expect(page.getByRole("list", { name: "What happened" }).getByRole("listitem").first()).toContainText("Asked for on");
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page);
      expect(await axe(page)).toEqual([]);
    }
  });

  test(`every way an email can stand, closed and open (${name})`, async ({ page, request }) => {
    const owner = await makeUser(request, "mail-log-owner", { roles: ["member", "owner"], totp: true });
    await page.route("**/api/mail-log/admin/summary", (route) => route.fulfill({ json: SUMMARY }));
    await page.route(/\/api\/mail-log\/admin\/mail(\?.*)?$/, (route) => route.fulfill({ json: { items: MAILS, next_cursor: null } }));
    await signInTo(page, owner, "/admin/mail");
    const main = page.getByRole("main");
    await expect(main.getByText("This site has no mail set up")).toBeVisible();
    const table = page.getByRole("table", { name: "The emails, newest first" });
    await expect(table.getByRole("rowheader")).toHaveCount(MAILS.length);
    for (const label of STANDINGS) await expect(table.getByText(label, { exact: true }).first()).toBeVisible();
    // Only one whose words are still held, and still good, can be sent again.
    await expect(table.getByRole("button", { name: /^Try again/ })).toHaveCount(1);
    await theme(page, name, canvas);
    for (const opened of [false, true]) {
      if (opened) {
        for (const button of await table.getByRole("button", { name: /^Steps/ }).all()) await button.click();
        await expect(table.getByRole("list", { name: "What happened" })).toHaveCount(MAILS.length);
        for (const title of ["What each word means", "Month by month"]) await main.getByText(title, { exact: true }).click();
        await expect(main.getByRole("table", { name: "Emails by month, newest first" })).toBeVisible();
      }
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await axe(page), `${opened ? "open" : "closed"} at ${String(size.width)}`).toEqual([]);
      }
    }
  });
}
