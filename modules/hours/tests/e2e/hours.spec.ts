// Hours in a browser (`dev plans/contracts/hours.md` §6): a week set up, seen by a visitor,
// closed for today and back, and a day that isn't like the week; then the pages and their
// dialogs at their worst, the answers given by the test, as a computer and a phone draw them.
// Nothing serious for axe, nothing wider than the screen, in both themes. The clock here is the
// real one, so the week is open all of it: what's said doesn't hang on when the test runs.
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { DayView, HoursAdmin, HoursView, Stretch } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const LONG = "averylongnamewithnobreakinitanywhereatallsoithastobebrokensomewherebythepage";
const SPLIT: Stretch[] = [
  { opens: "06:30", closes: "11:30" },
  { opens: "12:30", closes: "17:30" },
  { opens: "19:30", closes: "01:30" },
];
const SAID = "6:30 AM to 11:30 AM, 12:30 PM to 5:30 PM, 7:30 PM to 1:30 AM";
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const worstDay = (id: number): DayView => ({
  id: `0190a000-0000-7000-8000-00000000000${String(id)}`,
  version: 1,
  first: "2030-12-21",
  last: "2031-01-04",
  kind: "hours",
  hours: SPLIT,
  name: LONG,
  note: `${LONG}${LONG}`,
  when: "December 21, 2030 to January 4, 2031",
  words: SAID,
});
const SHOWN: HoursView = {
  set: true,
  zone: "America/Argentina/ComodRivadavia",
  summary: "",
  description: "",
  now: { open: false, words: "Closed now. Opens Wednesday, January 1, 2031 at 11:30 AM", note: `${LONG}${LONG}`, changes_at: null },
  week: DAYS.map((day, at) => ({ day, words: SAID, hours: SPLIT, today: at === 2 })),
  days: [worstDay(1)],
  place: { name: LONG, lines: [LONG, `${LONG}, ${LONG}`], phone: LONG, phone_link: "tel:+12075550123", directions: "https://www.google.com/maps/search/?api=1&query=12" },
};
const WORST: HoursAdmin = {
  version: 1,
  zone: SHOWN.zone,
  week: DAYS.map(() => SPLIT),
  place: { kind: "HairSalon", name: LONG, street: LONG, city: LONG, region: LONG, postal_code: "04101-0001", country: "US", phone: LONG.slice(0, 40) },
  holidays: true,
  today: { on: "2030-12-18", words: "Wednesday, December 18", closed: true, note: LONG },
  days: [worstDay(1), { ...worstDay(2), name: "", note: "", words: "Closed", kind: "closed", hours: [] }],
  ask: [{ on: "2030-12-25", name: "Martin Luther King Jr. Day", when: "Wednesday, December 25" }],
  shown: SHOWN,
};

/** The page is no wider than the screen, whatever it holds, nor with wider letters (WCAG 1.4.12). */
async function fits(page: Page, what: string): Promise<void> {
  const over = () => page.evaluate(() => Math.max(...[document.documentElement, ...document.querySelectorAll("dialog[open], [role=dialog]")].map((each) => each.scrollWidth - each.clientWidth)));
  expect(await over(), what).toBe(0);
  // In the widest face a machine draws them in: GitHub's, which isn't this one's.
  await page.evaluate(() => {
    const wider = new CSSStyleSheet();
    wider.replaceSync("* { font-family: 'DejaVu Sans' !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }");
    document.adoptedStyleSheets = [wider];
  });
  expect(await over(), `${what}, with wider letters`).toBe(0);
  await page.evaluate(() => {
    document.adoptedStyleSheets = [];
  });
}

