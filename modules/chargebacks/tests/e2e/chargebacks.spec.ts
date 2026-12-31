// Chargebacks in a browser (`dev plans/contracts/chargebacks.md` §7): a buyer's bank takes a
// real order's money back, and the owner finds it from the sidebar, reads the proof, writes
// their side, puts it in Stripe, which sends nothing, opens what was bought again, and reads
// that the bank decided for them; then both pages at their worst, their answers given by the
// test, as a computer and a phone draw them. Nothing serious for axe, nothing wider than the
// screen, in both themes. Stripe is the e2e server's fake (harness.stripe_fake).
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { DisputeOpened, DisputeRow, Telling } from "../../web/api";

const PAYMENTS = "/api/payments/admin/payments";
// The fake Stripe's own made-up key and signing secret (harness/stripe_fake.py).
const KEY = "rk_test_" + "fakeStripeKeyForTheTests0001";
const SECRET = "whsec_" + "fakeStripeSigningSecretForTheTests0001";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;
const LONG = "averylongnamewithnobreakinitanywhereatallsoithastobebrokensomewherebythepage";

const row = (id: string, more: Partial<DisputeRow> = {}): DisputeRow => ({
  id,
  money: "$32.00",
  test: false,
  says: "They say it never came",
  sold: "1 x Night Drive, Vinyl",
  state: "open",
  answerable: true,
  due_by: "2029-12-14T15:00:00+00:00",
  opened_at: "2029-12-05T15:00:00+00:00",
  closed_at: null,
  held: true,
  staged_at: null,
  ...more,
});
const done = { answerable: false, due_by: null, closed_at: "2029-12-06T15:00:00+00:00" } as const;
const ROWS: DisputeRow[] = [
  row("1", { staged_at: "2029-12-06T15:00:00+00:00", sold: `1 x ${LONG} and 11 more`, test: true }),
  row("2", { state: "inquiry", says: "They say it wasn't as described" }),
  row("3", { answerable: false, due_by: null }),
  row("4", { ...done, state: "won", held: false }),
  row("5", { ...done, state: "lost", sold: null, money: "4,999,000 JPY" }),
  row("6", { ...done, state: "over", held: false }),
];
const TELLING: Telling = { missing: ["charge.dispute.created", "charge.dispute.updated", "charge.dispute.closed"], asked_at: "2029-12-06T15:00:00+00:00" };

const opened = (one: DisputeRow): DisputeOpened => ({
  ...one,
  means: "The buyer says what they paid for never reached them.",
  answers: ["Proof that it did: the parcel's tracking, or when the files were downloaded.", "A message where the buyer says they'll drop it."],
  parts: [
    { key: "product_description", label: "What was sold", text: `1 x ${LONG}` },
    { key: "customer_email_address", label: "The buyer's email address", text: `${LONG}@example.test` },
    { key: "uncategorized_text", label: "What happened, in order", text: `December 5, 2029, 15:00 UTC: Order 12 paid.\n${"Cover.png downloaded. ".repeat(40)}` },
  ],
  gaps: ["The parcel hasn't been sent"],
  failed: ["stripe", "downloads"],
  links: ["/admin/shop/orders/1", "/admin/licensing/licenses"],
  words: `They wrote to thank us.\n\n${LONG}`,
  version: 1,
  changed: one.staged_at !== null,
  let_go_at: one.id === "4" ? "2029-12-06T15:00:00+00:00" : null,
  stripe_url: "https://dashboard.stripe.com/payments/pi_1",
});

/** The page is no wider than the screen, nor an open dialog's words than the dialog, whatever they hold. */
async function fits(page: Page): Promise<void> {
  const over = () => page.evaluate(() => [document.documentElement, ...document.querySelectorAll("dialog[open]")].map((box) => box.scrollWidth - box.clientWidth));
  const dialogs = await page.locator("dialog[open]").count();
  const none = Array.from({ length: 1 + dialogs }, () => 0);
  expect(await over()).toEqual(none);
  // And with the letters as far apart as WCAG 1.4.12 lets a reader set them, in the widest
  // face a machine draws them in: GitHub's, which isn't this one's.
  await page.evaluate(() => {
    const wider = new CSSStyleSheet();
    wider.replaceSync("* { font-family: 'DejaVu Sans' !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }");
    document.adoptedStyleSheets = [wider];
  });
  expect(await over(), "with wider letters").toEqual(none);
  await page.evaluate(() => {
    document.adoptedStyleSheets = [];
  });
}

