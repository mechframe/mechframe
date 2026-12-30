// The beat store in a browser (`dev plans/contracts/licensing.md` §2, acceptance 12):
// a beat is found, heard, its license chosen, the agreement read and accepted, paid for
// on Stripe's page (the harness's fake, harness.stripe_fake) and its files downloaded by
// the mailed link; then the license's check, and Licenses in the buyer's account. The
// buyer is staff, who may try a sale while the Marketplace is shut: every spec shares it,
// so this one never opens it. It pays through the site's one Stripe connection, so it
// runs in playwright.config.ts's `marketplace` project, after payments' own spec.
// Each page has nothing serious for axe, in both themes, and no sideways scroll at 320 px.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, silentWav, theme } from "../../../../kernel/tests/e2e/support";

// The Stripe connection and the seller's name are the site's: the two themes' runs take turns.
test.describe.configure({ mode: "serial" });

const PAYMENTS = "/api/payments/admin/payments";
const ADMIN = "/api/licensing/admin";
// The fake Stripe's own made-up key and signing secret (harness/stripe_fake.py).
const KEY = "rk_test_" + "fakeStripeKeyForTheTests0001";
const SECRET = "whsec_" + "fakeStripeSigningSecretForTheTests0001";
const WIDE = { width: 1280, height: 900 };
const NARROW = { width: 320, height: 720 };

