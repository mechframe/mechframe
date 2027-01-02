// Site watch in a browser (`dev plans/contracts/site-watch.md` §9): staff add a site by
// keyboard, see it break and work again, change it and take it off the list; then the pages
// at their worst, their answers given by the test, as a computer and a phone draw them.
// Nothing serious for axe, nothing wider than the screen, in both themes. The rest of the
// internet is `harness/fake_outside.py`'s, so nothing leaves the machine.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { THEMES, axe, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";
import type { SiteOpened, Thing, WatchedSite } from "../../web/api";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

const WHEN = "2029-12-27T08:40:00+00:00";
const LONG = "averylongnamewithnobreakinitanywhereatallsoithastobebrokensomewherebythepageitself";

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

const says = async (request: APIRequestContext, answers: Record<string, unknown>) => {
  const told = await request.post("/api/_test/outside", { data: { answers } });
  expect(told.status(), await told.text()).toBe(204);
};
const work = async (request: APIRequestContext) => {
  const ran = await request.post("/api/_test/jobs/run");
  expect(ran.status(), await ran.text()).toBe(204);
};

test("a site is watched, its trouble told and over, and it's taken off the list", async ({ page, request }) => {
  const admin = await makeUser(request, "watch-admin", { roles: ["member", "admin"], totp: true });
  const host = `bakery-${String(Date.now())}.example`;
  await signInTo(page, admin, "/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Site watch", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Site watch" })).toBeVisible();

  const add = page.getByRole("button", { name: "Watch a site" });
  await add.press("Enter");
  const box = page.getByRole("textbox", { name: "Its address" });
  await box.fill("bakery");
  await box.press("Enter");
  await expect(page.getByText("That isn't a site's address. Try example.com.")).toBeVisible();
  await expect(box).toBeFocused();
  await box.fill(`${host}/bread`);
  await box.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: host })).toBeVisible();
  await work(request);
  const stands = page.getByRole("region", { name: "How it stands" });
  await expect(stands.getByText("Works", { exact: true })).toBeVisible();
  const things = page.getByRole("table", { name: "Each thing that's looked at on the site" });
  await expect(things.getByRole("row", { name: /^The page \/bread/ })).toContainText("Opened in");

  // A certificate nobody renewed is told of at once, and so is a new one.
  const look = async () => {
    await page.getByRole("button", { name: "Look now" }).press("Enter");
    await expect(page.getByRole("button", { name: "Looking…" })).toBeVisible();
    await work(request);
  };
  await says(request, { [`https://${host}/`]: { good_for: 6 } });
  await look();
  await expect(stands.getByText("Runs out soon", { exact: true })).toBeVisible();
  await expect(stands.getByText(/^The certificate runs out on .+, in [56] days\.$/)).toBeVisible();
  await expect(stands.getByText(/^The host should have renewed it by now/)).toBeVisible();
  const mail = (await (await request.get("/api/_test/mail", { params: { to: admin.email } })).json()) as { messages: { subject: string }[] };
  expect(mail.messages.map(({ subject }) => subject).join("\n")).toContain(`${host}: The certificate runs out on`);

  // What breaks is tried once more in a minute before anything is said of it.
  await says(request, { [`https://${host}/`]: { good_for: 90 }, [`https://${host}/bread`]: { status: 500 } });
  await look();
  await expect(stands.getByText("Works", { exact: true })).toBeVisible();
  await expect(things.getByText("It went otherwise this time, so it’s tried once more in a minute.")).toBeVisible();

  // The page is taken off what's opened, and its doubt with it.
  await page.getByRole("button", { name: "Change" }).press("Enter");
  const dialog = page.getByRole("dialog", { name: "Change what's watched" });
  await expect(dialog.getByRole("textbox", { name: "The pages to open" })).toHaveValue("/bread");
  await dialog.getByRole("textbox", { name: "The pages to open" }).fill("");
  await dialog.getByRole("textbox", { name: "Its name" }).fill("The bakery");
  await dialog.getByRole("button", { name: "Save" }).press("Enter");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading", { level: 1, name: "The bakery" })).toBeVisible();
  await expect(things.getByText(/^It went otherwise/)).toHaveCount(0);
  await expect(page.getByRole("table", { name: /^What broke/ }).getByText("Over")).toBeVisible();

  const change = page.getByRole("button", { name: "Change" });
  await change.press("Enter");
  await page.getByRole("button", { name: "Take it off the list" }).press("Enter");
  const sure = page.getByRole("dialog", { name: "Take it off the list?" });
  await page.keyboard.press("Escape");
  await expect(sure).toBeHidden();
  await expect(change).toBeFocused();
  await change.press("Enter");
  await page.getByRole("button", { name: "Take it off the list" }).press("Enter");
  await sure.getByRole("button", { name: "Take it off" }).press("Enter");
  await expect(page.getByText("The bakery is off the list.")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Site watch" })).toBeVisible();
  await expect(page.getByRole("link", { name: "The bakery" })).toHaveCount(0);
});

