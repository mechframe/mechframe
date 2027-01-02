// community measured against VM Website's boards (canvas 149; canvas 151 for 0.1.3's CM7 to
// CM16 and CA9 to CA11; canvas 153 for 0.2.1's DM2 and CM3's links; canvas 174 for 0.3.0's
// unread counts and "New" line; canvas 176 for 0.4.0's pinned messages): the guest Community page (its take of 0.1.0, CM1 to CM6), the Community board's signed-in states (the words CW1 to
// CW4, confirmed by the owner on 2026-12-04) and AdminChannels (CA1 to CA5), in both themes
// at 1440 and at a phone's 390. community's reads are answered here with the boards' own
// stand-ins, as VM Website's parity helper answers them, and the live socket opens with no
// server behind it, so nothing is seeded but the accounts. Sizes the boards fix in code are
// compared as numbers; a height that rides on the font is its own line (the harness has no
// Geist), and a colour is the theme's token as the page computes it.
import { randomBytes } from "node:crypto";

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page, type Request, type WebSocketRoute } from "@playwright/test";

import { PASSWORD, THEMES, makeUser, signInTo, theme } from "../../../../kernel/tests/e2e/support";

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

/** Several elements' boxes read at one moment. What answers late (a feed's reactions) moves the
 * page, so boxes read one after another can be from before and after the move. */
async function boxesOf<Name extends string>(page: Page, parts: Record<Name, Locator>): Promise<Record<Name, Box>> {
  const names = Object.keys(parts) as Name[];
  const nodes = await Promise.all(names.map((name) => parts[name].elementHandle()));
  const boxes = await page.evaluate(
    (found) =>
      found.map((node) => {
        const box = (node as Element | null)?.getBoundingClientRect();
        return box && box.width > 0 && box.height > 0 ? { x: box.x, y: box.y, width: box.width, height: box.height } : null;
      }),
    nodes,
  );
  return Object.fromEntries(
    names.map((name, k) => {
      const box = boxes[k];
      if (!box) throw new Error(`${name} isn't drawn`);
      return [name, box];
    }),
  ) as Record<Name, Box>;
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

/** `locator`'s look with the pointer on it. The pointer stays where it was put while the page moves
 * under it: the feed grows when its reactions answer, and keeps to its end. So it goes back to
 * the element until the look is right (a trace of 2026-12-12: the hover, then the answers 64 ms
 * later, then the style read with nothing hovered). */
async function expectHovered(locator: Locator, look: Record<string, string>, what: string): Promise<void> {
  await expect(async () => {
    await locator.hover();
    expect(await styleOf(locator, Object.keys(look)), what).toEqual(look);
  }).toPass({ timeout: 15_000 });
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

type Tokens = Record<"strong" | "text" | "muted" | "danger" | "accent" | "accent2" | "onAccent" | "border" | "line2" | "control" | "surface" | "raised" | "canvas" | "success", string>;

/** The theme's colours, as the page computes them. */
async function colours(page: Page): Promise<Tokens> {
  const colour = (token: string) => computed(page, "color", `var(--mf-color-${token})`);
  return {
    strong: await colour("text-strong"),
    text: await colour("text"),
    muted: await colour("text-muted"),
    danger: await colour("danger"),
    accent: await colour("accent"),
    // Vibrant Mindz's volt; a theme without a second accent has its link colour there.
    accent2: await computed(page, "color", "var(--mf-color-accent-2, var(--mf-color-link))"),
    onAccent: await colour("on-accent"),
    border: await colour("border"),
    line2: await colour("border-strong"),
    control: await colour("border-control"),
    surface: await computed(page, "background-color", "var(--mf-color-surface)"),
    raised: await computed(page, "background-color", "var(--mf-color-surface-raised)"),
    canvas: await computed(page, "background-color", "var(--mf-color-canvas)"),
    success: await colour("success"),
  };
}

/** What axe finds wrong with the contrast inside `part`, as the page draws it now. */
async function contrastOf(page: Page, part: string): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page }).include(part).withRules(["color-contrast"]).analyze();
  return violations.flatMap((each) => each.nodes.map((node) => node.target.join(" ")));
}

/** A colour mixed into transparent, as the page computes it: the board's tints. */
function tint(page: Page, token: string, percent: number): Promise<string> {
  return computed(page, "background-color", `color-mix(in srgb, var(--mf-color-${token}) ${String(percent)}%, transparent)`);
}

/** How strong `locator`'s words are on its own ground (WCAG 1.4.3). axe passes over what a screen
 * reader doesn't hear, as a person's initials are, so it's worked out here. */
