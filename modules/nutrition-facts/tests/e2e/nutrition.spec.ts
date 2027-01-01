// nutrition-facts in a browser (`dev plans/contracts/nutrition-facts.md` §2, §7):
// an editor adds a panel for a note on Content › Nutrition facts and types its
// numbers, but can't put it on the site; the owner does, and a visitor reads it
// rounded, never as typed. Each screen has nothing serious for axe, and no
// sideways scroll, in both themes, at 1440 and a phone's 390.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

/** A probe note, live: what the harness offers for a panel to be for. Its id. */
async function note(page: Page, title: string, slug: string): Promise<string> {
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const made = await page.request.post("/api/probe/notes", { headers, data: { slug, title } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  const published = await page.request.post(`/api/probe/notes/${id}/publish`, { headers });
  expect(published.status(), await published.text()).toBe(204);
  return id;
}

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

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor types a panel's numbers, the owner puts it up, and a visitor reads it rounded (${name})`, async ({ page, browser }) => {
    const editor = await makeUser(page.request, "nutrition", { totp: true, roles: ["member", "editor"] });
    const owner = await makeUser(page.request, "nutrition-owner", { totp: true, roles: ["member", "owner"] });
    const tag = randomBytes(4).toString("hex");
    const thing = `Seeded loaf ${tag}`;

    await signInTo(page, editor, "/admin/nutrition-facts");
    const id = await note(page, thing, `loaf-${tag}`);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Nutrition facts" })).toBeVisible();
    await page.getByRole("button", { name: "Add a panel" }).click();
    const picker = page.getByRole("dialog", { name: "What's the panel for?" });
    await picker.getByRole("searchbox").fill(tag);
    // The one found, so axe doesn't read the list while the search is still changing it.
    await expect(picker.getByRole("button", { name: `Choose ${thing}` })).toBeVisible();
    await expect(picker.getByRole("button", { name: /^Choose / })).toHaveCount(1);
    await cleanAtEachWidth(page);
    await picker.getByRole("button", { name: `Choose ${thing}` }).click();

    await expect(page.getByRole("heading", { level: 1, name: thing })).toBeVisible();
    await expect(page.getByText("It still needs a serving size, a complete source and its calories.")).toBeVisible();
    await page.getByRole("textbox", { name: "Serving size" }).fill("1 slice (55 g)");
    await page.getByRole("button", { name: "Add a source" }).click();
    const source = page.getByRole("group", { name: "Source" });
    await expect(source.getByRole("combobox", { name: "Kind" })).toHaveValue("");
    await source.getByRole("combobox", { name: "Kind" }).selectOption({ label: "A lab's analysis" });
    await source.getByRole("textbox", { name: "Name" }).fill("Acme Labs, report 12");
    await source.getByLabel("Date (optional)").fill("2026-11-30");
    const typed: Record<string, string> = {
      Calories: "231.4",
      "Total Fat (g)": "12.345",
      "Saturated Fat (g)": "7.1",
      "Sodium (mg)": "163.7",
      "Total Carbohydrate (g)": "36.6",
      "Dietary Fiber (g)": "4.2",
      "Total Sugars (g)": "12.3",
      "Added Sugars (g)": "9.8",
      "Protein (g)": "0.7",
      "Iron (mg)": "2.52",
    };
    for (const [label, amount] of Object.entries(typed)) await page.getByRole("textbox", { name: label, exact: true }).fill(amount);
    await page.getByRole("checkbox", { name: "Calories is an estimate" }).uncheck();
    await page.getByText("More nutrients").click();
    await page.getByRole("textbox", { name: "Omega-3 (mg)" }).fill("118");
    await cleanAtEachWidth(page);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Nobody sees it yet. It's ready to go on the site.")).toBeVisible();
    const preview = page.getByRole("region", { name: "Nutrition Facts" });
    await expect(preview.getByRole("row", { name: /^Total Fat/ })).toHaveText(/12 g est\..*15%/);
    await expect(page.getByRole("button", { name: "Put it on the site" })).toHaveCount(0);
    await cleanAtEachWidth(page);
    const address = page.url();

    // The owner, who may put one live.
    const theirs = await browser.newContext();
    const theirPage = await theirs.newPage();
    await signInTo(theirPage, owner, new URL(address).pathname);
    await theme(theirPage, name, canvas);
    await theirPage.getByRole("button", { name: "Put it on the site" }).click();
    await expect(theirPage.getByText("On the site. Saving changes it there at once.")).toBeVisible();
    await theirPage.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Nutrition facts" }).click();
    await expect(theirPage.getByRole("row", { name: new RegExp(thing) })).toContainText("Live");
    await cleanAtEachWidth(theirPage);
    await theirs.close();

    // The editor again: it's on the site, so its numbers are there to read alone.
    await page.reload();
    await theme(page, name, canvas);
    await expect(page.getByText("This panel is on the site")).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Serving size" })).toBeDisabled();
    await cleanAtEachWidth(page);

    // A visitor, on a page that draws it.
    const visitor = await browser.newContext();
    const reader = await visitor.newPage();
    const answers: string[] = [];
    reader.on("response", (response) => {
      if (response.url().includes("/api/nutrition-facts/")) void response.text().then((body) => answers.push(body));
    });
    await reader.goto(`/nutrition.html?type=probe.note&ids=${id}`);
    await theme(reader, name, canvas);
    const shown = reader.getByRole("region", { name: "Nutrition Facts" });
    await expect(shown.getByRole("row", { name: "Calories 230" })).toBeVisible();
    await expect(shown.getByRole("row", { name: /^Includes 10 g Added Sugars est\. 20%$/ })).toBeVisible();
    await expect(shown.getByRole("row", { name: "Protein less than 1 g est." })).toBeVisible();
    await expect(shown.getByRole("row", { name: "Omega-3 120 mg est." })).toBeVisible();
    await expect(shown.getByText("A lab's analysis: Acme Labs, report 12, November 30, 2026")).toBeVisible();
    await cleanAtEachWidth(reader);
    expect(answers.length).toBeGreaterThan(0);
    for (const exact of ["231.4", "12.345", "163.7"]) expect(answers.join()).not.toContain(exact);
    await visitor.close();
  });
}

