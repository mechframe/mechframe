// shop's admin in a browser (`dev plans/contracts/marketplace.md` §7, decision 0089): the
// owner makes a product in the editor and publishes it, sets a shipping rate under
// Orders, buys it on Stripe's page, finds the order waiting, ships it with a tracking
// number, then buys it again and refunds that order before it ships. Stripe is the e2e
// server's fake (harness.stripe_fake), its keys made-up strings, so nothing leaves; the
// Marketplace is closed, so the owner's checkouts are test orders (payments' lock
// `payments.test_order`). Each page has nothing serious for axe, in both themes.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// The shipping rates and the orders waiting are the site's: the two themes' runs take turns.
test.describe.configure({ mode: "serial" });

const PAYMENTS = "/api/payments/admin/payments";
// The fake Stripe's own made-up key and signing secret (harness/stripe_fake.py).
const KEY = "rk_test_" + "fakeStripeKeyForTheTests0001";
const SECRET = "whsec_" + "fakeStripeSigningSecretForTheTests0001";

function sameSite(page: Page) {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

/** Stripe connected (payments' own run, before this one, may have left it so), over the API. */
async function connected(page: Page): Promise<void> {
  const isConnected = async (): Promise<boolean> => {
    const read = await page.request.get(PAYMENTS);
    expect(read.status(), await read.text()).toBe(200);
    return ((await read.json()) as { connected: boolean }).connected;
  };
  if (await isConnected()) return;
  const made = await page.request.put(`${PAYMENTS}/stripe`, { headers: sameSite(page), data: { secret_key: KEY, webhook_secret: SECRET } });
  // Another spec on another worker (downloads' order actions) may connect Stripe at the same
  // moment: the later save is then 409 kernel.settings_conflict, as a secret field always is,
  // and Stripe connected is all this wants (the side lane, CodeRabbit on #225).
  if (made.status() === 409 && ((await made.json()) as { code?: string }).code === "kernel.settings_conflict" && (await isConnected())) return;
  expect(made.status(), await made.text()).toBe(200);
}

async function runJobs(page: Page): Promise<void> {
  expect((await page.request.post("/api/_test/jobs/run")).status()).toBe(204);
}

/** One of `variant` bought on Stripe's page; answers the session Stripe made. */
async function buy(page: Page, variant: string): Promise<string> {
  const started = await page.request.post("/api/shop/checkout", { headers: sameSite(page), data: { lines: [{ variant_id: variant, quantity: 1 }] } });
  expect(started.status(), await started.text()).toBe(201);
  const { url } = (await started.json()) as { url: string };
  const session = new URL(url).pathname.split("/").pop() ?? "";
  await page.goto(url);
  await expect(page.getByRole("heading", { name: "Pay" })).toBeVisible();
  await page.getByRole("button", { name: "Pay" }).click();
  await page.waitForURL(/\/thanks\?order=/);
  // Stripe's notice is payments'; shop hears payments' event as a job.
  await runJobs(page);
  return session;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the owner makes a product, sells it twice, ships one and refunds the other (${name})`, async ({ page }) => {
    const owner = await makeUser(page.request, "shop", { totp: true, roles: ["member", "owner"] });
    const title = `Night Drive ${randomBytes(3).toString("hex")}`;
    await signInTo(page, owner, "/admin/shop/products");
    await connected(page);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "Products", level: 1 })).toBeVisible();
    expect(await axe(page)).toEqual([]);

    // The editor: a new product, one variant that ships, saved, then published.
    await page.getByRole("button", { name: "Add product" }).click();
    await expect(page).toHaveURL(/\/admin\/shop\/products\/new$/);
    await theme(page, name, canvas);
    await page.getByLabel("Title").fill(title);
    await page.getByLabel("One line").fill("Signed, 300 pressed");
    const variant = page.locator(".mf-shop-variant").first();
    await variant.getByLabel("Name").fill("CD");
    await variant.getByLabel("Price").fill("15");
    await variant.getByLabel("Stock").fill("5");
    await expect(variant.getByRole("switch", { name: "Ships" })).toBeChecked();
    expect(await axe(page)).toEqual([]);
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Saved.")).toBeVisible();
    await expect(page).toHaveURL(/\/admin\/shop\/products\/[0-9a-f-]{36}$/);
    const productId = new URL(page.url()).pathname.split("/").pop() ?? "";
    await page.getByRole("button", { name: "Publish" }).click();
    await expect(page.getByText("It's live in the shop.")).toBeVisible();
    await expect(page.getByText("Live", { exact: true })).toBeVisible();
    expect(await axe(page)).toEqual([]);
    const read = await page.request.get(`/api/shop/admin/products/${productId}`);
    expect(read.status(), await read.text()).toBe(200);
    const variantId = ((await read.json()) as { variants: { id: string }[] }).variants[0]?.id ?? "";

    // The list shows it, live, with shop handling it.
    await page.goto("/admin/shop/products");
    await theme(page, name, canvas);
    const row = page.getByRole("row", { name: new RegExp(title) });
    await expect(row.getByRole("cell", { name: "Live" })).toBeVisible();
    await expect(row.getByText("shop", { exact: true })).toBeVisible();

    // A rate, folded under Orders, so the cart can ship.
    await page.goto("/admin/shop/orders");
    await theme(page, name, canvas);
    await page.getByText("Shipping rates", { exact: true }).click();
    const rates = page.locator(".mf-shop-rates-section");
    // The form, not "Loading the rates…", before counting what's in it (CodeRabbit on #222).
    await expect(rates.getByRole("button", { name: "Save the rates" })).toBeVisible();
    if ((await rates.getByLabel("Name").count()) === 0) await rates.getByRole("button", { name: "Add a rate" }).click();
    await rates.getByLabel("Name").first().fill("Standard");
    await rates.getByLabel("Amount").first().fill("5");
    await rates.getByLabel("Countries").first().fill("US");
    await rates.getByLabel("Days, at least").first().fill("3");
    await rates.getByLabel("Days, at most").first().fill("7");
    expect(await axe(page)).toEqual([]);
    await rates.getByRole("button", { name: "Save the rates" }).click();
    await expect(page.getByText("The shipping rates are saved.")).toBeVisible();

    // Bought on Stripe's page: it waits to ship, and Ship the oldest opens it.
    await buy(page, variantId);
    await page.goto("/admin/shop/orders");
    await theme(page, name, canvas);
    await expect(page.getByText(/orders? (is|are) waiting to ship/)).toBeVisible();
    await page.getByRole("link", { name: "Ship the oldest" }).click();
    await expect(page).toHaveURL(/\/admin\/shop\/orders\/[0-9a-f-]{36}\?view=to_ship$/);
    const panel = page.locator(".mf-shop-order");
    await expect(panel.getByText(`${title}, CD`)).toBeVisible();
    await expect(panel.getByText("Stripe in test mode, card ending 4242")).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await panel.getByLabel("Tracking number").fill("USPS 9400 1000 0000 0000 0000 00");
    await panel.getByRole("button", { name: "Mark as shipped" }).click();
    await expect(page.getByText(/is marked shipped\. The buyer is emailed\./)).toBeVisible();
    await expect(panel.getByText(/Shipped, tracking USPS 9400/)).toBeVisible();
    await expect(panel.getByRole("button", { name: "Resend receipt" })).toBeVisible();

    // Bought again, then refunded before it ships: asked of Stripe, refunded once its notice comes.
    const session = await buy(page, variantId);
    await page.goto("/admin/shop/orders?view=to_ship");
    await theme(page, name, canvas);
    const waiting = page.locator(".mf-shop-pick");
    await expect(waiting).toHaveCount(1);
    await waiting.click();
    await panel.getByRole("button", { name: "Refund" }).click();
    const dialog = page.getByRole("dialog", { name: /^Refund #\d+\?$/ });
    await expect(dialog.getByText(/goes back to the buyer.s card through Stripe, and it won.t ship/)).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await dialog.getByRole("button", { name: "Refund" }).click();
    await expect(page.getByText("The refund is asked of Stripe. The order turns refunded once it's done.")).toBeVisible();
    await expect(panel.getByText(/A refund is under way/)).toBeVisible();
    const refunded = await page.request.post(`/api/_test/stripe/sessions/${session}/refunded`);
    expect(refunded.status(), await refunded.text()).toBe(200);
    await runJobs(page);
    await page.goto("/admin/shop/orders?view=refunded");
    await theme(page, name, canvas);
    const refundedRow = page.getByRole("row", { name: new RegExp(`${title}, CD`) });
    await expect(refundedRow.getByText("Refunded", { exact: true })).toBeVisible();
    await expect(refundedRow.getByText("Not shipped", { exact: true })).toBeVisible();
    expect(await axe(page)).toEqual([]);

    // Export saves what the view shows.
    const saved = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export" }).click();
    expect((await saved).suggestedFilename()).toMatch(/\.csv$/);
  });
}

// What's written of a product is kept (hook 15, decision 0134; `dev plans/contracts/revisions.md`
// §7): the price before the last save, brought back from its History while the stock stays as it
// is; then the product deleted, and undone from the note with the stock it had.
for (const [where, size] of [
  ["a desktop", { width: 1440, height: 900 }],
  ["a phone", { width: 390, height: 844 }],
] as const) {
  test(`an earlier version of a product comes back, and so does the product from the trash, on ${where}`, async ({ page }) => {
    await page.setViewportSize(size);
    const editor = await makeUser(page.request, "shop-history", { totp: true, roles: ["member", "editor"] });
    const title = `Harbour Lights ${randomBytes(4).toString("hex")}`;
    await signInTo(page, editor, "/admin/shop/products/new");
    await page.getByLabel("Title").fill(title);
    const variant = page.locator(".mf-shop-variant").first();
    await variant.getByLabel("Name").fill("CD");
    await variant.getByLabel("Price").fill("15");
    await variant.getByLabel("Stock").fill("5");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/shop\/products\/[0-9a-f-]{36}$/);
    const editing = page.url();
    const read = async (): Promise<number> => (await page.request.get(`/api/shop/products/${title.toLowerCase().replaceAll(" ", "-")}`)).status();
    await page.getByRole("button", { name: "Publish" }).click();
    await expect(page.getByText("It's live in the shop.")).toBeVisible();
    await variant.getByLabel("Price").fill("20");
    await variant.getByLabel("Stock").fill("3");
    await page.getByRole("button", { name: "Update", exact: true }).click();
    await expect(page.getByText("The product is updated in the shop.")).toBeVisible();

    await page.getByRole("button", { name: "History" }).click();
    const list = page.getByRole("dialog", { name: "History" });
    await expect(list.getByRole("listitem")).toHaveCount(2);
    await list.getByRole("listitem").nth(1).getByRole("button").click();
    const version = page.getByRole("dialog", { name: /^Version from / });
    const variants = version.getByRole("region", { name: "Variants" });
    await expect(variants).toContainText("$15.00");
    await expect(variants).toContainText("$20.00");
    await expect(version.getByText("This is live on your site")).toBeVisible();
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `a version in ${name}`).toEqual([]);
    }
    await version.getByRole("button", { name: "Bring back this version" }).click();
    await expect(page.getByText(/^The version from .* is back\.$/)).toBeVisible();
    await expect(variant.getByLabel("Price")).toHaveValue("15.00");
    await expect(variant.getByLabel("Stock")).toHaveValue("3");
    expect(await read()).toBe(200);

    await page.getByRole("button", { name: "Delete", exact: true }).click();
    const asked = page.getByRole("dialog", { name: `Delete ${title}?` });
    await expect(asked).toContainText("It goes from the shop at once. The product goes to Trash for 30 days, and can be brought back from there.");
    for (const [name, canvas] of Object.entries(THEMES)) {
      await theme(page, name, canvas);
      expect(await axe(page), `the delete's question in ${name}`).toEqual([]);
    }
    await asked.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page.getByText(`“${title}” moved to Trash.`)).toBeVisible();
    expect(await read()).toBe(404);
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(`“${title}” is back, as a draft.`)).toBeVisible();
    await page.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(editing);
    await expect(variant.getByLabel("Price")).toHaveValue("15.00");
    await expect(variant.getByLabel("Stock")).toHaveValue("3");
    await expect(page.getByText("A draft. Nothing shows in the shop until you publish it.")).toBeVisible();
    expect(await read()).toBe(404);
  });
}
