// The parts modules share, as Chromium draws and works them (harness/web/kit.html,
// `harness/web/src/parts.tsx`; decisions 0155 on): each used by keyboard and by
// touch, clean for axe in every theme at a computer's width and a phone's, with
// nothing wider than the phone, and big enough there for a thumb.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page } from "@playwright/test";

const THEMES = ["machined-dark", "machined-light", "new-release", "vibrant-mindz"] as const;
const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

async function open(page: Page, theme: string): Promise<void> {
  await page.goto("/kit.html");
  await expect(page.getByRole("heading", { level: 1, name: "UI kit" })).toBeVisible();
  await page.evaluate(async (name) => {
    document.documentElement.dataset.theme = name;
    document.body.getBoundingClientRect();
    await Promise.all(document.getAnimations().map((animation) => animation.finished.catch(() => undefined)));
  }, theme);
}

/** Clean at each width: no serious or critical fault, and nothing past the part's edge. */
async function clean(page: Page, part: Locator, what: string): Promise<void> {
  for (const size of WIDTHS) {
    await page.setViewportSize(size);
    const at = `${what} at ${String(size.width)}`;
    const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    expect.soft(violations.filter((each) => each.impact === "serious" || each.impact === "critical").map((each) => `${each.id}: ${each.help}`), at).toEqual([]);
    expect.soft(await part.evaluate((node) => node.scrollWidth - node.clientWidth), `${at}, sideways`).toBeLessThanOrEqual(0);
  }
}

/** The part's own controls that are smaller than a thumb needs, either way. */
const small = (part: Locator) =>
  part.evaluate((node) =>
    [...node.querySelectorAll<HTMLElement>('button, input:not([type="file"])')]
      .filter((each) => each.getClientRects().length > 0)
      .map((each) => ({ name: each.getAttribute("aria-label") ?? each.textContent, ...each.getBoundingClientRect().toJSON() }) as { name: string; width: number; height: number })
      .filter((each) => each.height < 44 || each.width < 44)
      .map((each) => `${each.name}: ${String(Math.round(each.width))} by ${String(Math.round(each.height))}`),
  );

