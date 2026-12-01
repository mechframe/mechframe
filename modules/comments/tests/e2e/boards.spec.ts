// comments measured against VM Website's boards (its board check of 2026-11-29, take
// 175: C1 to C16, D1 to D7, A1 to A7, L1 and L3): Post's comments section and its
// Report dialog, Comments to approve, and the confirm page, in both themes at 1440 and
// at a phone's 390. Comments' and reactions' reads are answered here with the boards'
// own stand-ins (a badge, a reply, a removed comment, More comments), so nothing is
// seeded but the post. Sizes the boards fix in code are compared as numbers; a height
// that rides on the font is its own line (the harness has no Geist), and a colour is
// the theme's token as the page computes it.
import { randomBytes } from "node:crypto";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { PASSWORD, THEMES, makeUser, signInTo, theme, totp } from "../../../../kernel/tests/e2e/support";

const WIDTHS = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
] as const;

type Box = { x: number; y: number; width: number; height: number };

async function boxOf(locator: Locator, what: string): Promise<Box> {
  const box = await locator.boundingBox();
  if (!box) throw new Error(`${what} isn't drawn`);
  return box;
}

async function styleOf(locator: Locator, names: string[], pseudo?: string): Promise<Record<string, string>> {
  return locator.evaluate(
    (node, [wanted, part]) => {
      const style = getComputedStyle(node, part ?? null);
      return Object.fromEntries(wanted.map((name) => [name, style.getPropertyValue(name)]));
    },
    [names, pseudo] as const,
  );
}

async function px(locator: Locator, name: string): Promise<number> {
  return Number.parseFloat((await styleOf(locator, [name]))[name] ?? "");
}

/** `value` for `property` as the page computes it: a token's colour, the display font. */
async function computed(page: Page, property: string, value: string): Promise<string> {
  return page.evaluate(
    ([name, given]) => {
      const probe = document.createElement("span");
      probe.style.setProperty(name, given);
      document.body.append(probe);
      const got = getComputedStyle(probe).getPropertyValue(name);
      probe.remove();
      return got;
    },
    [property, value] as const,
  );
}

/** The theme's words' colours, as the page computes them. */
async function colours(page: Page): Promise<Record<"strong" | "text" | "muted" | "danger", string>> {
  return {
    strong: await computed(page, "color", "var(--mf-color-text-strong)"),
    text: await computed(page, "color", "var(--mf-color-text)"),
    muted: await computed(page, "color", "var(--mf-color-text-muted)"),
    danger: await computed(page, "color", "var(--mf-color-danger)"),
  };
}

/** One line of `locator`'s font at its line height, in pixels. */
async function lineOf(locator: Locator): Promise<number> {
  return locator.evaluate((found) => {
    const style = getComputedStyle(found);
    const probe = document.createElement("span");
    probe.style.cssText = `position: absolute; display: block; font: ${style.font}; line-height: ${style.lineHeight}; white-space: nowrap`;
    probe.textContent = "Line";
    document.body.append(probe);
    const height = probe.getBoundingClientRect().height;
    probe.remove();
    return height;
  });
}

const DAY = 86_400_000;
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString();
const ID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

type Stand = { id: string; name: string | null; badge: string | null; at: string; html: string | null; removed: boolean; hearts: number; replies: Stand[] };

function one(n: number, name: string | null, badge: string | null, days: number, replies: Stand[] = []): Stand {
  return { id: ID(n), name, badge, at: ago(days), html: name ? `<p>Words of ${name}.</p>` : null, removed: name === null, hearts: 0, replies };
}

/** The Post board's thread: a badge, a reply, a removed comment with a reply, and More comments. */
function thread(open: boolean) {
  return {
    items: [one(1, "Ama", "Artist", 3, [one(2, "Kofi", null, 2)]), one(3, null, null, 5, [one(4, "Esi", "Artist", 4)]), one(5, "Yaw", null, 6)],
    open,
    guests: true,
    waits: true,
    next_cursor: "20",
  };
}

const PALETTE = [
  { key: "fire", label: "Fire" },
  { key: "love", label: "Love" },
  { key: "mind_blown", label: "Mind blown" },
];

