// Payments in a browser (`dev plans/contracts/marketplace.md` §7): the owner finds the
// Marketplace unable to take payments, connects Stripe in the dialog, makes a test
// order on Stripe's page, adds the business details and opens the Marketplace, each
// step counted on the page; then a live key, which asks for a real order of its own.
// Stripe is the e2e server's fake (harness.stripe_fake), its
// keys made-up strings, so nothing leaves; the seller is the harness's probe-buyer.
// The page and the dialog have nothing serious for axe, in both themes.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

// Payments' settings are the site's, one row: the two themes' runs take turns.
test.describe.configure({ mode: "serial" });

const PAGE = "/api/payments/admin/payments";
// The fake Stripe's own made-up key and signing secret (harness/stripe_fake.py).
const KEY = "rk_test_" + "fakeStripeKeyForTheTests0001";
const LIVE_KEY = "rk_live_" + "fakeStripeKeyForTheTests0001";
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

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

/** `value` for `property` as the page computes it: a token's colour. */
async function computed(page: Page, property: string, value: string): Promise<string> {
  return page.evaluate(
    ([named, given]) => {
      const probe = document.createElement("span");
      probe.style.setProperty(named, given);
      document.body.append(probe);
      const got = getComputedStyle(probe).getPropertyValue(named);
      probe.remove();
      return got;
    },
    [property, value] as const,
  );
}

async function styleOf(locator: Locator, names: string[]): Promise<Record<string, string>> {
  return locator.evaluate((node, wanted) => {
    const style = getComputedStyle(node);
    return Object.fromEntries(wanted.map((named) => [named, style.getPropertyValue(named)]));
  }, names);
}

async function boxOf(locator: Locator, what: string): Promise<{ x: number; y: number; width: number; height: number }> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