test.describe("finding a thing and putting it in", () => {
  for (const theme of THEMES) {
    test(`it's clean open on every kind, on one, and with nothing found (${theme})`, async ({ page }) => {
      await open(page, theme);
      await page.getByRole("button", { name: "Choose what it's about" }).click();
      const picker = page.getByRole("dialog", { name: "What's it about?" });
      await expect(picker.getByRole("list", { name: "Songs" }).getByRole("listitem")).toHaveCount(5);
      await clean(page, picker, "every kind");
      expect.soft(await small(picker.locator(".mf-items"))).toEqual([]);
      await picker.getByRole("button", { name: "More songs" }).click();
      await expect(picker.getByRole("button", { name: "Load more" })).toBeVisible();
      await clean(page, picker, "one kind");
      await picker.getByRole("searchbox").fill("zzz");
      await expect(picker.getByText("Nothing in songs matches “zzz”.")).toBeVisible();
      await clean(page, picker, "nothing found");
    });
  }

  test("a thing is found across kinds and put in, with the keyboard alone", async ({ page }) => {
    await open(page, "machined-light");
    await page.getByRole("button", { name: "Choose what it's about" }).focus();
    await page.keyboard.press("Enter");
    const picker = page.getByRole("dialog", { name: "What's it about?" });
    await expect(picker.getByRole("heading", { name: "What's it about?" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(picker.getByRole("searchbox", { name: "Search everything" })).toBeFocused();
    await page.keyboard.type("harbour");
    await expect(picker.getByRole("button", { name: "Choose Harbour T-shirt" })).toBeVisible();
    await expect(picker.getByRole("listitem")).toHaveCount(5); // two songs, two products and a post
    const shirt = picker.getByRole("button", { name: "Choose Harbour T-shirt" });
    for (let presses = 0; presses < 12 && !(await shirt.evaluate((each) => each === document.activeElement)); presses += 1) await page.keyboard.press("Tab");
    await expect(shirt).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(picker).toBeHidden();
    await expect(page.getByText("About: Harbour T-shirt.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Choose what it's about" })).toBeFocused();
  });

  test("a list takes several, each said as it goes in, until it's full", async ({ page }) => {
    await open(page, "machined-light");
    await page.getByRole("button", { name: "Add to the list" }).click();
    const picker = page.getByRole("dialog", { name: "Add to the list" });
    for (const title of ["Harbour lights", "Slow tide", "Night ferry"]) {
      await picker.getByRole("button", { name: `Add ${title}` }).click();
      await expect(picker.getByRole("button", { name: `Added: ${title}` })).toBeFocused();
    }
    await expect(picker.getByText("The list holds 3: take one out to add another.")).toBeVisible();
    await picker.getByRole("button", { name: "Add Paper boats" }).click({ force: true });
    await picker.getByRole("button", { name: "Done" }).click();
    await expect(page.getByText("In the list: Harbour lights, Slow tide, Night ferry.")).toBeVisible();
  });
});

test.describe("rows put in order", () => {
  const TRACKS = ["Harbour lights", "Slow tide", "Night ferry"];
  const order = (list: Locator) => list.getByRole("listitem").evaluateAll((rows) => rows.slice(0, 3).map((row) => row.textContent.replace(/^\d+\. /, "")));
  const middle = async (locator: Locator) => {
    const box = await locator.boundingBox();
    if (!box) throw new Error("It isn't drawn.");
    return { x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2) };
  };
  /** A finger on the glass, as a phone sends it: the browser itself decides whether it scrolls the page. */
  async function fingerOn(page: Page) {
    const client = await page.context().newCDPSession(page);
    return (type: "touchStart" | "touchMove" | "touchEnd", at?: { x: number; y: number }) => client.send("Input.dispatchTouchEvent", { type, touchPoints: at ? [at] : [] });
  }

  for (const theme of THEMES) {
    test(`it's clean, still and with a row held (${theme})`, async ({ page }) => {
      await open(page, theme);
      const part = page.locator('[data-kit="sorting"]');
      const asked = page.locator('[data-kit="sorting-asked"]');
      await asked.getByRole("button", { name: "Move Slow tide" }).click();
      await expect(asked.getByRole("button", { name: "Move Slow tide up" })).toBeVisible();
      await clean(page, part, "a list");
      expect.soft(await small(part)).toEqual([]);
      expect.soft(await small(asked)).toEqual([]);
      await page.setViewportSize(WIDTHS[0]);
      const list = page.getByRole("list", { name: "Tracks, in order" });
      await list.scrollIntoViewIfNeeded();
      const grip = await middle(list.getByRole("button", { name: "Move Harbour lights", exact: true }));
      await page.mouse.move(grip.x, grip.y);
      await page.mouse.down();
      await page.mouse.move(grip.x, grip.y + 30, { steps: 4 });
      await expect(list.locator(".mf-sort-row--held")).toHaveCount(1);
      const { violations } = await new AxeBuilder({ page }).include('[data-kit="sorting"]').analyze();
      expect.soft(violations.map((each) => each.id)).toEqual([]);
      await page.keyboard.press("Escape");
      await expect(list.locator(".mf-sort-row--held")).toHaveCount(0);
      await page.mouse.up();
      expect(await order(list)).toEqual(TRACKS);
    });
  }

  test("a mouse drags a row to its place, by the grip or by its words", async ({ page }) => {
    await open(page, "machined-light");
    const list = page.getByRole("list", { name: "Tracks, in order" });
    await list.scrollIntoViewIfNeeded();
    const from = await middle(list.getByRole("button", { name: "Move Harbour lights", exact: true }));
    const to = await middle(list.getByRole("listitem").nth(2));
    await page.mouse.move(from.x, from.y);
    await page.mouse.down();
    await page.mouse.move(from.x, to.y, { steps: 8 });
    await page.mouse.up();
    expect(await order(list)).toEqual(["Slow tide", "Night ferry", "Harbour lights"]);
    await expect(page.getByText("Harbour lights is number 3 of 6.")).toHaveCount(1);
    const words = await middle(list.getByText("3. Harbour lights"));
    const first = await middle(list.getByRole("listitem").first());
    await page.mouse.move(words.x, words.y);
    await page.mouse.down();
    await page.mouse.move(words.x, first.y, { steps: 8 });
    await page.mouse.up();
    expect(await order(list)).toEqual(TRACKS);
    expect(await page.evaluate(() => getSelection()?.toString())).toBe("");
  });

  test("a finger drags a row by its grip, scrolls the page anywhere else, and carries a row past the screen's edge", async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: 390, height: 500 }, hasTouch: true, isMobile: true });
    const page = await context.newPage();
    await open(page, "vibrant-mindz");
    // The kit's page has a save bar along the screen's foot, over the rows a finger is to reach.
    await page.evaluate(() => {
      for (const bar of document.querySelectorAll<HTMLElement>(".mf-save-bar")) bar.style.display = "none";
    });
    const list = page.getByRole("list", { name: "Tracks, in order" });
    await list.evaluate((node) => {
      node.scrollIntoView({ block: "center" });
    });
    const grip = await middle(list.getByRole("button", { name: "Move Harbour lights", exact: true }));
    const target = await middle(list.getByRole("listitem").nth(2));
    const finger = await fingerOn(page);
    const scroll = () => page.evaluate(() => window.scrollY);
    const was = await scroll();
    await finger("touchStart", grip);
    for (let step = 1; step <= 6; step += 1) await finger("touchMove", { x: grip.x, y: grip.y + Math.round(((target.y - grip.y) * step) / 6) });
    await expect(list.locator(".mf-sort-row--held")).toHaveCount(1);
    await finger("touchEnd");
    expect(await order(list)).toEqual(["Slow tide", "Night ferry", "Harbour lights"]);
    expect(await scroll()).toBe(was);

    // On the words it's the page's, and nothing moves in the list.
    const words = await middle(list.getByText("2. Night ferry"));
    await finger("touchStart", words);
    for (let step = 1; step <= 6; step += 1) await finger("touchMove", { x: words.x, y: words.y - step * 15 });
    await finger("touchEnd");
    await expect.poll(scroll).toBeGreaterThan(was);
    expect(await order(list)).toEqual(["Slow tide", "Night ferry", "Harbour lights"]);

    // Held near the bottom edge, the page scrolls on under it and the row goes to the end.
    await list.evaluate((node) => {
      window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 380);
    });
    const held = await middle(list.getByRole("button", { name: "Move Slow tide", exact: true }));
    const before = await scroll();
    await finger("touchStart", held);
    for (let step = 1; step <= 6; step += 1) await finger("touchMove", { x: held.x, y: held.y + Math.round(((495 - held.y) * step) / 6) });
    await expect.poll(scroll).toBeGreaterThan(before + 200);
    await finger("touchEnd");
    await expect(list.getByRole("listitem").last()).toContainText("Slow tide");
    await context.close();
  });
});

