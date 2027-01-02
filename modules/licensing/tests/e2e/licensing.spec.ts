// licensing's admin in a browser (`dev plans/contracts/licensing.md` §2 to §5, decision
// 0118): the owner makes a beat, adds its files and puts it on sale; answers a request
// for it; offers a license and takes it off again; saves an agreement and puts it in use.
// All of that is the site's own. The licenses sold are drawn from answers made here: a
// beat sells only while the Marketplace is open, which is every spec's, so it stays shut.
// Each page has nothing serious for axe, in both themes, and no sideways scroll at 320 px.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, silentWav, theme } from "../../../../kernel/tests/e2e/support";
import type { License } from "../../web/admin";

// The licenses and agreements are the site's: the two themes' runs take turns.
test.describe.configure({ mode: "serial" });

const ADMIN = "/admin/licensing";
const WIDE = { width: 1280, height: 900 };
const NARROW = { width: 320, height: 720 };
// The bucket here is slow to answer for its first file.
const UPLOAD = 30_000;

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

/** An MP3 as the server knows one: by its first bytes. */
function mp3(): Buffer {
  return Buffer.concat([Buffer.from("ID3"), randomBytes(2048)]);
}

function sold(beat: string, fields: Partial<License>): License {
  return {
    id: "6f0f8a3e-1c1b-4f0e-9d0c-6a1d8d0b7c11",
    license_id: "LIC-ABCD-EFGH-IJKL-MNOP",
    work_id: "0c1f4d8e-52b7-4a53-9b1e-2f8f0f6f2a10",
    beat,
    tier: "Exclusive",
    exclusive: true,
    price: 60000,
    currency: "usd",
    legal_name: "Ada Lovelace",
    artist_name: "A name long enough to need two lines on a phone",
    email: "a.buyer.with.a.long.address@example.test",
    status: "active",
    files: ["wav", "stems", "mp3", "agreement"],
    test: true,
    hash: "0".repeat(64),
    issued_at: "2026-12-20T15:00:00Z",
    revoked_at: null,
    held_at: null,
    lost: false,
    ...fields,
  };
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the owner makes a beat, adds its files, sells it and answers a request (${name})`, async ({ page }) => {
    test.slow(); // two files go up, and axe reads six screens: 24 seconds on a quiet PC
    const owner = await makeUser(page.request, "beats", { totp: true, roles: ["member", "owner"] });
    const mark = randomBytes(3).toString("hex");
    const title = `Night Drive ${mark}`;
    await page.setViewportSize(WIDE);
    await signInTo(page, owner, `${ADMIN}/beats`);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "Beats", level: 1 })).toBeVisible();
    // Why nothing sells, with the page that fixes it: the agreements aren't in use.
    await expect(page.getByRole("link", { name: "Go to Agreements" })).toBeVisible();
    await clean(page, "Beats");

    // The editor: a beat, its maker with the whole share, a genre of its own, a price.
    await page.getByRole("link", { name: "Add beat" }).click();
    await expect(page).toHaveURL(/\/beats\/new$/);
    await expect(page.getByText("Save the beat first, then add its files.")).toBeVisible();
    await page.getByLabel("Title").fill(title);
    await page.getByLabel("Tempo").fill("92");
    await page.getByLabel("Key", { exact: true }).fill("A minor");
    await page.getByRole("button", { name: "Add a maker" }).click();
    const maker = page.getByRole("group", { name: "Maker 1" });
    await maker.getByLabel("Name").fill("Big Beat");
    await expect(maker.getByLabel("Share, %")).toHaveValue("100");
    await page.getByLabel("Genre").selectOption({ label: "A new genre…" });
    await page.getByLabel("The new genre's name").fill(`Boom bap ${mark}`);
    await page.getByLabel("Moods").fill(`Dark ${mark}, Late night ${mark}`);
    await page.getByLabel("Exclusive price").fill("600");
    await clean(page, "a new beat");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Saved.", { exact: true })).toBeVisible();
    await expect(page).toHaveURL(/\/beats\/[0-9a-f-]{36}$/);
    await expect(page.getByText("its tagged preview")).toBeVisible();

    // Its files go up by themselves, past the picker, into the bucket.
    const long = `${"a-very-long-name-".repeat(6)}tagged.mp3`;
    await page.getByLabel("Tagged preview file").setInputFiles({ name: long, mimeType: "audio/mpeg", buffer: mp3() });
    await expect(page.getByText(`${long} is ${title}'s Tagged preview now.`)).toBeVisible({ timeout: UPLOAD });
    await page.getByLabel("WAV file").setInputFiles({ name: "night.wav", mimeType: "audio/wav", buffer: silentWav() });
    await expect(page.getByText(`night.wav is ${title}'s WAV now.`)).toBeVisible({ timeout: UPLOAD });
    await expect(page.getByRole("button", { name: "Replace the WAV" })).toBeEnabled();
    await expect(page.getByText("its tagged preview")).toHaveCount(0);

    await page.getByRole("button", { name: "Put on sale" }).click();
    await expect(page.getByText("It's on sale.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Take off sale" })).toBeVisible();
    await clean(page, "a beat on sale");

    // Leaving with a change asks first; staying keeps it.
    await page.getByLabel("Tempo").fill("93");
    await page.getByRole("link", { name: "All beats" }).click();
    const leaving = page.getByRole("dialog");
    await expect(leaving).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(leaving).toHaveCount(0);
    await expect(page.getByLabel("Tempo")).toHaveValue("93");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByRole("button", { name: "Save", exact: true })).toBeDisabled();

    // Deleting asks; it's kept.
    await page.getByRole("button", { name: "Delete", exact: true }).click();
    const deleting = page.getByRole("dialog", { name: `Delete ${title}?` });
    await expect(deleting).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await deleting.getByRole("button", { name: "Keep it" }).click();
    const slug = await page.getByLabel("Address").inputValue();

    // The list has it.
    await page.getByRole("link", { name: "All beats" }).click();
    const row = page.getByRole("row", { name: new RegExp(title) });
    await expect(row.getByRole("cell", { name: "93 BPM, A minor" })).toBeVisible();
    await expect(row.getByText("On sale", { exact: true })).toBeVisible();
    await clean(page, "Beats with one");

    // Someone asks for a license no tier covers; the owner reads it and marks it answered.
    const asked = await page.request.post("/api/licensing/requests", {
      data: {
        work: slug,
        name: "Grace Film",
        email: `film-${mark}@example.test`,
        use: "film",
        project: `Harbour Lights ${mark}`,
        message: `A two-minute scene at the harbour.\nIt ends on ${"a-word-too-long-for-a-phone-".repeat(4)}.`,
        bot: { website: "", elapsed_ms: 9000 },
      },
    });
    expect(asked.status(), await asked.text()).toBe(202);
    await page.goto(`${ADMIN}/requests`);
    await theme(page, name, canvas);
    await expect(page.getByText("Pick a request to read it here.")).toBeVisible();
    await page.getByRole("button", { name: `Harbour Lights ${mark}` }).click();
    await expect(page).toHaveURL(/\/requests\/[0-9a-f-]{36}$/);
    const request = page.getByRole("region", { name: `Harbour Lights ${mark}` });
    await expect(request.getByRole("link", { name: title })).toBeVisible();
    await expect(request.getByRole("link", { name: "Reply by email" })).toHaveAttribute("href", new RegExp(`^mailto:film-${mark}%40example\\.test\\?subject=`));
    await clean(page, "a request");
    await request.getByRole("button", { name: "Mark answered" }).click();
    await expect(page.getByText("Marked answered.")).toBeVisible();
    await expect(request.getByText("Answered", { exact: true })).toBeVisible();
  });

  test(`the owner offers a license, and puts an agreement in use (${name})`, async ({ page }) => {
    test.slow(); // axe reads seven screens, twice: 29 seconds on a busy PC
    const owner = await makeUser(page.request, "terms", { totp: true, roles: ["member", "owner"] });
    const mark = randomBytes(3).toString("hex");
    await page.setViewportSize(WIDE);
    await signInTo(page, owner, `${ADMIN}/agreements`);
    await theme(page, name, canvas);
    await expect(page.getByRole("link", { name: "Lease", exact: true })).toBeVisible();
    await clean(page, "Agreements");

    // The one that came with the site: a lawyer's marks are listed, and it can't be used yet.
    await page.getByRole("link", { name: "Lease", exact: true }).click();
    await expect(page.getByText("A lawyer still has to write:")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Put version \d+ in use$/ })).toBeDisabled();
    await clean(page, "an unfinished agreement");

    // One of its own, saved, then put in use: nothing else's sales use it.
    await page.getByRole("link", { name: "All agreements" }).click();
    await page.getByRole("link", { name: "Add agreement" }).click();
    await page.getByLabel("Name", { exact: true }).fill(`Test ${mark}`);
    await page.getByLabel("The agreement's words").fill("## Parties\n{{ licensor }} and {{ licensee_name }}.\n\n## Price\n{{ price }}.");
    await clean(page, "a new agreement");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Saved as the next version.")).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/agreements/test-${mark}$`));
    await page.getByRole("button", { name: "Put version 1 in use" }).click();
    const using = page.getByRole("dialog", { name: "Put version 1 in use?" });
    await expect(using).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await using.getByRole("button", { name: "Put it in use" }).click();
    await expect(page.getByText("Version 1 in use", { exact: true })).toBeVisible();

    // A license under it, on offer, then off again.
    await page.goto(`${ADMIN}/tiers`);
    await theme(page, name, canvas);
    await expect(page.getByRole("heading", { name: "License types", level: 1 })).toBeVisible();
    await clean(page, "License types");
    await page.getByRole("button", { name: "Add license" }).click();
    const adding = page.getByRole("dialog", { name: "Add a license" });
    await adding.getByRole("button", { name: "Save" }).click();
    await expect(adding.getByText("A license needs a name.")).toBeVisible();
    await clean(page, "a license with its mistakes marked");
    await adding.getByLabel("Name").fill(`Test ${mark}`);
    await adding.getByLabel("Price", { exact: true }).fill("20");
    const wav = adding.getByRole("checkbox", { name: "WAV" });
    if (!(await wav.isChecked())) await wav.check();
    await adding.getByLabel("Agreement").selectOption(`test-${mark}`);
    await adding.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText(`Test ${mark} is on offer.`)).toBeVisible();
    await expect(adding).toHaveCount(0);
    const row = page.getByRole("row", { name: new RegExp(`Test ${mark}`) });
    await expect(row.getByRole("cell", { name: "$20.00" })).toBeVisible();
    await row.getByRole("button", { name: `Take off offer: Test ${mark}` }).click();
    const retiring = page.getByRole("dialog", { name: `Take Test ${mark} off offer?` });
    await expect(retiring).toBeVisible();
    expect(await axe(page)).toEqual([]);
    await retiring.getByRole("button", { name: "Take off offer" }).click();
    await expect(row.getByText("Off offer", { exact: true })).toBeVisible();

    // The credit line, in Settings.
    await page.goto("/admin/settings");
    await theme(page, name, canvas);
    await expect(page.getByLabel("Credit line")).toBeVisible();
    await clean(page, "Settings");
  });

  test(`the owner opens a license sold, and is asked before it's refunded (${name})`, async ({ page }) => {
    const owner = await makeUser(page.request, "sold", { totp: true, roles: ["member", "owner"] });
    const live = sold("Night Drive", {});
    const ended = sold("Harbour", { id: "a3d9c0de-0a53-4a83-8c39-0b8f7f0a1c22", license_id: "LIC-QRST-UVWX-YZ23-4567", tier: "Basic", exclusive: false, price: 4999, status: "revoked", files: [], test: false, revoked_at: "2026-12-21T15:00:00Z" });
    await page.route(/\/api\/licensing\/admin\/licenses(\?.*)?$/, (route) => route.fulfill({ json: { items: [live, ended], next_cursor: null } }));
    for (const each of [live, ended]) await page.route(new RegExp(`/api/licensing/admin/licenses/${each.id}$`), (route) => route.fulfill({ json: each }));
    await page.setViewportSize(WIDE);
    await signInTo(page, owner, `${ADMIN}/licenses`);
    await theme(page, name, canvas);
    await expect(page.getByText("Pick a license to see it here.")).toBeVisible();
    await clean(page, "Licenses sold");
    // On a phone each license is a block, so an address isn't broken every few letters.
    await page.setViewportSize({ width: 390, height: 844 });
    const lines = await page.getByText(live.email ?? "").first().evaluate((element) => {
      const words = document.createRange();
      words.selectNodeContents(element);
      return new Set([...words.getClientRects()].map((line) => Math.round(line.top))).size;
    });
    expect(lines, "the buyer's address, in lines").toBeLessThanOrEqual(2);
    // Its status is level with its name, at the other side of the block.
    const row = page.getByRole("row", { name: /Night Drive, Exclusive/ });
    const [named, status] = [await row.getByRole("button").boundingBox(), await row.getByText("Active", { exact: true }).boundingBox()];
    if (!named || !status) throw new Error("The license's row isn't drawn.");
    expect(Math.abs(named.y + named.height / 2 - (status.y + status.height / 2)), "from the name's middle to its status's").toBeLessThanOrEqual(3);
    expect(status.x).toBeGreaterThan(named.x + named.width);
    await page.setViewportSize(WIDE);

    await page.getByRole("button", { name: "Night Drive, Exclusive" }).click();
    const panel = page.getByRole("region", { name: "Night Drive, Exclusive" });
    await expect(panel.getByText("Test mode")).toBeVisible();
    await expect(panel.getByRole("button", { name: "Download the agreement" })).toBeVisible();
    await clean(page, "a license");
    for (const [button, title] of [
      ["Refund", "Refund this license?"],
      ["End license", "End this license?"],
    ] as const) {
      await panel.getByRole("button", { name: button }).click();
      const asking = page.getByRole("dialog", { name: title });
      await expect(asking).toBeVisible();
      await clean(page, title);
      await asking.getByRole("button", { name: "Keep it" }).click();
      await expect(asking).toHaveCount(0);
    }

    await page.getByRole("button", { name: "Harbour, Basic" }).click();
    const over = page.getByRole("region", { name: "Harbour, Basic" });
    await expect(over.getByText("It opens nothing now that it’s ended.")).toBeVisible();
    await expect(over.getByRole("button", { name: "Refund" })).toHaveCount(0);
    await clean(page, "a license that's ended");
  });
}
