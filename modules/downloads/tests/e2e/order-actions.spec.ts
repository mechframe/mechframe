// "Resend download links" on shop's Orders (decision 0089, downloads 0.1.1): downloads
// fills the slot `shop.order.actions`, which shop's order panel draws through the
// kernel's `OrderActionParts` for a paid order with nothing to ship. The owner adds a
// private file and a product that delivers it (over the API: the upload dialog and the
// editor have their own specs), buys it on Stripe's page, and finds the order under
// Digital, where Resend download links sits beside Refund. Pressing it mails new keys:
// the new one opens the file's page and the old one no longer does. Stripe is the e2e
// server's fake (harness.stripe_fake), its keys made-up strings, so nothing leaves; the
// Marketplace is closed, so the owner's checkout is a test order. Each page has nothing
// serious for axe, in both themes. It pays through the site's one Stripe connection, so
// it runs in the Marketplace's project, after payments' specs.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// The Stripe connection and the Digital view are the site's: the two themes' runs take turns.
test.describe.configure({ mode: "serial" });

const PAYMENTS = "/api/payments/admin/payments";
const FILES = "/api/downloads/admin/files";
// The fake Stripe's own made-up key and signing secret (harness/stripe_fake.py).
const KEY = "rk_test_" + "fakeStripeKeyForTheTests0001";
const SECRET = "whsec_" + "fakeStripeSigningSecretForTheTests0001";
const READY = "Your downloads are ready";