test.describe("files put in", () => {
  for (const theme of THEMES) {
    test(`reads well, on a phone and a computer (${theme})`, async ({ page }) => {
      await open(page, theme);
      const part = page.locator('[data-kit="uploading"]');
      // Each says it where a person looks, and the line that waits keeps its row's height.
      await expect(part.getByText("42% of 118 MB")).toBeVisible();
      await expect(part.getByText("Connection dropped. Trying again.")).toBeVisible();
      await expect(part.getByText("67% of 118 MB")).toBeHidden();
      await expect(part.getByText("Finishing…")).toBeVisible();
      await part.locator('input[type="file"]').first().setInputFiles({ name: "a-very-long-name-for-a-page-of-notes-that-went-in-by-mistake.pdf", mimeType: "application/pdf", buffer: Buffer.from("no") });
      await expect(part.locator('[aria-live="assertive"]').first()).toHaveText("a-very-long-name-for-a-page-of-notes-that-went-in-by-mistake.pdf isn't PNG, JPEG or WebP.");
      await clean(page, part, "one left out");
      expect.soft(await small(part)).toEqual([]);
    });
  }

  test("a file goes in by the chooser, dropped and pasted, and one dropped beside the box doesn't open", async ({ page }) => {
    await open(page, "machined-light");
    const part = page.locator('[data-kit="uploading"]');
    const png = { mimeType: "image/png", buffer: Buffer.from("not really") };
    const asked = page.waitForEvent("filechooser");
    await part.getByRole("button", { name: "Upload photos" }).press("Enter");
    const chooser = await asked;
    expect(chooser.isMultiple()).toBe(true);
    await chooser.setFiles([
      { name: "one.png", ...png },
      { name: "two.png", ...png },
    ]);
    await expect(part.getByText("In: one.png, two.png.")).toBeVisible();

    /** What the browser hands over with a file in it: dropped on, or pasted with the focus on, `target`. */
    const given = async (target: Locator, type: "drop" | "paste", name: string) =>
      target.evaluate(
        (node, { type, name }) => {
          const data = new DataTransfer();
          data.items.add(new File(["not really"], name, { type: "image/png" }));
          const event = type === "paste" ? new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }) : new DragEvent("drop", { dataTransfer: data, bubbles: true, cancelable: true });
          node.dispatchEvent(event);
          return event.defaultPrevented;
        },
        { type, name },
      );
    expect(await given(part.locator(".mf-upload").first(), "drop", "three.png")).toBe(true);
    await expect(part.getByText("In: one.png, two.png, three.png.")).toBeVisible();
    await part.getByRole("button", { name: "Upload photos" }).focus();
    expect(await given(part.getByRole("button", { name: "Upload photos" }), "paste", "four.png")).toBe(true);
    await expect(part.getByText("In: one.png, two.png, three.png, four.png.")).toBeVisible();
    expect(await given(page.locator("h1").first(), "drop", "five.png")).toBe(true);
    await expect(part.getByText("In: one.png, two.png, three.png, four.png.")).toBeVisible();
  });

  test("a phone offers its camera for a photo, not for a song", async ({ browser }) => {
    const context = await browser.newContext({ viewport: WIDTHS[1], hasTouch: true, isMobile: true });
    const page = await context.newPage();
    await open(page, "machined-light");
    const part = page.locator('[data-kit="uploading"]');
    await expect(part.getByRole("button", { name: "Take a photo" })).toHaveCount(1);
    expect.soft(await small(part)).toEqual([]);
    const asked = page.waitForEvent("filechooser");
    await part.getByRole("button", { name: "Take a photo" }).tap();
    await (await asked).setFiles({ name: "photo.jpg", mimeType: "image/jpeg", buffer: Buffer.from("not really") });
    await expect(part.getByText("In: photo.jpg.")).toBeVisible();
    await context.close();
  });
});

