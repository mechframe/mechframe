// A credit linked to a member, in a browser (`dev plans/contracts/
// discography-link-it.md` §7), with discography and roster both on: an editor
// shows a member, publishes a release crediting a name, links it from the Credits
// board's note, and a visitor follows the name from the release's page to the
// member's. Hidden again, the member loses the link. In both themes, at 1440 and
// at a phone's 390, with nothing serious for axe.
//
// One test at a time through the file: the note's Link it names the first
// unlinked name, so each theme's name starts with a digit (before every other
// spec's) and is linked before the next theme makes its own.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

/** axe at each width, the page as it is. */
async function cleanAtEachWidth(page: Page): Promise<void> {
  for (const size of WIDTHS) {
    await page.setViewportSize(size);
    expect(await axe(page)).toEqual([]);
  }
  await page.setViewportSize(WIDTHS[0]);
}

test.describe.configure({ mode: "serial" });

for (const [name, canvas] of Object.entries(THEMES)) {
  test.describe(`a credit linked to a member (${name})`, () => {
    const tag = randomBytes(4).toString("hex");
    const member = `petroTHAdestroyer ${tag}`;
    const credited = `0 petro ${tag}`;
    const title = `Linked ${tag}`;
    const slug = `petrothadestroyer-${tag}`;
    let release = "";

    test(`an editor shows a member and publishes a release crediting a name (${name})`, async ({ page }) => {
      const editor = await makeUser(page.request, "members", { totp: true, roles: ["member", "editor"] });
      await signInTo(page, editor, "/admin/roster");
      await page.getByRole("button", { name: "Add a member" }).click();
      const adding = page.getByRole("dialog", { name: "Add a member" });
      await adding.getByRole("textbox", { name: "Name" }).fill(member);
      await adding.getByRole("button", { name: "Add", exact: true }).click();
      await expect(page.getByRole("textbox", { name: "Address" })).toHaveValue(slug);
      await page.getByRole("switch", { name: "Show on the Collective page" }).click();
      await page.getByRole("button", { name: "Save" }).click();
      await expect(page.getByRole("link", { name: "View profile" })).toBeVisible();

      await page.goto("/admin/music");
      await page.getByRole("button", { name: "New release" }).click();
      const making = page.getByRole("dialog", { name: "New release" });
      await making.getByRole("textbox", { name: "Title" }).fill(title);
      await making.getByRole("button", { name: "Make the draft" }).click();
      await expect(page).toHaveURL(/\/admin\/music\/[0-9a-f-]{36}$/);
      await page.locator("summary").filter({ hasText: "Who made it" }).click();
      await page.getByRole("button", { name: "Add a credit" }).click();
      await page.getByRole("combobox", { name: "Role" }).selectOption({ label: "Artist" }); // the roles may come after the click
      await page.getByRole("textbox", { name: "Name" }).fill(credited);
      await page.getByRole("button", { name: "Save", exact: true }).first().click();
      await expect(page.getByText("Saved.")).toBeVisible();
      await page.getByRole("button", { name: "Publish", exact: true }).click();
      await expect(page.getByText(/Live: saving changes its page at once\./)).toBeVisible();
      release = `/music/${title.toLowerCase().replace(" ", "-")}`;
    });

    test(`the note's Link it links the name to the member (${name})`, async ({ page }) => {
      const editor = await makeUser(page.request, "members", { totp: true, roles: ["member", "editor"] });
      await signInTo(page, editor, "/admin/music/credits");
      await theme(page, name, canvas);
      await expect(page.getByRole("rowheader", { name: credited, exact: true })).toBeVisible();
      await cleanAtEachWidth(page);

      await page.getByRole("link", { name: "Link it" }).click();
      const editing = page.getByRole("dialog", { name: `Edit ${credited}` });
      await editing.getByRole("searchbox", { name: "Search members" }).fill(tag);
      await editing.getByRole("button", { name: `Choose ${member}` }).click();
      await expect(editing.getByRole("button", { name: `Chosen: ${member}` })).toBeVisible();
      await cleanAtEachWidth(page);
      await editing.getByRole("button", { name: "Save" }).click();
      await expect(editing).toHaveCount(0);
      await expect(page).toHaveURL(/\/admin\/music\/credits$/);
      const row = page.getByRole("row").filter({ has: page.getByRole("rowheader", { name: credited, exact: true }) });
      await expect(row).toContainText("A member's profile");
      await expect(row).toContainText(member);
      await cleanAtEachWidth(page);
    });

    test(`a visitor follows the credit to the member's page, until they're hidden (${name})`, async ({ page, browser }) => {
      const visitor = await browser.newContext();
      const reader = await visitor.newPage();
      await reader.goto(release);
      await theme(reader, name, canvas);
      const link = reader.getByRole("link", { name: credited, exact: true });
      await expect(link).toHaveAttribute("href", `/collective/${slug}`);
      await cleanAtEachWidth(reader);

      // The server's copy links it too, for a crawler.
      const plain = await browser.newContext({ javaScriptEnabled: false });
      const crawler = await plain.newPage();
      expect((await crawler.goto(release))?.status()).toBe(200);
      await expect(crawler.locator(`[data-server-copy] a[href="/collective/${slug}"]`)).toHaveText(credited);
      await plain.close();

      await link.click();
      await expect(reader.getByRole("heading", { level: 1, name: member })).toBeVisible();

      const editor = await makeUser(page.request, "members", { totp: true, roles: ["member", "editor"] });
      await signInTo(page, editor, "/admin/roster");
      await page.getByRole("list", { name: "Members, in order" }).getByRole("listitem").filter({ hasText: member }).getByRole("link", { name: /Edit/ }).click();
      await page.getByRole("switch", { name: "Show on the Collective page" }).click();
      await page.getByRole("button", { name: "Save" }).click();
      await expect(page.getByRole("link", { name: "View profile" })).toHaveCount(0);

      await reader.goto(release);
      await expect(reader.getByText(`Artist: ${credited}`)).toBeVisible();
      await expect(reader.getByRole("link", { name: credited, exact: true })).toHaveCount(0);
      await visitor.close();
    });
  });
}