function sameSite(page: Page) {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

/** Whether the site's one Stripe connection is made. */
async function isConnected(page: Page): Promise<boolean> {
  const read = await page.request.get(PAYMENTS);
  expect(read.status(), await read.text()).toBe(200);
  return ((await read.json()) as { connected: boolean }).connected;
}

/**
 * Stripe connected (payments' own run, before this one, may have left it so), over the
 * API. shop's spec may connect it at the same moment on another worker: the later save
 * is then 409 `kernel.settings_conflict`, and the connection the other made does
 * (CodeRabbit on #225).
 */
async function connected(page: Page): Promise<void> {
  if (await isConnected(page)) return;
  const made = await page.request.put(`${PAYMENTS}/stripe`, { headers: sameSite(page), data: { secret_key: KEY, webhook_secret: SECRET } });
  if (made.status() === 409 && ((await made.json()) as { code?: string }).code === "kernel.settings_conflict") {
    expect(await isConnected(page), "Stripe connected by the save that won").toBe(true);
    return;
  }
  expect(made.status(), await made.text()).toBe(200);
}

async function runJobs(page: Page): Promise<void> {
  expect((await page.request.post("/api/_test/jobs/run")).status()).toBe(204);
}

/** A private file, sent straight to the bucket as the upload dialog does; its id. */
async function privateFile(page: Page, title: string): Promise<string> {
  const bytes = randomBytes(2048);
  const begun = await page.request.post(`${FILES}/uploads`, {
    headers: sameSite(page),
    data: { filename: `${title.toLowerCase().replaceAll(" ", "-")}.mp4`, content_type: "video/mp4", size: bytes.length },
  });
  expect(begun.status(), await begun.text()).toBe(201);
  const ticket = (await begun.json()) as { id: string; url: string; headers: Record<string, string> };
  const put = await page.request.put(ticket.url, { headers: ticket.headers, data: bytes });
  expect(put.status(), await put.text()).toBeLessThan(300);
  const added = await page.request.post(FILES, { headers: sameSite(page), data: { upload_id: ticket.id, title } });
  expect(added.status(), await added.text()).toBe(201);
  return ((await added.json()) as { id: string }).id;
}

/** A published product whose one variant ships nothing and delivers the file; the variant's id. */
async function productDelivering(page: Page, title: string, fileId: string): Promise<string> {
  const made = await page.request.post("/api/shop/admin/products", {
    headers: sameSite(page),
    data: { title, variants: [{ label: "Video", price: 900, ships: false, delivers: [{ type: "downloads.file", id: fileId }] }] },
  });
  expect(made.status(), await made.text()).toBe(201);
  const product = (await made.json()) as { id: string; variants: { id: string }[] };
  const published = await page.request.post(`/api/shop/admin/products/${product.id}/publish`, { headers: sameSite(page) });
  expect(published.status(), await published.text()).toBe(200);
  return product.variants[0]?.id ?? "";
}

/** One of `variant` bought on Stripe's page, and the jobs that deliver it run. */
async function buy(page: Page, variant: string): Promise<void> {
  const started = await page.request.post("/api/shop/checkout", { headers: sameSite(page), data: { lines: [{ variant_id: variant, quantity: 1 }] } });
  expect(started.status(), await started.text()).toBe(201);
  const { url } = (await started.json()) as { url: string };
  await page.goto(url);
  await expect(page.getByRole("heading", { name: "Pay" })).toBeVisible();
  await page.getByRole("button", { name: "Pay" }).click();
  await page.waitForURL(/\/thanks\?order=/);
  // Stripe's notice is payments'; shop hears it, and downloads hears shop, as jobs.
  await runJobs(page);
}

/** Every key mailed to `to` as "Your downloads are ready", oldest first. */
async function keysFor(page: Page, to: string): Promise<string[]> {
  const answer = await page.request.get(`/api/_test/mail?to=${encodeURIComponent(to)}`);
  expect(answer.status(), await answer.text()).toBe(200);
  const { messages } = (await answer.json()) as { messages: { subject: string; text: string }[] };
  return messages
    .filter((each) => each.subject === READY)
    .flatMap((each) => [...each.text.matchAll(/\/downloads\/([A-Za-z0-9_-]{20,64})/g)].map((found) => found[1] ?? ""));
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Resend download links on a paid order mails new keys, and the old one stops (${name})`, async ({ page, browser }) => {
    // A sign-in, an upload through the bucket and a payment: under a minute here, more under CI's load.
    test.setTimeout(150_000);
    const mark = randomBytes(3).toString("hex");
    const title = `Night Drive ${mark}`;
    const owner = await makeUser(page.request, "downloads-orders", { totp: true, roles: ["member", "owner"] });
    await signInTo(page, owner, "/admin/shop/orders");
    await connected(page);

    const fileId = await privateFile(page, `${title} video`);
    const variant = await productDelivering(page, title, fileId);
    await buy(page, variant);
    await expect.poll(async () => (await keysFor(page, owner.email)).length, { message: "the purchase's email" }).toBe(1);
    const [first = ""] = await keysFor(page, owner.email);

    // Under Digital, the order offers Resend download links beside Refund, and nothing to ship.
    await page.goto("/admin/shop/orders?view=digital");
    await theme(page, name, canvas);
    const row = page.getByRole("row", { name: new RegExp(`${title}, Video`) });
    await row.locator(".mf-shop-pick").click();
    const panel = page.locator(".mf-shop-order");
    await expect(panel.getByText(`${title}, Video`)).toBeVisible();
    const resend = panel.getByRole("button", { name: "Resend download links" });
    await expect(resend).toBeVisible();
    await expect(panel.getByRole("button", { name: "Refund" })).toBeVisible();
    await expect(panel.getByRole("button", { name: "Mark as shipped" })).toHaveCount(0);
    expect(await axe(page)).toEqual([]);

    await resend.click();
    await expect(page.getByText("Download links sent again. The old ones stop working.")).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await expect.poll(async () => (await keysFor(page, owner.email)).length, { message: "the resent email" }).toBe(2);
    const [, second = ""] = await keysFor(page, owner.email);
    expect(second).not.toBe(first);

    // The new key opens the file's page; the old one isn't one any more.
    const buyerContext = await browser.newContext();
    const buyer = await buyerContext.newPage();
    await buyer.goto(`/downloads/${second}`);
    await theme(buyer, name, canvas);
    await expect(buyer.getByRole("heading", { name: "Your download", level: 1 })).toBeVisible();
    await expect(buyer.getByText(`${title} video`)).toBeVisible();
    await expect(buyer.getByText("5 of 5 downloads left")).toBeVisible();
    expect(await axe(buyer)).toEqual([]);
    await buyer.goto(`/downloads/${first}`);
    await theme(buyer, name, canvas);
    await expect(buyer.getByText("This download link isn't one this site gave out. Check the link in your email.")).toBeVisible();
    expect(await axe(buyer)).toEqual([]);
    await buyerContext.close();
  });
}
