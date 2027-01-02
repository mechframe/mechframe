// Backups in a browser (`dev plans/contracts/backups.md` §7): an admin opens it from the
// sidebar and finds the steps, since the e2e site has no second store; then each state a
// site with one can be in, its answers given by the test, as a computer and a phone draw
// them. Nothing serious for axe, nothing wider than the screen, in both themes. That a
// copy asked for is made, tested and put back is the contract tests'
// (`modules/backups/tests/`, `tests/test_backups_round_trip.py`).
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { Copy, Status } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const COPY: Copy = {
  id: "11111111-1111-4111-8111-111111111111",
  started_at: "2029-12-29T08:15:00+00:00",
  finished_at: "2029-12-29T08:16:00+00:00",
  state: "done",
  reason: null,
  bytes: 48_234_496,
  tested_at: "2029-12-29T08:19:00+00:00",
  test_state: "passed",
  test_reason: null,
  files_at: "2029-12-29T08:18:00+00:00",
  files_reason: null,
  kept: ["daily", "weekly", "monthly"],
};
const WORKING: Status = {
  state: "working",
  since: null,
  why: null,
  last_copy: COPY,
  last_test: COPY,
  copying: false,
  testing: false,
  files: 1302,
  files_bytes: 21_481_285_100,
  next_at: "2029-12-30T08:15:00+00:00",
  missing: [],
  problems: [],
  test_copy: false,
    same_address: false,
};
const none = { tested_at: null, test_state: null } as const;
const failed: Copy = { ...COPY, ...none, state: "failed", bytes: null, files_at: null, kept: [] };
const NO_ROOM = "The database's user may not make a database, so there's nowhere to restore the copy to.";

const STATES: Record<string, { status: Status; copies: Copy[]; says: string }> = {
  working: {
    status: WORKING,
    copies: [
      COPY,
      { ...COPY, ...none, id: "2", started_at: "2029-12-28T08:15:00+00:00", kept: ["daily"] },
      { ...COPY, id: "3", started_at: "2029-12-23T08:15:00+00:00", kept: ["daily", "weekly"] },
    ],
    says: "Working",
  },
  "being made": {
    status: { ...WORKING, copying: true, same_address: true },
    copies: [{ ...failed, id: "2", state: "running", started_at: "2029-12-29T20:02:00+00:00", finished_at: null }, COPY],
    says: "A copy is being made now.",
  },
  failing: {
    status: { ...WORKING, state: "failing", since: "2029-12-27T08:15:00+00:00", why: "The second store refused the site's key: check BACKUPS_ACCESS_KEY_ID and its secret half." },
    copies: [
      { ...failed, id: "2", started_at: "2029-12-29T09:15:00+00:00", reason: "The second store refused the site's key: check BACKUPS_ACCESS_KEY_ID and its secret half." },
      { ...COPY, id: "3", started_at: "2029-12-27T08:15:00+00:00", test_state: "failed", test_reason: "Fewer rows came back than were copied: public.blog_post.", kept: [] },
      { ...COPY, id: "4", started_at: "2029-12-26T08:15:00+00:00", files_at: null, files_reason: "2 files weren't copied. They changed while they were being read." },
    ],
    says: "Failing",
  },
  "not tested": {
    status: { ...WORKING, state: "not_tested", why: NO_ROOM, last_test: null },
    copies: [{ ...COPY, test_state: "unable", test_reason: NO_ROOM, kept: ["recent"] }],
    says: "Not tested yet",
  },
};

/** The page is no wider than the screen, whatever its rows hold. */
async function fits(page: Page): Promise<void> {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an admin finds what to set up, from the sidebar (${name})`, async ({ page, request }) => {
    const admin = await makeUser(request, "backups", { roles: ["admin"], totp: true });
    await signInTo(page, admin, "/admin");
    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Backups" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Backups" })).toBeVisible();
    const steps = page.getByRole("region", { name: "Set up backups" });
    await expect(steps.getByText("BACKUPS_ENDPOINT_URL")).toBeVisible();
    await expect(page.getByRole("button", { name: "Back up now" })).toHaveCount(0);
    await theme(page, name, canvas);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await fits(page);
      expect(await axe(page)).toEqual([]);
    }
  });

  test(`each state of a site that's set up (${name})`, async ({ page, request }) => {
    const admin = await makeUser(request, "backups", { roles: ["admin"], totp: true });
    let now = STATES.working;
    await page.route("**/api/backups/admin/status", (route) => route.fulfill({ json: now?.status }));
    await page.route("**/api/backups/admin/copies", (route) => route.fulfill({ json: { items: now?.copies, next_cursor: null } }));
    await signInTo(page, admin, "/admin/backups");
    for (const [state, answers] of Object.entries(STATES)) {
      now = answers;
      await page.goto("/admin/backups");
      await theme(page, name, canvas);
      await expect(page.getByRole("main").getByText(answers.says, { exact: true }), state).toBeVisible();
      await expect(page.getByRole("table", { name: "The copies, newest first" }).getByRole("rowheader")).toHaveCount(answers.copies.length);
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await axe(page), `${state} at ${String(size.width)}`).toEqual([]);
      }
    }
  });
}
