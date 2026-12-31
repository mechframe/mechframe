// Downloads in a browser (`dev plans/contracts/marketplace.md` §2 C and §7): staff add a
// private file on Marketplace › Downloads, straight to the bucket (moto's, behind the
// site's own address); a guest's purchase of it downloads from the emailed key's page,
// and a member's from their account; a refund takes the member's away, and staff revoke
// the guest's, whose page then says so. Each page and dialog has nothing serious for axe,
// in both themes.
//
// The purchases are heard as shop's own events, emitted by the harness's `probe-orders`:
// a real one goes through payments, whose settings are the site's one row, which payments'
// spec connects, clears and closes while this one runs. downloads' contract suite buys
// through shop and the fake Stripe; the whole Marketplace's e2e comes with shop's pages.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { readFile } from "node:fs/promises";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

const API = "/api/downloads";

function sameSite(page: Page) {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

/** A purchase of `files` by `email`, heard as shop's `shop.order.paid`; its order's id. */
async function bought(page: Page, email: string, name: string, files: string[]): Promise<string> {
  const made = await page.request.post("/api/probe-orders/paid", { headers: sameSite(page), data: { email, name, files } });
  expect(made.status(), await made.text()).toBe(201);
  await runJobs(page.request);
  return ((await made.json()) as { order_id: string }).order_id;
}

async function runJobs(request: APIRequestContext): Promise<void> {
  expect((await request.post("/api/_test/jobs/run")).status()).toBe(204);
}

/** The key in the purchase's email to `to`. */
async function keyFor(request: APIRequestContext, to: string): Promise<string> {
  const answer = await request.get(`/api/_test/mail?to=${encodeURIComponent(to)}`);
  expect(answer.status(), await answer.text()).toBe(200);
  const { messages } = (await answer.json()) as { messages: { subject: string; text: string }[] };
  const ready = messages.find((each) => each.subject === "Your downloads are ready");
  expect(ready, `the email to ${to}`).toBeDefined();
  const key = /\/downloads\/([A-Za-z0-9_-]{20,64})/.exec(ready?.text ?? "")?.[1];
  expect(key, `a key in the email to ${to}`).toBeDefined();
  return key ?? "";
}

/** Download, and what the browser saved: its name and bytes. */
async function download(page: Page, button: ReturnType<Page["getByRole"]>): Promise<{ name: string; bytes: Buffer }> {
  const [saved] = await Promise.all([page.waitForEvent("download"), button.click()]);
  const path = await saved.path();
  return { name: saved.suggestedFilename(), bytes: await readFile(path) };
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a file added on Downloads downloads by its key and in the account, until it's refunded or revoked (${name})`, async ({ page, browser }) => {
    // Two sign-ins, an upload and two downloads through the bucket: over a minute here, more under CI's load.
    test.setTimeout(180_000);
    const mark = randomBytes(4).toString("hex");
    const title = `Night Drive ${mark}`;
    const filename = `night-drive-${mark}.mp4`;
    const bytes = randomBytes(4096);

    // Staff add the file: straight to the private bucket, never public.
    const staff = await makeUser(page.request, "downloads-staff", { totp: true, roles: ["member", "admin"] });
    await signInTo(page, staff, "/admin/downloads");
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "Downloads", level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Rules" })).toBeVisible();
    expect(await axe(page)).toEqual([]);

    await page.getByRole("button", { name: "Add a file" }).click();
    const adding = page.getByRole("dialog", { name: "Add a file" });
    await adding.getByLabel("File").setInputFiles({ name: filename, mimeType: "video/mp4", buffer: bytes });
    await adding.getByLabel("Title").fill(title);
    expect(await axe(page)).toEqual([]);
    await adding.getByRole("button", { name: "Add the file" }).click();
    // The bucket is moto's behind the site's own address: finishing an upload (head, copy, head,
    // peek, delete) takes seconds there, as media's and featured's specs allow.
    await expect(page.getByText(`${title} is in the private files.`)).toBeVisible({ timeout: 45_000 });
    await expect(adding).toBeHidden();
    const files = page.getByRole("list", { name: "Private files" });
    await expect(files.getByText(title)).toBeVisible();

    const listed = await page.request.get(`${API}/admin/files`);
    expect(listed.status(), await listed.text()).toBe(200);
    const file = ((await listed.json()) as { items: { id: string; title: string }[] }).items.find((each) => each.title === title);
    expect(file, "the file added").toBeDefined();
    const fileId = file?.id ?? "";

    // A guest buys it: the email's key opens its page, where Download spends one of five.
    const guestName = `Guest ${mark}`;
    const guestEmail = `guest-${mark}@mechframe.test`;
    await bought(page, guestEmail, guestName, [fileId]);
    const key = await keyFor(page.request, guestEmail);
    const guestContext = await browser.newContext();
    const guest = await guestContext.newPage();
    await guest.goto(`/downloads/${key}`);
    await theme(guest, name, canvas);
    await expect(guest.getByRole("heading", { name: "Your download", level: 1 })).toBeVisible();
    await expect(guest.getByText(title)).toBeVisible();
    await expect(guest.getByText("5 of 5 downloads left")).toBeVisible();
    expect(await axe(guest)).toEqual([]);
    const byKey = await download(guest, guest.getByRole("button", { name: "Download" }));
    expect(byKey.name).toBe(filename);
    expect(byKey.bytes.equals(bytes)).toBe(true);
    await expect(guest.getByText("4 of 5 downloads left")).toBeVisible();

    // A member buys it at their confirmed address: it's in their account's Downloads.
    const member = await makeUser(page.request, "downloads-buyer", { totp: true });
    const memberOrder = await bought(page, member.email, `Member ${mark}`, [fileId]);
    const memberContext = await browser.newContext();
    const mine = await memberContext.newPage();
    await signInTo(mine, member, "/account");
    await theme(mine, name, canvas);
    const yours = mine.getByRole("list", { name: "Your downloads" });
    await expect(yours.getByText(title)).toBeVisible();
    await expect(yours.getByText("5 of 5 downloads left")).toBeVisible();
    expect(await axe(mine)).toEqual([]);
    const inAccount = await download(mine, yours.getByRole("button", { name: "Download" }));
    expect(inAccount.name).toBe(filename);
    expect(inAccount.bytes.equals(bytes)).toBe(true);
    await expect(yours.getByText("4 of 5 downloads left")).toBeVisible();

    // The member's order is refunded: it leaves their account.
    const refunded = await page.request.post("/api/probe-orders/refunded", { headers: sameSite(page), data: { order_id: memberOrder } });
    expect(refunded.status(), await refunded.text()).toBe(204);
    await runJobs(page.request);
    await mine.reload();
    await theme(mine, name, canvas);
    await expect(mine.getByText("Nothing to download yet")).toBeVisible();

    // Staff see both purchases; they revoke the guest's, whose page then says so.
    await page.reload();
    await theme(page, name, canvas);
    const guestRow = page.getByRole("row").filter({ hasText: guestName });
    await expect(guestRow.getByText("1 of 5 used")).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: `Member ${mark}` }).getByText("Revoked")).toBeVisible();
    await expect(files.getByText(title)).toBeVisible();
    await guestRow.getByRole("button", { name: "Revoke" }).click();
    const revoking = page.getByRole("dialog", { name: "Revoke this download?" });
    await expect(revoking).toContainText(`${guestName} won't be able to download ${title} any more`);
    expect(await axe(page)).toEqual([]);
    await revoking.getByRole("button", { name: "Revoke" }).click();
    await expect(page.getByText("Revoked. Their links stop working.")).toBeVisible();
    await expect(guestRow.getByText("Revoked")).toBeVisible();

    await guest.reload();
    await theme(guest, name, canvas);
    await expect(guest.getByText("This purchase was refunded or revoked, so it no longer downloads.")).toBeVisible();
    await expect(guest.getByRole("button", { name: "Download" })).toHaveCount(0);
    expect(await axe(guest)).toEqual([]);

    await guestContext.close();
    await memberContext.close();
  });
}