/** Comments' and reactions' reads answered with the stand-ins; a comment posted waits. */
async function standIns(page: Page, open: () => boolean): Promise<void> {
  await page.route(
    (url) => url.pathname === "/api/comments",
    async (route) => {
      const method = route.request().method();
      if (method === "GET") await route.fulfill({ json: thread(open()) });
      else if (method === "POST") await route.fulfill({ status: 201, json: { id: ID(9), shown: false } });
      else await route.fallback();
    },
  );
  await page.route(
    (url) => url.pathname === "/api/reactions",
    async (route) => {
      if (route.request().method() !== "GET") {
        await route.fallback();
        return;
      }
      const ids = new URL(route.request().url()).searchParams.getAll("id");
      await route.fulfill({ json: { palette: PALETTE, items: ids.map((id) => ({ id, counts: {}, mine: [] })) } });
    },
  );
}

async function signInEditor(page: Page): Promise<void> {
  await page.goto("/");
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const editor = await makeUser(page.request, "comments-boards-editor", { totp: true, roles: ["member", "editor"] });
  const signed = await page.request.post("/api/auth/sign-in", { headers, data: { email: editor.email, password: PASSWORD } });
  expect(signed.status(), await signed.text()).toBe(200);
  const { challenge } = (await signed.json()) as { challenge: string };
  const second = await page.request.post("/api/auth/sign-in/second-factor", { headers, data: { challenge, totp: totp(editor.totp) } });
  expect(second.status(), await second.text()).toBe(200);
}