// What's written of a panel is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md` §7):
// its numbers from before the last save, brought back from its History on the site, and flagged for a
// look; then the panel deleted, and undone from the note.
for (const size of WIDTHS) {
  test(`an earlier version of a panel comes back, and so does the panel from the trash, at ${String(size.width)} px`, async ({ page }) => {
    await page.setViewportSize(size);
    const owner = await makeUser(page.request, "nutrition-history", { totp: true, roles: ["member", "owner"] });
    const tag = randomBytes(4).toString("hex");
    const thing = `Rye crackers ${tag}`;
    await signInTo(page, owner, "/admin/nutrition-facts");
    const id = await note(page, thing, `crackers-${tag}`);
    await page.getByRole("button", { name: "Add a panel" }).click();
    const picker = page.getByRole("dialog", { name: "What's the panel for?" });
    await picker.getByRole("searchbox").fill(tag);
    await picker.getByRole("button", { name: `Choose ${thing}` }).click();
    await expect(page.getByRole("heading", { level: 1, name: thing })).toBeVisible();
    const editing = page.url();
    await page.getByRole("textbox", { name: "Serving size" }).fill("4 crackers (30 g)");
    await page.getByRole("button", { name: "Add a source" }).click();
    const source = page.getByRole("group", { name: "Source" });
    await source.getByRole("combobox", { name: "Kind" }).selectOption({ label: "A lab's analysis" });
    await source.getByRole("textbox", { name: "Name" }).fill("Acme Labs, report 9");
    const calories = page.getByRole("textbox", { name: "Calories", exact: true });
    await calories.fill("121.5");
    await page.getByRole("button", { name: "Put it on the site" }).click();
    await expect(page.getByText("On the site. Saving changes it there at once.")).toBeVisible();
    await calories.fill("187");
    await page.getByRole("button", { name: "Update", exact: true }).click();
    await expect(page.getByText("The panel is updated on the site.")).toBeVisible();
    const shown = async () => (await page.request.get(`/api/nutrition-facts/panels?type=probe.note&ids=${id}`)).text();
    expect(await shown()).toContain("190");

    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    await list.getByRole("listitem").nth(1).getByRole("button").click();
    const version = page.getByRole("dialog", { name: /^Version from / });
    await expect(version.getByRole("region", { name: "Amounts in one serving" }).locator("ins")).toHaveText(["121.5,"]);
    await expect(version.getByText("This is live on your site")).toBeVisible();
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(calories).toHaveValue("121.5");
    expect(await shown()).toContain('"120"');

    await page.getByRole("button", { name: "Take it down" }).click();
    await page.getByRole("button", { name: "Delete", exact: true }).click();
    const asked = page.getByRole("dialog", { name: "Delete this panel?" });
    await expect(asked).toContainText("The panel goes to Trash for 30 days with its numbers, and can be brought back from there.");
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `the delete's question in ${name}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/nutrition-facts$/);
    await expect(page.getByText(`“${thing}” moved to Trash.`)).toBeVisible();
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${thing}” is back, as a draft.`)).toBeVisible();
    await expect(page.getByRole("row", { name: new RegExp(thing) })).toContainText("Draft");
    await page.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(editing);
    await expect(calories).toHaveValue("121.5");
  });
}
