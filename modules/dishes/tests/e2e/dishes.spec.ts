// dishes in a browser (`dev plans/contracts/dishes.md` §7): the owner, on a phone, adds a dish by its
// name, gives it one of the site's renders, its words, a part with a photo and a version, looks at the
// draft on the site's own page, and marks it as perfected; a visitor finds it only then. Then a photo
// with its blink, on the site too, an editor who can't sign off, and a dish taken down again. The
// first flow has nothing serious for axe on any page, in both themes, at a phone's 390 and at 1440,
// and each control on a phone is at least 44px each way; the second runs in the default theme. The site's pages are the harness's own (harness/web/src/dishes.tsx), and what a
// dish may have is the end-to-end server's (harness/options.py).
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, drawPng, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const PHONE = { width: 390, height: 844 } as const;
const DESKTOP = { width: 1440, height: 900 } as const;
const ALLERGENS = "Contains wheat and milk. Made in a kitchen that also handles nuts.";

/** axe at a phone's width and a computer's, and nothing wider than the window. */
async function cleanAtEachWidth(page: Page): Promise<void> {
  for (const size of [DESKTOP, PHONE]) {
    await page.setViewportSize(size);
    expect(await axe(page), `${String(size.width)}px`).toEqual([]);
    const spare = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(spare, `${String(size.width)}px`).toBeLessThanOrEqual(0);
  }
}

/** The controls in the page's own part, its dialogs with them, that are under 44px either way, as a phone draws them. */
async function tooSmall(page: Page): Promise<string[]> {
  await page.setViewportSize(PHONE);
  return page.getByRole("main").evaluate((root) =>
    [...root.querySelectorAll<HTMLElement>("button, a, input:not([type=radio]), select, textarea, label:has(input[type=radio])")]
      .filter((each) => each.checkVisibility())
      .map((each) => ({ name: each.getAttribute("aria-label") ?? each.textContent, box: each.getBoundingClientRect() }))
      .filter(({ box }) => box.width < 43.5 || box.height < 43.5)
      .map(({ name, box }) => `${name}: ${String(Math.round(box.width))} by ${String(Math.round(box.height))}`),
  );
}

async function add(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: "Add a dish" }).click();
  const adding = page.getByRole("dialog", { name: "Add a dish" });
  await adding.getByRole("textbox", { name: "Name" }).fill(name);
  expect(await tooSmall(page)).toEqual([]);
  await adding.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

/** Uploads a picture in the open picker, says what it shows, and places it. */
async function upload(page: Page, title: string, file: { name: string; buffer: Buffer }, alt: string): Promise<void> {
  const picker = page.getByRole("dialog", { name: title });
  await picker.getByLabel("Upload an image").setInputFiles({ ...file, mimeType: "image/png" });
  await picker.getByRole("textbox", { name: "Alt text: what's in the picture, for screen readers" }).fill(alt);
  await picker.getByRole("button", { name: "Place it" }).click();
  await expect(picker).toBeHidden();
}

