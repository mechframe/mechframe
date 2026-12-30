// galleries in a browser (`dev plans/contracts/galleries.md` §7): an editor makes an
// album, picks many photos at once and sees them land in the order of their names,
// puts one first, captions a few and publishes; a visitor looks through them full
// screen by key, touch and Back, and opens a link to one past the first page. Each
// screen has nothing serious for axe, and no sideways scroll, in both themes, at
// 1440 and a phone's 390. And media's picker, whose form is put away while it asks
// about alt text that isn't saved.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, closeNotes, drawPng, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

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

/** A photo's file, wide or tall by its number, each its own picture: the library keeps one of two that are the same. */
async function shot(page: Page, number: number, tag: string): Promise<{ name: string; mimeType: string; buffer: Buffer }> {
  const base64 = await page.evaluate(([at, tag]) => {
    const canvas = document.createElement("canvas");
    [canvas.width, canvas.height] = at % 3 === 0 ? [200, 300] : [300, 200];
    const context = canvas.getContext("2d");
    if (!context) throw new Error("no canvas");
    const ground = context.createImageData(canvas.width, canvas.height);
    for (let pixel = 0; pixel < ground.data.length; pixel += 4) ground.data.set([(at * 47) % 120, (at * 71) % 120, (at * 29) % 120, 255], pixel);
    context.putImageData(ground, 0, 0);
    context.fillStyle = "white";
    context.font = "80px sans-serif";
    context.fillText(String(at), 60, 130);
    context.font = "20px sans-serif";
    context.fillText(tag, 60, 170);
    return canvas.toDataURL("image/jpeg").split(",")[1] ?? "";
  }, [number, tag] as const);
  return { name: `IMG_${String(number)}.jpg`, mimeType: "image/jpeg", buffer: Buffer.from(base64, "base64") };
}

