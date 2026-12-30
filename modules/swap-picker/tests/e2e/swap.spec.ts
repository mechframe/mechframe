// swap-picker in a browser (`dev plans/contracts/swap-picker.md` §2, §7): an
// editor fills in a place on Content › Swap picker, with a render, a photo, a
// color, a note and what a choice is, but can't put it on the site; the owner
// reads its allergen lines and does. A visitor finds nothing there before that,
// then changes the picture, the words and the allergen line by mouse and by the
// arrow keys. Each screen has nothing serious for axe and no sideways scroll, in
// both themes, at 1440 and a phone's 390, where each control is at least 44px
// each way. Each test has a place of its own (harness/options.py), since a
// place holds one picker, and starts by emptying it.
import { randomBytes } from "node:crypto";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, closeNotes, drawPng, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const PHONE = { width: 390, height: 844 } as const;
const DESKTOP = { width: 1440, height: 900 } as const;
const OAT = "Contains oats and sesame.";
const RYE = "Contains rye. Made in a kitchen that also handles nuts.";
const PLACES: Record<string, string> = Object.fromEntries(Object.keys(THEMES).map((name, at) => [name, ["base", "topping"][at] ?? "base"]));

function headers(page: Page) {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

/** The place with nothing in it, as a run before this one may have left a picker there. */
async function empty(page: Page, place: string): Promise<void> {
  const one = `/api/swap-picker/admin/pickers/${place}`;
  type Row = { place: string; picker: { status: string; version: number } | null };
  const read = async () => ((await (await page.request.get("/api/swap-picker/admin/pickers")).json()) as { places: Row[] }).places.find((each) => each.place === place)?.picker;
  const there = await read();
  if (!there) return;
  if (there.status === "published") expect((await page.request.post(`${one}/unpublish`, { headers: headers(page) })).ok()).toBe(true);
  expect((await page.request.delete(one, { headers: headers(page) })).ok()).toBe(true);
}

/** A probe note, live: what the harness offers for a choice to be. */
async function note(page: Page, title: string, slug: string): Promise<void> {
  const made = await page.request.post("/api/probe/notes", { headers: headers(page), data: { slug, title } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  expect((await page.request.post(`/api/probe/notes/${id}/publish`, { headers: headers(page) })).status()).toBe(204);
}

/** axe at a phone's width and a computer's, and nothing wider than the window. */
async function cleanAtEachWidth(page: Page): Promise<void> {
  for (const size of [PHONE, DESKTOP]) {
    await page.setViewportSize(size);
    expect(await axe(page), `${String(size.width)}px`).toEqual([]);
    const spare = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(spare, `${String(size.width)}px`).toBeLessThanOrEqual(0);
  }
}

/** The controls under 44px either way, as a phone draws them. */
async function tooSmall(page: Page, root: Locator): Promise<string[]> {
  await page.setViewportSize(PHONE);
  const small = await root.evaluate((at) =>
    [...at.querySelectorAll<HTMLElement>("button, a, input:not([type=radio]), select, textarea, label:has(input[type=radio])")]
      .filter((each) => each.checkVisibility())
      .map((each) => ({ name: each.getAttribute("aria-label") ?? each.textContent, box: each.getBoundingClientRect() }))
      .filter(({ box }) => box.width < 43.5 || box.height < 43.5)
      .map(({ name, box }) => `${name}: ${String(Math.round(box.width))} by ${String(Math.round(box.height))}`),
  );
  await page.setViewportSize(DESKTOP);
  return small;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor fills in a picker, the owner puts it up, and a visitor changes the picture and the words (${name})`, async ({ page, browser }) => {
    test.slow(); // a screen at a time, each checked by axe at two widths
    const place = PLACES[name] ?? "base";
    const label = place === "base" ? "Base" : "Topping";
    const editor = await makeUser(page.request, "swap", { totp: true, roles: ["member", "editor"] });
    const owner = await makeUser(page.request, "swap-owner", { totp: true, roles: ["member", "owner"] });
    const tag = randomBytes(4).toString("hex");
    const title = `Pick yours ${tag}`;
    const thing = `Rye loaf ${tag}`;
    const main = page.getByRole("main");

    const visitor = await browser.newContext();
    const reader = await visitor.newPage();

    // The owner's window, first to empty the place, last to put the picker up.
    const theirs = await browser.newContext();
    const theirPage = await theirs.newPage();
    await signInTo(theirPage, owner, "/admin/swap-picker");
    await empty(theirPage, place);

    await signInTo(page, editor, "/admin/swap-picker");
    await note(page, thing, `rye-${tag}`);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Swap picker" })).toBeVisible();
    await expect(page.getByRole("row", { name: new RegExp(`^${label}`) })).toContainText("Not set up");
    await cleanAtEachWidth(page);
    expect(await tooSmall(page, main)).toEqual([]);
    await page.getByRole("link", { name: `Set up ${label}` }).click();

    await page.getByRole("textbox", { name: "Title" }).fill(title);
    await page.getByRole("textbox", { name: "Line under it" }).fill("The filling stays the same.");
    // The first: one of the site's renders, a color and a note.
    await page.getByRole("button", { name: "Add a choice" }).click();
    await page.getByRole("textbox", { name: "Name", exact: true }).fill("Oat base");
    await page.getByRole("button", { name: "Choose a picture of Oat base" }).click();
    const renders = page.getByRole("dialog", { name: /picture of Oat base/ });
    await cleanAtEachWidth(page);
    expect(await tooSmall(page, renders)).toEqual([]);
    await renders.getByRole("button", { name: "Tomato tart" }).click();
    await expect(renders).toBeHidden();
    await page.getByRole("radio", { name: "Butter" }).check();
    await page.getByRole("textbox", { name: "First note's words" }).fill("Oats in place of wheat.");
    await page.getByRole("textbox", { name: "Allergen line" }).fill(OAT);
    await cleanAtEachWidth(page);
    expect(await tooSmall(page, main)).toEqual([]);
    await page.getByRole("button", { name: "Close Oat base" }).click();
    // The second: a photo uploaded here, and the note it is.
    await page.getByRole("button", { name: "Add a choice" }).click();
    await page.getByRole("textbox", { name: "Name", exact: true }).fill("Rye base");
    await page.getByRole("textbox", { name: "Allergen line" }).fill(RYE);
    await page.getByRole("button", { name: "Choose a picture of Rye base" }).click();
    await page.getByRole("dialog", { name: /picture of Rye base/ }).getByRole("button", { name: "Use a photo instead" }).click();
    const photos = page.getByRole("dialog", { name: /photo of Rye base/ });
    await photos.getByLabel("Upload an image").setInputFiles({ name: "rye.png", mimeType: "image/png", buffer: await drawPng(page, 64) });
    await photos.getByRole("textbox", { name: "Alt text: what's in the picture, for screen readers" }).fill("A rye loaf, sliced");
    await photos.getByRole("button", { name: "Place it" }).click();
    await expect(photos).toBeHidden();
    await expect(page.getByText("A photo", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Say which one Rye base is" }).click();
    const things = page.getByRole("dialog", { name: "What is Rye base?" });
    const kind = things.getByRole("combobox", { name: "Show" });
    if (await kind.count()) await kind.selectOption({ label: "Notes" });
    await things.getByRole("searchbox", { name: "Search notes" }).fill(tag);
    await things.getByRole("button", { name: "Search" }).click();
    await expect(things.getByRole("button", { name: `Choose ${thing}` })).toBeVisible();
    await cleanAtEachWidth(page);
    expect(await tooSmall(page, things)).toEqual([]);
    await things.getByRole("button", { name: `Choose ${thing}` }).click();
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("region", { name: "Changes not saved" })).toBeHidden();
    await expect(page.getByText("Someone who may put pickers live does that.")).toBeVisible();
    await expect(page.getByRole("list", { name: "What it still needs" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Put it live" })).toHaveCount(0);
    await cleanAtEachWidth(page);

    // Nothing of a draft's reaches a visitor, not even its title, and a page whose place has no
    // picker on the site yet logs no error for it.
    const logged: string[] = [];
    reader.on("console", (message) => {
      if (message.type() === "error") logged.push(message.text());
    });
    await reader.goto(`/swap.html?place=${place}`);
    await expect(reader.getByRole("heading", { level: 1, name: "The home page" })).toBeVisible();
    const none = await reader.request.get(`/api/swap-picker/pickers/${place}`);
    expect(none.status()).toBe(200);
    expect(await none.json()).toEqual({ empty: true });
    await expect(reader.getByRole("radiogroup")).toHaveCount(0);
    expect(logged).toEqual([]);

    // The owner reads each allergen line once more, then it's on the site.
    await theirPage.goto(`/admin/swap-picker/${place}`);
    await theme(theirPage, name, canvas);
    await theirPage.getByRole("button", { name: "Put it live" }).click();
    const asked = theirPage.getByRole("dialog", { name: `Put ${title} live?` });
    await expect(asked.getByText(OAT)).toBeVisible();
    await expect(asked.getByText(RYE)).toBeVisible();
    await cleanAtEachWidth(theirPage);
    expect(await tooSmall(theirPage, asked)).toEqual([]);
    await asked.getByRole("button", { name: "Put it live" }).click();
    await expect(theirPage.getByText("Visitors see it now.")).toBeVisible();
    await theirPage.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Swap picker" }).click();
    await expect(theirPage.getByRole("row", { name: new RegExp(`^${label}`) })).toContainText("Live");
    await cleanAtEachWidth(theirPage);

    // The editor again: it's on the site, so it's theirs to read and take down, not change.
    await page.reload();
    await theme(page, name, canvas);
    await expect(page.getByText("This picker is on the site")).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Title" })).toBeDisabled();
    await cleanAtEachWidth(page);

    // The visitor, by mouse.
    await reader.reload();
    await theme(reader, name, canvas);
    const section = reader.getByRole("region", { name: title });
    await expect(section.getByRole("radio", { name: "Oat base" })).toBeChecked();
    await expect(section.getByText(OAT)).toBeVisible();
    await expect(section.getByRole("img", { name: /tart/i })).toBeVisible();
    await cleanAtEachWidth(reader);
    expect(await tooSmall(reader, section)).toEqual([]);
    await section.getByRole("radio", { name: "Rye base" }).click();
    await expect(section.getByText(RYE)).toBeVisible();
    await expect(section.getByText(OAT)).toHaveCount(0);
    const photo = section.getByRole("img", { name: "A rye loaf, sliced" });
    await expect.poll(() => photo.evaluate((image) => (image as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
    await expect(section.getByRole("link", { name: `More about ${thing}` })).toBeVisible();
    await cleanAtEachWidth(reader);

    // By the keys alone, on a page that draws it its own way; and nothing moves for someone who asks for that.
    await reader.emulateMedia({ reducedMotion: "reduce" });
    await reader.goto(`/swap.html?place=${place}&own=1`);
    const own = reader.getByTestId("own-panel");
    await expect(own).toContainText("Oat base");
    await expect(own).toHaveAttribute("aria-live", "polite");
    await reader.getByRole("radio", { name: "Oat base" }).focus();
    await reader.keyboard.press("ArrowRight");
    await expect(reader.getByRole("radio", { name: "Rye base" })).toBeFocused();
    await expect(own).toContainText(`Rye base${RYE}`);
    await reader.keyboard.press("ArrowRight");
    await expect(own).toContainText(`Oat base${OAT}`);
    await reader.goto(`/swap.html?place=${place}`);
    await expect.poll(() => reader.locator(".mf-swap-shown").evaluate((shown) => getComputedStyle(shown).animationName)).toBe("none");
    await visitor.close();

    // Down again, by the editor, who may do that much; then the place is empty.
    await page.getByRole("button", { name: "Take it down" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Take it down" }).click();
    await expect(page.getByRole("textbox", { name: "Title" })).toBeEnabled();
    await page.getByRole("button", { name: "Delete this picker" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
    await expect(page).toHaveURL(/\/admin\/swap-picker$/);
    await expect(page.getByRole("row", { name: new RegExp(`^${label}`) })).toContainText("Not set up");
    await theirs.close();
  });
}

// What's written of a picker is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md`
// §7): a choice removed, brought back from its History; then the picker deleted, and undone from the
// note, back in its place.
for (const [size, place, label] of [
  [DESKTOP, "sauce", "Sauce"],
  [PHONE, "side", "Side"],
] as const) {
  test(`an earlier version of a picker comes back, and so does the picker from the trash, at ${String(size.width)} px`, async ({ page }) => {
    await page.setViewportSize(size);
    const owner = await makeUser(page.request, "swap-history", { totp: true, roles: ["member", "owner"] });
    await signInTo(page, owner, "/admin/swap-picker");
    await empty(page, place);
    await page.goto(`/admin/swap-picker/${place}`);
    const title = page.getByRole("textbox", { name: "Title" });
    await expect(title).toHaveValue("");
    await expect(page.getByRole("button", { name: "History" })).toHaveCount(0);
    await title.fill("Pick yours");
    for (const [name, render, allergens] of [
      ["Oat", "Tomato tart", OAT],
      ["Rye", "Bowl of broth", RYE],
      ["Corn", "Tomato tart", "Nothing to warn about."],
    ] as const) {
      await page.getByRole("button", { name: "Add a choice" }).click();
      await page.getByRole("textbox", { name: "Name", exact: true }).fill(name);
      await page.getByRole("textbox", { name: "Allergen line" }).fill(allergens);
      await page.getByRole("button", { name: `Choose a picture of ${name}` }).click();
      await page.getByRole("dialog", { name: `picture of ${name}` }).getByRole("button", { name: render }).click();
      await page.getByRole("button", { name: `Close ${name}` }).click();
    }
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("region", { name: "Changes not saved" })).toBeHidden();
    await page.getByRole("button", { name: "Put it live" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Put it live" }).click();
    await expect(page.getByText("Visitors see it now.")).toBeVisible();
    await page.getByRole("button", { name: "Remove Corn" }).click();
    await page.getByRole("button", { name: "Update the site" }).click();
    await expect(page.getByText("Saved: the site shows it now.")).toBeVisible();
    await closeNotes(page);
    const names = async () => {
      const shown = (await (await page.request.get(`/api/swap-picker/pickers/${place}`)).json()) as { choices: { name: string }[] };
      return shown.choices.map((each) => each.name);
    };
    expect(await names()).toEqual(["Oat", "Rye"]);

    // Live, and the owner's to bring back: it's on the site again at once.
    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    // The notes open over it have the kit's own Close.
    const small = async (root: Locator) => (await tooSmall(page, root)).filter((each) => !each.startsWith("Close: "));
    if (size === PHONE) expect(await small(list)).toEqual([]);
    await page.setViewportSize(size);
    await list.getByRole("listitem").nth(1).getByRole("button").click();
    const version = page.getByRole("dialog", { name: /^Version from / });
    await expect(version.getByRole("region", { name: "Choices" }).locator("ins")).toContainText(["Corn"]);
    await expect(version.getByText("This is live on your site")).toBeVisible();
    if (size === PHONE) expect(await small(version)).toEqual([]);
    await page.setViewportSize(size);
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await closeNotes(page);
    await expect(page.getByRole("button", { name: "Edit Corn" })).toBeVisible();
    expect(await names()).toEqual(["Oat", "Rye", "Corn"]);

    await page.getByRole("button", { name: "Take it down" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Take it down" }).click();
    await page.getByRole("button", { name: "Delete this picker" }).click();
    const asked = page.getByRole("dialog", { name: `Delete the picker in ${label}?` });
    await expect(asked).toContainText("The place is empty again. The picker goes to Trash for 30 days with its choices, and can be brought back from there.");
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `the delete's question in ${name}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/swap-picker$/);
    await expect(page.getByText(`“${label}” moved to Trash.`)).toBeVisible();
    const row = page.getByRole("row", { name: new RegExp(`^${label}`) });
    await expect(row).toContainText("Not set up");
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${label}” is back, as a draft.`)).toBeVisible();
    await expect(row).toContainText("Draft");
    await page.getByRole("button", { name: "Open" }).click();
    // The trash knows it by its id: that address goes on to its place's.
    await expect(page).toHaveURL(new RegExp(`/admin/swap-picker/${place}$`));
    await expect(title).toHaveValue("Pick yours");
    await expect(page.getByRole("button", { name: "Edit Corn" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Put it live" })).toBeEnabled();
  });
}
