/**
 * site-watch's admin pages (`dev plans/contracts/site-watch.md` §4): the sites and how they
 * stand, one added, and one opened: what's wrong with what puts it right, Look now, its name
 * and pages changed, and taken off the list. Every answer comes from a fetch that answers by
 * method and path.
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { MANAGE, askAgain, knownWords, plainPath, standing, thingName, took, upWords, type SiteOpened, type Thing, type Trouble, type WatchedSite } from "../../web/api";
import siteWatch from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | (() => Answer | Promise<Answer>)>;

const API = "/api/site-watch/admin/sites";
const NOW = new Date().toISOString();

const site = (overrides: Partial<WatchedSite> = {}): WatchedSite => ({
  id: "1",
  name: "The shop",
  address: "https://shop.example",
  on: true,
  state: "good",
  says: null,
  wrong: 0,
  things: 4,
  looked_at: NOW,
  looking: false,
  late: false,
  unreached: false,
  own: false,
  ...overrides,
});

const thing = (overrides: Partial<Thing> = {}): Thing => ({
  id: "home",
  kind: "page",
  key: "/",
  name: "The home page",
  title: "Loaves and rolls",
  state: "good",
  says: null,
  fix: null,
  since: null,
  checked_at: NOW,
  took_ms: 412,
  until: null,
  again: false,
  ...overrides,
});
const BROKEN = thing({
  id: "checkout",
  kind: "form",
  key: "shop.checkout",
  name: "The checkout",
  title: "",
  state: "broken",
  says: "The checkout doesn't work.",
  fix: "Try it on the site yourself.",
  took_ms: null,
});
const DOMAIN = thing({ id: "domain", kind: "domain", key: "", name: "The domain shop.example", title: "", took_ms: null, until: "2029-03-04T12:00:00+00:00" });
const TROUBLE: Trouble = { id: "t", says: "The checkout doesn't work.", began_at: "2029-12-30T07:40:00+00:00", ended_at: null, lasted: "2 hours" };

const opened = (overrides: Partial<SiteOpened> = {}): SiteOpened => ({
  ...site(),
  version: 3,
  paths: ["/shop", "/%C3%BCber-uns"],
  most_paths: 19,
  checks: [thing(), DOMAIN],
  troubles: [],
  up: 99.86,
  up_since: "2029-12-01T12:00:00+00:00",
  has_forms: true,
  ...overrides,
});
const BAD = opened({ state: "broken", says: BROKEN.says, wrong: 1, checks: [thing(), BROKEN, DOMAIN], troubles: [TROUBLE, { ...TROUBLE, id: "u", says: "It was down.", ended_at: NOW }] });

const ok = (body: unknown, status = 200): Answer => ({ status, body });
const refused = (status: number, code: string, detail: string, errors?: Record<string, string[]>): Answer => ({
  status,
  body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...(errors ? { errors } : {}) },
});

type Sent = { asked: string; body: unknown };

function open(answers: Answers = {}, { path = "/admin/watch", permissions = [MANAGE] }: { path?: string; permissions?: string[] } = {}) {
  const all: Answers = { [`GET ${API}`]: ok({ items: [site()], most: 50 }), [`GET ${API}/1`]: ok(opened()), ...answers };
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const asked = `${request.method} ${new URL(request.url).pathname}`;
      const words = request.method === "GET" ? "" : await request.clone().text();
      sent.push({ asked, body: words ? (JSON.parse(words) as unknown) : undefined });
      const found = all[asked];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found() : found;
      if (answer.status === 204) return new Response(null, { status: 204 });
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  const { router } = renderApp({ path, modules: [siteWatch], session: testUser({ roles: ["member", "admin"], second_factor: true, permissions }) });
  return { sent, all, router };
}
const bodies = (sent: Sent[], asked: string): unknown[] => sent.filter((each) => each.asked === asked).map((each) => each.body);
const one = async (answers: Answers = {}) => {
  const found = open(answers, { path: "/admin/watch/1" });
  await screen.findByRole("heading", { level: 2, name: "How it stands" });
  return found;
};

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the words", () => {
  it("say how long a thing took, and until when it's good", () => {
    expect(took(40)).toBe("under 0.1 seconds");
    expect(took(1000)).toBe("1.0 second");
    expect(knownWords(thing())).toBe("Opened in 0.4 seconds");
    expect(knownWords(thing({ kind: "files" }))).toBe("Loaded in 0.4 seconds");
    expect(knownWords(thing({ kind: "form", took_ms: 2340 }))).toBe("Worked in 2.3 seconds");
    expect(knownWords(DOMAIN)).toBe("Good until March 4, 2029");
    // The day the emails say, which are the server's: not the evening before, in New York.
    vi.stubEnv("TZ", "America/New_York");
    expect(knownWords({ ...DOMAIN, until: "2029-03-04T02:00:00+00:00" })).toBe("Good until March 4, 2029");
    vi.unstubAllEnvs();
    expect(knownWords(thing({ kind: "form", state: "nothing", took_ms: null }))).toMatch(/^There's nothing to try just now/);
    expect(knownWords(thing({ state: "new", took_ms: null }))).toBe("");
    expect(thingName(thing({ kind: "files" }))).toBe("The home page: its scripts and styles");
  });

  it("say how much of the time its home page was up", () => {
    const now = new Date("2029-12-31T12:00:00Z");
    expect(upWords({ up: 99.86, up_since: "2029-12-01T12:00:00Z" }, now)).toBe("Its home page was up 99.86% of the time in the last 30 days.");
    expect(upWords({ up: 100, up_since: "2029-12-20T12:00:00Z" }, now)).toBe("Its home page hasn't been down since December 20, 2029.");
    expect(upWords({ up: null, up_since: "2029-12-31T12:00:00Z" }, now)).toBe("");
  });

  it("show a page's path as it's typed, unless that would be another page", () => {
    expect(plainPath("/%C3%BCber-uns?a=b")).toBe("/über-uns?a=b");
    expect(plainPath("/100%25")).toBe("/100%25");
    expect(plainPath("/a%2Fb")).toBe("/a%2Fb");
    expect(plainPath("/%E0%A4%A")).toBe("/%E0%A4%A");
    for (const path of ["/hello%20", "/one%20two", "/a%0Ab", "/a%C2%A0", "/a%E2%80%8B"]) expect(plainPath(path)).toBe(path);
  });

  it("have one for each way a site can stand, and ask often only while it's looked at", () => {
    expect((["new", "good", "unsure", "soon", "broken", "nothing", "off"] as const).map((state) => standing(state).label)).toEqual([
      "Not looked at yet",
      "Works",
      "Couldn't tell",
      "Runs out soon",
      "Broken",
      "Nothing to try",
      "Switched off",
    ]);
    expect(askAgain(true)).toBeLessThan(askAgain(false));
  });
});

describe("the sites", () => {
  it("say how each stands, what's wrong, and when it was last looked at", async () => {
    const items = [
      site({ state: "broken", says: "The checkout doesn't work.", wrong: 3 }),
      site({ id: "2", name: "cafe.example", address: "https://cafe.example", looking: true }),
      site({ id: "3", name: "Studio", late: true }),
      site({ id: "4", name: "Away", unreached: true }),
    ];
    open({ [`GET ${API}`]: ok({ items, most: 50 }) });
    const table = await screen.findByRole("table", { name: "The sites that are watched, the ones in trouble first" });
    const [, broken, looking, late, unreached] = within(table).getAllByRole("row");
    expect(broken).toHaveTextContent("The checkout doesn't work.And 2 more things");
    expect(within(table).getByRole("link", { name: "The shop" })).toHaveAttribute("href", "/admin/watch/1");
    expect(looking).toHaveTextContent("Looking now…");
    // Its name is its address: said once.
    expect(looking?.textContent.match(/cafe\.example/g)).toHaveLength(1);
    expect(late).toHaveTextContent("which is too long ago");
    expect(unreached).toHaveTextContent("Nothing answered here the last time");
  });

  it("are asked for with an address, and one that's refused says why in the field", async () => {
    const { sent, all, router } = open({
      [`GET ${API}`]: ok({ items: [], most: 50 }),
      [`POST ${API}`]: refused(422, "site-watch.invalid", "No.", { "body.address": ["That isn't a site's address. Try example.com."] }),
    });
    expect(await screen.findByText("No site is watched yet")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Watch a site" }));
    const dialog = screen.getByRole("dialog", { name: "Watch a site" });
    const box = within(dialog).getByRole("textbox", { name: "Its address" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Watch it" }));
    expect(box).toHaveAccessibleDescription("Like example.com. Type the site's address.");
    await userEvent.type(box, "shop{Enter}");
    await waitFor(() => {
      expect(box).toHaveAccessibleDescription("Like example.com. That isn't a site's address. Try example.com.");
    });
    expect(box).toHaveFocus();
    all[`POST ${API}`] = ok({ id: "1" }, 201);
    await userEvent.type(box, ".example{Enter}");
    expect(await screen.findByRole("heading", { level: 1, name: "The shop" })).toBeVisible();
    expect(router.state.location.pathname).toBe("/admin/watch/1");
    expect(bodies(sent, `POST ${API}`)).toEqual([{ address: "shop" }, { address: "shop.example" }]);
  });

  it("stop at the most there can be", async () => {
    open({ [`GET ${API}`]: ok({ items: [site()], most: 1 }) });
    expect(await screen.findByText("That's all 1 there can be. Take one off the list to watch another.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Watch a site" })).toBeDisabled();
  });

  it("aren't said to be none when they couldn't be read", async () => {
    const { all } = open({ [`GET ${API}`]: refused(500, "kernel.internal_error", "Something broke on our side.") });
    expect(await screen.findByText("The sites couldn't be loaded.", {}, { timeout: 5000 })).toBeVisible();
    expect(screen.queryByText("No site is watched yet")).toBeNull();
    all[`GET ${API}`] = ok({ items: [site()], most: 50 });
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "The shop" })).toBeVisible();
  });

  it("have no place for whoever may not manage them", async () => {
    open({}, { permissions: [] });
    await waitFor(() => {
      expect(screen.queryByRole("heading", { level: 1, name: "Site watch" })).toBeNull();
    });
    expect(screen.queryByRole("link", { name: "Site watch" })).toBeNull();
  });
});

describe("a site opened", () => {
  it("says what's wrong and what puts it right, each thing, and what broke before", async () => {
    await one({ [`GET ${API}/1`]: ok(BAD) });
    const stands = screen.getByRole("region", { name: "How it stands" });
    expect(stands).toHaveTextContent("The checkout doesn't work.Try it on the site yourself.");
    expect(stands).toHaveTextContent("Its home page was up 99.86% of the time");
    const things = screen.getByRole("table", { name: "Each thing that's looked at on the site" });
    expect(within(things).getAllByRole("row")).toHaveLength(4);
    expect(within(things).getByRole("row", { name: /The checkout/ })).toHaveTextContent("Broken");
    const before = screen.getByRole("table", { name: "What broke on the site, what's still wrong first" });
    const [, still, over] = within(before).getAllByRole("row");
    expect(still).toHaveTextContent("Still wrong");
    expect(still).toHaveTextContent("2 hours so far");
    expect(over).toHaveTextContent("Over");
  });

  it("says when what it knows isn't all there is to know", async () => {
    await one({ [`GET ${API}/1`]: ok(opened({ late: true, own: true, has_forms: false, checks: [thing({ again: true })], up: null })) });
    const stands = screen.getByRole("region", { name: "How it stands" });
    expect(stands).toHaveTextContent("Nobody has looked at it for a while");
    expect(within(stands).getByRole("link", { name: "Open System" })).toHaveAttribute("href", "/admin/settings/system");
    expect(stands).toHaveTextContent("This is the site you’re on.");
    expect(stands).toHaveTextContent("Its forms aren’t tried");
    expect(stands).toHaveTextContent("When its domain runs out isn’t known here");
    expect(screen.getByRole("table", { name: /^Each thing/ })).toHaveTextContent("it’s tried once more in a minute");
  });

  it("says nothing is wrong there when nothing answered here", async () => {
    await one({ [`GET ${API}/1`]: ok(opened({ unreached: true })) });
    expect(screen.getByText("Nothing on the internet answered from here the last time")).toBeVisible();
  });

  it("is looked at now when that's asked for", async () => {
    const { sent, all } = await one();
    all[`POST ${API}/1/look`] = () => {
      all[`GET ${API}/1`] = ok(BAD);
      return ok(opened({ looking: true }), 202);
    };
    await userEvent.click(screen.getByRole("button", { name: "Look now" }));
    expect(await screen.findByRole("button", { name: "Looking…" })).toBeDisabled();
    expect(await screen.findByText("Try it on the site yourself.", {}, { timeout: 5000 })).toBeVisible();
    expect(screen.getByRole("button", { name: "Look now" })).toBeEnabled();
    expect(bodies(sent, `POST ${API}/1/look`)).toHaveLength(1);
  });

  it("has its name and pages changed, and each page that's refused is said", async () => {
    const { sent, all } = await one({
      [`PUT ${API}/1`]: refused(422, "site-watch.invalid", "No.", { "body.paths": ["“https://x.example” is on another site."] }),
    });
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    const dialog = screen.getByRole("dialog", { name: "Change what's watched" });
    const pages = within(dialog).getByRole("textbox", { name: "The pages to open" });
    expect(pages).toHaveValue("/shop\n/über-uns");
    await userEvent.type(pages, "\n\nhttps://x.example");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("“https://x.example” is on another site.")).toBeVisible();
    await userEvent.clear(pages);
    await userEvent.type(pages, "/bread");
    await userEvent.click(within(dialog).getByRole("switch", { name: "Watch it" }));
    const off = ok(opened({ on: false, state: "off", paths: ["/bread"], version: 4 }));
    all[`PUT ${API}/1`] = all[`GET ${API}/1`] = off;
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved. It isn't watched until you switch it on again.")).toBeVisible();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("Nobody is told when it breaks.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Look now" })).toBeNull();
    expect(bodies(sent, `PUT ${API}/1`).at(-1)).toEqual({ name: "The shop", paths: ["/bread"], on: false, version: 3 });
  });

  it("keeps what's typed when somebody else changed it first", async () => {
    await one({ [`PUT ${API}/1`]: refused(409, "site-watch.changed", "Somebody changed this while you had it open. Look at it again first.") });
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    const dialog = screen.getByRole("dialog");
    const name = within(dialog).getByRole("textbox", { name: "Its name" });
    await userEvent.type(name, " by the sea");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Somebody changed this while you had it open.");
    expect(name).toHaveValue("The shop by the sea");
  });

  /** A site somebody else saved meanwhile: a save at version 3 is refused, and one at 4 taken. */
  const overtaken = async (theirs: Partial<SiteOpened>) => {
    const found = await one();
    const now = opened({ version: 4, ...theirs });
    found.all[`GET ${API}/1`] = ok(now);
    found.all[`PUT ${API}/1`] = () => {
      const last = bodies(found.sent, `PUT ${API}/1`).at(-1) as { version: number };
      return last.version === 4 ? ok({ ...now, ...last, version: 5 }) : refused(409, "site-watch.changed", CHANGED);
    };
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Its name" }), " by the sea");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    return { ...found, dialog };
  };
  const CHANGED = "Somebody changed this while you had it open. Look at it again first.";

  it("takes what only somebody else changed, and saves the rest over it", async () => {
    const { sent } = await overtaken({ paths: ["/bread"], on: false });
    expect(await screen.findByText("Saved. It isn't watched until you switch it on again.")).toBeVisible();
    expect(bodies(sent, `PUT ${API}/1`).at(-1)).toEqual({ name: "The shop by the sea", paths: ["/bread"], on: false, version: 4 });
  });

  it("asks about a thing both changed, and saves what's chosen", async () => {
    const { sent, dialog } = await overtaken({ name: "The bakery", paths: ["/bread"] });
    const question = await within(dialog).findByRole("group", { name: "Saved by someone else since you opened it" });
    expect(within(question).getByRole("heading")).toHaveFocus();
    expect(question).toHaveTextContent("The bakery");
    expect(question).toHaveTextContent("The shop by the sea");
    expect(within(question).getAllByRole("group")).toHaveLength(1);
    // Put away, a save asks it again: nobody's is ever taken without a word.
    await userEvent.click(within(question).getByRole("button", { name: "Back to the form" }));
    expect(within(dialog).getByRole("textbox", { name: "Its name" })).toHaveValue("The shop by the sea");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await userEvent.click(await within(dialog).findByRole("radio", { name: "Use theirs" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Save with these choices" }));
    expect(await screen.findByText("Saved. It's being looked at now.")).toBeVisible();
    expect(bodies(sent, `PUT ${API}/1`).at(-1)).toEqual({ name: "The bakery", paths: ["/bread"], on: true, version: 4 });
  });

  it("holds the form still while it asks, so nothing is typed that nobody is asked about", async () => {
    const { dialog } = await overtaken({ name: "The bakery", paths: ["/bread"] });
    const question = await within(dialog).findByRole("group", { name: "Saved by someone else since you opened it" });
    const held = [within(dialog).getByRole("textbox", { name: "Its name" }), within(dialog).getByRole("textbox", { name: "The pages to open" }), within(dialog).getByRole("switch", { name: "Watch it" })];
    for (const each of held) expect(each).toBeDisabled();
    await userEvent.click(within(question).getByRole("button", { name: "Back to the form" }));
    for (const each of held) expect(each).toBeEnabled();
  });

  it("holds the form still while it saves, since it closes then", async () => {
    const { all } = await one();
    let answer: () => void = () => undefined;
    const saving = new Promise<void>((done) => {
      answer = done;
    });
    all[`PUT ${API}/1`] = async () => {
      await saving;
      return ok(opened({ version: 4, name: "The shop by the sea" }));
    };
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    const dialog = screen.getByRole("dialog");
    const name = within(dialog).getByRole("textbox", { name: "Its name" });
    await userEvent.type(name, " by the sea");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(name).toBeDisabled();
    answer();
    expect(await screen.findByText("Saved. It's being looked at now.")).toBeVisible();
  });

  it("asks about what was typed while the save was on its way too", async () => {
    const { sent, all } = await one();
    const theirs = opened({ version: 4, name: "The bakery", paths: ["/bread"] });
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    const dialog = screen.getByRole("dialog");
    const name = within(dialog).getByRole("textbox", { name: "Its name" });
    const pages = within(dialog).getByRole("textbox", { name: "The pages to open" });
    all[`PUT ${API}/1`] = () => {
      if ((bodies(sent, `PUT ${API}/1`).at(-1) as { version: number }).version === 4) return ok({ ...theirs, version: 5 });
      all[`GET ${API}/1`] = ok(theirs);
      fireEvent.change(name, { target: { value: "The shop by the lake" } });
      fireEvent.change(pages, { target: { value: "/cakes" } });
      return refused(409, "site-watch.changed", CHANGED);
    };
    await userEvent.type(name, " by the sea");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await userEvent.click(await within(dialog).findByRole("radio", { name: "Keep mine" }));
    expect(within(dialog).getByRole("group", { name: "Its name" })).toHaveTextContent("The shop by the sea");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(within(dialog).getAllByRole("radio", { name: "Use theirs" })).toHaveLength(2);
    });
    expect(within(dialog).getByRole("group", { name: "Its name" })).toHaveTextContent("The shop by the lake");
    expect(bodies(sent, `PUT ${API}/1`)).toHaveLength(1);
    for (const each of within(dialog).getAllByRole("radio", { name: "Use theirs" })) await userEvent.click(each);
    await userEvent.click(within(dialog).getByRole("button", { name: "Save with these choices" }));
    expect(await screen.findByText("Saved. It's being looked at now.")).toBeVisible();
    expect(bodies(sent, `PUT ${API}/1`).at(-1)).toEqual({ name: "The bakery", paths: ["/bread"], on: true, version: 4 });
  });

  it("never keeps another of yours than the one it showed", async () => {
    const { sent, all } = await one();
    const theirs = opened({ version: 4, name: "The bakery" });
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    const dialog = screen.getByRole("dialog");
    const name = within(dialog).getByRole("textbox", { name: "Its name" });
    all[`PUT ${API}/1`] = () => {
      if ((bodies(sent, `PUT ${API}/1`).at(-1) as { version: number }).version === 4) return ok({ ...theirs, version: 5 });
      all[`GET ${API}/1`] = ok(theirs);
      fireEvent.change(name, { target: { value: "The shop by the l" } });
      return refused(409, "site-watch.changed", CHANGED);
    };
    await userEvent.type(name, " by the sea");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await userEvent.click(await within(dialog).findByRole("radio", { name: "Keep mine" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Save with these choices" }));
    expect(bodies(sent, `PUT ${API}/1`)).toHaveLength(1);
    expect(within(dialog).getByRole("group", { name: "Its name" })).toHaveTextContent("The shop by the l");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save with these choices" }));
    expect(await screen.findByText("Saved. It's being looked at now.")).toBeVisible();
    expect(bodies(sent, `PUT ${API}/1`).at(-1)).toMatchObject({ name: "The shop by the l", version: 4 });
  });

  it("asks before what's typed is lost, however it's closed", async () => {
    const { sent, all } = await one();
    const change = async () => {
      await userEvent.click(screen.getByRole("button", { name: "Change" }));
      return screen.getByRole("dialog", { name: "Change what's watched" });
    };
    // Nothing typed: nothing asked.
    await change();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();

    const name = within(await change()).getByRole("textbox", { name: "Its name" });
    await userEvent.type(name, " by the sea");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    const question = () => screen.getByRole("dialog", { name: "You have changes that aren't saved" });
    await userEvent.click(within(question()).getByRole("button", { name: "Stay" }));
    expect(name).toHaveValue("The shop by the sea");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await userEvent.click(within(question()).getByRole("button", { name: "Leave without saving" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(bodies(sent, `PUT ${API}/1`)).toHaveLength(0);

    await userEvent.type(within(await change()).getByRole("textbox", { name: "Its name" }), "!");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    all[`PUT ${API}/1`] = ok(opened({ name: "The shop!", version: 4 }));
    await userEvent.click(within(question()).getByRole("button", { name: "Save and leave" }));
    expect(await screen.findByText("Saved. It's being looked at now.")).toBeVisible();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("asks before another page is opened over it too, and saves on the way", async () => {
    const { sent, all, router } = await one();
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Its name" }), "!");
    void router.navigate("/admin/watch");
    const question = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    expect(router.state.location.pathname).toBe("/admin/watch/1");
    all[`PUT ${API}/1`] = ok(opened({ name: "The shop!", version: 4 }));
    await userEvent.click(within(question).getByRole("button", { name: "Save and leave" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/watch");
    });
    expect(bodies(sent, `PUT ${API}/1`)).toHaveLength(1);
  });

  it("goes off the list with no word on what was typed", async () => {
    const { router } = await one({ [`DELETE ${API}/1`]: { status: 204 } });
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Its name" }), "!");
    await userEvent.click(screen.getByRole("button", { name: "Take it off the list" }));
    await userEvent.click(screen.getByRole("button", { name: "Take it off" }));
    expect(await screen.findByText("The shop is off the list.")).toBeVisible();
    expect(router.state.location.pathname).toBe("/admin/watch");
  });

  it("goes off the list once that's asked twice", async () => {
    const { sent, router } = await one({ [`DELETE ${API}/1`]: { status: 204 } });
    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    await userEvent.click(screen.getByRole("button", { name: "Take it off the list" }));
    const dialog = screen.getByRole("dialog", { name: "Take it off the list?" });
    expect(within(dialog).getByRole("heading", { name: "Take it off the list?" })).toHaveFocus();
    await userEvent.click(within(dialog).getByRole("button", { name: "Keep it" }));
    await userEvent.click(screen.getByRole("button", { name: "Take it off the list" }));
    expect(bodies(sent, `DELETE ${API}/1`)).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Take it off" }));
    expect(await screen.findByText("The shop is off the list.")).toBeVisible();
    expect(router.state.location.pathname).toBe("/admin/watch");
  });

  it("says so when it isn't there any more", async () => {
    open({ [`GET ${API}/1`]: refused(404, "site-watch.site_not_found", "That site isn't watched any more.") }, { path: "/admin/watch/1" });
    expect(await screen.findByText("That site isn't watched", {}, { timeout: 5000 })).toBeVisible();
    expect(screen.getByRole("link", { name: "All sites" })).toHaveAttribute("href", "/admin/watch");
  });
});