const sameSite = (page: Page) => ({ Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" });

/** Stripe connected (another spec may have left it so, or be at it now), over the API. */
async function connected(page: Page): Promise<void> {
  const isConnected = async () => ((await (await page.request.get(PAYMENTS)).json()) as { connected: boolean }).connected;
  if (await isConnected()) return;
  const made = await page.request.put(`${PAYMENTS}/stripe`, { headers: sameSite(page), data: { secret_key: KEY, webhook_secret: SECRET } });
  if (made.status() === 409 && (await isConnected())) return;
  expect(made.status(), await made.text()).toBe(200);
}

async function runJobs(page: Page): Promise<void> {
  expect((await page.request.post("/api/_test/jobs/run")).status()).toBe(204);
}

/** A file's product, bought on Stripe's page: Stripe's session. */
async function sold(page: Page, title: string): Promise<string> {
  const send = async (path: string, data: unknown) => {
    const answer = await page.request.post(path, { headers: sameSite(page), data });
    expect(answer.ok(), await answer.text()).toBe(true);
    return (await answer.json()) as Record<string, unknown>;
  };
  const product = await send("/api/shop/admin/products", { title, variants: [{ label: "Poster", price: 3200, stock: 5, ships: false }] });
  await send(`/api/shop/admin/products/${String(product.id)}/publish`, {});
  const variant = (product.variants as { id: string }[])[0]?.id;
  const { url } = await send("/api/shop/checkout", { lines: [{ variant_id: variant, quantity: 1 }] });
  await page.goto(String(url));
  await page.getByRole("button", { name: "Pay" }).click();
  await page.waitForURL(/\/thanks\?order=/);
  await runJobs(page);
  return new URL(String(url)).pathname.split("/").pop() ?? "";
}

test("the owner answers a chargeback in Stripe, with the site's proof", async ({ page }) => {
  const owner = await makeUser(page.request, "chargebacks", { totp: true, roles: ["member", "owner"] });
  const title = `Night Drive ${randomBytes(3).toString("hex")}`;
  await signInTo(page, owner, "/admin");
  await connected(page);
  const session = await sold(page, title);
  const took = await page.request.post(`/api/_test/stripe/sessions/${session}/dispute`, { data: { reason: "fraudulent" } });
  expect(took.status(), await took.text()).toBe(200);
  const { event } = (await took.json()) as { event: { data: { object: { id: string } } } };
  const stripes = event.data.object.id;
  await runJobs(page);

  await page.goto("/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Marketplace" }).click();
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Chargebacks", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Chargebacks" })).toBeVisible();
  const listed = page.getByRole("row").filter({ hasText: title });
  await expect(listed.getByText("Waiting for your answer")).toBeVisible();
  await listed.getByRole("link", { name: "$32.00 (test)" }).press("Enter");

  await expect(page.getByRole("heading", { level: 1, name: "$32.00 (test)" })).toBeVisible();
  await expect(page.getByText("What the site and Stripe know of this sale, word for word as it goes to Stripe.")).toBeVisible();
  await expect(page.getByRole("definition").filter({ hasText: `1 x ${title}, Poster` })).toBeVisible();
  await expect(page.getByText("Closed to the buyer")).toBeVisible();

  // What's typed goes too, saved first; nothing is ever sent to the bank.
  await page.getByRole("textbox", { name: "Your side of it" }).fill("They wrote to thank us.");
  await page.getByRole("button", { name: "Put this in Stripe" }).click();
  await expect(page.getByText("It's in Stripe. Read it there, then send it.")).toBeVisible();
  type Side = { disputes: { id: string; evidence: Record<string, string> }[]; answers: { submit?: unknown }[] };
  const side = (await (await page.request.get("/api/_test/stripe")).json()) as Side;
  const there = side.disputes.find((each) => each.id === stripes)?.evidence ?? {};
  expect(there.product_description).toBe(`1 x ${title}, Poster`);
  expect(there.uncategorized_text).toMatch(/^They wrote to thank us\.\n\n/);
  expect(side.answers.length).toBeGreaterThan(0);
  expect(side.answers.every(({ submit }) => submit === false || submit === "false")).toBe(true);

  // Opened to the buyer again, once that's been asked; Escape is a no.
  const again = page.getByRole("button", { name: "Open it again" });
  await again.click();
  await page.keyboard.press("Escape");
  await expect(again).toBeFocused();
  await again.click();
  await page.getByRole("dialog").getByRole("button", { name: "Open it again" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator("p:focus").getByText("Open to the buyer", { exact: true })).toBeVisible();

  const decided = await page.request.post(`/api/_test/stripe/disputes/${stripes}/won`);
  expect(decided.status(), await decided.text()).toBe(200);
  await runJobs(page);
  await page.reload();
  await expect(page.getByText("You won")).toBeVisible();
  await expect(page.getByText("They wrote to thank us.")).toBeVisible();
  await expect(page.getByRole("button", { name: /Stripe/ })).toHaveCount(0);
});

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`both pages at their worst (${name})`, async ({ page, request }) => {
    const owner = await makeUser(request, "chargebacks", { totp: true, roles: ["member", "owner"] });
    await page.route(/\/api\/chargebacks\/admin\/(telling|check)$/, (route) => route.fulfill({ json: TELLING }));
    await page.route(/\/api\/chargebacks\/admin\/disputes(\?.*)?$/, (route) => route.fulfill({ json: { items: ROWS, next_cursor: "more" } }));
    await page.route(/\/api\/chargebacks\/admin\/disputes\/\d+$/, (route) => {
      const one = ROWS.find((each) => each.id === new URL(route.request().url()).pathname.split("/").at(-1));
      return one ? route.fulfill({ json: opened(one) }) : route.abort();
    });
    await signInTo(page, owner, "/admin/chargebacks");
    const main = page.getByRole("main");
    const looks = async (what: string) => {
      await theme(page, name, canvas);
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await axe(page), `${what} at ${String(size.width)}`).toEqual([]);
      }
    };
    await expect(main.getByRole("heading", { name: "Stripe has to tell this site first" })).toBeVisible();
    await expect(main.getByRole("table").getByRole("row")).toHaveCount(ROWS.length + 1);
    await looks("the list");
    for (const each of ROWS) {
      await page.goto(`/admin/chargebacks/${each.id}`);
      await expect(main.getByRole("heading", { name: "The proof" })).toBeVisible();
      await looks(`one that's ${each.state}`);
    }
    await page.goto("/admin/chargebacks/1");
    await main.getByRole("button", { name: "Open it again" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await looks("the question");
  });
}