const row = (id: number, state: WatchedSite["state"], more: Partial<WatchedSite> = {}): WatchedSite => ({
  id: String(id),
  name: `The shop ${String(id)}`,
  address: `https://shop-${String(id)}.example`,
  on: state !== "off",
  state,
  says: null,
  wrong: 0,
  things: 8,
  looked_at: WHEN,
  looking: false,
  late: false,
  unreached: false,
  own: false,
  ...more,
});
const SITES: WatchedSite[] = [
  row(1, "broken", { name: LONG, says: "The checkout doesn't work.", wrong: 3, late: true }),
  row(2, "soon", { says: "The certificate runs out on January 4, 2030, in 7 days.", wrong: 1, unreached: true }),
  row(3, "unsure", { address: `https://${LONG.slice(0, 60)}.example`, says: "The home page turned the check away (error 403)." }),
  row(4, "new", { looked_at: null }),
  row(5, "good", { looking: true }),
  row(6, "off"),
];
const thing = (id: number, state: Thing["state"], more: Partial<Thing> = {}): Thing => ({
  id: String(id),
  kind: "page",
  key: "/",
  name: "The home page",
  title: "Loaves and rolls",
  state,
  says: null,
  fix: null,
  since: null,
  checked_at: WHEN,
  took_ms: state === "good" ? 412 : null,
  until: null,
  again: false,
  ...more,
});
const OPENED: SiteOpened = {
  ...row(1, "broken", { name: LONG, says: "The checkout doesn't work.", wrong: 3, late: true, unreached: true, own: true }),
  version: 1,
  paths: [`/${LONG}`],
  most_paths: 19,
  checks: [
    thing(1, "good"),
    thing(2, "broken", { kind: "files", says: `The home page opens, but a part of it doesn't load: /assets/${LONG}.js.`, fix: "It often means an update was only half put up: put it up again." }),
    thing(3, "unsure", { name: `The page /${LONG}`, title: LONG, again: true, says: `The page /${LONG} turned the check away (error 403).`, fix: "Let “MechFrame site watch” in." }),
    thing(4, "broken", { kind: "form", name: "The checkout", title: "", says: "The checkout doesn't work.", fix: "Try it on the site yourself." }),
    thing(5, "nothing", { kind: "form", name: "The contact form", title: "" }),
    thing(6, "soon", { kind: "certificate", name: "The certificate", title: "", until: "2030-01-04T12:00:00+00:00", says: "The certificate runs out on January 4, 2030, in 7 days.", fix: "Look at the host." }),
    thing(7, "new", { kind: "form", name: "The newsletter's sign-up", title: "", checked_at: null }),
  ],
  troubles: [
    { id: "a", says: "The checkout doesn't work.", began_at: WHEN, ended_at: null, lasted: "2 hours and 10 minutes" },
    { id: "b", says: `The page /${LONG} isn't there any more (error 404).`, began_at: WHEN, ended_at: WHEN, lasted: "4 minutes" },
  ],
  up: 99.86,
  up_since: "2029-12-01T12:00:00+00:00",
  has_forms: false,
};

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the sites, and one opened, at their worst (${name})`, async ({ page, request }) => {
    const admin = await makeUser(request, "watch-admin", { roles: ["member", "admin"], totp: true });
    let sites = SITES;
    await page.route("**/api/site-watch/admin/sites", (route) => route.fulfill({ json: { items: sites, most: 6 } }));
    // A save finds that somebody else changed all of it meanwhile.
    let opened = OPENED;
    const changed = { type: "urn:mechframe:problem:site-watch.changed", title: "Conflict", status: 409, code: "site-watch.changed" };
    await page.route("**/api/site-watch/admin/sites/1", (route) => {
      if (route.request().method() === "GET") return route.fulfill({ json: opened });
      opened = { ...OPENED, version: 2, name: `${LONG}-theirs`.slice(-80), paths: [`/${LONG}/theirs`, "/bread"], on: false };
      const detail = "Somebody changed this while you had it open. Look at it again first.";
      return route.fulfill({ status: 409, contentType: "application/problem+json", body: JSON.stringify({ ...changed, detail }) });
    });
    await signInTo(page, admin, "/admin/watch");
    const main = page.getByRole("main");
    const each = async (what: string) => {
      for (const size of WIDTHS) {
        await page.setViewportSize(size);
        await fits(page);
        expect(await axe(page), `${what} at ${String(size.width)}`).toEqual([]);
      }
    };
    await expect(main.getByRole("link", { name: LONG })).toBeVisible();
    await theme(page, name, canvas);
    await each("the sites");
    await main.getByRole("link", { name: LONG }).click();
    await expect(main.getByText("Nobody has looked at it for a while")).toBeVisible();
    await each("one opened");
    await main.getByRole("button", { name: "Change" }).click();
    await each("its name and pages");
    await page.getByRole("button", { name: "Take it off the list" }).click();
    await each("taking it off");
    await page.getByRole("button", { name: "Keep it" }).click();
    await page.getByRole("textbox", { name: "Its name" }).fill(LONG.slice(0, 79));
    await page.getByRole("textbox", { name: "The pages to open" }).fill(`/${LONG}/mine`);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("radio", { name: "Use theirs" })).toHaveCount(2);
    await each("what both changed");
    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByRole("dialog", { name: "You have changes that aren't saved" })).toBeVisible();
    await each("what isn't saved");
    await page.getByRole("button", { name: "Leave without saving" }).click();

    sites = [];
    await page.goto("/admin/watch");
    await expect(main.getByText("No site is watched yet")).toBeVisible();
    await theme(page, name, canvas);
    await main.getByRole("button", { name: "Watch a site" }).click();
    await each("the first one");
  });
}