test.describe("a day or a time, picked", () => {
  // The browser's own clock and zone, the same on every machine: a Wednesday morning in New York.
  test.use({ timezoneId: "America/New_York" });

  for (const theme of THEMES) {
    test(`reads well, on a phone and a computer (${theme})`, async ({ page }) => {
      await page.clock.setFixedTime(new Date("2026-12-30T15:12:00Z"));
      await open(page, theme);
      const part = page.locator('[data-kit="dates"]');
      await part.getByRole("button", { name: "Friday at 9 AM" }).click();
      await expect(part.getByText("Friday, January 1, 2027 at 9:00 AM, in your own time, Eastern Standard Time.")).toBeVisible();
      await expect(part.getByText("Given: 2027-01-01T09:00.")).toBeVisible();
      await clean(page, part, "one picked");
      expect.soft(await small(part)).toEqual([]);
      await part.getByLabel("Goes live at").fill("2026-12-29T09:00");
      await expect(part.getByText("That's already gone by. Pick a time still to come.")).toBeVisible();
      await expect(part.getByText("Given: nothing.")).toBeVisible();
      await clean(page, part, "one gone by");
    });
  }

  test("is picked with the keyboard alone, and a day has no time zone", async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-12-30T15:12:00Z"));
    await open(page, "machined-light");
    const part = page.locator('[data-kit="dates"]');
    await part.getByRole("button", { name: "Today at 5 PM" }).focus();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(part.getByRole("button", { name: "Tomorrow at 9 AM" })).toBeFocused();
    await expect(part.getByRole("button", { name: "Tomorrow at 9 AM" })).toHaveAttribute("aria-pressed", "true");
    await expect(part.getByLabel("Goes live at")).toHaveValue("2026-12-31T09:00");
    await part.getByRole("button", { name: "Yesterday" }).press("Enter");
    await expect(part.getByText("Day given: 2026-12-29.")).toBeVisible();
    await expect(part.getByText("Tuesday, December 29, 2026.", { exact: true })).toBeVisible();
  });
});