// Closing the tab while a file goes up loses it, so the browser asks first (the owner, 2026-12-25), on another
// page too: leaving by Back, as Add a file covers the page's links, lets the file finish.
test("a file still going up goes on when Downloads is left, and closing its tab asks first", async ({ page }) => {
  test.setTimeout(120_000);
  const staff = await makeUser(page.request, "downloads-tab", { totp: true, roles: ["member", "admin"] });
  await signInTo(page, staff, "/admin/shop/products");
  const title = `Going up ${randomBytes(4).toString("hex")}`;
  const waiting: (() => void)[] = [];
  await page.route(/\/e2e-private\/downloads\//, async (route) => {
    if (route.request().method() === "PUT") await new Promise<void>((go) => waiting.push(go));
    await route.continue();
  });

  await page.locator('a[href="/admin/downloads"]').first().dispatchEvent("click"); // in the phone's closed menu too
  await page.getByRole("button", { name: "Add a file" }).click();
  const adding = page.getByRole("dialog", { name: "Add a file" });
  await adding.getByLabel("File").setInputFiles({ name: "going-up.wav", mimeType: "audio/wav", buffer: randomBytes(4096) });
  // The file's name keeps the box's own gap, with no paragraph margins of the browser's on top.
  await expect(adding.getByText(/^going-up\.wav, /)).toHaveCSS("margin", "0px");
  await adding.getByLabel("Title").fill(title);
  await adding.getByRole("button", { name: "Add the file" }).click();
  await expect.poll(() => waiting.length, { timeout: 60_000 }).toBe(1);

  await page.goBack();
  await expect(page).toHaveURL(/\/admin\/shop\/products$/);
  await expect(adding).toHaveCount(0);
  const closing = page.waitForEvent("dialog");
  await page.close({ runBeforeUnload: true });
  const browsers = await closing;
  expect(browsers.type()).toBe("beforeunload");
  await browsers.dismiss();
  waiting.shift()?.();
  await expect(page.getByText(`${title} is in the private files.`)).toBeVisible({ timeout: 60_000 });
});
