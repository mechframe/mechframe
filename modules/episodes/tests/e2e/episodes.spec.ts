// episodes in a browser (`dev plans/contracts/episodes.md` §6): an editor pastes a
// YouTube link on Content › Episodes, picks a picture and what the video is about,
// and publishes; a visitor who allowed players before finds it in the list and on
// its page, where nothing is asked of YouTube until Play. Each screen has nothing
// serious for axe, and no sideways scroll, in both themes, at 1440 and a phone's 390.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, drawPng, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;
const VIDEO = "https://youtu.be/aBcDeFgHiJk";

/** A probe note, live: what the harness offers for an episode to be about. */
async function note(page: Page, title: string, slug: string): Promise<void> {
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const made = await page.request.post("/api/probe/notes", { headers, data: { slug, title } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  const published = await page.request.post(`/api/probe/notes/${id}/publish`, { headers });
  expect(published.status(), await published.text()).toBe(204);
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

/** Every request for one of YouTube's hosts, from now on. None leaves: the player is stood in. */
async function watched(page: Page): Promise<string[]> {
  const asked: string[] = [];
  await page.context().route(/^https?:\/\/([a-z0-9-]+\.)*(youtube|youtube-nocookie|ytimg|google|googlevideo)\.com\//, async (route) => {
    asked.push(route.request().url());
    await route.fulfill({ contentType: "text/html", body: "<!doctype html><title>Player</title>" });
  });
  return asked;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor puts up an episode and a visitor plays it (${name})`, async ({ page, browser }) => {
    const editor = await makeUser(page.request, "episodes", { totp: true, roles: ["member", "editor"] });
    const tag = randomBytes(4).toString("hex");
    // Long enough that its words need more room than a phone's 16:9 tile has.
    const title = `Banana bread ${tag}, start to finish, with the loaf pan, the oven and all the waiting in between`;
    const thing = `The recipe ${tag}`;
    const asked = await watched(page);

    await signInTo(page, editor, "/admin/episodes");
    await note(page, thing, `recipe-${tag}`);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Episodes" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Episodes" })).toBeVisible();
    await page.getByRole("link", { name: "Add an episode" }).click();

    await page.getByRole("textbox", { name: "YouTube link" }).fill(VIDEO);
    await expect(page.getByText("A video on YouTube.")).toBeVisible();
    await page.getByRole("textbox", { name: "Title" }).fill(title);
    const address = page.getByRole("textbox", { name: "Address" });
    await expect(address).toHaveValue(new RegExp(`^banana-bread-${tag}-start-to-finish-`));
    await address.fill(`banana-bread-${tag}`);
    await page.getByLabel("Date").fill("2026-12-14");
    await page.getByRole("textbox", { name: "Summary" }).fill("One bowl, one pan.\n\nThe whole thing, start to finish.");

    await page.getByRole("button", { name: "Choose what it's about" }).click();
    const about = page.getByRole("dialog", { name: "What's it about?" });
    // Every kind there's something in has a chip; community's messages are never anyone's to choose.
    await expect(about.getByRole("group", { name: "Show" }).getByRole("button", { name: "Everything" })).toBeVisible();
    await expect(about.getByRole("button", { name: "Messages" })).toHaveCount(0);
    await about.getByRole("searchbox").fill(tag);
    await expect(about.getByRole("button", { name: `Choose ${thing}` })).toBeVisible();
    await cleanAtEachWidth(page);
    await about.getByRole("button", { name: `Choose ${thing}` }).click();

    await page.getByRole("button", { name: "Add a picture" }).click();
    const pictures = page.getByRole("dialog", { name: "Choose the episode's picture" });
    await pictures.getByLabel("Upload an image").setInputFiles({ name: `loaf-${tag}.png`, mimeType: "image/png", buffer: await drawPng(page, 128) });
    // Its own form, so placing it must not save the episode behind it, or reload the page.
    await pictures.getByRole("textbox", { name: /^Alt text/ }).fill("A loaf on a board");
    await pictures.getByRole("button", { name: "Place it" }).click();
    await expect(pictures).toBeHidden();
    await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue(title);
    await expect(page.getByRole("button", { name: "Change picture" })).toBeVisible();
    await cleanAtEachWidth(page);

    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByText("Live on the site. Saving changes it there at once.")).toBeVisible();
    await expect(page.getByRole("link", { name: "View on the site" })).toHaveAttribute("href", `/episodes/banana-bread-${tag}`);
    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Episodes" }).click();
    const row = page.getByRole("row", { name: new RegExp(title) });
    await expect(row).toContainText("Live");
    await expect(row).toContainText(thing);
    await cleanAtEachWidth(page);
    // Nothing of YouTube's on any admin screen.
    expect(asked).toEqual([]);

    // A visitor, who said yes to players once: here Play still waits for them.
    const visitor = await browser.newContext();
    const reader = await visitor.newPage();
    const theirs = await watched(reader);
    const answer = await reader.goto("/episodes");
    expect(answer?.status()).toBe(200);
    const asking = reader.getByRole("button", { name: /^(Accept all|Allow all|Accept)$/ });
    if (await asking.count()) await asking.first().click();
    await theme(reader, name, canvas);
    const card = reader.getByRole("link", { name: `${title} December 14, 2026` });
    await expect(card).toBeVisible();
    await cleanAtEachWidth(reader);
    await card.click();
    await expect(reader.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await reader.reload();
    await theme(reader, name, canvas);
    const play = reader.getByRole("button", { name: `Play: ${title}` });
    await expect(play).toBeVisible();
    await expect(reader.getByText("The whole thing, start to finish.")).toBeVisible();
    await expect(reader.getByRole("link", { name: thing })).toHaveAttribute("href", `/probe/notes/recipe-${tag}`);
    await cleanAtEachWidth(reader);
    // The tile grows with its words: none is cut off at its top.
    await reader.setViewportSize(WIDTHS[1]);
    const over = await play.evaluate((button) => {
      const tile = button.closest(".mf-embed-facade");
      const first = tile?.querySelector("p");
      if (!tile || !first) throw new Error("No tile around Play.");
      return tile.getBoundingClientRect().top - first.getBoundingClientRect().top;
    });
    expect(over).toBeLessThan(0);
    await reader.setViewportSize(WIDTHS[0]);
    expect(theirs).toEqual([]);

    await play.click();
    await expect(reader.getByTitle(`YouTube player: ${title}`)).toHaveAttribute("src", "https://www.youtube-nocookie.com/embed/aBcDeFgHiJk?autoplay=1");
    await expect.poll(() => theirs.length).toBeGreaterThan(0);
    await visitor.close();
  });
}

// What's written of an episode is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md`
// §7): the words before the last save, brought back from its History; then the episode deleted, and
// undone from the note.
for (const size of WIDTHS) {
  test(`an earlier version of an episode comes back, and so does the episode from the trash, at ${String(size.width)} px`, async ({ page }) => {
    await page.setViewportSize(size);
    const editor = await makeUser(page.request, "episodes-history", { totp: true, roles: ["member", "editor"] });
    const tag = randomBytes(4).toString("hex");
    const title = `Rye bread ${tag}`;
    await signInTo(page, editor, "/admin/episodes/new");
    await page.getByRole("textbox", { name: "YouTube link" }).fill(VIDEO);
    await page.getByRole("textbox", { name: "Title" }).fill(title);
    const summary = page.getByRole("textbox", { name: "Summary" });
    await summary.fill("Slow rise, dark crust.");
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/episodes\/[0-9a-f-]{36}$/);
    const editing = page.url();
    const path = (await page.getByRole("link", { name: "View on the site" }).getAttribute("href")) ?? "";
    await summary.fill("Slow rise, pale crust.");
    await page.getByRole("button", { name: "Update", exact: true }).click();
    await expect(page.getByRole("button", { name: "Update", exact: true })).toBeDisabled();
    await expect(page.getByText("The episode is updated on the site.")).toBeVisible();

    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    await list.getByRole("listitem").nth(1).getByRole("button").click();
    const version = page.getByRole("dialog", { name: /^Version from / });
    await expect(version.getByRole("region", { name: "Summary" }).locator("ins")).toHaveText(["dark"]);
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(summary).toHaveValue("Slow rise, dark crust.");
    expect((await page.request.get(path)).status()).toBe(200);

    await page.getByRole("button", { name: "Delete", exact: true }).click();
    const asked = page.getByRole("dialog", { name: `Delete ${title}?` });
    await expect(asked).toContainText("Its page goes from the site at once. The episode goes to Trash for 30 days, and can be brought back from there. The video stays on YouTube.");
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `the delete's question in ${name}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page.getByText(`“${title}” moved to Trash.`)).toBeVisible();
    expect((await page.request.get(path)).status()).toBe(404);
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${title}” is back, as a draft.`)).toBeVisible();
    await expect(page.getByRole("link", { name: `Edit ${title}` })).toBeVisible();
    await page.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(editing);
    await expect(summary).toHaveValue("Slow rise, dark crust.");
  });
}