const ask = (page: Page) => ({ Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" });

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`an editor puts up an album and a visitor looks through it (${name})`, async ({ page, browser }) => {
    test.setTimeout(90_000);
    const editor = await makeUser(page.request, "galleries", { totp: true, roles: ["member", "editor"] });
    const tag = randomBytes(4).toString("hex");
    const title = `Summer show ${tag}, the whole night from the doors to the last song and the walk home`;

    await signInTo(page, editor, "/admin/galleries");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { level: 1, name: "Photo albums" })).toBeVisible();
    await page.getByRole("button", { name: "Add an album" }).click();
    const adding = page.getByRole("dialog", { name: "Add an album" });
    await adding.getByRole("textbox", { name: "Title" }).fill(title);
    await adding.getByLabel("Date").fill("2026-07-04");
    await cleanAtEachWidth(page);
    await adding.getByRole("button", { name: "Add", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();

    // Twelve at once, picked in no order; one of them isn't a photo at all.
    const files = await Promise.all([11, 2, 9, 1, 12, 3, 10, 4, 5, 8, 6, 7].map((number) => shot(page, number, tag)));
    await page.getByLabel("Photos to upload").setInputFiles([...files, { name: "IMG_2b.jpg", mimeType: "image/jpeg", buffer: Buffer.from("not a photo") }]);
    await expect(page.getByText("All 12 are up.")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("list", { name: "Photos that didn't go up" })).toContainText("IMG_2b.jpg");
    const tiles = page.getByRole("list", { name: "Photos, in order" });
    await expect(tiles.getByRole("listitem")).toHaveCount(12);
    await cleanAtEachWidth(page);
    await page.getByRole("button", { name: "Leave it out: IMG_2b.jpg" }).click();

    // They're in the order of their names: each picture's shape and color says which it is.
    await page.getByRole("button", { name: "Write them" }).click();
    const one = page.getByRole("dialog");
    await expect(one.getByRole("heading", { name: "Photo 1 of 12" })).toBeVisible();
    await one.getByRole("textbox", { name: "Caption" }).fill("Doors at seven");
    await one.getByRole("textbox", { name: "Alt text" }).fill("A queue outside a barn at dusk");
    await cleanAtEachWidth(page);
    await one.getByRole("button", { name: "Next" }).click();
    await expect(one.getByRole("heading", { name: "Photo 2 of 12" })).toBeVisible();
    await expect(one.getByRole("textbox", { name: "Caption" })).toBeFocused();
    await page.keyboard.type("The first song");
    await page.keyboard.press("Enter");
    await expect(one.getByRole("heading", { name: "Photo 3 of 12" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(one).toBeHidden();
    await expect(tiles.getByRole("button", { name: "Photo 2: The first song" })).toBeVisible();

    // The second photo dragged past the fourth, then both captioned ones put first.
    const second = tiles.getByRole("listitem").nth(1);
    const fourth = tiles.getByRole("listitem").nth(3);
    const box = await fourth.boundingBox();
    if (!box) throw new Error("The tile isn't drawn.");
    await second.dragTo(fourth, { targetPosition: { x: box.width - 10, y: box.height / 2 } });
    await expect(tiles.getByRole("button", { name: "Photo 4: The first song" })).toBeVisible();
    await tiles.getByRole("checkbox", { name: "Select photo 4" }).check();
    await tiles.getByRole("checkbox", { name: "Select photo 1", exact: true }).check();
    await cleanAtEachWidth(page);
    await page.getByRole("button", { name: "Move to the end" }).click();
    await expect(tiles.getByRole("button", { name: "Photo 12: The first song" })).toBeVisible();
    await page.getByRole("button", { name: "Move to the start" }).click();
    await expect(tiles.getByRole("button", { name: "Photo 1, the cover: A queue outside a barn at dusk" })).toBeVisible();
    await expect(tiles.getByRole("button", { name: "Photo 2: The first song" })).toBeVisible();

    await page.getByRole("textbox", { name: "Address" }).fill(`summer-${tag}`);
    await page.getByRole("textbox", { name: "Place" }).fill("The barn");
    await page.getByRole("textbox", { name: "Photos by" }).fill("Sam");
    await page.getByRole("textbox", { name: "Words" }).fill("Doors at seven.\n\nEverybody stayed.");
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByRole("link", { name: "View on the site" })).toHaveAttribute("href", `/photos/summer-${tag}`);
    await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Photo albums" }).click();
    const row = page.getByRole("row", { name: new RegExp(title) });
    await expect(row).toContainText("Live");
    await expect(row).toContainText("12 photos");
    await cleanAtEachWidth(page);

    // A visitor, on the list, the album and a photo.
    const visitor = await browser.newContext({ hasTouch: true });
    const reader = await visitor.newPage();
    const answer = await reader.goto("/photos");
    expect(answer?.status()).toBe(200);
    await theme(reader, name, canvas);
    const card = reader.getByRole("link", { name: new RegExp(title) });
    await expect(card).toContainText("July 4, 2026 · The barn · 12 photos");
    await cleanAtEachWidth(reader);
    await card.click();
    await expect(reader.getByRole("heading", { level: 1, name: title })).toBeVisible();
    const photos = reader.getByRole("list", { name: `Photos in ${title}` });
    await expect(photos.getByRole("button")).toHaveCount(12);
    // Each row one height, and no photo cropped: its box has its picture's own shape.
    const cells = await photos.locator("img").evaluateAll((images) => images.map((image) => ({ box: image.getBoundingClientRect(), shape: Number(image.getAttribute("width")) / Number(image.getAttribute("height")) })));
    for (const { box: drawn, shape } of cells) expect(Math.abs(drawn.width / drawn.height - shape)).toBeLessThan(0.05);
    const rows = new Map<number, number[]>();
    for (const { box: drawn } of cells) rows.set(Math.round(drawn.top), [...(rows.get(Math.round(drawn.top)) ?? []), drawn.height]);
    for (const heights of rows.values()) expect(Math.max(...heights) - Math.min(...heights)).toBeLessThan(2);
    await cleanAtEachWidth(reader);

    await photos.getByRole("button", { name: "A queue outside a barn at dusk" }).click();
    const viewer = reader.getByRole("dialog", { name: title });
    await expect(viewer.getByText("1 of 12", { exact: true })).toBeVisible();
    await expect(viewer.getByText("Doors at seven")).toBeVisible();
    await expect(viewer.getByRole("img", { name: "A queue outside a barn at dusk" })).toBeVisible();
    await cleanAtEachWidth(reader);
    await reader.keyboard.press("ArrowRight");
    await expect(viewer.getByText("2 of 12", { exact: true })).toBeVisible();
    await reader.keyboard.press("End");
    await expect(viewer.getByText("12 of 12", { exact: true })).toBeVisible();
    // One Back leaves the look through, with the focus on the photo it ended on.
    await reader.goBack();
    await expect(viewer).toBeHidden();
    await expect(photos.getByRole("button", { name: "Photo 12 of 12" })).toBeFocused();
    await visitor.close();
  });
}

test("a photo past the first page opens from its link, and a finger goes on from there", async ({ page, browser }) => {
  test.setTimeout(90_000);
  const editor = await makeUser(page.request, "galleries-link", { totp: true, roles: ["member", "editor"] });
  const tag = randomBytes(4).toString("hex");
  await signInTo(page, editor, "/admin/galleries");
  const made = await page.request.post("/api/galleries/admin/albums", { headers: ask(page), data: { title: `Open day ${tag}`, date: "2026-05-02", slug: `open-day-${tag}` } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  // Sixty-three photos: the page has the first sixty in it.
  const pictures = await Promise.all(Array.from({ length: 63 }, (_, index) => shot(page, index + 1, tag)));
  const images: string[] = [];
  for (let at = 0; at < pictures.length; at += 8) {
    const some = await Promise.all(
      pictures.slice(at, at + 8).map(async (file) => {
        const sent = await page.request.post("/api/media/admin/images", { headers: ask(page), multipart: { file } });
        expect(sent.status(), await sent.text()).toBe(201);
        return ((await sent.json()) as { id: string }).id;
      }),
    );
    images.push(...some);
  }
  const added = await page.request.post(`/api/galleries/admin/albums/${id}/photos`, { headers: ask(page), data: { image_ids: images } });
  expect(added.status(), await added.text()).toBe(200);
  const { photos } = (await added.json()) as { photos: { id: string }[] };
  const published = await page.request.post(`/api/galleries/admin/albums/${id}/publish`, { headers: ask(page), data: {} });
  expect(published.status(), await published.text()).toBe(200);

  const phone = await browser.newContext({ viewport: WIDTHS[1], hasTouch: true, isMobile: true });
  const reader = await phone.newPage();
  await reader.goto(`/photos/open-day-${tag}?photo=${photos[61]?.id ?? ""}`);
  const viewer = reader.getByRole("dialog", { name: `Open day ${tag}` });
  await expect(viewer.getByText("62 of 63", { exact: true })).toBeVisible();

  // A real finger, through the browser's own touch input.
  const touch = await phone.newCDPSession(reader);
  const swipe = async (from: number, to: number) => {
    const point = (x: number) => [{ x, y: 400 }];
    await touch.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: point(from) });
    for (let step = 1; step <= 5; step += 1) await touch.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: point(from + ((to - from) * step) / 5) });
    await touch.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  };
  await swipe(300, 80);
  await expect(viewer.getByText("63 of 63", { exact: true })).toBeVisible();
  await swipe(80, 300);
  await expect(viewer.getByText("62 of 63", { exact: true })).toBeVisible();
  // Opened from a link, there's no page to go back to: Close stays on the album.
  await viewer.getByRole("button", { name: "Close" }).click();
  await expect(viewer).toBeHidden();
  await expect(reader).toHaveURL(new RegExp(`/photos/open-day-${tag}$`));
  await expect(reader.getByRole("heading", { level: 1, name: `Open day ${tag}` })).toBeVisible();
  await phone.close();
});