function sameSite(page: Page) {
  return { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
}

async function sent<T>(page: Page, method: "POST" | "PUT", url: string, data: unknown, status = 200): Promise<T> {
  const answer = await page.request.fetch(url, { method, headers: sameSite(page), data });
  expect(answer.status(), `${url}: ${await answer.text()}`).toBe(status);
  return (await answer.json()) as T;
}

/** An MP3 a browser really plays: an empty ID3 tag, then two seconds of silent 128 kbit/s frames. */
function silentMp3(): Buffer {
  const frame = Buffer.alloc(417);
  Buffer.from([0xff, 0xfb, 0x90, 0x00]).copy(frame);
  return Buffer.concat([Buffer.from([0x49, 0x44, 0x33, 3, 0, 0, 0, 0, 0, 0]), ...Array.from({ length: 77 }, () => frame)]);
}

type Payments = { connected: boolean; version: number; seller_name: string };

/** Stripe connected and the seller named, as an agreement needs. Another spec on another worker
 * may save the same settings at the same moment: that save is 409, and this reads them again. */
async function ready(page: Page): Promise<void> {
  for (let tries = 0; tries < 5; tries += 1) {
    const now = (await (await page.request.get(PAYMENTS)).json()) as Payments;
    if (now.connected && now.seller_name) return;
    const headers = sameSite(page);
    const saved = now.connected
      ? await page.request.put(`${PAYMENTS}/settings`, { headers, data: { version: now.version, changes: { seller_name: "Vibrant Mindz", seller_address: "1 Harbour St" } } })
      : await page.request.put(`${PAYMENTS}/stripe`, { headers, data: { secret_key: KEY, webhook_secret: SECRET } });
    expect([200, 409], await saved.text()).toContain(saved.status());
  }
  throw new Error("payments' settings weren't saved: each save crossed another");
}

/** A beat on sale under a license of its own, its files in the bucket. */
async function onSale(page: Page, mark: string): Promise<{ slug: string; title: string; tier: string }> {
  const tier = `Test ${mark}`;
  const key = `store-${mark}`;
  const template = await sent<{ version: number }>(page, "PUT", `${ADMIN}/templates/${key}`, {
    version: 0,
    body: "## Parties\n{{ licensor }} licenses {{ work_title }} to {{ licensee_name }}, known as {{ artist_name }}.\n\n## Price\n{{ price }}, paid once.",
  });
  await sent(page, "POST", `${ADMIN}/templates/${key}/${String(template.version)}/activate`, undefined);
  await sent(page, "PUT", `${ADMIN}/tiers/${key}`, { version: 0, name: tier, price: 4999, files: ["wav"], template: key, position: 50 });
  const title = `Night Drive ${mark}`;
  const beat = await sent<{ id: string; slug: string }>(page, "POST", `${ADMIN}/works`, { title, bpm: 92, key: "A minor", splits: [{ name: "Ada Keys", share: 100 }] }, 201);
  for (const [format, name, bytes] of [["preview", "tagged.mp3", silentMp3()], ["wav", "night.wav", silentWav(2)]] as const) {
    const ticket = await sent<{ id: string; url: string; headers: Record<string, string> }>(page, "POST", `${ADMIN}/works/${beat.id}/uploads`, { format, filename: name, size: bytes.length }, 201);
    const put = await page.request.put(ticket.url, { headers: ticket.headers, data: bytes });
    expect(put.status(), await put.text()).toBeLessThan(300);
    await sent(page, "POST", `${ADMIN}/works/${beat.id}/files`, { upload_id: ticket.id, format }, 201);
  }
  await sent(page, "POST", `${ADMIN}/works/${beat.id}/publish`, undefined);
  return { slug: beat.slug, title, tier };
}

/** Nothing for axe on the page as it is, wide and at 320 px, and nothing wider than it. */
async function clean(page: Page, what: string): Promise<void> {
  for (const size of [NARROW, WIDE]) {
    await page.setViewportSize(size);
    const at = `${what}, ${String(size.width)} px`;
    expect(await axe(page), at).toEqual([]);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(over, at).toBeLessThanOrEqual(0);
  }
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`a beat is heard, its license chosen, accepted and paid for, and its files downloaded (${name})`, async ({ page }) => {
    test.slow(); // two files go up, a payment, and axe reads eight screens twice
    const owner = await makeUser(page.request, "beatstore", { totp: true, roles: ["member", "owner"] });
    const mark = randomBytes(3).toString("hex");
    await page.setViewportSize(WIDE);
    await signInTo(page, owner, "/account");
    await ready(page);
    const { slug, title, tier } = await onSale(page, mark);

    // Found from the site's own menu, and heard where it's listed.
    await page.goto("/");
    await page.getByRole("banner").getByRole("link", { name: "Beats", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Beat store", level: 1 })).toBeVisible();
    await theme(page, name, canvas);
    const row = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: title, level: 2 }) });
    await row.getByRole("button", { name: `Play ${title}` }).click();
    await expect(row.getByRole("button", { name: `Pause ${title}` })).toBeVisible();
    await row.getByRole("button", { name: `Pause ${title}` }).click();
    await row.getByRole("button", { name: `License ${title}` }).click();
    const panel = page.getByRole("complementary", { name: `Licenses for ${title}` });
    await panel.getByRole("radio", { name: new RegExp(tier) }).check();
    await clean(page, "The store");
    // Beside a long list it stops under a header the site keeps at the window's top.
    await page.evaluate(() => {
      document.documentElement.style.setProperty("--mf-beats-header", "79px");
    });
    await expect(panel).toHaveCSS("top", "103px");
    // An empty radio is drawn for the theme: a light one's is white, picked to the eye on a dark panel.
    if (name === "vibrant-mindz") await expect(panel.getByRole("radio").first()).toHaveCSS("color-scheme", "dark");

    // Its own page, the license still chosen.
    await panel.getByRole("link", { name: "Continue" }).click();
    await expect(page).toHaveURL(new RegExp(`/beats/${slug}\\?license=store-${mark}$`));
    await expect(page.getByRole("heading", { name: title, level: 1 })).toBeVisible();
    await theme(page, name, canvas);
    const form = page.getByRole("form", { name: "Who the license is for" });
    await expect(page.getByRole("radio", { name: new RegExp(tier) })).toBeChecked();
    await clean(page, "A beat's page");
    await form.getByLabel("Your legal name").fill("Grace Hopper");
    await form.getByLabel("Artist name").fill(`DJ ${mark}`);
    await expect(form.getByLabel("Email")).toHaveValue(owner.email);

    // The agreement, with their names in it: nothing is paid for before it's accepted.
    await form.getByRole("button", { name: "Read the agreement" }).click();
    const agreement = page.getByRole("dialog", { name: "Your agreement" });
    await expect(agreement.getByText(`Vibrant Mindz licenses ${title} to Grace Hopper, known as DJ ${mark}.`)).toBeVisible();
    await clean(page, "The agreement");
    await agreement.getByRole("button", { name: "Pay $49.99" }).click();
    await expect(agreement.getByRole("alert")).toHaveText("Accept the agreement first.");
    await agreement.getByRole("checkbox", { name: /I’ve read this agreement/ }).check();

    // Stripe's Back link: nothing charged, and the page says so.
    await agreement.getByRole("button", { name: "Pay $49.99" }).click();
    await expect(page.getByRole("heading", { name: "Pay" })).toBeVisible();
    await page.getByRole("link", { name: "Back" }).click();
    await expect(page.getByText("You came back from Stripe’s page. If you didn’t pay there, nothing was charged.")).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/beats/${slug}$`));

    // Again, and paid.
    await page.getByRole("radio", { name: new RegExp(tier) }).check();
    await form.getByLabel("Your legal name").fill("Grace Hopper");
    await form.getByLabel("Artist name").fill(`DJ ${mark}`);
    await form.getByRole("button", { name: "Read the agreement" }).click();
    await agreement.getByRole("checkbox", { name: /I’ve read this agreement/ }).check();
    await agreement.getByRole("button", { name: "Pay $49.99" }).click();
    await expect(page.getByRole("heading", { name: "Pay" })).toBeVisible();
    await page.getByRole("button", { name: "Pay" }).click();
    await expect(page).toHaveURL(/\/beats\/thanks/);
    await expect(page.getByRole("heading", { name: "Thank you", level: 1 })).toBeVisible();
    await theme(page, name, canvas);
    await clean(page, "Thank you");

    // Stripe's notice is payments'; licensing writes the license as a job, then mails it.
    let link = "";
    await expect(async () => {
      expect((await page.request.post("/api/_test/jobs/run")).status()).toBe(204);
      const { messages } = (await (await page.request.get(`/api/_test/mail?to=${encodeURIComponent(owner.email)}`)).json()) as { messages: { text: string }[] };
      link = messages.map((each) => /\/beats\/files\/[\w-]+/.exec(each.text)?.[0] ?? "").find(Boolean) ?? "";
      expect(link).not.toBe("");
    }).toPass({ timeout: 30_000 });

    // The mailed link opens the files, each a download of its own.
    await page.goto(link);
    await expect(page.getByRole("heading", { name: "Your license", level: 1 })).toBeVisible();
    await theme(page, name, canvas);
    await clean(page, "The mailed link's page");
    for (const [button, ending] of [["Download WAV", ".wav"], ["Download agreement", ".pdf"]] as const) {
      const coming = page.waitForEvent("download");
      await page.getByRole("button", { name: new RegExp(button) }).click();
      expect((await coming).suggestedFilename(), button).toMatch(new RegExp(`\\${ending}$`));
    }

    // Anyone can check the license: made with a test card, so it says it gives no rights.
    await page.getByRole("link", { name: /^LIC-/ }).click();
    await expect(page.getByRole("heading", { name: "License check", level: 1 })).toBeVisible();
    await expect(page.getByText(`DJ ${mark}`)).toBeVisible();
    await expect(page.getByText("It gives no rights.")).toBeVisible();
    await expect(page.getByText("Grace Hopper")).toHaveCount(0);
    await clean(page, "The license check");

    // And it's in the buyer's account.
    await page.goto("/account");
    await theme(page, name, canvas);
    await expect(page.getByRole("list", { name: "Your licenses" }).getByText(`${title}, ${tier}`, { exact: true })).toBeVisible();
    await clean(page, "The account");

    // The license is off offer again: it was this test's alone.
    const gone = await page.request.delete(`${ADMIN}/tiers/store-${mark}`, { headers: sameSite(page) });
    expect(gone.status(), await gone.text()).toBe(204);
  });
}
