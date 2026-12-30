// Every one-time link the kernel mails, opened in Chromium from its real mail (decision 0147): the
// page works, its address loses the token, and no request the browser makes before the button is
// pressed tells the server the token, in its address or in a header such as `Referer`. The pages'
// own behavior is in sign-in.spec.ts and invites.spec.ts.
import { expect, test, type APIRequestContext, type Browser, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";

import { PASSWORD, makeUser, signInTo, totp } from "./support";

const NEW_PASSWORD = "copper heron valley 2093 tide";
const address = (name: string) => `${name}-${randomBytes(5).toString("hex")}@mechframe.test`;

/** The newest link to `path` mailed to `to`, waiting for it, as a mail program would open it. */
async function linkTo(request: APIRequestContext, to: string, path: string): Promise<string> {
  let found = "";
  await expect
    .poll(
      async () => {
        const answer = await request.get(`/api/_test/mail?to=${encodeURIComponent(to)}`);
        const { messages } = (await answer.json()) as { messages: { text: string }[] };
        const words = messages.flatMap((message) => message.text.split(/\s+/)).filter((word) => /^https?:/.test(word));
        found = words.filter((word) => new URL(word).pathname === path && word.includes("token=")).at(-1) ?? "";
        return found;
      },
      { timeout: 10_000 },
    )
    .not.toBe("");
  return found;
}

/** What each request `page` makes tells a server: its address without the part a browser keeps, and its headers. */
function heard(page: Page): Promise<string>[] {
  const told: Promise<string>[] = [];
  page.on("request", (request) => {
    const { origin, pathname, search } = new URL(request.url());
    told.push(request.allHeaders().then((headers) => `${origin}${pathname}${search} ${JSON.stringify(headers)}`));
  });
  return told;
}

/** Opens `link` in a browser of its own, as its reader would, and checks the server isn't told the token. */
async function opened(browser: Browser, link: string, heading: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  const token = /token=([\w-]{43})/.exec(link)?.[1] ?? "";
  expect(token, link).not.toBe("");
  const told = heard(page);
  await page.goto(link);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  await page.waitForLoadState("networkidle");
  const { pathname } = new URL(link);
  await expect(page).toHaveURL(new RegExp(`${pathname}$`)); // out of the address bar
  const requests = await Promise.all(told);
  expect(requests.length).toBeGreaterThan(3); // the page, its scripts and its styles
  expect(requests.filter((each) => each.includes(token)).map((each) => each.split(" ")[0])).toEqual([]);
  return page;
}

const post = async (page: Page, path: string, data: object = {}) => {
  const { origin } = new URL(page.url());
  const answer = await page.request.post(path, { data, headers: { Origin: origin } });
  expect(answer.ok(), `${path}: ${await answer.text()}`).toBe(true);
  return answer;
};

test("a sign-up's link", async ({ page, browser }) => {
  await page.goto("/sign-up");
  const email = address("verify");
  await post(page, "/api/auth/sign-up", { email, password: PASSWORD });
  const theirs = await opened(browser, await linkTo(page.request, email, "/auth/verify"), "Confirm your email");
  await theirs.getByRole("button", { name: "Confirm my email" }).click();
  await expect(theirs.getByRole("heading", { level: 1, name: "Email confirmed" })).toBeVisible();
});

test("a sign-in link", async ({ page, browser }) => {
  await page.goto("/sign-in");
  const { email } = await makeUser(page.request, "link");
  await post(page, "/api/auth/code", { email });
  const theirs = await opened(browser, await linkTo(page.request, email, "/auth/link"), "Sign in here?");
  await theirs.getByRole("button", { name: "Sign me in" }).click();
  await expect(theirs).toHaveURL(/\/$/);
});

test("a reset's link, and a newer one opened over it in the same tab", async ({ page, browser }) => {
  await page.goto("/sign-in");
  const { email } = await makeUser(page.request, "reset");
  await post(page, "/api/auth/password/reset-request", { email });
  const link = await linkTo(page.request, email, "/auth/reset");
  const theirs = await opened(browser, link.replace(/.{6}$/, "AAAAAA"), "New password"); // cut short in copying, say
  await theirs.getByLabel("New password").fill(NEW_PASSWORD);
  await theirs.getByRole("button", { name: "Save password" }).click();
  await expect(theirs.getByRole("alert")).toContainText("Ask for a new one.");
  // Only what follows the `#` differs, so the browser loads nothing: the page has to start again itself.
  await theirs.goto(link);
  await expect(theirs.getByRole("alert")).toHaveCount(0);
  await expect(theirs.getByLabel("New password")).toHaveValue("");
  await theirs.getByLabel("New password").fill(NEW_PASSWORD);
  await theirs.getByRole("button", { name: "Save password" }).click();
  await expect(theirs.getByRole("heading", { level: 1, name: "Password saved" })).toBeVisible();
});

test("an invite", async ({ page, browser }) => {
  const admin = await makeUser(page.request, "inviter", { totp: true, roles: ["member", "admin"] });
  await signInTo(page, admin, "/admin/people/invites");
  const email = address("invitee");
  await post(page, "/api/auth/admin/invites", { email, role: "editor" });
  const theirs = await opened(browser, await linkTo(page.request, email, "/auth/invite"), "You're invited");
  await theirs.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await theirs.getByRole("button", { name: "Create account" }).click();
  await expect(theirs.getByRole("heading", { level: 1, name: "Your account is ready" })).toBeVisible();
});

test("an email change's link, and the old address's undo", async ({ page, browser }) => {
  const user = await makeUser(page.request, "mover", { totp: true });
  await signInTo(page, user, "/account");
  const email = address("moved");
  await post(page, "/api/auth/email/change", { email });
  const theirs = await opened(browser, await linkTo(page.request, email, "/auth/email"), "Confirm your new email");
  await theirs.getByRole("button", { name: "Confirm new email" }).click();
  await expect(theirs.getByRole("heading", { level: 1, name: "Email changed" })).toBeVisible();
  const old = await opened(browser, await linkTo(page.request, user.email, "/auth/email/undo"), "Undo the email change");
  await old.getByRole("button", { name: "Put my old email back" }).click();
  await expect(old.getByRole("heading", { level: 1, name: "Old email back" })).toBeVisible();
});

test("a second factor's undo", async ({ page, browser }) => {
  const { email } = await makeUser(page.request, "factor");
  await page.goto("/sign-in");
  await post(page, "/api/auth/sign-in", { email, password: PASSWORD });
  const { secret } = (await (await post(page, "/api/auth/totp/setup")).json()) as { secret: string };
  await post(page, "/api/auth/totp/confirm", { code: totp(secret) });
  const theirs = await opened(browser, await linkTo(page.request, email, "/auth/second-factor/undo"), "Remove the new sign-in step");
  await theirs.getByRole("button", { name: "Remove it" }).click();
  await expect(theirs.getByRole("heading", { level: 1, name: "Removed" })).toBeVisible();
});