test("media's picker puts its form away while it asks about alt text that isn't saved", async ({ page }) => {
  const editor = await makeUser(page.request, "galleries-picker", { totp: true, roles: ["member", "editor"] });
  await signInTo(page, editor, "/admin/galleries");
  const made = await page.request.post("/api/galleries/admin/albums", { headers: ask(page), data: { title: "Picking", date: "2026-05-02" } });
  const { id } = (await made.json()) as { id: string };
  await page.goto(`/admin/galleries/${id}`);
  await page.getByRole("button", { name: "From the library" }).click();
  const picker = page.getByRole("dialog", { name: "Choose a photo" });
  await picker.getByLabel("Upload an image").setInputFiles({ name: "door.png", mimeType: "image/png", buffer: await drawPng(page, 64) });
  const alt = picker.getByRole("textbox", { name: /^Alt text/ });
  await alt.fill("A door");
  await page.keyboard.press("Escape");
  await expect(picker.getByText("Your alt text isn't saved. Leave it?")).toBeVisible();
  await expect(alt).toBeHidden();
  await picker.getByRole("button", { name: "Keep writing" }).click();
  await expect(alt).toHaveValue("A door");
  await picker.getByRole("button", { name: "Place it" }).click();
  await expect(page.getByRole("button", { name: "Photo 1, the cover: A door" })).toBeVisible();
  await closeNotes(page);
});
