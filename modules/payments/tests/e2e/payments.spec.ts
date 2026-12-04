// Payments in a browser (`dev plans/contracts/marketplace.md` §7): the owner finds the
// Marketplace unable to take payments, connects Stripe in the dialog, makes a test
// order on Stripe's page, adds the business details and opens the Marketplace, each
// step counted on the page. Stripe is the e2e server's fake (harness.stripe_fake), its
// keys made-up strings, so nothing leaves; the seller is the harness's probe-buyer.
// The page and the dialog have nothing serious for axe, in both themes.
import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// Payments' settings are the site's, one row: the two themes' runs take turns.
test.describe.configure({ mode: "serial" });

const PAGE = "/api/payments/admin/payments";
// The fake Stripe's own made-up key and signing secret (harness/stripe_fake.py).
const KEY = "rk_test_" + "fakeStripeKeyForTheTests0001";
const SECRET = "whsec_" + "fakeStripeSigningSecretForTheTests0001";

function sameSite(page: Page) {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

/** Stripe disconnected, the details cleared and the Marketplace closed, over the API. */
async function startOver(page: Page): Promise<void> {
  const headers = sameSite(page);
  const gone = await page.request.delete(`${PAGE}/stripe`, { headers });
  expect(gone.status(), await gone.text()).toBe(204);
  const read = await page.request.get(PAGE);
  const { version } = (await read.json()) as { version: number };
  const cleared = await page.request.put(`${PAGE}/settings`, {
    headers,
    data: { version, changes: { open: false, seller_name: "", seller_address: "" } },
  });
  expect(cleared.status(), await cleared.text()).toBe(200);
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the owner connects Stripe, makes a test order and opens the Marketplace (${name})`, async ({ page }) => {
    const owner = await makeUser(page.request, "payments", { totp: true, roles: ["member", "owner"] });
    await signInTo(page, owner, "/admin/payments");
    await startOver(page);
    await page.reload();
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "Payments", level: 1 })).toBeVisible();
    await expect(page.getByText("The Marketplace can't take payments yet")).toBeVisible();
    await expect(page.getByText("Not connected")).toBeVisible();
    expect(await axe(page)).toEqual([]);

    await page.getByRole("link", { name: "Connect Stripe" }).click();
    const dialog = page.getByRole("dialog", { name: "Connect Stripe" });
    await expect(dialog.getByRole("list", { name: "The key's permissions" })).toContainText("Checkout Sessions");
    expect(await axe(page)).toEqual([]);
    await dialog.getByLabel("Restricted key").fill(KEY);
    await dialog.getByLabel("Signing secret").fill(SECRET);
    await dialog.getByRole("button", { name: "Connect Stripe" }).click();
    await expect(page.getByText("Stripe is connected in test mode.")).toBeVisible();
    await expect(dialog).toBeHidden();
    await expect(page.getByText("Test mode", { exact: true })).toBeVisible();
    await expect(page.getByText(/Key ending 0001/)).toBeVisible();

    // A test order: the Marketplace is closed, so only the owner may check out.
    const started = await page.request.post("/api/probe-buyer/checkouts", {
      headers: sameSite(page),
      data: {
        lines: [{ name: "Night Drive (CD)", amount: 1500, quantity: 1 }],
        countries: ["US"],
        rates: [{ label: "Standard", amount: 500, min_days: 3, max_days: 7 }],
      },
    });
    expect(started.status(), await started.text()).toBe(201);
    const { id, url } = (await started.json()) as { id: string; url: string };
    await page.goto(url);
    await expect(page.getByText("Night Drive (CD) × 1")).toBeVisible();
    await page.getByLabel("Email").fill("owner-test@mechframe.test");
    await page.getByRole("button", { name: "Pay" }).click();
    await page.waitForURL("**/probe/paid");
    // This run's own checkout is paid, not one an earlier run left: the steps count any.
    const shown = await page.request.get(`/api/probe-buyer/checkouts/${id}`);
    expect(shown.status(), await shown.text()).toBe(200);
    expect(((await shown.json()) as { checkout: { status: string } }).checkout.status).toBe("paid");

    await page.goto("/admin/payments");
    await theme(page, name, canvas);
    await expect(page.getByText("3 of 5 done")).toBeVisible();
    await expect(page.getByText(/last notice/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Open it" })).toBeDisabled();

    await page.getByRole("button", { name: "Add details" }).click();
    const details = page.getByRole("dialog", { name: "Your business details" });
    await details.getByLabel("Business name").fill("Vibrant Mindz");
    await details.getByLabel("Business address").fill("1 Harbour Street, Boston, MA 02110");
    await details.getByLabel("Shipping, returns and refunds").fill("/policies");
    expect(await axe(page)).toEqual([]);
    await details.getByRole("button", { name: "Save the details" }).click();
    await expect(page.getByText("Your business details are saved.")).toBeVisible();
    await expect(page.getByText("4 of 5 done")).toBeVisible();

    await page.getByRole("button", { name: "Open it" }).click();
    await expect(page.getByText("The Marketplace is open.")).toBeVisible();
    await expect(page.getByText("5 of 5 done")).toBeVisible();
    await expect(page.getByText("The Marketplace is taking test payments")).toBeVisible();
    expect(await axe(page)).toEqual([]);

    await page.getByRole("button", { name: "Close it" }).click();
    await expect(page.getByText(`The Marketplace is closed: it shows "Opening soon".`)).toBeVisible();
  });
}