test("a place says when it's open, shuts for today, and names a day that isn't like the week", async ({ page, browser, request }) => {
  const editor = await makeUser(request, "hours-editor", { roles: ["member", "editor"], totp: true });
  await signInTo(page, editor, "/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Hours", exact: true }).click();
  await page.getByLabel("Monday", { exact: true }).selectOption("all");
  await page.getByRole("button", { name: "Same on every weekday" }).click();
  await page.getByLabel("Saturday", { exact: true }).selectOption("all");
  await page.getByLabel("Sunday", { exact: true }).selectOption("all");
  await page.getByLabel("Time zone").selectOption("America/Chicago");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Your hours are on the site.")).toBeVisible();

  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto("/");
  await visitor.getByRole("link", { name: "Hours", exact: true }).first().click();
  const now = visitor.getByRole("status").filter({ hasText: "Open" });
  await expect(now).toHaveText("Open 24 hours");

  const shut = page.getByRole("switch", { name: "Closed today" });
  await shut.press("Enter");
  await expect(page.getByText("The site says you're closed today.")).toBeVisible();
  await expect(shut).toBeChecked();
  await page.getByLabel("Why, if you like").fill("The power's out.");
  await page.getByLabel("Why, if you like").press("Enter");
  await expect(page.getByText("It's on the site.")).toBeVisible();
  await visitor.reload();
  await expect(visitor.getByText(/^Closed today/)).toBeVisible();
  await expect(visitor.getByText("The power's out.").first()).toBeVisible();
  await shut.press("Enter");
  await expect(page.getByText("You're back to your usual hours.")).toBeVisible();

  // A day four weeks on, by the place's own calendar.
  const on = await page.evaluate(async () => {
    const { today } = (await (await fetch("/api/hours/admin/hours")).json()) as { today: { on: string } };
    const day = new Date(`${today.on}T12:00:00Z`);
    day.setUTCDate(day.getUTCDate() + 28);
    return day.toISOString().slice(0, 10);
  });
  await page.getByRole("button", { name: "Add a day" }).click();
  const dialog = page.getByRole("dialog", { name: "Add a day" });
  await dialog.getByLabel("Day", { exact: true }).fill(on);
  await dialog.getByLabel("What it is").fill("The big clean");
  await dialog.getByRole("button", { name: "Add it" }).click();
  await expect(page.getByText("It's on the Hours page.")).toBeVisible();
  await expect(dialog).toBeHidden();
  await visitor.reload();
  await expect(visitor.getByRole("region", { name: "Coming up" }).getByText("The big clean")).toBeVisible();

  // What a search engine reads: the same day, as data, in the page as the server sends it.
  const html = await (await request.get("/hours")).text();
  expect(html).toContain('"openingHoursSpecification"');
  expect(html).toContain(on);
  await visitor.context().close();

  await page.getByRole("button", { name: "Change it: The big clean" }).click();
  await page.getByRole("button", { name: "Take it away" }).click();
  await expect(page.getByText("It's off the list. That day is like the week again.")).toBeVisible();
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the pages at their worst (${name})`, async ({ page, request }) => {
    const editor = await makeUser(request, "hours-editor", { roles: ["member", "editor"], totp: true });
    await page.route("**/api/hours", (route) => route.fulfill({ json: SHOWN }));
    await page.route("**/api/hours/admin/hours", (route) => route.fulfill({ json: WORST }));
    await signInTo(page, editor, "/admin/hours");
    await expect(page.getByRole("switch", { name: "Closed today" })).toBeVisible();
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      const at = `at ${String(size.width)}`;
      await page.setViewportSize(size);
      await fits(page, `the admin page ${at}`);
      expect(await axe(page), `the admin page ${at}`).toEqual([]);
      for (const [button, title] of [
        [`Change it: ${LONG}`, "Change this day"],
        ["Change the place", "The place"],
      ] as const) {
        await page.getByRole("button", { name: button }).click();
        const dialog = page.getByRole("dialog", { name: title });
        await expect(dialog).toBeVisible();
        await fits(page, `${title} ${at}`);
        expect(await axe(page), `${title} ${at}`).toEqual([]);
        await dialog.getByRole("button", { name: "Cancel" }).click();
        await expect(dialog).toBeHidden();
      }
    }
    await page.goto("/hours");
    await expect(page.getByRole("heading", { name: "Find us" })).toBeVisible();
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page, `the page at ${String(size.width)}`);
      expect(await axe(page), `the page at ${String(size.width)}`).toEqual([]);
    }
  });
}
