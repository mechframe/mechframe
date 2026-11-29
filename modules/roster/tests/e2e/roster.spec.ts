// roster in a browser (`dev plans/contracts/roster.md` §7): an editor adds a member on
// Collective › Members, fills in and shows their profile, and finds them in the
// order; a visitor finds them on the Collective page and opens their page. Each page
// has nothing serious for axe, in both themes, at 1440 and at a phone's 390. Every
// answer is the e2e server's own: a profile needs no storage until it has a photo.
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

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor adds and shows a member, and a visitor opens their page (${name})`, async ({ page, browser }) => {
    const editor = await makeUser(page.request, "roster", { totp: true, roles: ["member", "editor"] });
    const tag = randomBytes(4).toString("hex");
    const member = `Moya ${tag}`;

    await signInTo(page, editor, "/admin/roster");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Members" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Members" })).toBeVisible();

    await page.getByRole("button", { name: "Add a member" }).click();
    const adding = page.getByRole("dialog", { name: "Add a member" });
    await adding.getByRole("textbox", { name: "Name" }).fill(member);
    expect(await axe(page)).toEqual([]);
    await adding.getByRole("button", { name: "Add", exact: true }).click();

    await expect(page.getByRole("heading", { level: 1, name: member })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Address" })).toHaveValue(`moya-${tag}`);
    await page.getByRole("textbox", { name: "What they do" }).fill("Singer and poet");
    await page.getByRole("textbox", { name: "Bio" }).fill("Soul from the city.\n\nA second thought.");
    await page.getByRole("textbox", { name: "Link 1" }).fill("https://soundcloud.com/moya");
    await page.getByRole("switch", { name: "Show on the Collective page" }).click();
    await cleanAtEachWidth(page);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("link", { name: "View profile" })).toHaveAttribute("href", `/collective/moya-${tag}`);
    await cleanAtEachWidth(page);

    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Members" }).click();
    const order = page.getByRole("list", { name: "Members, in order" });
    await expect(order.getByRole("listitem").filter({ hasText: member })).toContainText("Shown");
    await cleanAtEachWidth(page);

    // A visitor, with no session: the Collective page lists them, and their card opens their page.
    const visitor = await browser.newContext();
    const reader = await visitor.newPage();
    await reader.goto("/collective");
    await theme(reader, name, canvas);
    await expect(reader.getByRole("heading", { level: 1, name: "Members" })).toBeVisible();
    const card = reader.getByRole("link", { name: new RegExp(member) });
    await expect(card).toHaveAttribute("href", `/collective/moya-${tag}`);
    await cleanAtEachWidth(reader);

    await card.click();
    await expect(reader).toHaveURL(new RegExp(`/collective/moya-${tag}$`));
    await expect(reader.getByRole("heading", { level: 1, name: member })).toBeVisible();
    await expect(reader.getByText("A second thought.")).toBeVisible();
    await expect(reader.getByRole("link", { name: "SoundCloud" })).toHaveAttribute("href", "https://soundcloud.com/moya");
    await cleanAtEachWidth(reader);
    await visitor.close();
  });
}