/** A live post, the editor who wrote it signed out after: its path. */
async function livePost(page: Page): Promise<string> {
  await signInEditor(page);
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const slug = `boards-${randomBytes(4).toString("hex")}`;
  const made = await page.request.post("/api/blog/admin/posts", { headers, data: { title: "Catalyst is out", slug, body: "Words." } });
  expect(made.status(), await made.text()).toBe(201);
  const { id } = (await made.json()) as { id: string };
  const published = await page.request.post(`/api/blog/admin/posts/${id}/publish`, { headers, data: {} });
  expect(published.status(), await published.text()).toBe(200);
  await page.context().clearCookies();
  return `/blog/${slug}`;
}

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`Post's comments and the Report dialog sit as VM Website's board draws them (${name})`, async ({ page }) => {
    const path = await livePost(page);
    let open = true;
    await standIns(page, () => open);

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto(path);
      await theme(page, name, canvas);
      const tokens = await colours(page);
      const border = await computed(page, "color", "var(--mf-color-border)");
      const surface = await computed(page, "background-color", "var(--mf-color-surface)");
      const display = await computed(page, "font-family", "var(--mf-font-display)");
      const at = `${String(size.width)}px`;
      const wide = size.width > 700;
      const section = page.getByRole("region", { name: "Comments" });
      await expect(section.getByRole("article", { name: "Ama's comment" })).toBeVisible();

      // C1: 760px of content, 40px either side (20px on a phone), 88 over and 110 under (64 and 64).
      const column = await styleOf(section, ["box-sizing", "padding-top", "padding-bottom", "padding-left", "padding-right"]);
      expect.soft(column, at).toEqual(
        wide
          ? { "box-sizing": "content-box", "padding-top": "88px", "padding-bottom": "110px", "padding-left": "40px", "padding-right": "40px" }
          : { "box-sizing": "content-box", "padding-top": "64px", "padding-bottom": "64px", "padding-left": "20px", "padding-right": "20px" },
      );
      if (wide) {
        const box = await boxOf(section, "the section");
        expect.soft(box.width - 80, at).toBeCloseTo(760, 0);
        expect.soft(box.x + 40, at).toBeCloseTo((size.width - 760) / 2, 0);
      }

      // C2: the page's h2, the display face at 800, 4.4vw between 40 and 64px, its line 0.95.
      const heading = section.getByRole("heading", { level: 2, name: "Comments" });
      const h2 = await styleOf(heading, ["font-family", "font-weight"]);
      expect.soft(h2, at).toEqual({ "font-family": display, "font-weight": "800" });
      const h2Size = Math.min(64, Math.max(40, size.width * 0.044));
      expect.soft(await px(heading, "font-size"), at).toBeCloseTo(h2Size, 1);
      expect.soft(await px(heading, "line-height"), at).toBeCloseTo(h2Size * 0.95, 1);

      // C3: Top and Newest 44px, 0 20px, 15px at 600, 10px apart.
      const top = section.getByRole("button", { name: "Top" });
      expect.soft((await boxOf(top, "Top")).height, at).toBeCloseTo(44, 0);
      expect.soft(await styleOf(top, ["padding-left", "padding-right", "font-size", "font-weight"]), at).toEqual({
        "padding-left": "20px",
        "padding-right": "20px",
        "font-size": "15px",
        "font-weight": "600",
      });
      expect.soft(await styleOf(section.getByRole("group", { name: "Sort comments" }), ["column-gap"]), at).toEqual({ "column-gap": "10px" });

      // C4: the form's labels in the body's words at 600, the strongest colour.
      const form = section.getByRole("form", { name: "Add a comment" });
      for (const label of ["Your comment", "Name"]) {
        expect.soft(await styleOf(form.getByText(label, { exact: true }), ["font-size", "font-weight", "color"]), `${label}, ${at}`).toEqual({
          "font-size": "17px",
          "font-weight": "600",
          color: tokens.strong,
        });
      }
      // C5: fields 17px at a 14px radius; the textarea padded 14 18, an input 54px, 0 18.
      const words = form.getByRole("textbox", { name: "Your comment" });
      expect.soft(await styleOf(words, ["font-size", "border-top-left-radius", "padding-top", "padding-left"]), at).toEqual({
        "font-size": "17px",
        "border-top-left-radius": "14px",
        "padding-top": "14px",
        "padding-left": "18px",
      });
      const who = form.getByRole("textbox", { name: "Name" });
      expect.soft((await boxOf(who, "Name")).height, at).toBeCloseTo(54, 0);
      expect.soft(await styleOf(who, ["font-size", "border-top-left-radius", "padding-left"]), at).toEqual({
        "font-size": "17px",
        "border-top-left-radius": "14px",
        "padding-left": "18px",
      });
      // C6: Email me replies in the body's words.
      const replies = form.getByText("Email me replies");
      expect.soft(await styleOf(replies, ["font-size", "color"]), at).toEqual({ "font-size": "17px", color: tokens.text });
      expect.soft(await px(replies, "line-height"), at).toBeCloseTo(17 * 1.55, 1);
      // C7: Post comment 50px, 0 26px, 16px at 600, no border.
      const post = form.getByRole("button", { name: "Post comment" });
      expect.soft((await boxOf(post, "Post comment")).height, at).toBeCloseTo(50, 0);
      expect.soft(await styleOf(post, ["padding-left", "font-size", "font-weight", "border-top-width"]), at).toEqual({
        "padding-left": "26px",
        "font-size": "16px",
        "font-weight": "600",
        "border-top-width": "0px",
      });
      // C8: the note 15px in its 1.55 line.
      const note = form.getByText(/^Comments from guests/);
      expect.soft(await styleOf(note, ["font-size", "color"]), at).toEqual({ "font-size": "15px", color: tokens.muted });
      expect.soft(await px(note, "line-height"), at).toBeCloseTo(15 * 1.55, 1);
      // E2 (VM Website's take of #184, and of #190): its Sign in in the words' colour (#C8CEDD on the
      // board, the colour of a comment's words, Reply and Report), not the note's muted one, underlined 5px below.
      const signIn = note.getByRole("link", { name: "Sign in" });
      expect.soft(await styleOf(signIn, ["color", "text-decoration-line", "text-underline-offset"]), at).toEqual({
        color: tokens.text,
        "text-decoration-line": "underline",
        "text-underline-offset": "5px",
      });

      const ama = section.getByRole("article", { name: "Ama's comment" });
      // C9: a 44px picture inside its 1px ring, filled, the person drawn in it.
      const avatar = ama.locator(".mf-comment-avatar");
      const picture = await boxOf(avatar, "the picture");
      expect.soft([picture.width, picture.height], at).toEqual([46, 46]);
      expect.soft(await styleOf(avatar, ["background-color", "border-top-style", "color"]), at).toEqual({
        "background-color": surface,
        "border-top-style": "dashed",
        color: tokens.muted,
      });
      await expect.soft(avatar.locator("svg")).toHaveCount(1);
      // C10: the badge a filled tag, 6 12px, 13px at 600, no border.
      const badge = ama.locator(".mf-comment-badge");
      expect.soft(await styleOf(badge, ["font-size", "font-weight", "padding-top", "padding-left", "border-top-width", "color", "background-color"]), at).toEqual({
        "font-size": "13px",
        "font-weight": "600",
        "padding-top": "6px",
        "padding-left": "12px",
        "border-top-width": "0px",
        color: tokens.strong,
        "background-color": await computed(page, "background-color", "color-mix(in srgb, var(--mf-color-text-strong) 7%, transparent)"),
      });
      expect.soft((await boxOf(badge, "the badge")).height, at).toBeCloseTo((await lineOf(badge)) + 12, 0);
      // C11: Heart, Reply and Report 40px, 0 14px, 14px at 600 in the body's colour, a 1px line.
      for (const action of [ama.getByRole("button", { name: "Love, 0" }), ama.getByRole("button", { name: "Reply" }), ama.getByRole("button", { name: "Report" })]) {
        const label = await action.innerText();
        expect.soft((await boxOf(action, label)).height, `${label}, ${at}`).toBeCloseTo(40, 0);
        expect.soft(await styleOf(action, ["padding-left", "font-size", "font-weight", "color", "border-top-width", "border-top-color"]), `${label}, ${at}`).toEqual({
          "padding-left": "14px",
          "font-size": "14px",
          "font-weight": "600",
          color: tokens.text,
          "border-top-width": "1px",
          "border-top-color": border,
        });
      }
      // C16: the time 14px in its 1.55 line.
      const time = ama.locator("time");
      expect.soft(await px(time, "font-size"), at).toBe(14);
      expect.soft(await px(time, "line-height"), at).toBeCloseTo(14 * 1.55, 1);
      // C12: a removed comment in the body's words, padded 18 20.
      const removed = section.getByText("This comment was removed.");
      expect.soft(await styleOf(removed, ["font-size", "padding-top", "padding-left"]), at).toEqual({ "font-size": "17px", "padding-top": "18px", "padding-left": "20px" });
      expect.soft((await boxOf(removed, "the removed comment")).height, at).toBeCloseTo((await lineOf(removed)) + 38, 0);
      // C13: More comments the site's secondary button, 48px, 0 24px, 16px at 600.
      const more = section.getByRole("button", { name: "More comments" });
      expect.soft((await boxOf(more, "More comments")).height, at).toBeCloseTo(48, 0);
      expect.soft(await styleOf(more, ["padding-left", "font-size", "font-weight"]), at).toEqual({ "padding-left": "24px", "font-size": "16px", "font-weight": "600" });
      // E3: its words in the site's 1.55 line, 24.8px.
      expect.soft(await px(more, "line-height"), at).toBeCloseTo(16 * 1.55, 1);

      // C15: once a comment waits, the line in the strongest colour, the accent's check before it.
      await words.fill("Loved it");
      await who.fill("Abena");
      await form.getByRole("textbox", { name: /^Email/ }).fill("abena@example.test");
      await post.click();
      const waiting = form.getByRole("status");
      await expect(waiting).toHaveText("Thanks. Your comment shows once a moderator approves it.");
      expect.soft(await styleOf(waiting, ["font-size", "color", "display", "column-gap"]), at).toEqual({
        "font-size": "17px",
        color: tokens.strong,
        display: "flex",
        "column-gap": "10px",
      });
      await expect.soft(waiting.locator("svg")).toHaveCount(1);

      // C14: closed, a box where the form was: 24px in, a 20px radius, a 1px line.
      open = false;
      await page.reload();
      await theme(page, name, canvas);
      const closed = section.getByText("Comments are closed.");
      await expect(closed).toBeVisible();
      expect.soft(await styleOf(closed, ["padding-top", "border-top-left-radius", "border-top-width", "font-size", "color"]), at).toEqual({
        "padding-top": "24px",
        "border-top-left-radius": "20px",
        "border-top-width": "1px",
        "font-size": "17px",
        color: tokens.text,
      });
      open = true;
    }

    // The Report dialog, signed in (D1 to D7).
    const reader = await makeUser(page.request, "comments-boards-reader", { totp: true });
    await page.setViewportSize(WIDTHS[0]);
    await signInTo(page, reader, path);
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto(path);
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const tokens = await colours(page);
      const surface = await computed(page, "background-color", "var(--mf-color-surface)");
      const display = await computed(page, "font-family", "var(--mf-font-display)");
      const ama = page.getByRole("article", { name: "Ama's comment" });
      await ama.getByRole("button", { name: "Report" }).click();
      const dialog = page.getByRole("dialog", { name: "Report this comment" });
      await expect(dialog).toBeVisible();
      // D1: the panel's colour, a 24px radius, 28px in; 16px from a phone's edges.
      expect.soft(await styleOf(dialog, ["background-color", "border-top-left-radius", "padding-top", "padding-left", "row-gap"]), at).toEqual({
        "background-color": surface,
        "border-top-left-radius": "24px",
        "padding-top": "28px",
        "padding-left": "28px",
        "row-gap": "22px",
      });
      if (size.width < 512 + 32) expect.soft((await boxOf(dialog, "the dialog")).x, at).toBeCloseTo(16, 0);
      // D2: the title the display face at 800, 28px in a 1.05 line.
      const title = dialog.getByRole("heading", { name: "Report this comment" });
      expect.soft(await styleOf(title, ["font-family", "font-weight", "font-size"]), at).toEqual({ "font-family": display, "font-weight": "800", "font-size": "28px" });
      expect.soft(await px(title, "line-height"), at).toBeCloseTo(28 * 1.05, 1);
      // D3: the reasons in two columns (one on a phone), in the body's colour.
      const spam = await boxOf(dialog.getByText("Spam", { exact: true }), "Spam");
      const harassment = await boxOf(dialog.getByText("Harassment", { exact: true }), "Harassment");
      if (size.width > 700) expect.soft(harassment.y, at).toBeCloseTo(spam.y, 0);
      else expect.soft(harassment.y, at).toBeGreaterThan(spam.y + spam.height - 1);
      expect.soft(await styleOf(dialog.getByText("Spam", { exact: true }), ["color"]), at).toEqual({ color: tokens.text });
      // D4: the note's label in the body's words at 600, "(optional)" beside it, quieter.
      const optional = dialog.getByText("(optional)");
      expect.soft(await styleOf(optional, ["font-weight", "color"]), at).toEqual({ "font-weight": "400", color: tokens.muted });
      expect.soft(await styleOf(dialog.getByText(/^Anything else a moderator should know/), ["font-size", "font-weight", "color"]), at).toEqual({
        "font-size": "17px",
        "font-weight": "600",
        color: tokens.strong,
      });
      await expect.soft(dialog.getByText("Optional.", { exact: true })).toHaveCount(0);
      // D5: Report and Cancel 50px, 0 26 and 0 22px, 16px at 600.
      for (const [label, side] of [
        ["Report", "26px"],
        ["Cancel", "22px"],
      ] as const) {
        const button = dialog.getByRole("button", { name: label, exact: true });
        expect.soft((await boxOf(button, label)).height, `${label}, ${at}`).toBeCloseTo(50, 0);
        expect.soft(await styleOf(button, ["padding-left", "font-size", "font-weight"]), `${label}, ${at}`).toEqual({ "padding-left": side, "font-size": "16px", "font-weight": "600" });
      }
      // D6: Report with no reason: the line 15px in its 1.55 line, in the danger colour.
      await dialog.getByRole("button", { name: "Report", exact: true }).click();
      const problem = dialog.getByRole("alert");
      await expect(problem).toHaveText("Choose why you're reporting it.");
      expect.soft(await styleOf(problem, ["font-size", "color"]), at).toEqual({ "font-size": "15px", color: tokens.danger });
      expect.soft(await px(problem, "line-height"), at).toBeCloseTo(15 * 1.55, 1);
      // D7: the page under it the canvas at 72%.
      expect.soft(await styleOf(dialog, ["background-color"], "::backdrop"), at).toEqual({
        "background-color": await computed(page, "background-color", "color-mix(in srgb, var(--mf-color-canvas) 72%, transparent)"),
      });
      await dialog.getByRole("button", { name: "Cancel" }).click();
      await expect(dialog).toHaveCount(0);
    }
  });

  test(`Comments to approve sits as VM Website's board draws it (${name})`, async ({ page }) => {
    const queue = {
      items: [
        { id: ID(11), name: "Ama", kind: "guest", on: { title: "Catalyst is out", path: "/blog/catalyst" }, at: ago(3), body: "Loved it.", reason: "Guests always wait for approval", status: "waiting" },
        { id: ID(12), name: "Kofi", kind: "member", on: { title: "Catalyst is out", path: "/blog/catalyst" }, at: ago(1), body: "Me too.", reason: null, status: "waiting" },
      ],
      counts: { waiting: 2, approved: 0, spam: 0 },
      oldest_waiting_at: ago(3),
      next_cursor: null,
    };
    await page.route(
      (url) => url.pathname === "/api/comments/admin",
      async (route) => {
        if (route.request().method() === "GET") await route.fulfill({ json: queue });
        else await route.fallback();
      },
    );
    const editor = await makeUser(page.request, "comments-boards-queue", { totp: true, roles: ["member", "editor"] });
    await signInTo(page, editor, "/admin/comments");
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/admin/comments");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const muted = await computed(page, "color", "var(--mf-color-text-muted)");
      const strong = await computed(page, "color", "var(--mf-color-text-strong)");
      const list = page.getByRole("list", { name: "Comments" });
      await expect(list.getByRole("listitem")).toHaveCount(2);
      const card = page.locator(".mf-card", { has: list });
      // A1: the card 18px in.
      expect.soft(await styleOf(card, ["padding-top", "padding-left"]), at).toEqual({ "padding-top": "18px", "padding-left": "18px" });
      // A2: rows edge to edge in the card, each 18 20px with a line above.
      const first = list.getByRole("listitem").first();
      const [cardBox, row] = await Promise.all([boxOf(card, "the card"), boxOf(first, "the first row")]);
      expect.soft(row.x, at).toBeCloseTo(cardBox.x + 1, 0);
      expect.soft(row.width, at).toBeCloseTo(cardBox.width - 2, 0);
      expect.soft(row.y, at).toBeCloseTo(cardBox.y + 1, 0);
      expect.soft(await styleOf(first, ["padding-top", "padding-left", "border-top-width", "border-bottom-width"]), at).toEqual({
        "padding-top": "18px",
        "padding-left": "20px",
        "border-top-width": "1px",
        "border-bottom-width": "0px",
      });
      // A3: Guest outlined, 2 8px, 12px at 600, muted, no fill.
      const kind = first.getByText("Guest", { exact: true });
      expect.soft(await styleOf(kind, ["font-size", "font-weight", "padding-top", "padding-left", "border-top-width", "background-color", "color"]), at).toEqual({
        "font-size": "12px",
        "font-weight": "600",
        "padding-top": "2px",
        "padding-left": "8px",
        "border-top-width": "1px",
        "background-color": await computed(page, "background-color", "transparent"),
        color: muted,
      });
      // A4: "on …", the reason and the note under the card 13px.
      const reason = first.getByText("Guests always wait for approval");
      const lead = page.getByText(/^Approved comments appear on the page/);
      for (const [label, part] of [
        ["on", first.locator(".mf-queue-on")],
        ["the reason", reason],
        ["the note", lead],
      ] as const) {
        expect.soft(await px(part, "font-size"), `${label}, ${at}`).toBe(13);
      }
      // A6: "on [Post title]" a link, in the strongest colour, underlined.
      expect.soft(await styleOf(first.getByRole("link", { name: "Catalyst is out" }), ["color", "text-decoration-line"]), at).toEqual({
        color: strong,
        "text-decoration-line": "underline",
      });
      // A5: the tabs 22px under the note that comments wait, the card 18px under them; the note 14px under it.
      const [attention, tabs, below] = await Promise.all([
        boxOf(page.locator(".mf-attention"), "the attention note"),
        boxOf(page.getByRole("tablist", { name: "Comments" }), "the tabs"),
        boxOf(lead, "the note under the card"),
      ]);
      expect.soft(tabs.y, at).toBeCloseTo(attention.y + attention.height + 22, 0);
      expect.soft(cardBox.y, at).toBeCloseTo(tabs.y + tabs.height + 18, 0);
      expect.soft(below.y, at).toBeCloseTo(cardBox.y + cardBox.height + 14, 0);
      // A7: the reason at the row's end on a wide screen, under the name on a phone.
      const [who, why] = await Promise.all([boxOf(first.getByText("Ama", { exact: true }), "the name"), boxOf(reason, "the reason")]);
      if (size.width > 700) {
        expect.soft(why.y, at).toBeLessThan(who.y + who.height);
        expect.soft(why.x + why.width, at).toBeCloseTo(row.x + row.width - 20, 0);
      } else {
        expect.soft(why.y, at).toBeGreaterThanOrEqual(who.y + who.height - 1);
        expect.soft(why.x, at).toBeCloseTo(who.x, 0);
      }
    }
  });

  test(`a reply-by-email link's page sits as VM Website's board draws it (${name})`, async ({ page }) => {
    await page.route(
      (url) => url.pathname === "/api/comments/guests/confirm",
      async (route) => {
        await route.fulfill({ status: 204 });
      },
    );
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/comments/confirm?token=t");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const wide = size.width > 600;
      const display = await computed(page, "font-family", "var(--mf-font-display)");
      const text = await computed(page, "color", "var(--mf-color-text)");
      const accent = await computed(page, "background-color", "var(--mf-color-accent)");
      const title = page.getByRole("heading", { level: 1, name: "Get replies by email" });
      await expect(title).toBeVisible();
      // L1: Confirm's column, 760px at the page's middle (20px from a phone's edge), 64px under the header.
      const [heading, main] = await Promise.all([boxOf(title, "the heading"), boxOf(page.locator("main"), "the page")]);
      expect.soft(heading.x, at).toBeCloseTo(wide ? (size.width - 760) / 2 : 20, 0);
      expect.soft(heading.y, at).toBeCloseTo(main.y + 64, 0);
      // The display heading: 900, 6.6vw between 52 and 96px, in capitals.
      const h1Size = Math.min(96, Math.max(52, size.width * 0.066));
      expect.soft(await styleOf(title, ["font-family", "font-weight", "text-transform"]), at).toEqual({ "font-family": display, "font-weight": "900", "text-transform": "uppercase" });
      expect.soft(await px(title, "font-size"), at).toBeCloseTo(h1Size, 1);
      // The lead 20px in a 1.5 line; Confirm 54px, 0 30px, 17px, no border.
      const lead = page.getByText(/^Press Confirm and replies/);
      expect.soft(await styleOf(lead, ["font-size", "line-height", "color"]), at).toEqual({ "font-size": "20px", "line-height": "30px", color: text });
      const confirm = page.getByRole("button", { name: "Confirm" });
      expect.soft((await boxOf(confirm, "Confirm")).height, at).toBeCloseTo(54, 0);
      expect.soft(await styleOf(confirm, ["padding-left", "font-size", "border-top-width"]), at).toEqual({ "padding-left": "30px", "font-size": "17px", "border-top-width": "0px" });
      // L3: done, the accent's check circle, 64px.
      await confirm.click();
      const done = page.getByRole("status");
      await expect(done.getByRole("heading", { level: 1, name: "You're confirmed" })).toBeVisible();
      const check = done.locator(".mf-comments-page-check");
      const circle = await boxOf(check, "the check");
      expect.soft([circle.width, circle.height], at).toEqual([64, 64]);
      expect.soft(await styleOf(check, ["background-color", "border-top-left-radius"]), at).toEqual({ "background-color": accent, "border-top-left-radius": "50%" });
    }
  });
}
