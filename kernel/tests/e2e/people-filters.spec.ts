// The People page's filter chips in Chromium: Staff, one of the site's own roles and Members each
// keep the list to them, beside the search and with "See who". The focus stays on the chip pressed
// and the page doesn't move; a reload keeps the choice. The database is shared, so the lists hold
// whatever the other specs' accounts make them, and each test looks for its own people.
import { expect, test } from "@playwright/test";
import { randomBytes } from "node:crypto";

import { PASSWORD, THEMES, axe, closeNotes, makeUser, signInTo, theme } from "./support";

test("a chip keeps the list to staff, a site's own role or members, and a reload keeps the chip", async ({ page }) => {
  test.slow(); // three sign-ins' worth of password hashing beside the other tests
  const admin = await makeUser(page.request, "filters", { totp: true, roles: ["member", "owner"] });
  const helper = await makeUser(page.request, "helper");
  const member = await makeUser(page.request, "filtered");
  const role = `Filter crew ${randomBytes(3).toString("hex")}`;
  await signInTo(page, admin, "/admin/roles");
  await page.getByRole("button", { name: "New role" }).click();
  const editor = page.getByRole("dialog", { name: "New role" });
  await editor.getByRole("textbox", { name: "Name" }).fill(role);
  await editor.getByRole("button", { name: "Make role" }).click();
  await expect(editor).toBeHidden();

  await page.goto("/admin/people");
  const show = page.getByRole("group", { name: "Show" });
  const table = page.getByRole("table");
  await expect(show.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");
  await expect(show.getByRole("button").last()).toHaveText("Members");
  await show.getByRole("button", { name: role }).click();
  await expect(page.getByText(`No one has the role ${role} yet.`)).toBeVisible();

  // Someone given the role, from Members: they leave that list, and are under the role and Staff.
  await show.getByRole("button", { name: "Members" }).click();
  await expect(table.getByText(member.email)).toBeVisible();
  await page.getByRole("button", { name: `Open ${helper.email}` }).click();
  const dialog = page.getByRole("dialog", { name: helper.email });
  await dialog.getByRole("switch", { name: new RegExp(`^${role}`) }).click();
  await dialog.getByRole("button", { name: "Save roles" }).click();
  await expect(dialog).toBeHidden();
  await expect(table.getByText(helper.email)).toHaveCount(0);
  await expect(page.getByRole("searchbox", { name: "Search by name or email" })).toBeFocused();

  await show.getByRole("button", { name: role }).click();
  await expect(page.getByRole("table", { name: `People with the role ${role}, newest first` }).getByText(helper.email)).toBeVisible();
  await expect(table.getByRole("row")).toHaveCount(2);
  await page.reload();
  await expect(show.getByRole("button", { name: role })).toHaveAttribute("aria-pressed", "true");
  await expect(table.getByRole("row")).toHaveCount(2);

  await show.getByRole("button", { name: "Staff" }).click();
  await expect(page.getByRole("table", { name: "Staff, newest first" }).getByText(helper.email)).toBeVisible();
  await expect(table.getByText(member.email)).toHaveCount(0);
});

test("the chips sit beside the search, under it on a phone, and pressing one moves neither the focus nor the page", async ({ page }) => {
  const admin = await makeUser(page.request, "filters", { totp: true, roles: ["member", "admin"] });
  const email = `filters-${randomBytes(5).toString("hex")}@mechframe.test`;
  const made = await page.request.post("/api/_test/users", { data: { email, password: PASSWORD, verified: false } });
  expect(made.status()).toBe(201);
  await signInTo(page, admin, "/admin/people");
  const show = page.getByRole("group", { name: "Show" });
  const place = () =>
    page.evaluate(() => {
      const box = (at: string) => document.querySelector(at)?.getBoundingClientRect() ?? new DOMRect();
      const [search, chip] = [box(".mf-people-find .mf-search"), box(".mf-people-kinds .mf-chip")];
      return { beside: chip.left - search.right, under: chip.top - search.bottom, middles: (chip.top + chip.bottom - search.top - search.bottom) / 2, wide: document.documentElement.scrollWidth - innerWidth };
    });
  await expect(show).toBeVisible();
  // As the board draws them: 12px between, on one line.
  expect(await place()).toMatchObject({ beside: 12, middles: 0, wide: 0 });

  await page.setViewportSize({ width: 390, height: 844 });
  expect(await place()).toMatchObject({ under: 12, wide: 0 });
  await page.getByRole("link", { name: "See who" }).click();
  await expect(page.locator("#unconfirmed")).toBeFocused();
  const members = show.getByRole("button", { name: "Members" });
  await members.scrollIntoViewIfNeeded();
  const before = await page.evaluate(() => scrollY);
  await members.press("Enter");
  await expect(page.getByRole("table", { name: "Members who haven't confirmed their email, newest first" }).getByText(email)).toBeVisible();
  await expect(members).toBeFocused();
  expect(await page.evaluate(() => scrollY)).toBe(before);
  await closeNotes(page);
  for (const [name, canvas] of Object.entries(THEMES)) {
    await theme(page, name, canvas);
    expect(await axe(page), name).toEqual([]);
  }
  await page.getByRole("button", { name: "Show everyone" }).click();
  await expect(show.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");
});