// VM Website's board check of payments 0.1.0 (its Dev 39, PY1 and PY2): AdminPayments
// against its AdminPayments board, not connected, at 1440 and 390. These run before the
// flow below, which leaves a paid test order; step 1 is measured, undone either way.
for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the page measures as VM Website's AdminPayments board (${name})`, async ({ page }) => {
    const owner = await makeUser(page.request, "payments", { totp: true, roles: ["member", "owner"] });
    await signInTo(page, owner, "/admin/payments");
    await startOver(page);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.reload();
      await theme(page, name, canvas);
      await expect(page.getByText("Not connected")).toBeVisible();
      const muted = await computed(page, "color", "var(--mf-color-text-muted)");
      // The page's own text colour, which the admin frame sets and a provider's name keeps (PY7).
      const strong = await computed(page, "color", "var(--mf-color-text-strong)");
      const at = `${name} at ${String(size.width)}`;

      // PY1: the small text at the board's sizes (the theme's `type.small` was written as
      // a `font-size`, invalid, so all of it was 16px), weight 400 but the step's mark.
      const steps = page.locator(".mf-payments-grid > .mf-card").first();
      const step = steps.locator(".mf-payments-step").first();
      const mark = step.locator(".mf-payments-step-mark");
      const words = step.locator(".mf-payments-step-words");
      const title = step.locator(".mf-payments-step-title");
      const line = step.getByText("Stripe takes the payments; card details never touch this site.");
      const count = steps.locator(".mf-card-actions").getByText(/^\d of 5 done$/);
      const rows = page.locator(".mf-payments-rows");
      const stripe = rows.getByText("Stripe", { exact: true });
      const stripeLine = rows.getByText("Cards, Apple Pay and Google Pay, on Stripe's own page");
      const paypalLine = rows.getByText("Comes after Stripe");
      const note = page.locator(".mf-payments-foot");
      const want: [string, Locator, string, string, string][] = [
        ["a step's line", line, "14px", "400", muted],
        ["a step's mark", mark, "13px", "600", muted],
        ["the count", count, "13px", "400", muted],
        ["a provider's name", stripe, "14px", "400", strong],
        ["Stripe's line", stripeLine, "13px", "400", muted],
        ["PayPal's line", paypalLine, "13px", "400", muted],
        ["the money settings' note", note, "12px", "400", muted],
      ];
      for (const [what, found, fontSize, weight, colour] of want) {
        const got = await styleOf(found, ["font-size", "font-weight", "color"]);
        expect(got, `${what}, ${at}`).toEqual({ "font-size": fontSize, "font-weight": weight, color: colour });
      }

      // PY2: the spacing.
      const markBox = await boxOf(mark, "the mark");
      expect((await boxOf(words, "the words")).x - (markBox.x + markBox.width), `mark to words, ${at}`).toBeCloseTo(14, 0);
      const titleBox = await boxOf(title, "the title");
      expect((await boxOf(line, "the line")).y - (titleBox.y + titleBox.height), `title to line, ${at}`).toBeCloseTo(3, 0);
      const stripeBox = await boxOf(stripe, "Stripe");
      expect((await boxOf(stripeLine, "Stripe's line")).y - (stripeBox.y + stripeBox.height), `name to line, ${at}`).toBeCloseTo(2, 0);
      const bar = page.locator(".mf-payments-progress");
      expect(await styleOf(bar, ["height", "margin-bottom"]), `the bar, ${at}`).toEqual({ height: "6px", "margin-bottom": "4px" });
      expect(await styleOf(step, ["padding-top", "padding-bottom"]), `a step, ${at}`).toEqual({ "padding-top": "16px", "padding-bottom": "16px" });
      expect(await styleOf(rows.locator(":scope > li").first(), ["padding-top", "padding-bottom"]), `a provider, ${at}`).toEqual({
        "padding-top": "12px",
        "padding-bottom": "12px",
      });
      const cards = page.locator(".mf-payments-side > .mf-card");
      await expect(cards).toHaveCount(2);
      for (const index of [0, 1]) {
        expect(await styleOf(cards.nth(index), ["padding-top", "padding-left"]), `side card ${String(index)}, ${at}`).toEqual({
          "padding-top": "18px",
          "padding-left": "18px",
        });
      }
      const first = await boxOf(cards.nth(0), "Providers");
      expect((await boxOf(cards.nth(1), "Money settings")).y - (first.y + first.height), `side cards apart, ${at}`).toBeCloseTo(16, 0);
      // The owner's yes after PY2: the money settings' note sits 10px under the form.
      const form = await boxOf(cards.nth(1).locator(".mf-payments-form"), "the money settings' form");
      expect((await boxOf(note, "the note")).y - (form.y + form.height), `form to note, ${at}`).toBeCloseTo(10, 0);

      // PY5: the money settings' card has one label style, Sales tax's as Currency's.
      const label = ["font-size", "font-weight", "line-height", "color"];
      const currency = await styleOf(cards.nth(1).locator(".mf-field-label").first(), label);
      // The theme's meta size: the board's 13px in Vibrant Mindz, Machined Light's own 12px.
      expect(currency["font-size"], `Currency's label, ${at}`).toBe(name === "vibrant-mindz" ? "13px" : "12px");
      expect(await styleOf(cards.nth(1).locator(".mf-switch-label"), label), `Sales tax's label, ${at}`).toEqual(currency);

      // PY9: the cards 20px under the alert, as the grid's columns are apart.
      const alert = await boxOf(page.locator(".mf-payments > .mf-attention"), "the alert");
      expect((await boxOf(page.locator(".mf-payments-grid"), "the grid")).y - (alert.y + alert.height), `alert to grid, ${at}`).toBeCloseTo(20, 0);

      // PY3: the page's one primary button is the next step's; Open it waits, outlined, till it's next.
      const openIt = steps.getByRole("button", { name: "Open it" });
      await expect(openIt, `Open it, ${at}`).toBeDisabled();
      await expect(openIt, `Open it, ${at}`).toHaveClass(/mf-button--secondary/);
      await expect(page.locator(".mf-payments-grid .mf-button--primary"), `the primary buttons, ${at}`).toHaveText(["Connect Stripe"]);

      // PY10: a provider's words run to its pill, as the board's row has no gap.
      const stripeRow = rows.locator(":scope > li").first();
      const stripeWords = await boxOf(stripeRow.locator(".mf-payments-row-words"), "Stripe's words");
      const pill = await boxOf(stripeRow.locator(".mf-pill"), "Stripe's pill");
      expect(pill.x - (stripeWords.x + stripeWords.width), `Stripe's words to its pill, ${at}`).toBeCloseTo(0, 0);

      // PY11: Sales tax's row has no rule above it, the board's; its 12px above and below stay.
      expect(
        await styleOf(cards.nth(1).locator(".mf-switch-row"), ["border-top-width", "padding-top", "padding-bottom"]),
        `Sales tax's row, ${at}`,
      ).toEqual({ "border-top-width": "0px", "padding-top": "12px", "padding-bottom": "12px" });

      // PY12: a step's mark is the board's 26px square, its border inside.
      expect([markBox.width, markBox.height], `a step's mark, ${at}`).toEqual([26, 26]);

      // On a phone a step's button sits under its words, at their left (the owner, 2026-12-30);
      // beside them anywhere wider.
      for (const row of await steps.locator(".mf-payments-step").filter({ has: page.locator(".mf-button") }).all()) {
        const said = await boxOf(row.locator(".mf-payments-step-words"), "a step's words");
        const button = await boxOf(row.locator(".mf-button"), "a step's button");
        if (size.width === 390) {
          expect(button.y - (said.y + said.height), `words to button, ${at}`).toBeCloseTo(12, 0);
          expect(button.x, `the button's left, ${at}`).toBeCloseTo(said.x, 0);
        } else {
          expect(button.x, `the button beside the words, ${at}`).toBeGreaterThanOrEqual(said.x + said.width);
        }
      }

      if (size.width === 390) {
        // PY13: stacked, the side column sits 20px under the steps, as the columns are apart.
        const stepsBox = await boxOf(steps, "the steps");
        const side = await boxOf(page.locator(".mf-payments-side"), "the side column");
        expect(side.y - (stepsBox.y + stepsBox.height), `the grid's row gap, ${at}`).toBeCloseTo(20, 0);
      }
      if (size.width === 1440) {
        const side = await boxOf(page.locator(".mf-payments-side"), "the side column");
        const stepsBox = await boxOf(steps, "the steps");
        expect(side.width, `the side column, ${at}`).toBeCloseTo(320, 0);
        expect(side.x - (stepsBox.x + stepsBox.width), `the grid's column gap, ${at}`).toBeCloseTo(20, 0);
        expect((await boxOf(rows, "the providers' rows")).width, `a side card's content, ${at}`).toBeCloseTo(282, 0);
      }
    }

    // PY13: the grid stacks at 960 and below, where every admin board stacks (`a-grid2`),
    // and keeps its two columns above.
    for (const [width, stacked] of [
      [960, true],
      [961, false],
    ] as const) {
      await page.setViewportSize({ width, height: 900 });
      await expect(page.getByText("Not connected")).toBeVisible();
      const stepsBox = await boxOf(page.locator(".mf-payments-grid > .mf-card").first(), "the steps");
      const side = await boxOf(page.locator(".mf-payments-side"), "the side column");
      expect(side.y > stepsBox.y + stepsBox.height, `stacked at ${String(width)} (${name})`).toBe(stacked);
    }
  });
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
    await expect(dialog).toContainText("Choose Snapshot, not Thin");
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
    await expect(page.getByRole("button", { name: "Open it" })).toHaveClass(/mf-button--secondary/);

    await page.getByRole("button", { name: "Add details" }).click();
    const details = page.getByRole("dialog", { name: "Your business details" });
    await details.getByLabel("Business name").fill("Vibrant Mindz");
    await details.getByLabel("Business address").fill("1 Harbour Street, Boston, MA 02110");
    await details.getByLabel("Shipping, returns and refunds").fill("/policies");
    expect(await axe(page)).toEqual([]);
    await details.getByRole("button", { name: "Save the details" }).click();
    await expect(page.getByText("Your business details are saved.")).toBeVisible();
    await expect(page.getByText("4 of 5 done")).toBeVisible();
    // PY3: every earlier step done, Open it is the next step and the primary one.
    await expect(page.getByRole("button", { name: "Open it" })).toHaveClass(/mf-button--primary/);

    await page.getByRole("button", { name: "Open it" }).click();
    await expect(page.getByText("The Marketplace is open.")).toBeVisible();
    await expect(page.getByText("5 of 5 done")).toBeVisible();
    await expect(page.getByText("The Marketplace is taking test payments")).toBeVisible();
    expect(await axe(page)).toEqual([]);

    await page.getByRole("button", { name: "Close it" }).click();
    await expect(page.getByText(`The Marketplace is closed: it shows "Opening soon".`)).toBeVisible();

    // A live key: the test order and its notice don't count for it, and the page says an
    // order charges a real card (the owner, 2026-12-27). No live order is ever paid here,
    // so the second theme's run finds the same.
    await page.getByRole("button", { name: "Replace the key" }).click();
    const replace = page.getByRole("dialog", { name: "Replace the Stripe key" });
    await replace.getByLabel("Restricted key").fill(LIVE_KEY);
    await replace.getByLabel("Signing secret").fill(SECRET);
    await replace.getByRole("button", { name: "Connect Stripe" }).click();
    await expect(page.getByText("Stripe is connected in live mode.")).toBeVisible();
    await expect(replace).toBeHidden();
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await expect(page.getByText("2 of 5 done")).toBeVisible();
      await expect(page.getByText("Your Stripe key is live, so an order charges a real card.")).toBeVisible();
      await expect(page.getByText("Check that real payments work")).toBeVisible();
      await expect(page.getByRole("link", { name: "Place a real order" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Open it" })).toBeDisabled();
      const spill = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(spill, `sideways scroll at ${String(size.width)} (${name})`).toBe(0);
      expect(await axe(page)).toEqual([]);
    }
    // The test key back, as the specs after this one find it.
    const back = await page.request.put(`${PAGE}/stripe`, { headers: sameSite(page), data: { secret_key: KEY, webhook_secret: SECRET } });
    expect(back.status(), await back.text()).toBe(200);
  });
}