async function save(page: Page, label = "Save"): Promise<void> {
  await page.getByRole("button", { name: label, exact: true }).click();
  await expect(page.getByRole("region", { name: "Changes not saved" })).toBeHidden();
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the owner perfects a dish on a phone, and only then does a visitor see it (${name})`, async ({ page, browser }) => {
    test.slow(); // a screen at a time, each checked by axe at two widths
    await page.setViewportSize(PHONE);
    const owner = await makeUser(page.request, "dishes", { totp: true, roles: ["member", "owner"] });
    const tag = randomBytes(4).toString("hex");
    const dish = `Tomato tart ${tag}`;
    const path = `/dishes/tomato-tart-${tag}`;

    await signInTo(page, owner, "/admin/dishes");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Dishes" })).toBeVisible();
    await add(page, dish);
    await expect(page.getByRole("textbox", { name: "Address" })).toHaveValue(`tomato-tart-${tag}`);
    await expect(page.getByText("It still needs a summary, a picture and the allergen line.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Mark as perfected" })).toBeDisabled();

    // One of the site's own renders, its blink with it.
    await page.getByRole("button", { name: "Choose a picture of the dish" }).click();
    const renders = page.getByRole("dialog", { name: "Choose a picture of the dish" });
    await expect(renders.getByRole("list", { name: "From the site" }).getByRole("listitem")).toHaveCount(2);
    await cleanAtEachWidth(page);
    expect(await tooSmall(page)).toEqual([]);
    await renders.getByRole("button", { name: "Tomato tart" }).click();
    await expect(page.getByText("Tomato tart, with a blink")).toBeVisible();

    await page.getByRole("textbox", { name: "Tagline" }).fill("Late summer, on a plate.");
    await page.getByRole("textbox", { name: "Summary" }).fill("A crisp open tart of slow-roasted tomatoes.");
    await page.getByRole("radio", { name: "Butter" }).check();
    await page.getByRole("button", { name: "Add a part" }).click();
    await page.getByRole("textbox", { name: "Part", exact: true }).fill("Rye crust");
    await page.getByRole("textbox", { name: "Its job" }).fill("Holds it all and stays crisp");
    await page.getByRole("button", { name: "Choose a picture of Rye crust" }).click();
    await page.getByRole("dialog", { name: "Choose a picture of Rye crust" }).getByRole("button", { name: "Use a photo instead" }).click();
    await upload(page, "Choose a photo of Rye crust", { name: "crust.png", buffer: await drawPng(page, 64) }, "A rye crust, baked");
    await page.getByRole("button", { name: "Add a version" }).click();
    await page.getByRole("textbox", { name: "Version", exact: true }).fill("Dairy-free");
    await page.getByRole("textbox", { name: "What changes" }).fill("Almond cheese in place of the herbed one");
    await page.getByRole("textbox", { name: "Allergen line" }).fill(ALLERGENS);
    await page.getByRole("combobox", { name: "Its place" }).selectOption("Wide tile");
    expect(await tooSmall(page)).toEqual([]);
    await cleanAtEachWidth(page);
    await save(page);

    // The draft on the site's own page: marked, and only for people who work on dishes.
    const visitor = await browser.newContext({ viewport: PHONE });
    const reader = await visitor.newPage();
    const refused = await reader.goto(path);
    expect(refused?.status()).toBe(404);
    expect(await refused?.text()).not.toContain(dish);
    await expect(reader.getByRole("heading", { name: "There’s no such dish" })).toBeVisible();
    const [preview] = await Promise.all([page.waitForEvent("popup"), page.getByRole("link", { name: "See it on the site" }).click()]);
    await expect(preview.getByRole("heading", { level: 1, name: dish })).toBeVisible();
    await theme(preview, name, canvas);
    const mark = preview.getByRole("complementary", { name: "Draft" });
    await expect(mark).toContainText("This is a draft.");
    await expect(preview.locator('meta[name="robots"]')).toHaveAttribute("content", "noindex");
    await expect(preview.getByText(ALLERGENS)).toBeVisible();
    await cleanAtEachWidth(preview);
    await mark.getByRole("link", { name: "Back to the editor" }).click();
    await expect(preview).toHaveURL(/\/admin\/dishes\/[0-9a-f-]{36}$/);
    await preview.close();

    // The sign-off says the allergen line once more, then the dish is on the site.
    await page.getByRole("button", { name: "Mark as perfected" }).click();
    const asked = page.getByRole("dialog", { name: `Mark ${dish} as perfected?` });
    await expect(asked.getByText(ALLERGENS)).toBeVisible();
    await cleanAtEachWidth(page);
    await asked.getByRole("button", { name: "Mark as perfected" }).click();
    await expect(page.getByText(/^Perfected by .+, [A-Z][a-z]+ \d{1,2}, \d{4}\.$/)).toBeVisible();
    expect(await tooSmall(page)).toEqual([]);
    await cleanAtEachWidth(page);

    const shown = await reader.goto(path);
    expect(shown?.status()).toBe(200);
    const copy = (await shown?.text()) ?? "";
    for (const words of [dish, "Rye crust: Holds it all and stays crisp", "Dairy-free: Almond cheese", ALLERGENS, '"@type":"MenuItem"']) {
      expect(copy.replaceAll('": "', '":"')).toContain(words);
    }
    expect(copy).not.toContain('"Recipe"');
    await theme(reader, name, canvas);
    await expect(reader.getByRole("heading", { level: 1, name: dish })).toBeVisible();
    await expect(reader.getByRole("complementary", { name: "Draft" })).toHaveCount(0);
    await expect(reader.getByRole("img", { name: "A round tomato tart seen from above" })).toHaveJSProperty("naturalWidth", 1200);
    await cleanAtEachWidth(reader);
    await reader.goto("/dishes");
    await expect(reader.getByRole("link", { name: dish })).toHaveAttribute("href", path);
    await visitor.close();

    // The list: it stands as perfected, with its place on the home page.
    await page.setViewportSize(DESKTOP);
    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Dishes" }).click();
    const row = page.getByRole("list", { name: "Dishes, in order" }).getByRole("listitem").filter({ hasText: dish });
    await expect(row).toContainText("Perfected");
    await expect(row).toContainText("Home page: Wide tile");
    expect(await tooSmall(page)).toEqual([]);
    await cleanAtEachWidth(page);
  });
}

test("a photo takes a blink of its own size alone, and an editor who can't sign off can take the dish down", async ({ page, browser }) => {
  const owner = await makeUser(page.request, "dishes-photo", { totp: true, roles: ["member", "owner"] });
  const tag = randomBytes(4).toString("hex");
  const dish = `Mushroom broth ${tag}`;
  await signInTo(page, owner, "/admin/dishes");
  await add(page, dish);
  await page.getByRole("button", { name: "Choose a picture of the dish" }).click();
  await page.getByRole("dialog", { name: "Choose a picture of the dish" }).getByRole("button", { name: "Use a photo instead" }).click();
  await upload(page, "Choose a photo of the dish", { name: "broth.png", buffer: await drawPng(page, 96) }, "A bowl of broth");
  await page.getByRole("button", { name: "Add a blink to the picture of the dish" }).click();
  await upload(page, "Choose the blink picture", { name: "small.png", buffer: await drawPng(page, 80) }, "A smaller bowl");
  await expect(page.getByText(/exactly the same size, 96 by 96/)).toBeVisible();
  await page.getByRole("button", { name: "Add a blink to the picture of the dish" }).click();
  await upload(page, "Choose the blink picture", { name: "steam.png", buffer: await drawPng(page, 96) }, "A bowl of broth, steaming");
  await expect(page.getByText("A photo, with a blink")).toBeVisible();
  await page.getByRole("textbox", { name: "Summary" }).fill("Slow broth, strained twice.");
  await page.getByRole("textbox", { name: "Allergen line" }).fill("Contains soy.");
  await save(page);
  await page.getByRole("button", { name: "Mark as perfected" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Mark as perfected" }).click();
  await expect(page.getByRole("link", { name: "View on the site" })).toBeVisible();
  const address = page.url();

  // The photo and its blink are on the page a visitor opens, each the size it was uploaded at.
  const visitor = await browser.newContext();
  const site = await visitor.newPage();
  await site.goto(`/dishes/mushroom-broth-${tag}`);
  const photo = site.getByRole("img", { name: "A bowl of broth", exact: true });
  await expect(photo).toBeVisible();
  for (const frame of [photo, site.locator("img.dishes-blink")]) {
    await expect(frame).toHaveCount(1);
    await expect.poll(() => frame.evaluate((image: HTMLImageElement) => [image.complete && image.naturalWidth > 0, image.width / image.height])).toEqual([true, 1]);
  }
  await visitor.close();

  // The signed-off words are a signer's to change; the editor reads them, and may take the dish down.
  const other = await browser.newContext({ viewport: PHONE });
  const desk = await other.newPage();
  const editor = await makeUser(desk.request, "dishes-editor", { totp: true, roles: ["member", "editor"] });
  await signInTo(desk, editor, new URL(address).pathname);
  await expect(desk.getByText("This dish is signed off")).toBeVisible();
  await expect(desk.getByRole("textbox", { name: "Allergen line" })).toBeDisabled();
  await cleanAtEachWidth(desk);
  await desk.getByRole("button", { name: "Take it down" }).click();
  await desk.getByRole("dialog", { name: `Take ${dish} down?` }).getByRole("button", { name: "Take it down" }).click();
  await expect(desk.getByRole("textbox", { name: "Allergen line" })).toBeEnabled();
  await expect(desk.getByRole("button", { name: "Mark as perfected" })).toHaveCount(0);
  const gone = await other.request.get(`/dishes/mushroom-broth-${tag}`);
  expect(gone.status()).toBe(404);

  // The editor's save, and the owner's page read before it: the owner is shown the dish as it is now.
  await desk.getByRole("textbox", { name: "Allergen line" }).fill("Contains soy and celery.");
  await save(desk);
  await other.close();
  await page.getByRole("textbox", { name: "Tagline" }).fill("Strained twice.");
  await save(page, "Save and sign off");
  await expect(page.getByRole("textbox", { name: "Allergen line" })).toHaveValue("Contains soy and celery.");
  await expect(page.getByRole("button", { name: "Mark as perfected" })).toBeEnabled();
});

// What an editor writes is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md` §7): on the
// site, only who may sign a dish off brings its words from before back, and that signs it off; taken
// down and deleted, it's undone from the note, a draft with everything on it.
for (const [where, size] of [
  ["a desktop", DESKTOP],
  ["a phone", PHONE],
] as const) {
  test(`an earlier version of a dish comes back, and so does the dish from the trash, on ${where}`, async ({ page, browser }) => {
    await page.setViewportSize(size);
    const owner = await makeUser(page.request, "dishes-history", { totp: true, roles: ["member", "owner"] });
    const tag = randomBytes(4).toString("hex");
    const dish = `Plum cake ${tag}`;
    const address = `/dishes/plum-cake-${tag}`;
    await signInTo(page, owner, "/admin/dishes");
    await add(page, dish);
    await page.getByRole("button", { name: "Choose a picture of the dish" }).click();
    await page.getByRole("dialog", { name: "Choose a picture of the dish" }).getByRole("button", { name: "Tomato tart" }).click();
    await page.getByRole("textbox", { name: "Summary" }).fill("A cake with plums on top.");
    await page.getByRole("button", { name: "Add a version" }).click();
    await page.getByRole("textbox", { name: "Version", exact: true }).fill("Dairy-free");
    const allergens = page.getByRole("textbox", { name: "Allergen line" });
    await allergens.fill("Contains wheat and milk.");
    await save(page);
    await page.getByRole("button", { name: "Mark as perfected" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Mark as perfected" }).click();
    await expect(page.getByRole("link", { name: "View on the site" })).toBeVisible();
    await allergens.fill("Contains wheat and nuts.");
    await page.getByRole("button", { name: "Remove Dairy-free" }).click();
    await save(page, "Save and sign off");
    await expect(page.getByText("Saved: the site shows it now.")).toBeVisible();
    const editing = page.url();

    // An editor who can't sign off may look, and is told why it stays as it is.
    const other = await browser.newContext({ viewport: size });
    const desk = await other.newPage();
    const editor = await makeUser(desk.request, "dishes-looks", { totp: true, roles: ["member", "editor"] });
    await signInTo(desk, editor, new URL(editing).pathname);
    const opened = async (on: Page) => {
      await on.getByRole("button", { name: "History" }).click();
      // Measured where no note is open: the notes' own Close is the kit's.
      if (size === PHONE && on === desk) expect(await tooSmall(on)).toEqual([]);
      await on.getByRole("dialog", { name: "History" }).getByRole("listitem").nth(1).getByRole("button").click();
      const version = on.getByRole("dialog", { name: /^Version from / });
      await expect(version.getByRole("region", { name: "Allergens" }).locator("ins")).toHaveText("milk.");
      await expect(version.getByText("This is live on your site")).toBeVisible();
      return version;
    };
    const looked = await opened(desk);
    if (size === PHONE) expect(await tooSmall(desk)).toEqual([]);
    await looked.getByRole("button", { name: "Bring back this version" }).click();
    await expect(looked.getByText(/This dish is signed off and on the site\. Take it down to change it/)).toBeVisible();
    await other.close();

    const version = await opened(page);
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(allergens).toHaveValue("Contains wheat and milk.");
    await expect(page.getByRole("textbox", { name: "Version", exact: true })).toHaveValue("Dairy-free");
    expect(await (await page.request.get(address)).text()).toContain("Contains wheat and milk.");

    await page.getByRole("button", { name: "Take it down" }).click();
    await page.getByRole("dialog", { name: `Take ${dish} down?` }).getByRole("button", { name: "Take it down" }).click();
    await page.getByRole("button", { name: "Delete this dish" }).click();
    const asked = page.getByRole("dialog", { name: `Delete ${dish}?` });
    await expect(asked).toContainText("The dish goes to Trash for 30 days with its parts and versions, and can be brought back from there.");
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `the delete's question in ${name}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/dishes$/);
    await expect(page.getByText(`“${dish}” moved to Trash.`)).toBeVisible();
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${dish}” is back, as a draft.`)).toBeVisible();
    await page.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(editing);
    await expect(allergens).toHaveValue("Contains wheat and milk.");
    await expect(page.getByRole("textbox", { name: "Version", exact: true })).toHaveValue("Dairy-free");
    await expect(page.getByRole("button", { name: "Mark as perfected" })).toBeEnabled();
  });
}