async function ratioOf(locator: Locator): Promise<number> {
  return locator.evaluate((node) => {
    const brush = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    if (!brush) throw new Error("No canvas");
    const light = (colour: string) => {
      brush.fillStyle = colour;
      brush.fillRect(0, 0, 1, 1);
      const [r = 0, g = 0, b = 0] = Array.from(brush.getImageData(0, 0, 1, 1).data, (part) => {
        const value = part / 255;
        return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05;
    };
    const { color, backgroundColor } = getComputedStyle(node);
    const [words, ground] = [light(color), light(backgroundColor)];
    return Math.max(words, ground) / Math.min(words, ground);
  });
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

// --- The boards' stand-ins (VM Website's design/generators/parity/community.mjs) -----------

const ID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const HOUR = 3_600_000;
const AT = (k: number) => new Date(Date.now() - 2 * HOUR + k * 1000).toISOString();
const ARTISTS = ["J Tone", "Moya Brown", "N33kNow", "Lil' Ma", "DanjaRus", "petroTHAdestroyer", "OrigiNaliti"];
const SLUGS = ["announcements", "general", "new-music", "rap-battles", "art"];
const LOCKED = "vault";
const ANNOUNCES = ["discography.release", "blog.post", "shop.product"];

type Channel = Record<string, unknown> & { slug: string };

function channel(slug: string, k: number, member: boolean): Channel {
  const announcements = slug === "announcements";
  return {
    id: ID(100 + k),
    slug,
    topic: announcements ? "Releases, posts and Marketplace drops" : "[Channel topic]",
    announces: announcements ? ANNOUNCES : [],
    can_read: true,
    can_post: member && !announcements,
    post: announcements ? "roles" : "members",
    offers: [],
    slow_seconds: 0,
    wait_seconds: 0,
    unread: member ? 0 : null,
    pins: 0,
    can_pin: false,
  };
}

type Scene = {
  member: boolean;
  /** Changes to the channels as the board's states draw them. */
  channels?: (each: Channel) => Channel;
  /** A locked channel after the board's five: for a visitor, or for a plan. */
  locked?: "signed-out" | "plan";
  empty?: boolean;
  /** Where the member's unread messages start: the channel's message by its place (canvas 174). */
  newFrom?: number;
  /** The channel's messages pinned, by their places, the newest pin first (canvas 176); "failed" or
   * "slow", its list's read. Each channel's card says how many. */
  pins?: number[];
  pinsRead?: "failed" | "slow";
  canPin?: boolean;
  /** A pin refused: the channel has ten. */
  pinsFull?: boolean;
  timedOut?: string | null;
  /** A message's send answered with this status, or the message. */
  sendFails?: boolean;
  /** Direct messages on (canvas 153's `directMessages`): names and mentions open cards. */
  directMessages?: boolean;
  /** The Artists have pages (hook 11's account pages): CM3's links, DM1's in the card. */
  pages?: boolean;
  /** The Messages board's conversations: J Tone's (blocked, or not) and a new one; or none. */
  dms?: { blocked?: boolean; empty?: boolean };
};

function overview(scene: Scene) {
  const channels = SLUGS.map((slug, k) => channel(slug, k, scene.member)).map(scene.channels ?? ((each) => each));
  if (scene.pins) for (const each of channels) Object.assign(each, { pins: scene.pins.length, can_pin: scene.canPin ?? false });
  if (scene.locked) {
    channels.push({
      ...channel(LOCKED, 9, scene.member),
      can_read: false,
      can_post: false,
      offers: scene.locked === "plan" ? [{ module: "shop", label: "Join the plan", link: "/shop/plan" }] : [],
    });
  }
  return {
    channels,
    artists: ARTISTS.map((name, k) => ({ id: ID(200 + k), name, badge: "Artist", page: scene.pages ? `/collective/${String(k)}` : null })),
    fans: 120,
    // 0.2.0: who's online carries each one's account; the names the board draws.
    online: { people: scene.member ? ["J Tone", "Ama", "Kofi"].map((name, k) => ({ id: ID(400 + k), name, badge: "Fan", page: null })) : [], count: 3 },
    sign_up: "open",
    // The boards' words are Vibrant Mindz's, given by its site options (0.3.1, decision 0107).
    lead: "Talk music, art and battles with the collective and other fans. Free to join.",
    messages_lead: "Talk one to one with the artists and other fans.",
    some_post: "Only the collective posts here.",
    timed_out_until: scene.timedOut ?? null,
    // The board's 0.1.x states are drawn with direct messages off (canvas 153's `directMessages` Off).
    direct_messages: scene.directMessages ?? false,
  };
}

const SITE = { id: null, name: "Vibrant Mindz", badge: "Automatic", page: null };
const FAN = (k: number) => ({ id: ID(300 + k), name: "[Member name]", badge: "Fan", page: null });
const J_TONE = { id: ID(200), name: "J Tone", badge: "Artist", page: null };
const WORDS = "<p>[Message]</p>";

function message(k: number, fields: Record<string, unknown>) {
  return { id: ID(400 + k), at: AT(k), edited: false, author: null, html: null, source: null, reply_to: null, thread: null, thread_id: null, card: null, mentions: [], mine: false, held: false, pinned: false, ...fields };
}

const card = (k: number, heading: string, title: string, line: string, to: string) => message(k, { author: SITE, card: { heading, title, line, image: null, path: to } });

const ANNOUNCEMENTS = [
  card(1, "New release", "Catalyst", "petro and J Tone, featuring Vibrant Mindz", "/music/catalyst"),
  card(2, "New on the blog", "[Post title]", "[Author]", "/blog/a-post"),
  card(3, "New in the Marketplace", "Unified Vibration, on CD", "[PRICE]", "/marketplace/product"),
];
const ROOT = message(11, { author: J_TONE, html: WORDS, thread: { count: 2, last_at: AT(11) } });

function chat(scene: Scene) {
  const member = scene.member;
  // 0.2.1: a mention says whose it is, and the message names them (DM2).
  const mentioned = { ...J_TONE, page: scene.pages ? "/collective/0" : null };
  const items = [
    message(10, { author: FAN(1), html: WORDS }),
    ROOT,
    message(12, {
      author: FAN(2),
      html: `<p><span class="mention" data-account="${J_TONE.id}">@J Tone</span> [Message]</p>`,
      mentions: [mentioned],
      reply_to: { id: ID(410), name: "[Member name]" },
    }),
    message(13, { author: FAN(3), html: WORDS }),
  ];
  if (member) {
    // The reader's own, edited and still in its 15 minutes, and one held for a moderator.
    items.push(message(14, { author: FAN(4), html: "<p>Mine</p>", source: "Mine", at: new Date().toISOString(), edited: true, mine: true }));
    items.push(message(15, { author: FAN(4), html: "<p>Held</p>", source: "Held", at: new Date().toISOString(), mine: true, held: true }));
  }
  return items;
}

/** The channel's messages as the scene has them, pinned ones marked. */
function feedOf(scene: Scene, slug: string) {
  return (slug === "announcements" ? ANNOUNCEMENTS : chat(scene)).map((each, k) => ({ ...each, pinned: scene.pins?.includes(k) ?? false }));
}

// --- The Messages board's stand-ins (VM Website's parity/messages.mjs) -----------------------

const C1 = ID(600);
const C2 = ID(601);
const YOU = { id: ID(399), name: "[Your name]", badge: "Fan", page: null };

function conversations(scene: Scene) {
  if (scene.dms?.empty) return [];
  const blocked = scene.dms?.blocked ?? false;
  return [
    // The server says no one is online across a block (CM28).
    { id: C1, with: { ...J_TONE, page: "/collective/0", online: !blocked }, last: { at: AT(40), excerpt: "[Message]", mine: false }, unread: false, blocked },
    { id: C2, with: { ...FAN(7), online: false }, last: null, unread: false, blocked: false },
  ];
}

function dmAnswer(scene: Scene, method: string, parts: string[]): { status?: number; json?: unknown } {
  if (parts[3] === "blocks") return { json: { items: [{ id: ID(307), name: "[Member name]" }] } };
  if (parts.length === 4) return { json: { items: conversations(scene), next_cursor: null } };
  if (parts[4] === "unread") return { json: { unread: false } };
  const card = conversations(scene).find((each) => each.id === parts[4]);
  if (!card) return { status: 404, json: { type: "about:blank", title: "Not found", status: 404, code: "community.not_found" } };
  if (parts[5] === "read") return { status: 204 };
  if (parts[5] === "messages") {
    if (method === "POST") return { status: 201, json: message(45, { author: YOU, html: "<p>Sent</p>", mine: true }) };
    return {
      json: {
        items: [
          message(41, { author: J_TONE, html: WORDS }),
          message(42, { author: YOU, html: "<p>Mine</p>", source: "Mine", at: new Date().toISOString(), mine: true }),
        ],
        before: null,
      },
    };
  }
  return { json: card };
}

const THREAD = {
  root: ROOT,
  items: [
    message(20, { author: FAN(5), html: WORDS, thread_id: ROOT.id }),
    message(21, { author: FAN(6), html: WORDS, thread_id: ROOT.id, reply_to: { id: ID(420), name: "[Member name]" } }),
    // A reply deleted: its ring alone.
    message(22, { thread_id: ROOT.id }),
  ],
  channel: "general",
};

const PALETTE = [
  { key: "fire", label: "Fire" },
  { key: "love", label: "Love" },
  { key: "mind_blown", label: "Mind blown" },
];

/** community's reads answered with the board's stand-ins; the live socket held here, to speak or close. */
async function standIns(page: Page, scene: () => Scene): Promise<{ socket: () => WebSocketRoute | null; refuse: (on: boolean) => void }> {
  let socket: WebSocketRoute | null = null;
  let refusing = false;
  await page.route(
    (url) => url.pathname === "/api/community" || url.pathname.startsWith("/api/community/"),
    async (route) => {
      const now = scene();
      const url = new URL(route.request().url());
      const parts = url.pathname.split("/");
      const method = route.request().method();
      if (url.pathname === "/api/community") return route.fulfill({ json: overview(now) });
      if (url.pathname === "/api/community/live/ticket") return route.fulfill({ json: { ticket: "stand-in", expires_in: 60 } });
      if (parts[3] === "channels" && parts[5] === "people") return route.fulfill({ json: { items: [J_TONE, FAN(1), FAN(2)].map((each, k) => ({ ...each, id: ID(500 + k) })) } });
      if (parts[3] === "channels" && parts[5] === "messages") {
        if (method === "POST") {
          if (now.sendFails) return route.fulfill({ status: 500, json: { type: "about:blank", title: "Internal Server Error", status: 500 } });
          return route.fulfill({ status: 201, json: message(30, { author: FAN(4), html: "<p>Sent</p>", mine: true }) });
        }
        const items = now.empty ? [] : feedOf(now, parts[4] ?? "");
        const start = now.newFrom === undefined ? undefined : items[now.newFrom];
        return route.fulfill({ json: { items, before: null, new_from: start ? { id: start.id, at: start.at } : null } });
      }
      if (parts[3] === "channels" && parts[5] === "pins") {
        if (now.pinsRead === "slow") return; // never answered: the list says it's loading
        if (now.pinsRead === "failed") return route.fulfill({ status: 404, json: { type: "about:blank", title: "Not found", status: 404, code: "community.not_found" } });
        const items = feedOf(now, parts[4] ?? "");
        const pins = (now.pins ?? []).flatMap((place, k) => {
          const pinned = items[place];
          // The last was pinned by someone who has left since.
          return pinned ? [{ message: pinned, pinned_at: AT(60 - k), by: k > 0 && k === (now.pins?.length ?? 0) - 1 ? null : "Dana" }] : [];
        });
        return route.fulfill({ json: { items: pins } });
      }
      if (parts[3] === "messages" && parts[5] === "pin") {
        const places = now.pins ?? [];
        const place = feedOf(now, "general").findIndex((each) => each.id === parts[4]);
        if (method === "DELETE") {
          now.pins = places.filter((each) => each !== place);
          return route.fulfill({ status: 204 });
        }
        if (now.pinsFull) {
          const detail = "This channel has 10 pinned messages, the most it can have. Unpin one first.";
          return route.fulfill({ status: 409, contentType: "application/problem+json", json: { type: "about:blank", title: "Conflict", status: 409, code: "community.pins_full", detail } });
        }
        now.pins = [place, ...places];
        return route.fulfill({ json: { message: feedOf(now, "general")[place], pinned_at: AT(90), by: "Dana" } });
      }
      if (parts[3] === "channels" && parts[5] === "read") return route.fulfill({ status: 204 });
      if (parts[3] === "messages" && parts[5] === "thread") return route.fulfill({ json: THREAD });
      if (parts[3] === "dms" || parts[3] === "blocks") {
        const answer = dmAnswer(now, method, parts);
        return answer.status === 204 ? route.fulfill({ status: 204 }) : route.fulfill({ status: answer.status ?? 200, json: answer.json });
      }
      return route.fallback();
    },
  );
  await page.routeWebSocket(/\/api\/community\/live/, (ws) => {
    if (refusing) {
      void ws.close({ code: 1011 });
      return;
    }
    socket = ws;
    ws.onMessage(() => undefined);
  });
  await page.route(
    (url) => url.pathname === "/api/reactions",
    async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      const ids = new URL(route.request().url()).searchParams.getAll("id");
      return route.fulfill({ json: { palette: PALETTE, items: ids.map((id) => ({ id, counts: {}, mine: [] })) } });
    },
  );
  return {
    socket: () => socket,
    refuse: (on) => {
      refusing = on;
    },
  };
}

async function signInMember(page: Page, label: string, verified = true): Promise<void> {
  await page.goto("/");
  const headers = { Origin: new URL(page.url()).origin, "Sec-Fetch-Site": "same-origin" };
  const email = `${label}-${randomBytes(4).toString("hex")}@example.test`;
  const made = await page.request.post("/api/_test/users", { data: { email, password: PASSWORD, verified } });
  expect(made.status(), await made.text()).toBe(201);
  const signed = await page.request.post("/api/auth/sign-in", { headers, data: { email, password: PASSWORD } });
  expect(signed.status(), await signed.text()).toBe(200);
}

/** The feed's message whose words or name are `words`. */
function messageWith(page: Page, words: string | RegExp): Locator {
  return page.getByRole("list", { name: /^Messages in #/ }).getByRole("listitem").filter({ hasText: words });
}

/** A message's action button, its name kept for screen readers when only its icon shows. */
function act(within: Locator, name: string | RegExp): Locator {
  return within.getByRole("button", { name, exact: typeof name === "string" });
}

// The page writes dates in US order whatever the browser's is (decision 0107), so this browser is a British one.
test.use({ locale: "en-GB" });

// Each test walks its board's states at two widths, some 100 reads: 3 to 9 seconds in CI, 10 to 16
// on a PC, and past the usual 30 on one that's busy. A state that never shows still fails in 5.
test.describe.configure({ timeout: 120_000 });

/** The fit each theme names for community's headings, `ext.community-title.fit` (CM41); a theme
 * that names none takes the fallback fonts' 7.5. */
const OWN_FIT: Partial<Record<string, number>> = { "vibrant-mindz": 5.05 };

for (const [name, canvas] of Object.entries(THEMES)) {
  test(`the guest Community page sits as VM Website's board draws it (${name})`, async ({ page }) => {
    let scene: Scene = { member: false };
    await standIns(page, () => scene);

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/community");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      // CM6: the page's line is the board's lead (CodeRabbit on #218: here, before a channel's).
      await expect.soft(page.locator('meta[name="description"]')).toHaveAttribute("content", "Talk music, art and battles with the collective and other fans. Free to join.");
      const wide = size.width > 600;
      const tokens = await colours(page);
      const display = await computed(page, "font-family", "var(--mf-font-display)");

      // CM1: the board's display heading, its lead at 20px, Join free and Sign in beside the lead.
      const heading = page.getByRole("heading", { level: 1, name: "Community" });
      await expect(heading).toBeVisible();
      // The board's 64px at the least, but smaller where the hero's room is less (the owner's pick, 2026-12-19),
      // by the theme's own fit where it names one (CM41), else the fallback fonts' 7.5.
      const fit = Number((await heading.evaluate((node) => getComputedStyle(node).getPropertyValue("--mf-ext-community-title-fit"))).trim() || "7.5");
      const h1Size = Math.min(132, Math.max(Math.min(64, (size.width - 40) / fit), size.width * 0.09));
      expect.soft(await styleOf(heading, ["font-family", "font-weight", "text-transform"]), at).toEqual({ "font-family": display, "font-weight": "900", "text-transform": "uppercase" });
      expect.soft(await px(heading, "font-size"), at).toBeCloseTo(h1Size, 1);
      expect.soft(await px(heading, "line-height"), at).toBeCloseTo(h1Size * 0.86, 1);
      const lead = page.getByText("Talk music, art and battles with the collective and other fans. Free to join.");
      expect.soft(await styleOf(lead, ["font-size", "color"]), at).toEqual({ "font-size": "20px", color: tokens.text });
      const hero = page.locator(".mf-community-hero");
      expect.soft(await styleOf(hero, ["padding-top", "padding-bottom", "padding-left", "padding-right"]), at).toEqual({
        "padding-top": "56px",
        "padding-bottom": "36px",
        "padding-left": wide ? "40px" : "20px",
        "padding-right": wide ? "40px" : "20px",
      });
      const join = hero.getByRole("link", { name: "Join free" });
      const signIn = hero.getByRole("link", { name: "Sign in" });
      for (const [label, button] of [
        ["Join free", join],
        ["Sign in", signIn],
      ] as const) {
        expect.soft((await boxOf(button, label)).height, `${label}, ${at}`).toBeCloseTo(48, 0);
        // CM12: the board's words on the page's 1.55 line (24.8px), not the kit's 24px.
        expect.soft(await px(button, "line-height"), `${label}, ${at}`).toBeCloseTo(24.8, 1);
        expect.soft(await styleOf(button, ["padding-left", "font-size", "font-weight", "border-top-left-radius"]), `${label}, ${at}`).toEqual({
          "padding-left": "24px",
          "font-size": "16px",
          "font-weight": "600",
          "border-top-left-radius": "999px",
        });
      }
      expect.soft(await styleOf(join, ["background-color", "color"]), at).toEqual({ "background-color": tokens.accent, color: tokens.onAccent });
      if (size.width === 1440) {
        // Beside the lead, their foot on its line's.
        const { lead: leadBox, join: joinBox } = await boxesOf(page, { lead, join });
        expect.soft(joinBox.x, at).toBeGreaterThan(leadBox.x + leadBox.width);
        expect.soft(joinBox.y + joinBox.height, at).toBeCloseTo(leadBox.y + leadBox.height, -1);
      }

      // The chat's box: 780px tall at 1440, a 24px radius, the panel's colour.
      const app = page.getByRole("region", { name: "Chat" });
      expect.soft(await styleOf(app.locator(".mf-community-app"), ["border-top-left-radius", "background-color"]), at).toEqual({
        "border-top-left-radius": "24px",
        "background-color": tokens.surface,
      });
      if (size.width === 1440) {
        // CM7: the board's boxes are content-box: 780 inside its 1px line, 782 drawn.
        expect.soft((await boxOf(app.locator(".mf-community-app"), "the chat")).height, at).toBeCloseTo(782, 0);
        // 1360 wide at most, 40px in from each side of the page (its scrollbar not counted).
        const room = await page.evaluate(() => document.documentElement.clientWidth);
        expect.soft((await boxOf(app.locator(".mf-community-app"), "the chat")).width, at).toBeCloseTo(Math.min(1360, room - 80), 0);
      }

      // CM2: "Channels" in sentence case; a megaphone for #announcements, a # for each chat,
      // the current one tinted with the accent at 14%.
      const channels = page.getByRole("navigation", { name: "Channels" });
      const label = channels.getByText("Channels", { exact: true });
      expect.soft(await styleOf(label, ["font-size", "font-weight", "text-transform", "color"]), at).toEqual({
        "font-size": "13px",
        "font-weight": "600",
        "text-transform": "none",
        color: tokens.muted,
      });
      const announcements = channels.getByRole("link", { name: "announcements" });
      const general = channels.getByRole("link", { name: "general" });
      await expect.soft(announcements.locator("svg[data-icon='megaphone']")).toHaveCount(1);
      await expect.soft(general.locator("svg[data-icon='hash']")).toHaveCount(1);
      expect.soft(await styleOf(announcements, ["background-color", "color", "font-size", "font-weight", "padding-left", "border-top-left-radius"]), at).toEqual({
        "background-color": await tint(page, "accent", 14),
        color: tokens.strong,
        "font-size": "16px",
        "font-weight": "500",
        "padding-left": "10px",
        "border-top-left-radius": "10px",
      });
      expect.soft(await styleOf(general, ["color"]), at).toEqual({ color: tokens.text });
      expect.soft((await boxOf(general, "#general")).height, at).toBeCloseTo(44, 0);
      // CM8: a channel's name on the font's normal line, not the page's 1.55.
      expect.soft(await styleOf(general.getByText("general", { exact: true }), ["line-height"]), at).toEqual({ "line-height": "normal" });
      // CM7: the channels column 250 inside 14px each side and its 1px line: 279.
      if (size.width === 1440) expect.soft((await boxOf(channels, "the channels")).width, at).toBeCloseTo(279, 0);

      // CM3: the people, at 1440 (the board hides them under 1100px).
      const people = page.getByRole("complementary", { name: "People" });
      if (size.width === 1440) {
        for (const word of ["Artists", "Fans", "Online"]) {
          expect.soft(await styleOf(people.getByText(word, { exact: true }), ["font-size", "font-weight", "text-transform", "color"]), `${word}, ${at}`).toEqual({
            "font-size": "13px",
            "font-weight": "600",
            "text-transform": "none",
            color: tokens.muted,
          });
        }
        const artists = people.getByRole("list", { name: "Artists" }).getByRole("listitem");
        await expect(artists).toHaveCount(ARTISTS.length);
        const first = artists.nth(0).locator(".mf-community-initials");
        await expect.soft(first).toHaveText("JT");
        expect.soft(await styleOf(first, ["width", "height", "font-family", "font-weight", "font-size", "background-color", "color"]), at).toEqual({
          width: "34px",
          height: "34px",
          "font-family": display,
          "font-weight": "800",
          "font-size": "14px",
          "background-color": tokens.accent,
          color: tokens.onAccent,
        });
        expect.soft(await styleOf(artists.nth(1).locator(".mf-community-initials"), ["background-color"]), at).toEqual({ "background-color": tokens.accent2 });
        // Every one of them strong enough to read, in either colour.
        for (const k of [0, 1]) expect.soft(await ratioOf(artists.nth(k).locator(".mf-community-initials")), `an Artist's initials, ${at}`).toBeGreaterThanOrEqual(4.5);
        expect.soft(await styleOf(artists.nth(0).getByText("J Tone", { exact: true }), ["color", "font-weight", "font-size"]), at).toEqual({ color: tokens.strong, "font-weight": "500", "font-size": "17px" });
        expect.soft(await styleOf(people.getByText("120 members"), ["color"]), at).toEqual({ color: tokens.text });
        expect.soft(await styleOf(people.getByText("3 online now"), ["color"]), at).toEqual({ color: tokens.text });
        // CM7: 230 inside 18px each side and its 1px line.
        expect.soft((await boxOf(people, "the people")).width, at).toBeCloseTo(267, 0);
      } else {
        await expect.soft(people).toBeHidden();
      }

      // CM4: the line under #announcements.
      const foot = page.getByText("Only the collective posts here. New releases, posts and drops appear by themselves.");
      await expect.soft(foot).toBeVisible();
      expect.soft(await styleOf(foot, ["color"]), at).toEqual({ color: tokens.muted });

      // An announcement: the site's mark, the accent's circle and its initials; "Automatic" its badge.
      const release = messageWith(page, "Catalyst");
      const mark = release.locator(".mf-community-mark");
      expect.soft(await styleOf(mark, ["width", "height", "background-color", "color", "font-family", "font-weight", "font-size"]), at).toEqual({
        width: "40px",
        height: "40px",
        "background-color": tokens.accent,
        color: tokens.onAccent,
        "font-family": display,
        "font-weight": "800",
        "font-size": "17px",
      });
      expect.soft(await ratioOf(mark), `the site's initials, ${at}`).toBeGreaterThanOrEqual(4.5);
      const automatic = release.locator(".mf-community-badge");
      expect.soft(await styleOf(automatic, ["font-size", "font-weight", "padding-top", "padding-left", "color", "background-color"]), at).toEqual({
        "font-size": "13px",
        "font-weight": "600",
        "padding-top": "6px",
        "padding-left": "12px",
        color: tokens.strong,
        "background-color": await tint(page, "text-strong", 7),
      });
      expect.soft(await styleOf(automatic.locator(".mf-community-badge-dot"), ["background-color"]), at).toEqual({ "background-color": tokens.accent2 });
      // CM7: each card 520 inside 14px each side and its 1px line: 550.
      if (size.width === 1440) expect.soft((await boxOf(release.locator(".mf-community-card"), "the card")).width, at).toBeCloseTo(550, 0);
      // CM9: 26px between #announcements' messages.
      expect.soft(await styleOf(page.getByRole("list", { name: "Messages in #announcements" }), ["row-gap"]), at).toEqual({ "row-gap": "26px" });

      // CM5: a chat's foot for a visitor: Join free alone.
      // CM16: the reactions answer after the messages, growing the feed; it stays at its end.
      const late = (url: URL) => url.pathname === "/api/reactions";
      await page.route(late, async (route) => {
        await new Promise((done) => setTimeout(done, 600));
        await route.fallback();
      });
      await page.goto("/community/general");
      await theme(page, name, canvas);
      await expect(page.getByRole("list", { name: "Messages in #general" }).getByRole("button", { name: /^Fire, / }).first()).toBeVisible();
      const chatFeed = page.locator(".mf-community-feed");
      await expect
        .poll(() => chatFeed.evaluate((node) => node.scrollHeight - node.scrollTop - node.clientHeight), { message: `the feed at its end, ${at}`, timeout: 3000 })
        .toBeLessThan(2);
      await page.unroute(late);
      // CM9: a chat keeps 22px between its messages.
      expect.soft(await styleOf(page.getByRole("list", { name: "Messages in #general" }), ["row-gap"]), at).toEqual({ "row-gap": "22px" });
      const chatFoot = page.locator(".mf-community-foot");
      const words = chatFoot.getByText("Join free to chat in #general.");
      await expect(words).toBeVisible();
      expect.soft(await styleOf(words, ["color"]), at).toEqual({ color: tokens.text });
      await expect.soft(chatFoot.getByRole("link")).toHaveCount(1);
      await expect.soft(chatFoot.getByRole("link", { name: "Join free" })).toBeVisible();
      expect.soft(await styleOf(chatFoot, ["padding-top", "padding-left", "border-top-width"]), at).toEqual({ "padding-top": "16px", "padding-left": "24px", "border-top-width": "1px" });

      // A channel's line is its topic.
      await expect.soft(page.locator('meta[name="description"]')).toHaveAttribute("content", "[Channel topic]");

      // A member's message: the dashed ring and the person in it, the badge's dot, the time 14px.
      const fan = messageWith(page, "Replying to");
      const ring = fan.locator(".mf-community-mark");
      expect.soft(await styleOf(ring, ["width", "height", "border-top-style", "border-top-color", "background-color", "color"]), at).toEqual({
        width: "40px",
        height: "40px",
        "border-top-style": "dashed",
        "border-top-color": tokens.line2,
        "background-color": tokens.canvas,
        color: tokens.muted,
      });
      await expect.soft(ring.locator("svg")).toHaveCount(1);
      // CM7: 40 inside its 1px dashed line: 42.
      expect.soft((await boxOf(ring, "the mark")).width, at).toBeCloseTo(42, 0);
      // CM10: the message's chip 32px high: 4px 10px, a 1px line, 6px gap, 14px words at 400
      // on a 21.7px line, a 14px flame.
      const chip = fan.getByRole("button", { name: /^Fire, / });
      expect.soft((await boxOf(chip, "the chip")).height, at).toBeCloseTo(32, 0);
      expect.soft(await styleOf(chip, ["padding-top", "padding-left", "border-top-width", "column-gap", "font-size", "font-weight"]), at).toEqual({
        "padding-top": "4px",
        "padding-left": "10px",
        "border-top-width": "1px",
        "column-gap": "6px",
        "font-size": "14px",
        "font-weight": "400",
      });
      expect.soft(await px(chip, "line-height"), at).toBeCloseTo(21.7, 1);
      expect.soft((await boxOf(chip.locator("svg"), "the flame")).width, at).toBeCloseTo(14, 0);
      expect.soft(await styleOf(fan.locator(".mf-community-badge-dot"), ["background-color"]), at).toEqual({ "background-color": tokens.muted });
      expect.soft(await styleOf(messageWith(page, "J Tone").first().locator(".mf-community-badge-dot"), ["background-color"]), at).toEqual({ "background-color": tokens.accent });
      expect.soft(await styleOf(fan.locator("time"), ["font-size", "color"]), at).toEqual({ "font-size": "14px", color: tokens.muted });
      // The reply's line, the mention in the second accent.
      const replying = fan.getByText("Replying to [Member name]");
      expect.soft(await styleOf(replying, ["font-size", "color", "padding-left", "border-left-width", "border-left-color"]), at).toEqual({
        "font-size": "15px",
        color: tokens.muted,
        "padding-left": "12px",
        "border-left-width": "2px",
        "border-left-color": tokens.line2,
      });
      expect.soft(await styleOf(fan.getByText("@J Tone"), ["color", "font-weight"]), at).toEqual({ color: tokens.accent2, "font-weight": "600" });
      expect.soft(await styleOf(fan.locator(".mf-community-words"), ["color", "font-size"]), at).toEqual({ color: tokens.text, "font-size": "17px" });
      // The thread's link in the second accent, "· last" after it quieter; no Reply for a visitor.
      const root = messageWith(page, "J Tone").first();
      const threadLink = root.getByRole("button", { name: /^2 replies/ });
      expect.soft(await styleOf(threadLink, ["color", "font-size", "font-weight", "min-height", "padding-left"]), at).toEqual({
        color: tokens.accent2,
        "font-size": "14px",
        "font-weight": "600",
        "min-height": "32px",
        "padding-left": "10px",
      });
      expect.soft(await styleOf(threadLink.locator(".mf-community-last"), ["color", "font-weight"]), at).toEqual({ color: tokens.muted, "font-weight": "400" });
      // CM11: on the font's normal line.
      expect.soft(await styleOf(threadLink, ["line-height"]), at).toEqual({ "line-height": "normal" });
      await expect.soft(root.getByRole("button", { name: "Reply", exact: true })).toHaveCount(0);

      // CW2: a visitor's thread, "Join free to reply in the thread." at its foot; 380px beside the
      // messages at 1440, in their place on a phone.
      await threadLink.click();
      const thread = page.getByRole("complementary", { name: "Thread" });
      await expect(thread.getByText("Join free to reply in the thread.")).toBeVisible();
      expect.soft(await styleOf(thread.getByText("Join free to reply in the thread."), ["color"]), at).toEqual({ color: tokens.text });
      const threadHeading = thread.getByRole("heading", { name: "Thread" });
      expect.soft(await styleOf(threadHeading, ["font-size", "font-weight"]), at).toEqual({ "font-size": "18px", "font-weight": "700" });
      expect.soft(await styleOf(thread.getByText("#general", { exact: true }), ["font-size", "color"]), at).toEqual({ "font-size": "15px", color: tokens.muted });
      const close = thread.getByRole("button", { name: "Close the thread" });
      expect.soft(await styleOf(close, ["width", "height", "border-top-left-radius", "border-top-color"]), at).toEqual({ width: "40px", height: "40px", "border-top-left-radius": "50%", "border-top-color": tokens.line2 });
      // CM7: a deleted message's ring is the board's border-box one, 40 drawn.
      expect.soft((await boxOf(thread.locator(".mf-community-mark--gone"), "the deleted ring")).width, at).toBeCloseTo(40, 0);
      const rule = thread.getByText("2 replies", { exact: true });
      expect.soft(await styleOf(rule, ["font-size", "font-weight", "color"]), at).toEqual({ "font-size": "13px", "font-weight": "600", color: tokens.muted });
      if (size.width === 1440) {
        // CM7: 380 inside its 1px line: 381.
        expect.soft((await boxOf(thread, "the thread")).width, at).toBeCloseTo(381, 0);
        await expect.soft(page.getByRole("list", { name: "Messages in #general" })).toBeVisible();
      } else {
        await expect.soft(page.getByRole("list", { name: "Messages in #general" })).toBeHidden();
      }
      await close.click();
      await expect(thread).toHaveCount(0);

      // CW4: a channel a visitor can't read: the ring and its lock, the words, Sign in and Join free.
      scene = { member: false, locked: "signed-out" };
      await page.goto(`/community/${LOCKED}`);
      await theme(page, name, canvas);
      const locked = page.getByText(`Sign in to read #${LOCKED}.`);
      await expect(locked).toBeVisible();
      expect.soft(await styleOf(locked, ["font-size", "color"]), at).toEqual({ "font-size": "19px", color: tokens.text });
      const lockBox = page.locator(".mf-community-locked");
      expect.soft(await styleOf(lockBox.locator(".mf-community-lock"), ["width", "height", "border-top-color", "color"]), at).toEqual({ width: "64px", height: "64px", "border-top-color": tokens.line2, color: tokens.muted });
      const lockedSignIn = lockBox.getByRole("link", { name: "Sign in" });
      const lockedJoin = lockBox.getByRole("link", { name: "Join free" });
      expect.soft(await styleOf(lockedSignIn, ["background-color"]), at).toEqual({ "background-color": tokens.accent });
      expect.soft(await styleOf(lockedJoin, ["background-color"]), at).toEqual({ "background-color": await computed(page, "background-color", "transparent") });
      // CM7: the lock's ring 64 inside its 1px line: 66. CM12: its buttons on the page's 1.55 line.
      expect.soft((await boxOf(lockBox.locator(".mf-community-lock"), "the lock")).width, at).toBeCloseTo(66, 0);
      for (const [label, button] of [
        ["Sign in", lockedSignIn],
        ["Join free", lockedJoin],
      ] as const) {
        expect.soft(await px(button, "line-height"), `${label}, ${at}`).toBeCloseTo(24.8, 1);
      }
      await expect.soft(channels.getByRole("link", { name: LOCKED }).locator("svg[data-icon='lock']")).toHaveCount(1);
      scene = { member: false };
    }
  });

  test(`a member's Community page sits as the board draws its signed-in states (${name})`, async ({ page }) => {
    let scene: Scene = { member: true };
    const live = await standIns(page, () => scene);
    await signInMember(page, "community-boards-member");

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/community/general");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const narrow = size.width < 560;
      const tokens = await colours(page);
      const display = await computed(page, "font-family", "var(--mf-font-display)");
      await expect(page.getByRole("list", { name: "Messages in #general" })).toBeVisible();

      // The composer: one row of words 17px at a 14px radius, Send 52px with its icon.
      const form = page.getByRole("form", { name: "Write a message" });
      const box = form.getByRole("textbox", { name: "Message #general" });
      expect.soft(await styleOf(box, ["font-size", "padding-top", "padding-left", "border-top-left-radius", "border-top-color", "background-color"]), at).toEqual({
        "font-size": "17px",
        "padding-top": "12px",
        "padding-left": "18px",
        "border-top-left-radius": "14px",
        "border-top-color": tokens.control,
        "background-color": await computed(page, "background-color", "var(--mf-color-field)"),
      });
      expect.soft((await boxOf(box, "the words")).height, at).toBeCloseTo((await lineOf(box)) + 26, 0);
      const send = form.getByRole("button", { name: "Send" });
      expect.soft((await boxOf(send, "Send")).height, at).toBeCloseTo(52, 0);
      expect.soft(await styleOf(send, ["background-color", "color", "font-size", "font-weight"]), at).toEqual({
        "background-color": tokens.accent,
        color: tokens.onAccent,
        "font-size": "16px",
        "font-weight": "600",
      });
      await expect.soft(send.locator("svg")).toHaveCount(1);
      if (narrow) expect.soft((await boxOf(send, "Send")).width, at).toBeCloseTo(52, 0);
      // CM11: on the font's normal line.
      expect.soft(await styleOf(send, ["line-height"]), at).toEqual({ "line-height": "normal" });

      // A message's actions: 32px, 0 10px, 14px at 600, muted; their icons only on a phone.
      const other = messageWith(page, "Replying to");
      for (const label of ["Reply", "Reply in thread", "Report"]) {
        const button = act(other, label === "Report" ? /^Report/ : label);
        expect.soft((await boxOf(button, label)).height, `${label}, ${at}`).toBeCloseTo(32, 0);
        expect.soft(await styleOf(button, ["font-size", "font-weight", "color", "border-top-width"]), `${label}, ${at}`).toEqual({
          "font-size": "14px",
          "font-weight": "600",
          color: tokens.muted,
          "border-top-width": "0px",
        });
        await expect.soft(button.locator("svg")).toHaveCount(1);
        if (narrow) expect.soft((await boxOf(button, label)).width, `${label}, ${at}`).toBeCloseTo(32, 0);
        // CM11: on the font's normal line.
        expect.soft(await styleOf(button, ["line-height"]), `${label}, ${at}`).toEqual({ "line-height": "normal" });
      }
      // The reader's own: Edit and Delete, no Report; "(edited)" 14px.
      const mine = messageWith(page, "Mine");
      await expect.soft(act(mine, "Edit")).toBeVisible();
      await expect.soft(act(mine, "Delete")).toBeVisible();
      for (const label of ["Edit", "Delete"]) {
        expect.soft(await styleOf(act(mine, label), ["line-height"]), `${label}, ${at}`).toEqual({ "line-height": "normal" });
      }
      await expect.soft(mine.getByRole("button", { name: /^Report/ })).toHaveCount(0);
      expect.soft(await styleOf(mine.getByText("(edited)"), ["font-size", "color"]), at).toEqual({ "font-size": "14px", color: tokens.muted });
      // Held: the lock's line, then Edit and Delete only.
      const held = messageWith(page, "Held");
      const heldLine = held.getByText("Waiting for a moderator. Only you can see this.");
      expect.soft(await styleOf(heldLine, ["font-size", "color", "font-style"]), at).toEqual({ "font-size": "14px", color: tokens.muted, "font-style": "normal" });
      await expect.soft(heldLine.locator("svg")).toHaveCount(1);
      await expect.soft(held.getByRole("button")).toHaveCount(2);

      // Who's online, signed in: the success colour's dot, the name in the strongest.
      if (size.width === 1440) {
        const online = page.getByRole("list", { name: "Online" }).getByRole("listitem").first();
        expect.soft(await styleOf(online.locator(".mf-community-online-dot"), ["width", "background-color"]), at).toEqual({ width: "8px", "background-color": tokens.success });
        expect.soft(await styleOf(online.getByText("J Tone"), ["color"]), at).toEqual({ color: tokens.strong });
      }

      // Replying: the line over the words, 15px, Cancel beside it.
      await act(other, "Reply").click();
      const replyLine = form.getByText("Replying to [Member name]");
      await expect(replyLine).toBeVisible();
      expect.soft(await styleOf(replyLine, ["font-size", "color"]), at).toEqual({ "font-size": "15px", color: tokens.text });
      await form.getByRole("button", { name: "Stop replying" }).click();
      await expect(replyLine).toHaveCount(0);

      // The picker: over the words, 340px at most, 6px in, the chosen one tinted.
      await box.fill("[Message] @J");
      const picker = form.getByRole("listbox", { name: "People to mention" });
      await expect(picker).toBeVisible();
      expect.soft(await styleOf(picker, ["padding-top", "border-top-left-radius", "border-top-color", "background-color"]), at).toEqual({
        "padding-top": "6px",
        "border-top-left-radius": "16px",
        "border-top-color": tokens.line2,
        "background-color": tokens.raised,
      });
      const placed = await boxesOf(page, { picker, box });
      expect.soft(placed.picker.width, at).toBeLessThanOrEqual(340.5);
      expect.soft(placed.picker.y + placed.picker.height, at).toBeLessThan(placed.box.y);
      const chosen = picker.getByRole("option", { selected: true });
      expect.soft((await boxOf(chosen, "the chosen")).height, at).toBeCloseTo(44, 0);
      expect.soft(await styleOf(chosen, ["background-color", "border-top-left-radius", "padding-left"]), at).toEqual({
        "background-color": await tint(page, "accent", 14),
        "border-top-left-radius": "10px",
        "padding-left": "12px",
      });
      await box.press("Escape");

      // Near the limit, then CW1: too long, in the danger colour.
      await box.fill("x".repeat(1850));
      const left = form.getByText("150 characters left");
      await expect(left).toBeVisible();
      expect.soft(await styleOf(left, ["font-size", "color"]), at).toEqual({ "font-size": "14px", color: tokens.muted });
      await box.fill("x".repeat(2010));
      const over = form.getByText("10 characters too long: a message is at most 2,000.");
      await expect(over).toBeVisible();
      expect.soft(await styleOf(over, ["color"]), at).toEqual({ color: tokens.danger });

      // Didn't send: the alert 15px in the danger colour.
      scene = { member: true, sendFails: true };
      await box.fill("Hello");
      await send.click();
      const failed = form.getByRole("alert");
      await expect(failed).toHaveText("Your message didn't send. Try again in a moment.");
      expect.soft(await styleOf(failed, ["font-size", "color"]), at).toEqual({ "font-size": "15px", color: tokens.danger });
      scene = { member: true };
      await box.fill("");

      // Typing: in the feed's foot, over its padding, so nothing moves.
      const feed = page.locator(".mf-community-feed");
      const before = await boxOf(feed, "the feed");
      const socket = live.socket();
      expect(socket, "the live socket").not.toBeNull();
      socket?.send(JSON.stringify({ type: "typing", channel: "general", id: ID(301), name: "[Member name]", thread: null }));
      const typing = page.getByText("[Member name] is typing…");
      await expect(typing).toBeVisible();
      expect.soft(await styleOf(typing, ["position", "font-size", "font-style", "color", "background-color"]), at).toEqual({
        position: "absolute",
        "font-size": "14px",
        "font-style": "normal",
        color: tokens.muted,
        "background-color": tokens.surface,
      });
      expect.soft((await boxOf(feed, "the feed")).height, at).toBeCloseTo(before.height, 0);

      // Editing: three rows 17px, padded 12 16, Save and Cancel 40px.
      await act(mine, "Edit").click();
      const edit = page.getByRole("textbox", { name: "Edit your message" });
      expect.soft(await styleOf(edit, ["font-size", "padding-top", "padding-left", "border-top-left-radius", "border-top-color"]), at).toEqual({
        "font-size": "17px",
        "padding-top": "12px",
        "padding-left": "16px",
        "border-top-left-radius": "14px",
        "border-top-color": tokens.control,
      });
      for (const [label, side] of [
        ["Save", "20px"],
        ["Cancel", "18px"],
      ] as const) {
        const button = messageWith(page, "(edited)").getByRole("button", { name: label, exact: true });
        expect.soft((await boxOf(button, label)).height, `${label}, ${at}`).toBeCloseTo(40, 0);
        expect.soft(await styleOf(button, ["padding-left", "font-size", "font-weight"]), `${label}, ${at}`).toEqual({ "padding-left": side, "font-size": "15px", "font-weight": "600" });
      }
      // CM30 (VM Website's measure of 0.2.0): editing's Cancel on Save's 1.5 line, as both boards draw it.
      expect.soft(await styleOf(messageWith(page, "(edited)").getByRole("button", { name: "Cancel", exact: true }), ["line-height"]), at).toEqual({ "line-height": "22.5px" });
      await messageWith(page, "(edited)").getByRole("button", { name: "Cancel", exact: true }).click();

      // Delete: the dialog in the page's look, 512px, 28px in, its title the display face.
      await act(mine, "Delete").click();
      const dialog = page.getByRole("dialog", { name: "Delete this message?" });
      await expect(dialog).toBeVisible();
      expect.soft(await styleOf(dialog, ["background-color", "border-top-left-radius", "padding-top", "row-gap"]), at).toEqual({
        "background-color": tokens.surface,
        "border-top-left-radius": "24px",
        "padding-top": "28px",
        "row-gap": "22px",
      });
      if (size.width >= 512 + 32) expect.soft((await boxOf(dialog, "the dialog")).width, at).toBeCloseTo(512, 0);
      else expect.soft((await boxOf(dialog, "the dialog")).x, at).toBeCloseTo(16, 0);
      // CM21: the straight apostrophe, as community's other lines.
      await expect.soft(dialog.getByText("It goes for everyone, and this can't be undone.", { exact: true })).toBeVisible();
      const title = dialog.getByRole("heading", { name: "Delete this message?" });
      expect.soft(await styleOf(title, ["font-family", "font-weight", "font-size"]), at).toEqual({ "font-family": display, "font-weight": "800", "font-size": "28px" });
      for (const [label, side] of [
        ["Delete", "26px"],
        ["Cancel", "22px"],
      ] as const) {
        const button = dialog.getByRole("button", { name: label, exact: true });
        expect.soft((await boxOf(button, label)).height, `${label}, ${at}`).toBeCloseTo(50, 0);
        expect.soft(await styleOf(button, ["padding-left", "font-size"]), `${label}, ${at}`).toEqual({ "padding-left": side, "font-size": "16px" });
      }
      await dialog.getByRole("button", { name: "Cancel" }).click();

      // Report: the same panel, its reasons in two columns (one on a phone).
      await act(other, /^Report/).click();
      const report = page.getByRole("dialog", { name: "Report this message" });
      await expect(report).toBeVisible();
      expect.soft(await styleOf(report, ["border-top-left-radius", "padding-top"]), at).toEqual({ "border-top-left-radius": "24px", "padding-top": "28px" });
      const { spam, harassment } = await boxesOf(page, {
        spam: report.getByText("Spam", { exact: true }),
        harassment: report.getByText("Harassment", { exact: true }),
      });
      if (size.width > 700) expect.soft(harassment.y, at).toBeCloseTo(spam.y, 0);
      else expect.soft(harassment.y, at).toBeGreaterThan(spam.y + spam.height - 1);
      // CM19: the note's box 14px 18px inside, its words off the box's top line.
      expect.soft(await styleOf(report.getByRole("textbox"), ["padding-top", "padding-left"]), at).toEqual({ "padding-top": "14px", "padding-left": "18px" });
      await report.getByRole("button", { name: "Cancel" }).click();

      // The thread, signed in: 381px at 1440, the messages' place on a phone; its composer.
      await messageWith(page, "J Tone").first().getByRole("button", { name: /^2 replies/ }).click();
      const thread = page.getByRole("complementary", { name: "Thread" });
      await expect(thread.getByRole("form", { name: "Write in the thread" })).toBeVisible();
      await expect.soft(thread.getByRole("textbox", { name: "Message the thread" })).toBeVisible();
      // CM7: 380 inside its 1px line.
      if (size.width === 1440) expect.soft((await boxOf(thread, "the thread")).width, at).toBeCloseTo(381, 0);
      else await expect.soft(page.getByRole("list", { name: "Messages in #general" })).toBeHidden();
      await thread.getByRole("button", { name: "Close the thread" }).click();

      // Slow mode: its line under the words; waiting, Send quiet.
      scene = { member: true, channels: (each) => (each.slug === "general" ? { ...each, slow_seconds: 120, wait_seconds: 90 } : each) };
      await page.reload();
      await theme(page, name, canvas);
      const slow = page.getByText(/^Slow mode: you can post again in /);
      await expect(slow).toBeVisible();
      expect.soft(await styleOf(slow, ["font-size", "color"]), at).toEqual({ "font-size": "14px", color: tokens.muted });
      const quiet = page.getByRole("form", { name: "Write a message" }).getByRole("button", { name: "Send" });
      await expect.soft(quiet).toHaveAttribute("aria-disabled", "true");
      expect.soft(await styleOf(quiet, ["background-color", "color"]), at).toEqual({ "background-color": await computed(page, "background-color", "var(--mf-color-border-strong)"), color: tokens.muted });
      scene = { member: true };
    }
  });

  test(`the unread counts and the "New" line sit as canvas 174 draws them (${name})`, async ({ page }) => {
    const counted: Record<string, number> = { announcements: 3, "new-music": 12, "rap-battles": 100 };
    let scene: Scene = { member: true };
    const live = await standIns(page, () => scene);
    await signInMember(page, "community-boards-unread");
    // Chrome puts a space between a flex row's parts, so before the comma too.
    const row = (accessible: string) => page.getByRole("navigation", { name: "Channels" }).getByRole("link", { name: new RegExp(`^${accessible.replace(",", " ?,")}$`) });

    for (const size of WIDTHS) {
      const at = `${String(size.width)}px`;
      await page.setViewportSize(size);

      // "Unread channels": three counted, the open one and a read one without.
      scene = { member: true, channels: (each) => ({ ...each, unread: counted[each.slug] ?? 0 }) };
      await page.goto("/community/general");
      await theme(page, name, canvas);
      const tokens = await colours(page);
      await expect(page.getByRole("list", { name: "Messages in #general" })).toBeVisible();
      for (const [slug, shown, words] of [
        ["announcements", "3", "announcements, 3 unread"],
        ["new-music", "12", "new-music, 12 unread"],
        ["rap-battles", "99+", "rap-battles, more than 99 unread"],
      ] as const) {
        const link = row(words);
        const count = link.getByText(shown, { exact: true });
        const named = link.getByText(slug, { exact: true });
        const boxes = await boxesOf(page, { link, count, named });
        expect.soft(boxes.link.height, `${slug}, ${at}`).toBeCloseTo(44, 0);
        expect.soft(boxes.count.height, `${slug}, ${at}`).toBeCloseTo(22, 1);
        // 22px at least; its number between 7px each side.
        const number = await count.evaluate((node) => {
          const range = document.createRange();
          range.selectNodeContents(node);
          return range.getBoundingClientRect().width;
        });
        expect.soft(boxes.count.width, `${slug}, ${at}`).toBeCloseTo(Math.max(22, number + 14), 0);
        // The row's end, 10px in; on a phone, 10px after the name.
        if (size.width > 760) expect.soft(boxes.link.x + boxes.link.width - boxes.count.x - boxes.count.width, `${slug}, ${at}`).toBeCloseTo(10, 0);
        else expect.soft(boxes.count.x - boxes.named.x - boxes.named.width, `${slug}, ${at}`).toBeCloseTo(10, 0);
        expect.soft(await styleOf(count, ["background-color", "color", "font-size", "font-weight", "line-height", "font-variant-numeric"]), `${slug}, ${at}`).toEqual({
          "background-color": tokens.accent,
          color: tokens.onAccent,
          "font-size": "13px",
          "font-weight": "600",
          "line-height": "13px",
          "font-variant-numeric": "tabular-nums",
        });
        expect.soft(await styleOf(link, ["font-size", "font-weight", "color"]), `${slug}, ${at}`).toEqual({ "font-size": "16px", "font-weight": "600", color: tokens.strong });
      }
      // Read, or open: as ever.
      expect.soft(await styleOf(row("art"), ["font-weight", "color"]), at).toEqual({ "font-weight": "500", color: tokens.text });
      await expect.soft(row("general")).toHaveAttribute("aria-current", "page");
      // Hover is today's: the row's 5% behind it, its name as strong as it was.
      await expectHovered(row("announcements, 3 unread"), { color: tokens.strong, "background-color": await tint(page, "text-strong", 5) }, `hovered, ${at}`);
      const list = page.getByRole("navigation", { name: "Channels" });
      expect.soft(await list.evaluate((node) => node.scrollWidth - node.clientWidth), at).toBeLessThanOrEqual(0);
      expect.soft(await contrastOf(page, ".mf-community-channels"), at).toEqual([]);

      // "Unread here": the open channel counts while the reader is in another tab, and stops when they're back.
      const tab = (state: string) =>
        page.evaluate((now) => {
          Object.defineProperty(document, "visibilityState", { configurable: true, get: () => now });
          document.dispatchEvent(new Event("visibilitychange"));
        }, state);
      await tab("hidden");
      live.socket()?.send(JSON.stringify({ type: "channel.count", channel: "general", unread: 3 }));
      const here = row("general, 3 unread");
      await expect(here).toBeVisible();
      expect.soft(await styleOf(here, ["font-weight", "color", "background-color"]), at).toEqual({ "font-weight": "600", color: tokens.strong, "background-color": await tint(page, "accent", 14) });
      await page.getByRole("list", { name: "Messages in #general" }).getByRole("listitem").last().scrollIntoViewIfNeeded();
      await tab("visible");
      await expect.soft(row("general")).toBeVisible();

      // "New messages": the line between two messages; "New announcements": between two cards.
      for (const [slug, gap] of [
        ["general", 22],
        ["announcements", 26],
      ] as const) {
        scene = { member: true, newFrom: 1 };
        await page.goto(`/community/${slug}`);
        await theme(page, name, canvas);
        const items = page.getByRole("list", { name: `Messages in #${slug}` }).getByRole("listitem");
        const line = items.filter({ hasText: /^New$/ });
        await expect(line).toHaveCount(1);
        const boxes = await boxesOf(page, { line, before: items.nth(0), after: items.nth(2), rule: line.locator("span") });
        expect.soft(boxes.line.height, `${slug}, ${at}`).toBeCloseTo(await lineOf(line), 0);
        expect.soft(boxes.line.y - boxes.before.y - boxes.before.height, `${slug}, ${at}`).toBeCloseTo(gap, 0);
        expect.soft(boxes.after.y - boxes.line.y - boxes.line.height, `${slug}, ${at}`).toBeCloseTo(gap, 0);
        expect.soft(boxes.rule.height, `${slug}, ${at}`).toBeCloseTo(1, 1);
        expect.soft(boxes.rule.x + boxes.rule.width, `${slug}, ${at}`).toBeCloseTo(boxes.line.x + boxes.line.width, 0);
        expect.soft(await styleOf(line, ["font-size", "font-weight", "color", "column-gap"]), `${slug}, ${at}`).toEqual({ "font-size": "13px", "font-weight": "600", color: tokens.accent, "column-gap": "12px" });
        expect.soft(await styleOf(line.locator("span"), ["background-color"]), `${slug}, ${at}`).toEqual({ "background-color": tokens.accent });
        expect.soft(await contrastOf(page, ".mf-community-new"), `${slug}, ${at}`).toEqual([]);
      }

      // "New at the top": over the feed's first message.
      scene = { member: true, newFrom: 0 };
      await page.goto("/community/general");
      await theme(page, name, canvas);
      await expect.soft(page.getByRole("list", { name: "Messages in #general" }).getByRole("listitem").first()).toHaveText("New");
    }
  });

  test(`the pinned messages sit as canvas 176 draws them (${name})`, async ({ page }) => {
    let scene: Scene = { member: true };
    await standIns(page, () => scene);
    await signInMember(page, "community-boards-pins");
    const feed = (slug = "general") => page.getByRole("list", { name: `Messages in #${slug}` }).getByRole("listitem");
    const head = page.locator(".mf-community-channel-head");
    const opens = page.getByRole("button", { name: /^Pinned( ?, \d+ messages?)?$/ });
    const panel = page.getByRole("region", { name: "Pinned messages" });
    const open = async (slug = "general") => {
      await page.goto(`/community/${slug}`);
      await theme(page, name, canvas);
      await expect(feed(slug).first()).toBeVisible();
    };

    for (const size of WIDTHS) {
      const at = `${String(size.width)}px`;
      const phone = size.width <= 560;
      await page.setViewportSize(size);

      // Nothing pinned: no button, and how high the head is.
      scene = { member: true };
      await open();
      await expect(opens).toHaveCount(0);
      const bare = (await boxOf(head, "the head")).height;

      // "Pinned, can pin": the button at the head's right, which keeps its height; "Pinned" beside
      // the time; Pin and Unpin after Reply in thread and before Report.
      scene = { member: true, pins: [2, 0, 1], canPin: true };
      await open();
      const tokens = await colours(page);
      const ground = await tint(page, "text-strong", 7);
      await expect(opens).toHaveAccessibleName(/^Pinned ?, 3 messages$/);
      const count = opens.getByText("3", { exact: true });
      const words = page.locator(".mf-community-channel-words");
      const drawn = await boxesOf(page, { head, opens, count, words, icon: opens.locator("svg") });
      // As high as its words make it, 18 above and below and the line: the button adds nothing. In a
      // wider font than Geist (CI's), the topic takes a second line beside it on a phone.
      expect.soft(drawn.head.height, at).toBeCloseTo(drawn.words.height + 37, 0);
      if (!phone) expect.soft(drawn.head.height, at).toBeCloseTo(bare, 0);
      expect.soft(drawn.opens.height, at).toBeCloseTo(40, 0);
      expect.soft(drawn.head.x + drawn.head.width - drawn.opens.x - drawn.opens.width, at).toBeCloseTo(await px(head, "padding-right"), 0);
      expect.soft(drawn.icon.width, at).toBeCloseTo(16, 0);
      expect.soft(drawn.count.height, at).toBeCloseTo(22, 1);
      expect.soft(drawn.count.width, at).toBeGreaterThanOrEqual(22);
      expect.soft(drawn.opens.x + drawn.opens.width - drawn.count.x - drawn.count.width, at).toBeCloseTo(13, 0); // 16 and 1, less 4
      expect.soft(await styleOf(opens, ["border-top-width", "border-top-color", "border-top-left-radius", "background-color", "color", "font-size", "font-weight", "line-height", "column-gap", "padding-left"]), at).toEqual({
        "border-top-width": "1px",
        "border-top-color": tokens.line2,
        "border-top-left-radius": "999px",
        "background-color": await computed(page, "background-color", "transparent"),
        color: tokens.strong,
        "font-size": "15px",
        "font-weight": "600",
        "line-height": "22.5px",
        "column-gap": "8px",
        "padding-left": "16px",
      });
      expect.soft(await styleOf(count, ["background-color", "font-size", "font-weight", "line-height", "font-variant-numeric"]), at).toEqual({
        "background-color": ground,
        "font-size": "13px",
        "font-weight": "600",
        "line-height": "13px",
        "font-variant-numeric": "tabular-nums",
      });
      // Its word is for screen readers only at 560 px and under.
      const word = (await boxOf(opens.getByText("Pinned", { exact: true }), "the button's word")).width;
      if (phone) expect.soft(word, at).toBeLessThanOrEqual(1);
      else expect.soft(word, at).toBeGreaterThan(30);
      await expectHovered(opens, { "border-top-color": tokens.accent, color: tokens.accent }, `hovered, ${at}`);
      expect.soft(await contrastOf(page, ".mf-community-channel-head"), `hovered, ${at}`).toEqual([]);

      const first = feed().first();
      const mark = first.locator(".mf-community-pinned");
      expect.soft(await styleOf(mark, ["font-size", "color", "column-gap"]), at).toEqual({ "font-size": "14px", color: tokens.muted, "column-gap": "6px" });
      expect.soft((await boxOf(mark.locator("svg"), "the mark's pin")).width, at).toBeCloseTo(14, 0);
      const names = (row: Locator) => row.locator(".mf-community-act").evaluateAll((found) => found.map((node) => node.textContent));
      expect.soft(await names(first), at).toEqual(["Reply", "Reply in thread", "Unpin", "Report"]);
      expect.soft(await names(feed().nth(3)), at).toEqual(["Reply", "Reply in thread", "Pin", "Report"]);
      expect.soft(await names(messageWith(page, "Mine")), at).toEqual(["Reply", "Reply in thread", "Pin", "Edit", "Delete"]);
      await expect.soft(act(messageWith(page, "Held"), "Pin")).toHaveCount(0);

      // "Pinned list, can pin": over the feed, 8px from its top and 12 from its right, 440 wide at
      // most; on a phone it fills the feed's box.
      await opens.click();
      await expect(panel.getByRole("listitem")).toHaveCount(3);
      const title = panel.getByRole("heading", { name: "Pinned messages" });
      await expect(title).toBeFocused();
      await expectHovered(opens, { "background-color": ground, "border-top-color": tokens.accent, color: tokens.strong }, `open and hovered, ${at}`);
      const body = page.locator(".mf-community-body");
      const close = panel.getByRole("button", { name: "Close the pinned messages" });
      const sat = await boxesOf(page, { panel, body, close });
      if (phone) {
        for (const side of ["x", "y", "width", "height"] as const) expect.soft(sat.panel[side], `${side}, ${at}`).toBeCloseTo(sat.body[side], 0);
        expect.soft(await styleOf(panel, ["border-top-width", "border-top-left-radius", "box-shadow", "background-color"]), at).toEqual({
          "border-top-width": "0px",
          "border-top-left-radius": "0px",
          "box-shadow": "none",
          "background-color": tokens.surface,
        });
      } else {
        expect.soft(sat.panel.y - sat.body.y, at).toBeCloseTo(8, 0);
        expect.soft(sat.body.x + sat.body.width - sat.panel.x - sat.panel.width, at).toBeCloseTo(12, 0);
        expect.soft(sat.panel.width, at).toBeCloseTo(Math.min(440, sat.body.width - 24), 0);
        expect.soft(sat.panel.height, at).toBeLessThanOrEqual(sat.body.height - 16 + 0.5);
        expect.soft(await styleOf(panel, ["border-top-width", "border-top-color", "border-top-left-radius", "background-color"]), at).toEqual({
          "border-top-width": "1px",
          "border-top-color": tokens.line2,
          "border-top-left-radius": "16px",
          "background-color": tokens.raised,
        });
      }
      expect.soft(sat.close.height, at).toBeCloseTo(40, 0);
      expect.soft(sat.close.width, at).toBeCloseTo(40, 0);
      expect.soft(await styleOf(title, ["font-size", "font-weight", "line-height"]), at).toEqual({ "font-size": "18px", "font-weight": "700", "line-height": "27.9px" });
      const rows = panel.getByRole("listitem");
      expect.soft(await styleOf(rows.nth(1), ["padding-top", "padding-bottom", "border-top-width", "border-top-color", "column-gap"]), at).toEqual({
        "padding-top": "18px",
        "padding-bottom": "18px",
        "border-top-width": "1px",
        "border-top-color": tokens.border,
        "column-gap": "14px",
      });
      expect.soft(await styleOf(rows.first(), ["border-top-width"]), at).toEqual({ "border-top-width": "0px" });
      // The newest pin first; whoever has left since is "a former member".
      await expect.soft(rows.nth(0).locator(".mf-community-pinned")).toHaveText("Pinned by Dana");
      await expect.soft(rows.nth(2).locator(".mf-community-pinned")).toHaveText("Pinned by a former member");
      await expect.soft(rows.nth(0).locator(".mf-community-replying")).toHaveText("Replying to [Member name]");
      const shows = rows.nth(0).getByRole("button", { name: "Show in the channel" });
      const placed = await boxesOf(page, { shows, by: rows.nth(0).locator(".mf-community-pinned") });
      expect.soft(placed.shows.x, at).toBeCloseTo(placed.by.x - 10, 0);
      expect.soft(placed.shows.height, at).toBeCloseTo(32, 0);
      expect.soft(placed.shows.width, `its words on a phone too, ${at}`).toBeGreaterThan(100);
      expect.soft(await panel.evaluate((node) => node.scrollWidth - node.clientWidth), at).toBeLessThanOrEqual(0);
      for (const part of [".mf-community-channel-head", ".mf-community-pins"]) expect.soft(await contrastOf(page, part), `${part}, ${at}`).toEqual([]);

      // On a phone the keyboard goes past the feed, which the list covers: before the list's title
      // comes the channel's own button. Wider, the feed keeps its place.
      await title.focus();
      await page.keyboard.press("Shift+Tab");
      if (phone) await expect.soft(opens, at).toBeFocused();
      else await expect.soft(page.locator(".mf-community-feed :focus"), at).toHaveCount(1);

      // "Show in the channel": the message on its ground, 10px above and below and 12 each side,
      // in the place it had.
      const was = await boxOf(feed().nth(2).locator(".mf-community-words"), "its words");
      const scrolled = () => page.locator(".mf-community-feed").evaluate((node) => node.scrollTop);
      const before = await scrolled();
      await shows.click();
      await expect(panel).toHaveCount(0);
      const found = feed().nth(2);
      await expect(found).toBeFocused();
      expect.soft(await styleOf(found, ["background-color", "padding-top", "padding-left", "margin-top", "margin-left", "border-top-left-radius"]), at).toEqual({
        "background-color": ground,
        "padding-top": "10px",
        "padding-left": "12px",
        "margin-top": "-10px",
        "margin-left": "-12px",
        "border-top-left-radius": "14px",
      });
      const is = await boxOf(found.locator(".mf-community-words"), "its words");
      expect.soft(is.x, at).toBeCloseTo(was.x, 0);
      expect.soft(is.y + (await scrolled()) - before, at).toBeCloseTo(was.y, 0);

      // "Nothing pinned": after the last Unpin the list stays, and the button with no number.
      scene = { member: true, pins: [0], canPin: true };
      await open();
      await opens.click();
      await act(panel, "Unpin").click();
      const none = panel.getByText("Nothing is pinned here now.");
      await expect(none).toBeVisible();
      await expect(title).toBeFocused();
      await expect(opens).toHaveAccessibleName("Pinned");
      expect.soft(await styleOf(none, ["padding-top", "color"]), at).toEqual({ "padding-top": "18px", color: tokens.text });
      await close.click();
      await expect(opens).toHaveCount(0);
      await expect(page.getByRole("textbox", { name: "Message #general" })).toBeFocused();

      // "Pinned, loading" and "Pinned, couldn't load".
      scene = { member: true, pins: [0], pinsRead: "slow" };
      await open();
      await opens.click();
      expect.soft(await styleOf(panel.getByRole("status"), ["padding-top", "color"]), at).toEqual({ "padding-top": "18px", color: tokens.muted });
      scene = { member: true, pins: [0], pinsRead: "failed" };
      await open();
      await opens.click();
      await expect(panel.getByRole("alert")).toContainText("The pinned messages couldn't be loaded.");
      const again = panel.getByRole("button", { name: "Try again" });
      expect.soft((await boxOf(again, "Try again")).height, at).toBeCloseTo(40, 0);
      expect.soft(await styleOf(again, ["padding-left", "font-size", "font-weight"]), at).toEqual({ "padding-left": "18px", "font-size": "15px", "font-weight": "600" });

      // "Pinned, an artist": a card has a row for Pin or Unpin alone, its words under the card's.
      scene = { member: true, pins: [1], canPin: true };
      await open("announcements");
      expect.soft(await names(feed("announcements").nth(1)), at).toEqual(["Unpin"]);
      expect.soft(await names(feed("announcements").nth(0)), at).toEqual(["Pin"]);
      const carded = await boxesOf(page, { pin: act(feed("announcements").nth(0), "Pin"), card: feed("announcements").nth(0).locator(".mf-community-card") });
      expect.soft(carded.pin.x, at).toBeCloseTo(carded.card.x - 10, 0);
      expect.soft(carded.pin.y - carded.card.y - carded.card.height, at).toBeCloseTo(8, 0);
      // One who may not has no row there.
      scene = { member: true, pins: [1] };
      await open("announcements");
      expect.soft(await names(feed("announcements").nth(1)), at).toEqual([]);

      // "Pins full": the refusal's note, in the server's words.
      scene = { member: true, pins: [0], canPin: true, pinsFull: true };
      await open();
      await act(feed().nth(3), "Pin").click();
      const refusal = page.getByText("This channel has 10 pinned messages, the most it can have. Unpin one first.");
      await expect(refusal).toBeVisible();
      // Alone, it sits 16px from the window's top (VM Website's KS9).
      expect.soft((await boxOf(page.locator(".mf-toast", { has: refusal }), "the refusal's note")).y, at).toBeCloseTo(16, 0);
    }
  });

  test(`the states a member can't post in sit as the board draws them (${name})`, async ({ page }) => {
    let scene: Scene = { member: true };
    const live = await standIns(page, () => scene);
    await signInMember(page, "community-boards-unverified", false);

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      const at = `${String(size.width)}px`;

      // Unverified: the line in the composer's place, Your account a link in it.
      scene = { member: true };
      await page.goto("/community/general");
      await theme(page, name, canvas);
      const tokens = await colours(page);
      const unverified = page.getByText(/^Confirm your email address to post: the link is in the mail we sent you\./);
      await expect(unverified).toBeVisible();
      expect.soft(await styleOf(unverified, ["color", "font-size"]), at).toEqual({ color: tokens.text, "font-size": "17px" });
      await expect.soft(unverified.getByRole("link", { name: "Your account" })).toBeVisible();
      await expect.soft(page.getByRole("form", { name: "Write a message" })).toHaveCount(0);
      // CM17: their own message offers no Edit while they can't post, as no Reply; Delete stays.
      await expect.soft(act(messageWith(page, "Mine"), "Delete")).toBeVisible();
      await expect.soft(act(messageWith(page, "Mine"), "Edit")).toHaveCount(0);

      // CW3: timed out, the line with its end in the composer's place.
      const until = new Date(Date.now() + 2 * HOUR);
      scene = { member: true, timedOut: until.toISOString() };
      await page.reload();
      await theme(page, name, canvas);
      const timedOut = page.getByText(/^You can't post until your time-out ends: .+\.$/);
      await expect(timedOut).toBeVisible();
      expect.soft(await timedOut.innerText(), at).toBe(`You can't post until your time-out ends: ${until.toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" })}.`);
      expect.soft(await styleOf(timedOut, ["color"]), at).toEqual({ color: tokens.text });
      await expect.soft(page.getByRole("form", { name: "Write a message" })).toHaveCount(0);
      await expect.soft(act(messageWith(page, "Mine"), "Edit")).toHaveCount(0);

      // Locked for a plan: the words and the plan's offer.
      scene = { member: true, locked: "plan" };
      await page.goto(`/community/${LOCKED}`);
      await theme(page, name, canvas);
      const plan = page.getByText(`#${LOCKED} is for members of a plan.`);
      await expect(plan).toBeVisible();
      expect.soft(await styleOf(plan, ["font-size", "color"]), at).toEqual({ "font-size": "19px", color: tokens.text });
      const offer = page.locator(".mf-community-locked").getByRole("link", { name: "Join the plan" });
      expect.soft((await boxOf(offer, "the offer")).height, at).toBeCloseTo(48, 0);

      // An empty channel: the dashed box, 40px in, 19px words.
      scene = { member: true, empty: true };
      await page.goto("/community/new-music");
      await theme(page, name, canvas);
      const empty = page.getByText(/^No messages yet\./);
      await expect(empty).toBeVisible();
      expect.soft(await styleOf(empty, ["padding-top", "border-top-left-radius", "border-top-style", "border-top-color", "font-size", "color"]), at).toEqual({
        "padding-top": "40px",
        "border-top-left-radius": "22px",
        "border-top-style": "dashed",
        "border-top-color": tokens.line2,
        "font-size": "19px",
        color: tokens.text,
      });

      // Reconnecting: the second accent's dot, the words 14px. The socket closed is the one this
      // page opened, not the last pass's (CodeRabbit on #218).
      scene = { member: true };
      const earlier = live.socket();
      await page.goto("/community/general");
      await theme(page, name, canvas);
      await expect(page.getByRole("list", { name: "Messages in #general" })).toBeVisible();
      await expect.poll(() => live.socket() !== null && live.socket() !== earlier).toBe(true);
      live.refuse(true);
      await live.socket()?.close({ code: 1011 });
      const reconnecting = page.getByRole("status").filter({ hasText: "Reconnecting…" });
      await expect(reconnecting).toBeVisible();
      expect.soft(await styleOf(reconnecting, ["font-size", "color"]), at).toEqual({ "font-size": "14px", color: tokens.muted });
      expect.soft(await styleOf(reconnecting.locator(".mf-community-status-dot"), ["width", "background-color"]), at).toEqual({ width: "8px", "background-color": tokens.accent2 });
      live.refuse(false);
    }
  });

  test(`an @mention opens its card, and an Artist's name links their page, as canvas 153 draws them (${name})`, async ({ page }) => {
    const scene: Scene = { member: false, directMessages: true, pages: true };
    await standIns(page, () => scene);

    // CM3, a visitor's: each Artist's name a link to their page, in the name's own look (the board's
    // `<a>` in Bone at 500, no underline); the people column shows at 1440 alone.
    await page.setViewportSize(WIDTHS[0]);
    await page.goto("/community/general");
    await theme(page, name, canvas);
    let tokens = await colours(page);
    const artists = page.getByRole("complementary", { name: "People" }).getByRole("list", { name: "Artists" });
    await expect(artists.getByRole("link")).toHaveCount(ARTISTS.length);
    const jTone = artists.getByRole("link", { name: "J Tone" });
    await expect.soft(jTone).toHaveAttribute("href", "/collective/0");
    expect.soft(await styleOf(jTone, ["color", "font-weight", "font-size", "text-decoration-line"]), "CM3").toEqual({
      color: tokens.strong,
      "font-weight": "500",
      "font-size": "17px",
      "text-decoration-line": "none",
    });
    // A visitor's mention is the words as they were: the second accent at 600, no button.
    const said = messageWith(page, "Replying to");
    const words = said.locator(".mf-community-words");
    expect.soft(await styleOf(words.getByText("@J Tone", { exact: true }), ["color", "font-weight"]), "a visitor's mention").toEqual({ color: tokens.accent2, "font-weight": "600" });
    await expect.soft(words.getByRole("button")).toHaveCount(0);

    // DM2, a member's: the mention is a button in the mention's look, and opens the member's card
    // under the words, at their left, min(300px, the column) wide, 8px below.
    scene.member = true;
    await signInMember(page, "community-boards-mention");
    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/community/general");
      await theme(page, name, canvas);
      tokens = await colours(page);
      const at = `${String(size.width)}px`;
      const message = messageWith(page, "Replying to");
      const box = message.locator(".mf-community-words");
      const at_ = box.getByRole("button", { name: "@J Tone" });
      expect.soft(await styleOf(at_, ["color", "font-weight", "font-size", "padding-left", "border-top-width", "background-color", "text-decoration-line"]), at).toEqual({
        color: tokens.accent2,
        "font-weight": "600",
        "font-size": "17px",
        "padding-left": "0px",
        "border-top-width": "0px",
        "background-color": await computed(page, "background-color", "transparent"),
        "text-decoration-line": "none",
      });
      await expectHovered(at_, { "text-decoration-line": "underline" }, `hovered, ${at}`);
      await expect(at_).toHaveAttribute("aria-expanded", "false");
      await at_.click();
      await expect(at_).toHaveAttribute("aria-expanded", "true");
      const card = page.getByRole("group", { name: "J Tone" });
      await expect(card).toBeVisible();
      const { box: under, card: drawn } = await boxesOf(page, { box, card });
      expect.soft(drawn.x, `the card's left, ${at}`).toBeCloseTo(under.x, 0);
      expect.soft(drawn.y, `the card's top, ${at}`).toBeCloseTo(under.y + under.height + 8, 0);
      expect.soft(drawn.width, `the card's width, ${at}`).toBeCloseTo(Math.min(300, under.width), 0);
      expect.soft(await styleOf(card, ["padding-top", "border-top-left-radius", "border-top-width", "border-top-color", "background-color", "font-size"]), at).toEqual({
        "padding-top": "18px",
        "border-top-left-radius": "16px",
        "border-top-width": "1px",
        "border-top-color": tokens.line2,
        "background-color": tokens.raised,
        "font-size": "17px",
      });
      // DM1 in the mention's card: their name the underlined link to their page, 18px at 600.
      const named = card.getByRole("link", { name: "J Tone" });
      await expect.soft(named).toHaveAttribute("href", "/collective/0");
      expect.soft(await styleOf(named, ["font-size", "font-weight", "text-decoration-line"]), at).toEqual({ "font-size": "18px", "font-weight": "600", "text-decoration-line": "underline" });
      await expect.soft(card.getByRole("button", { name: "Message" })).toBeVisible();
      // Escape shuts it, and focus stays where it was.
      await card.getByRole("button", { name: "Message" }).focus();
      await page.keyboard.press("Escape");
      await expect(card).toBeHidden();
      await expect(at_).toHaveAttribute("aria-expanded", "false");

      // CM34: a member's name that opens their card keeps the name's 600, in the feed and the thread.
      expect.soft(await styleOf(message.getByRole("button", { name: "[Member name]", exact: true }), ["font-weight", "color"]), `a name, ${at}`).toEqual({ "font-weight": "600", color: tokens.strong });
      // CM35: Messages in the hero, its icon and words 10px apart.
      expect.soft(await styleOf(page.getByRole("link", { name: /^Messages/ }), ["column-gap"]), `Messages, ${at}`).toEqual({ "column-gap": "10px" });
    }
  });

  // VM Website's WD2 and WD5: the page's line comes with its first answer, and how wide it is says
  // whether the buttons fit beside it. So nothing that's drawn before it moves when it comes, at any
  // width, whatever its length, as the browser itself counts it (`layout-shift`).
  test(`nothing moves when the page's line comes (${name})`, async ({ page }) => {
    const scene: Scene = { member: false, directMessages: true, pages: true, dms: {} };
    await standIns(page, () => scene);
    const asks = (url: URL) => url.pathname === "/api/community";
    const waiting = new Set<Request>();
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.pathname.startsWith("/api/") && !asks(url)) waiting.add(request);
    });
    page.on("requestfinished", (request) => waiting.delete(request));
    page.on("requestfailed", (request) => waiting.delete(request));
    await page.addInitScript(() => {
      const seen: { value: number; what: string[] }[] = [];
      Object.assign(window, { shifts: seen });
      new PerformanceObserver((list) => {
        for (const each of list.getEntries() as (PerformanceEntry & { value: number; sources: { node: Node | null }[] })[]) {
          seen.push({ value: each.value, what: each.sources.map(({ node }) => (node instanceof Element ? node.className || node.tagName : "text")) });
        }
      }).observe({ type: "layout-shift", buffered: true });
    });

    for (const member of [false, true]) {
      scene.member = member;
      if (member) await signInMember(page, "community-boards-line");
      const site = overview(scene);
      const own = { ...site, lead: "Talk with other members, live.", messages_lead: "Talk one to one with other members." };
      for (const [path, heading, words, said] of [
        ["/community", "Community", site.lead, site],
        ["/community", "Community", own.lead, own],
        ...(member
          ? ([
              ["/community/messages", "Messages", site.messages_lead, site],
              ["/community/messages", "Messages", own.messages_lead, own],
            ] as const)
          : []),
      ] as const) {
        for (const width of [360, 390, 481, 560, 640, 768, 900, 960, 1024, 1440]) {
          const at = `${member ? "a member's" : "a visitor's"} ${path}, "${words}", at ${String(width)}px`;
          await page.setViewportSize({ width, height: 900 });
          let answer: () => void = () => undefined;
          const held = new Promise<void>((done) => {
            answer = done;
          });
          await page.route(asks, async (route) => {
            await held;
            await route.fulfill({ json: said });
          });
          waiting.clear();
          await page.goto(path);
          // All else the page asks has answered before the line comes: who's reading, which its buttons wait for
          // too, and what fills the site's header. One that came between the chat and the measure would move
          // the page on its own account (#313's CI).
          const account = page.getByRole("navigation", { name: "Account" });
          await expect(account.getByRole("link", { name: member ? "Your account" : "Sign in", exact: true })).toBeVisible();
          await expect.poll(() => [...waiting].map((each) => each.url())).toEqual([]);
          await theme(page, name, canvas);
          const title = page.getByRole("heading", { level: 1, name: heading });
          // Its place and height: the box is as wide as the line under it, the words in it are not.
          const before = { ...(await boxOf(title, "the heading")), width: 0 };
          await page.evaluate(async () => {
            await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
            (window as unknown as { shifts: unknown[] }).shifts.length = 0;
          });
          answer();
          await expect(page.getByText(words, { exact: true })).toBeVisible();
          await expect(page.locator(".mf-community-chat")).toBeVisible();
          const hero = page.locator(".mf-community-hero");
          if (path === "/community") await expect(hero.getByRole("link", { name: member ? /^Messages/ : "Sign in" })).toBeVisible();
          await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
          expect.soft({ ...(await boxOf(title, "the heading")), width: 0 }, at).toEqual(before);
          const moved = await page.evaluate(() => (window as unknown as { shifts: { value: number; what: string[] }[] }).shifts);
          expect.soft(moved.reduce((sum, { value }) => sum + value, 0), `${at}: ${JSON.stringify(moved)}`).toBeLessThan(0.01);
          await page.unroute(asks);
        }
      }
    }
  });

  // Fault 5 (M33): at its 64px floor the heading needs 420 to 451px in the fallback fonts, and a
  // phone gives it the window less the hero's 40px. It fits its line at every width, Messages too,
  // at the fallback fonts' own fit: a theme's names its display face's, which the harness hasn't
  // (Vibrant Mindz's 5.05, CM41), so the heading takes none here.
  test(`the heading fits its line at a phone's widths, in the fallback fonts (${name})`, async ({ page }) => {
    const scene: Scene = { member: true, directMessages: true, dms: {} };
    await standIns(page, () => scene);
    await signInMember(page, "community-boards-heading");
    for (const [path, heading] of [
      ["/community", "Community"],
      ["/community/messages", "Messages"],
    ] as const) {
      for (const width of [320, 360, 390, 419, 420, 460, 490, 520, 600]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(path);
        await theme(page, name, canvas);
        const title = page.getByRole("heading", { level: 1, name: heading });
        await expect(title).toBeVisible();
        await title.evaluate((node) => {
          node.style.setProperty("--mf-ext-community-title-fit", "initial");
        });
        // Against the hero's room, not the heading's own box, which grows with its words.
        const { left, right, lines, from, to } = await title.evaluate((node) => {
          const range = document.createRange();
          range.selectNodeContents(node);
          const words = range.getBoundingClientRect();
          const hero = node.closest(".mf-community-hero");
          if (!hero) throw new Error("No hero");
          const box = hero.getBoundingClientRect();
          const style = getComputedStyle(hero);
          return {
            left: words.left,
            right: words.right,
            lines: range.getClientRects().length,
            from: box.left + parseFloat(style.paddingLeft),
            to: box.right - parseFloat(style.paddingRight),
          };
        });
        const at = `${heading} at ${String(width)}px`;
        expect.soft(lines, `${at}: one line`).toBe(1);
        expect.soft(left, `${at}: its left`).toBeGreaterThanOrEqual(from - 0.5);
        expect.soft(right, `${at}: its right`).toBeLessThanOrEqual(to + 0.5);
      }
    }
  });

  // CM41 (VM Website's measure of #284, the owner's pick, 2026-12-21): the fit is the theme's. A theme
  // whose display face is narrower names how many of its sizes the heading's word takes
  // (`ext.community-title.fit`: Vibrant Mindz's is 5.05, VM Website's measure), and the heading
  // keeps the board's 64px wherever that fits.
  test(`a theme's own fit sizes the heading, and without one the fallback fonts' 7.5 (${name})`, async ({ page }) => {
    const own = OWN_FIT[name] ?? 7.5;
    const scene: Scene = { member: true, directMessages: true, dms: {} };
    await standIns(page, () => scene);
    await signInMember(page, "community-boards-fit");
    const sized = (width: number, fit: number) => Math.min(132, Math.max(Math.min(64, (width - 40) / fit), width * 0.09));
    for (const [path, heading] of [
      ["/community", "Community"],
      ["/community/messages", "Messages"],
    ] as const) {
      for (const width of [320, 390, 520]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(path);
        await theme(page, name, canvas);
        const title = page.getByRole("heading", { level: 1, name: heading });
        await expect(title).toBeVisible();
        const at = `${heading} at ${String(width)}px`;
        expect.soft(await px(title, "font-size"), `${at}, the theme's own fit, ${String(own)}`).toBeCloseTo(sized(width, own), 1);
        await title.evaluate((node) => {
          node.style.setProperty("--mf-ext-community-title-fit", "initial");
        });
        expect.soft(await px(title, "font-size"), `${at}, no fit named`).toBeCloseTo(sized(width, 7.5), 1);
        await title.evaluate((node) => {
          node.style.setProperty("--mf-ext-community-title-fit", "5");
        });
        expect.soft(await px(title, "font-size"), `${at}, a fit of 5`).toBeCloseTo(sized(width, 5), 1);
        await title.evaluate((node) => {
          node.style.removeProperty("--mf-ext-community-title-fit");
        });
      }
    }
  });

  // The page waits for its own answer alone: who's reading may be slow to say, or never come, and
  // anyone reads an open channel (CodeRabbit on #260). It opens at its newest message then too.
  test(`an open channel shows while the session is still on its way (${name})`, async ({ page }) => {
    const scene: Scene = { member: false };
    await standIns(page, () => scene);
    const many = Array.from({ length: 40 }, (_, k) => message(k, { author: FAN(1), html: WORDS }));
    await page.route(
      (url) => url.pathname === "/api/community/channels/general/messages",
      (route) => route.fulfill({ json: { items: many, before: null, new_from: null } }),
    );
    let answer: () => void = () => undefined;
    const held = new Promise<void>((done) => {
      answer = done;
    });
    await page.route(
      (url) => url.pathname === "/api/auth/session",
      async (route) => {
        await held;
        await route.fallback();
      },
    );
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/community/general");
    await theme(page, name, canvas);
    const feed = page.locator(".mf-community-feed");
    await expect(page.getByRole("list", { name: "Messages in #general" }).getByRole("listitem").last()).toBeVisible();
    expect(await feed.evaluate((node) => node.scrollHeight - node.clientHeight), "there's more than fits").toBeGreaterThan(50);
    const fromEnd = () => feed.evaluate((node) => node.scrollHeight - node.scrollTop - node.clientHeight);
    await expect.poll(fromEnd, { timeout: 3000 }).toBeLessThan(2);
    await expect(page.getByRole("link", { name: "Join free" })).toHaveCount(0);
    answer();
    await expect(page.getByRole("link", { name: "Join free" }).first()).toBeVisible();
    // The foot comes with it and the feed is shorter: still at its end, and so when the foot grows.
    await expect.poll(fromEnd, { timeout: 3000 }).toBeLessThan(2);
    // A scroll of the feed's own may be told only as the foot grows: that isn't the reader leaving.
    await page.locator(".mf-community-foot").evaluate((node: HTMLElement) => {
      const messages = document.querySelector(".mf-community-feed");
      if (messages) messages.scrollTop -= 1;
      node.style.minHeight = `${String(node.offsetHeight + 100)}px`;
    });
    await expect.poll(fromEnd, { timeout: 3000 }).toBeLessThan(2);
  });

  // CM38: a message's reactions are a part that loads and then reads, so they come after its words.
  test(`nothing moves when a message's reactions come (${name})`, async ({ page }) => {
    const scene: Scene = { member: false };
    await standIns(page, () => scene);
    await page.addInitScript(() => {
      const seen: { value: number; what: string[] }[] = [];
      Object.assign(window, { shifts: seen });
      new PerformanceObserver((list) => {
        for (const each of list.getEntries() as (PerformanceEntry & { value: number; sources: { node: Node | null }[] })[]) {
          seen.push({ value: each.value, what: each.sources.map(({ node }) => (node instanceof Element ? node.className || node.tagName : "text")) });
        }
      }).observe({ type: "layout-shift", buffered: true });
    });
    for (const member of [false, true]) {
      scene.member = member;
      if (member) await signInMember(page, "community-boards-reactions");
      for (const width of [360, 390, 768, 1280, 1440]) {
        const at = `${member ? "a member's" : "a visitor's"}, at ${String(width)}px`;
        await page.setViewportSize({ width, height: 900 });
        let load: () => void = () => undefined;
        const loaded = new Promise<void>((done) => {
          load = done;
        });
        let answer: () => void = () => undefined;
        const answered = new Promise<void>((done) => {
          answer = done;
        });
        const part = /\/assets\/ReactionRow-[^/]+\.js$/;
        const read = (url: URL) => url.pathname === "/api/reactions";
        let parts = 0;
        let reads = 0;
        // One figure and two, in turn: a count of 10 to 99 holds the same place (M34).
        let served = 0;
        await page.route(part, async (route) => {
          parts += 1;
          await loaded;
          await route.continue();
        });
        await page.route(read, async (route) => {
          reads += 1;
          await answered;
          const ids = new URL(route.request().url()).searchParams.getAll("id");
          await route.fulfill({
            json: {
              palette: PALETTE,
              items: ids.map((id) => {
                served += 1;
                return { id, counts: { fire: served % 2 === 0 ? 12 : 3 }, mine: [] };
              }),
            },
          });
        });
        await page.goto("/community/general");
        await theme(page, name, canvas);
        const feed = page.getByRole("list", { name: "Messages in #general" });
        await expect(feed.getByRole("listitem").first()).toBeVisible();
        const settled = () => page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
        await settled();
        // Every message and each thing in its row of actions but the pill, where it's drawn.
        const places = () =>
          feed.evaluate((list) =>
            Array.from(list.querySelectorAll("li, .mf-community-act"), (node) => {
              const { x, y, width: wide, height } = node.getBoundingClientRect();
              return [x, y, wide, height];
            }),
          );
        // To a pixel: a font may draw a figure a part of one wider than the place held for it, as CI's does.
        const elsewhere = (now: number[][], then: number[][]) =>
          now.flatMap((box, k) => (box.every((side, n) => Math.abs(side - (then[k]?.[n] ?? Number.NaN)) <= 1) ? [] : [{ was: then[k], is: box }]));
        await expect.poll(() => parts, { message: `the part is asked for, ${at}` }).toBeGreaterThan(0);
        const before = await places();
        expect(before.length, `what's beside and under the pills, ${at}`).toBeGreaterThan(4);
        await page.evaluate(() => {
          (window as unknown as { shifts: unknown[] }).shifts.length = 0;
        });
        load();
        await expect.poll(() => reads, { message: `the counts are asked for, ${at}` }).toBe(member ? 5 : 4);
        await settled();
        expect.soft(elsewhere(await places(), before), `once the part has loaded, ${at}`).toEqual([]);
        answer();
        await expect(feed.getByRole("button", { name: /^Fire, (3|12)$/ })).toHaveCount(member ? 5 : 4);
        await expect(feed.getByRole("button", { name: "Fire, 12" })).toHaveCount(2);
        await settled();
        expect.soft(elsewhere(await places(), before), `once the counts are in, ${at}`).toEqual([]);
        const moved = await page.evaluate(() => (window as unknown as { shifts: { value: number; what: string[] }[] }).shifts);
        expect.soft(moved.reduce((sum, { value }) => sum + value, 0), `${at}: ${JSON.stringify(moved)}`).toBe(0);
        await page.unroute(part);
        await page.unroute(read);
      }
    }
  });

  // As a channel's feed, above (CM16): a conversation opens at its newest and stays there as its foot
  // grows, though not when the reader has gone back up it.
  test(`a conversation stays at its newest message as its foot grows (${name})`, async ({ page }) => {
    const scene: Scene = { member: true, directMessages: true, dms: {} };
    await standIns(page, () => scene);
    await signInMember(page, "community-boards-dm-end");
    const many = Array.from({ length: 40 }, (_, k) => message(k, { author: J_TONE, html: WORDS }));
    await page.route(
      (url) => url.pathname === `/api/community/dms/${C1}/messages`,
      (route) => route.fulfill({ json: { items: many, before: null } }),
    );
    for (const size of WIDTHS) {
      const at = `${String(size.width)}px`;
      await page.setViewportSize(size);
      await page.goto(`/community/messages/${C1}`);
      await theme(page, name, canvas);
      const conversation = page.getByRole("region", { name: "Conversation with J Tone" });
      await expect(conversation.getByRole("listitem").last()).toBeVisible();
      const feed = conversation.locator(".mf-community-feed");
      expect(await feed.evaluate((node) => node.scrollHeight - node.clientHeight), `there's more than fits, ${at}`).toBeGreaterThan(50);
      const fromEnd = () => feed.evaluate((node) => node.scrollHeight - node.scrollTop - node.clientHeight);
      await expect.poll(fromEnd, { timeout: 3000, message: `opened, ${at}` }).toBeLessThan(2);
      // Replying puts a line over the message box.
      await act(conversation.getByRole("listitem").last(), "Reply").click();
      await expect(conversation.getByText("Replying to J Tone")).toBeVisible();
      await expect.poll(fromEnd, { timeout: 3000, message: `replying, ${at}` }).toBeLessThan(2);
      // And a foot taller than the 80px that count as the end.
      const grow = (by: number) =>
        conversation.locator(".mf-community-foot").evaluate((node: HTMLElement, more) => {
          node.style.minHeight = `${String(node.offsetHeight + more)}px`;
        }, by);
      await grow(120);
      await expect.poll(fromEnd, { timeout: 3000, message: `its foot grown, ${at}` }).toBeLessThan(2);
      // Back up it, the reader's place is theirs.
      await feed.evaluate((node) => {
        node.scrollTop = 100;
      });
      await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
      await grow(60);
      await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
      expect(await feed.evaluate((node) => node.scrollTop), `up it, ${at}`).toBe(100);
    }
  });

  test(`Messages sits as VM Website's Messages board draws it (${name})`, async ({ page }) => {
    const scene: Scene = { member: true, directMessages: true, pages: true, dms: {} };
    const live = await standIns(page, () => scene);
    await signInMember(page, "community-boards-messages");
    const pill = await computed(page, "border-top-left-radius", "var(--mf-radius-pill)");

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      const at = `${String(size.width)}px`;
      const phone = size.width <= 760;

      // CM32: an empty inbox draws no list under its words.
      scene.dms = { empty: true };
      await page.goto("/community/messages");
      await theme(page, name, canvas);
      const tokens = await colours(page);
      const inbox = page.getByRole("navigation", { name: "Conversations" });
      await expect(inbox.getByText(/No messages yet\. Message someone/)).toBeVisible();
      await expect.soft(inbox.getByRole("list"), `the empty inbox, ${at}`).toHaveCount(0);

      // CM29: Blocked people, each with their mark, Unblock 40px on the font's normal line, the note 15px muted.
      scene.dms = {};
      await page.goto("/community/messages");
      await theme(page, name, canvas);
      await inbox.getByRole("button", { name: "Blocked people" }).click();
      const dialog = page.getByRole("dialog", { name: "Blocked people" });
      const row = dialog.getByRole("listitem").filter({ hasText: "[Member name]" });
      const ring = row.locator(".mf-community-mark");
      await expect.soft(ring, `a blocked row's mark, ${at}`).toHaveCount(1);
      if (await ring.count()) {
        const drawn = await boxesOf(page, { ring, name: row.getByText("[Member name]") });
        expect.soft([drawn.ring.width, drawn.ring.height], `the mark, ${at}`).toEqual([42, 42]);
        expect.soft(drawn.ring.x, `the mark before the name, ${at}`).toBeLessThan(drawn.name.x);
      }
      const unblock = row.getByRole("button", { name: "Unblock" });
      expect.soft((await boxOf(unblock, "Unblock")).height, `Unblock, ${at}`).toBeCloseTo(40, 0);
      expect.soft(await styleOf(unblock, ["line-height", "font-size", "padding-left"]), `Unblock, ${at}`).toEqual({ "line-height": "normal", "font-size": "15px", "padding-left": "18px" });
      const note = dialog.getByText("Neither of you can message the other while they're blocked.");
      expect.soft(await styleOf(note, ["font-size", "color", "line-height"]), `the note, ${at}`).toEqual({ "font-size": "15px", color: tokens.muted, "line-height": "23.25px" });
      await dialog.getByRole("button", { name: "Close" }).click();

      // A conversation with an Artist (J Tone), open.
      await page.goto(`/community/messages/${C1}`);
      await theme(page, name, canvas);
      const conversation = page.getByRole("region", { name: "Conversation with J Tone" });
      const theirs = conversation.getByRole("listitem").filter({ hasText: "[Message]" });
      const mine = conversation.getByRole("listitem").filter({ hasText: "Mine" });
      // CM23: the other's messages carry the other's mark: an Artist's initials in the accent's circle, 40px.
      const theirMark = theirs.locator(".mf-community-mark").first();
      await expect.soft(theirMark, `J Tone's mark, ${at}`).toHaveText("JT");
      const markBox = await boxOf(theirMark, "J Tone's mark");
      expect.soft([markBox.width, markBox.height], `J Tone's mark, ${at}`).toEqual([40, 40]);
      expect.soft(await styleOf(theirMark, ["background-color"]), `J Tone's mark, ${at}`).toEqual({ "background-color": tokens.accent });
      const myMark = await boxOf(mine.locator(".mf-community-mark").first(), "my mark");
      expect.soft([myMark.width, myMark.height], `my mark, ${at}`).toEqual([42, 42]);
      // CM24: the head's mark has no online dot: "Online now" under the name says it.
      const head = conversation.locator(".mf-dm-head");
      await expect(head.getByText("Online now")).toBeVisible();
      await expect.soft(head.locator(".mf-dm-online"), `the head's dot, ${at}`).toHaveCount(0);
      // CM25: Conversation options in the actions' look: 40 square, no line, the pill, muted, a 20px icon.
      const options = head.getByRole("button", { name: "Conversation options" });
      const optionsBox = await boxOf(options, "the options");
      expect.soft([optionsBox.width, optionsBox.height], `the options, ${at}`).toEqual([40, 40]);
      expect.soft(await styleOf(options, ["border-top-width", "background-color", "border-top-left-radius", "color"]), `the options, ${at}`).toEqual({
        "border-top-width": "0px",
        "background-color": await computed(page, "background-color", "transparent"),
        "border-top-left-radius": pill,
        color: tokens.muted,
      });
      const icon = await boxOf(options.locator("svg"), "the options' icon");
      expect.soft([icon.width, icon.height], `the options' icon, ${at}`).toEqual([20, 20]);
      // Machined Light names no wash of its own: the action takes its neutral tint there.
      const wash = await computed(page, "background-color", "var(--mf-color-wash, var(--mf-color-neutral-tint))");
      await expectHovered(options, { color: tokens.strong, "background-color": wash }, `the options hovered, ${at}`);
      // CM31: the menu's item on the page's line.
      await options.click();
      const item = head.getByRole("button", { name: "Block J Tone" });
      expect.soft(await styleOf(item, ["line-height"]), `the menu's item, ${at}`).toEqual({ "line-height": "26.35px" });
      await page.keyboard.press("Escape");
      // CM26: on a phone, the way back in the actions' look: 32 square at 560 and narrower, a 16px icon.
      if (phone) {
        const back = head.getByRole("link", { name: "Back to the conversations" });
        const backBox = await boxOf(back, "the way back");
        expect.soft([backBox.width, backBox.height], `the way back, ${at}`).toEqual([32, 32]);
        expect.soft(await styleOf(back, ["border-top-left-radius", "color"]), `the way back, ${at}`).toEqual({ "border-top-left-radius": pill, color: tokens.muted });
        const arrow = await boxOf(back.locator("svg"), "the way back's icon");
        expect.soft([arrow.width, arrow.height], `the way back's icon, ${at}`).toEqual([16, 16]);
      }
      // CM30: editing's Cancel on the 1.5 line, as Save.
      await act(mine, "Edit").click();
      const cancel = conversation.getByRole("button", { name: "Cancel", exact: true });
      expect.soft(await styleOf(cancel, ["line-height"]), `editing's Cancel, ${at}`).toEqual({ "line-height": "22.5px" });
      await cancel.click();
      // CM33: too long, the foot the count's words alone, no empty row after them (the words wrap at 390).
      const write = conversation.getByRole("textbox", { name: "Message J Tone" });
      await write.fill("x".repeat(2010));
      const foot = conversation.locator(".mf-community-composer-foot");
      await expect(foot).toContainText("10 characters too long");
      await expect.soft(foot.locator("span"), `the foot's parts, ${at}`).toHaveCount(1);
      const counted = await boxesOf(page, { foot, count: foot.getByText(/characters too long/) });
      expect.soft(counted.foot.height, `the foot, ${at}`).toBeCloseTo(counted.count.height, 0);
      await write.fill("");

      // CM28: blocked, no one is online, though the socket names them: no "Online now", no dot.
      scene.dms = { blocked: true };
      await page.goto(`/community/messages/${C1}`);
      await theme(page, name, canvas);
      await expect(conversation.getByText("You can't message this member.")).toBeVisible();
      await expect.poll(() => live.socket() !== null).toBe(true);
      live.socket()?.send(JSON.stringify({ type: "online", people: [{ ...J_TONE, page: "/collective/0" }], count: 1 }));
      await expect.soft(head.getByText("Online now"), `blocked, ${at}`).toHaveCount(0);
      await expect.soft(page.locator(".mf-dm-online"), `blocked, ${at}`).toHaveCount(0);
      scene.dms = {};
    }
  });

  test(`Channels sits as VM Website's AdminChannels board draws it (${name})`, async ({ page }) => {
    const announceable = [
      { type: "discography.release", label: "Releases" },
      { type: "blog.post", label: "Posts" },
      { type: "shop.product", label: "Products" },
    ];
    const items = SLUGS.map((slug, k) => ({
      id: ID(100 + k),
      slug,
      topic: slug === "announcements" ? "Releases, posts and Marketplace drops" : "[Channel topic]",
      position: k,
      read: "everyone",
      post: slug === "announcements" ? "roles" : "members",
      read_roles: [],
      post_roles: slug === "announcements" ? ["artist"] : [],
      slow_seconds: slug === "rap-battles" ? 30 : 0,
      announces: slug === "announcements" ? ANNOUNCES : [],
      archived: false,
      messages: 0,
      version: 1,
    }));
    await page.route(
      (url) => url.pathname === "/api/community/admin/channels",
      async (route) => (route.request().method() === "GET" ? route.fulfill({ json: { items, announceable, artists_only: "The collective only" } }) : route.fallback()),
    );
    await page.goto("/");
    const editor = await makeUser(page.request, "community-boards-editor", { totp: true, roles: ["member", "editor", "admin"] });
    await signInTo(page, editor, "/admin/community");

    for (const size of WIDTHS) {
      await page.setViewportSize(size);
      await page.goto("/admin/community");
      await theme(page, name, canvas);
      const at = `${String(size.width)}px`;
      const tokens = await colours(page);
      await expect(page.getByRole("heading", { level: 1, name: "Channels" })).toBeVisible();

      // CA3: View Community carries the external-link icon.
      await expect.soft(page.getByRole("link", { name: "View Community" }).locator("svg")).toHaveCount(1);

      // CA2: the board's rows: the grip, the name with its kind under it, who posts at right; no
      // column headings, no topic, no arrows, no Edit buttons; the chosen row tinted.
      const list = page.getByRole("list", { name: "Channels" });
      const rows = list.getByRole("listitem");
      await expect(rows).toHaveCount(SLUGS.length);
      await expect.soft(page.getByText("Who posts", { exact: true })).toHaveCount(0);
      await expect.soft(list.getByRole("button", { name: /^Edit #/ })).toHaveCount(0);
      await expect.soft(list.getByRole("button", { name: /^Move #.* (up|down)$/ })).toHaveCount(0);
      await expect.soft(list.getByText("[Channel topic]")).toHaveCount(0);
      const first = rows.nth(0);
      const pick = first.getByRole("button", { name: /^#announcements/ });
      await expect.soft(pick).toHaveAttribute("aria-pressed", "true");
      expect.soft(await styleOf(first, ["background-color", "border-top-color"]), at).toEqual({ "background-color": await tint(page, "accent", 8), "border-top-color": tokens.border });
      expect.soft(await styleOf(first.getByText("#announcements"), ["font-weight", "color"]), at).toEqual({ "font-weight": "600", color: tokens.strong });
      expect.soft(await styleOf(first.getByText("Posts by itself"), ["font-size", "color"]), at).toEqual({ "font-size": "13px", color: tokens.muted });
      expect.soft(await styleOf(first.getByText("The collective only"), ["font-size", "color"]), at).toEqual({ "font-size": "13px", color: tokens.text });
      expect.soft(await styleOf(rows.nth(1).getByText("Chat", { exact: true }), ["font-size"]), at).toEqual({ "font-size": "13px" });
      expect.soft(await styleOf(pick, ["padding-top", "padding-right"]), at).toEqual({ "padding-top": "14px", "padding-right": "16px" });
      // The dots are 14px in from the edge at every width: the kit draws a phone's grip over the gaps beside it.
      const { row: rowBox, dots } = await boxesOf(page, { row: first, dots: first.locator(".mf-sort-grip svg") });
      expect.soft(dots.x - rowBox.x, at).toBeCloseTo(14, 0);
      // The names stand where a computer's do. On a phone the grip is a thumb wide over the gap
      // beside it, and takes the press there, with Move up and Move down shown or not.
      const grip = first.locator(".mf-sort-grip");
      const { grip: gripBox, name: nameBox } = await boxesOf(page, { grip, name: first.getByText("#announcements") });
      expect.soft(nameBox.x - rowBox.x, at).toBeCloseTo(40, 0);
      expect.soft(gripBox.width, at).toBeCloseTo(size.width === 1440 ? 30 : 44, 0);
      if (size.width !== 1440) {
        await page.mouse.click(gripBox.x + 42, gripBox.y + gripBox.height / 2);
        await expect.soft(grip, at).toHaveAttribute("aria-expanded", "true");
        const open = await boxesOf(page, { grip, up: first.locator(".mf-sort-step--up"), down: first.locator(".mf-sort-step--down"), name: first.getByText("#announcements") });
        expect.soft(open.grip.width, at).toBeCloseTo(44, 0);
        expect.soft(open.up.x, at).toBeGreaterThanOrEqual(open.grip.x + open.grip.width);
        expect.soft(open.name.x, at).toBeGreaterThanOrEqual(open.down.x + open.down.width);
        expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), at).toBeLessThanOrEqual(0);
        await grip.click();
        await expect.soft(grip, at).toHaveAttribute("aria-expanded", "false");
      }

      // CA1: the list and the settings at left, "Edit channel" a card at right, always shown,
      // editing the chosen row; one column on a phone.
      const edit = page.getByRole("region", { name: "Edit channel" });
      await expect(edit).toBeVisible();
      await expect.soft(edit.getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
      await expect.soft(page.getByRole("dialog")).toHaveCount(0);
      const settings = page.getByRole("region", { name: "Community settings" });
      const { list: listBox, edit: editBox, settings: settingsBox } = await boxesOf(page, { list, edit, settings });
      expect.soft(await styleOf(edit, ["padding-top"]), at).toEqual({ "padding-top": "18px" });
      if (size.width === 1440) {
        expect.soft(editBox.width, at).toBeCloseTo(360, 0);
        expect.soft(editBox.x, at).toBeGreaterThan(listBox.x + listBox.width);
        expect.soft(settingsBox.x, at).toBeCloseTo(listBox.x - 1, 0);
        expect.soft(settingsBox.y, at).toBeGreaterThan(listBox.y + listBox.height);
      } else {
        expect.soft(editBox.y, at).toBeGreaterThan(listBox.y + listBox.height);
      }
      // Another row chosen, the card edits it.
      await rows.nth(3).getByRole("button", { name: /^#rap-battles/ }).click();
      await expect.soft(edit.getByRole("textbox", { name: "Name" })).toHaveValue("rap-battles");
      await expect.soft(rows.nth(3).getByRole("button", { name: /^#rap-battles/ })).toHaveAttribute("aria-pressed", "true");
      // What it posts by itself: switches, the board's words.
      await rows.nth(0).getByRole("button", { name: /^#announcements/ }).click();
      for (const [label, hint] of [
        ["A new release", "From Music"],
        ["A new blog post", "From Blog, when it's published"],
        ["Something new in the Marketplace", "From the shop, once it's open"],
      ] as const) {
        await expect.soft(edit.getByRole("switch", { name: label })).toBeChecked();
        await expect.soft(edit.getByText(hint, { exact: true })).toBeVisible();
      }
      await expect.soft(edit.getByRole("button", { name: "Save" })).toBeVisible();
      await expect.soft(edit.getByRole("button", { name: "Archive channel" })).toBeVisible();
      // CA9: the role ticks in the accent; CA10: their legend without the browser's 2px.
      const posters = edit.getByRole("group", { name: "The roles that post in it" });
      expect.soft(await styleOf(posters.getByRole("checkbox").first(), ["accent-color"]), at).toEqual({ "accent-color": tokens.accent });
      expect.soft(await styleOf(posters.locator("legend"), ["padding-left", "padding-right"]), at).toEqual({ "padding-left": "0px", "padding-right": "0px" });

      // CA4: "Anyone can join" a label in the words' own size; Days 260px wide; Badges an Artist
      // chip and Add a role, its hint under; A member's badge 360px.
      const join = settings.getByText("Anyone can join", { exact: true });
      expect.soft(await styleOf(join, ["font-size", "font-weight", "color"]), at).toEqual({ "font-size": "16px", "font-weight": "400", color: tokens.strong });
      const days = settings.getByRole("spinbutton", { name: "Days a member counts as new" });
      if (size.width === 1440) expect.soft((await boxOf(days, "Days")).width, at).toBeCloseTo(260, 0);
      const badges = settings.getByRole("group", { name: "Badges" });
      const chip = badges.locator(".mf-channels-chip").filter({ hasText: "Artist" });
      await expect.soft(chip).toBeVisible();
      expect.soft((await boxOf(chip, "the chip")).height, at).toBeCloseTo(34, 0);
      expect.soft(await styleOf(chip, ["border-top-color", "color", "font-size", "border-top-left-radius"]), at).toEqual({ "border-top-color": tokens.line2, color: tokens.strong, "font-size": "14px", "border-top-left-radius": "999px" });
      await expect.soft(badges.getByRole("button", { name: "Remove Artist" })).toBeVisible();
      await expect.soft(badges.getByRole("combobox", { name: "Add a role" })).toBeVisible();
      await expect.soft(badges.getByText("The roles whose name shows beside a member's. Their holders are the Artists.")).toBeVisible();
      // CA11: 12px, as the other fields' hints.
      expect.soft(await styleOf(badges.getByText("The roles whose name shows beside a member's. Their holders are the Artists."), ["font-size"]), at).toEqual({ "font-size": "12px" });
      const badge = settings.getByRole("textbox", { name: "A member's badge" });
      if (size.width === 1440) expect.soft((await boxOf(badge, "the badge")).width, at).toBeCloseTo(360, 0);

      // CA5 (0.2.0): Direct messages, on, with its line under it.
      const direct = settings.getByRole("switch", { name: /Direct messages/ });
      await expect.soft(direct).toBeVisible();
      await expect.soft(direct).toBeChecked();
      await expect.soft(settings.getByText("Members can message each other", { exact: true })).toBeVisible();
    }
  });
}
