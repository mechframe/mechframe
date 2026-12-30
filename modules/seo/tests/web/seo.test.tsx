/**
 * SEO's admin page (`dev plans/contracts/seo.md` §2): how the site stands in words, what
 * the whole site says of itself, the rule that makes pictures and the colours it sends,
 * the list with its filter in the address, and a page opened, with what each fault says.
 * Every answer comes from a fetch that answers by method and path.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import {
  FAULTS,
  FAULT_KEYS,
  READ,
  WRITE,
  crumbs,
  fixWords,
  isShow,
  readyWords,
  themeColours,
  type PageView,
  type Site,
} from "../../web/api";
import seo from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const SITE = "GET /api/seo/admin/site";
const LIST = "GET /api/seo/admin/pages";
const LOOK = "POST /api/seo/admin/look";
const RULE = "PUT /api/seo/admin/pictures/rule";
const MAKE = "PUT /api/seo/admin/pictures";
const OFF = "DELETE /api/seo/admin/pictures";
const COLOURS = { ground: "#f3f3f1", ink: "#2c2b28", accent: "#c93a0c" };
const PICTURE = "https://files.example/seo/1.png";

function view(overrides: Partial<PageView> = {}): PageView {
  return {
    path: "/blog/bread",
    url: "https://studio.example/blog/bread",
    owner: "blog",
    owner_name: "Blog",
    kind: "page",
    status: 200,
    moved_to: null,
    title: "Slow bread",
    description: "Two days, four ingredients.",
    image: null,
    image_from: null,
    words: 812,
    unsaid: 0,
    faults: [],
    same_title_as: [],
    same_description_as: [],
    editor: "/admin/blog/1",
    drawable: true,
    looked_at: "2029-12-30T07:40:00+00:00",
    ...overrides,
  };
}

function site(overrides: Partial<Site> = {}, pictures: Partial<Site["pictures"]> = {}): Site {
  return {
    name: "Example Studio",
    url: "https://studio.example",
    looked: { at: "2029-12-30T07:40:00+00:00", running: false, failed: null, left_out: 0 },
    pages: 42,
    ready: 36,
    faults: { picture: 1200, title: 2 },
    hidden: false,
    description: "A small kitchen.",
    card_image: null,
    logo: "https://files.example/logo.png",
    crawlers: true,
    pictures: { on: false, colours: COLOURS, made: 0, waiting: 0, can: true, ...pictures },
    ...overrides,
  };
}

const ok = (body: unknown): Answer => ({ status: 200, body });
const list = (...items: PageView[]): Answer => ok({ items, next_cursor: null });

function refused(status: number, code: string, detail: string): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code } };
}

type Sent = { asked: string; search: string; body: unknown };

function routed(answers: Answers): Sent[] {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname, search } = new URL(request.url);
      const asked = `${request.method} ${pathname}`;
      const words = request.method === "GET" ? "" : await request.clone().text();
      sent.push({ asked, search: decodeURIComponent(search), body: words ? (JSON.parse(words) as unknown) : undefined });
      const found = answers[asked];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

function open(answers: Answers = {}, { permissions = [READ, WRITE], path = "/admin/seo" }: { permissions?: string[]; path?: string } = {}) {
  const sent = routed({ [SITE]: ok(site()), [LIST]: list(view()), ...answers });
  renderApp({ path, modules: [seo], session: testUser({ roles: ["member", "editor"], second_factor: true, permissions }) });
  return sent;
}

const table = async (): Promise<HTMLElement> => screen.findByRole("table", { name: "The site's pages, the ones that need a look first" });
const asks = (sent: Sent[], asked: string): Sent[] => sent.filter((each) => each.asked === asked);

async function opened(page: PageView, answers: Answers = {}, options = {}): Promise<{ sent: Sent[]; dialog: HTMLElement }> {
  const sent = open({ [LIST]: list(page), ...answers }, options);
  await userEvent.click(await within(await table()).findByRole("button", { name: `See how it looks: ${page.title ?? page.path}` }));
  return { sent, dialog: await screen.findByRole("dialog") };
}

/** The theme's three tokens as the page would have them; the tests' own page has no CSS. */
function themed(accent = COLOURS.accent): void {
  const root = document.documentElement.style;
  root.setProperty("--mf-color-surface", ` ${COLOURS.ground.toUpperCase()}`);
  root.setProperty("--mf-color-text-strong", COLOURS.ink);
  root.setProperty("--mf-color-accent", accent);
}

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.useRealTimers();
  document.documentElement.removeAttribute("style");
  vi.unstubAllGlobals();
});

describe("the words", () => {
  it("count the pages, one or many", () => {
    expect(readyWords(site())).toBe("36 of 42 pages are ready. 6 need a look.");
    expect(readyWords(site({ pages: 1204, ready: 1203 }))).toBe("1,203 of 1,204 pages are ready. 1 needs a look.");
    expect(readyWords(site({ pages: 5, ready: 1 }))).toBe("1 of 5 pages is ready. 4 need a look.");
    expect(readyWords(site({ pages: 1, ready: 0 }))).toBe("0 of 1 page are ready. 1 needs a look.");
    expect(readyWords(site({ pages: 42, ready: 42 }))).toBe("All 42 pages are ready.");
    expect(readyWords(site({ pages: 1, ready: 1 }))).toBe("The site's one page is ready.");
    expect(readyWords(site({ pages: 0, ready: 0 }))).toBe("The site lists no pages yet.");
  });

  it("say where a page is, as a result does", () => {
    expect(crumbs("https://studio.example/blog/caf%C3%A9")).toBe("studio.example › blog › café");
    expect(crumbs("https://studio.example/")).toBe("studio.example");
    expect(crumbs("https://studio.example/100%")).toBe("studio.example › 100%");
  });

  it("send a page with no editor to the site's code, but for what's fixed elsewhere", () => {
    const code = view({ editor: null });
    expect(fixWords(view(), "title")).toBe(FAULTS.title.fix);
    expect(fixWords(code, "title")).toMatch(/written in the site's own code/);
    expect(fixWords(code, "picture")).toBe("Make one here, or give the whole site one in Settings.");
    expect(fixWords(code, "closed")).toBe(FAULTS.closed.fix);
  });

  it("say why of every fault, and what became of a page that doesn't open", () => {
    for (const fault of FAULT_KEYS) expect(FAULTS[fault].why(view({ same_title_as: ["/a"], same_description_as: ["/b"] }))).toMatch(/\.$/);
    expect(FAULTS.closed.why(view({ kind: "moved", status: 301, moved_to: "/new" }))).toContain("moved to /new");
    expect(FAULTS.closed.why(view({ kind: "none", status: 404 }))).toContain("no such page (404)");
    expect(FAULTS.closed.why(view({ kind: "failed", status: 500 }))).toContain("breaks (500)");
    expect(FAULTS.closed.why(view({ kind: "closed", status: 200 }))).toContain("isn't a public page");
    expect(FAULTS.same_title.why(view({ same_title_as: ["/a", "/b", "/c"] }))).toContain("/a, /b and /c");
    expect(FAULTS.alt.why(view({ unsaid: 1 }))).toContain("A picture on it says nothing to someone who can't see it");
  });

  it("take a filter only from the ones there are", () => {
    expect([isShow("title"), isShow("ready"), isShow("toString"), isShow(null)]).toEqual([true, true, false, false]);
  });
});

describe("the theme's colours", () => {
  it("are read as the picture takes them, or not at all", () => {
    themed("#C30");
    expect(themeColours(document.documentElement)).toEqual({ ...COLOURS, accent: "#cc3300" });
    document.documentElement.style.setProperty("--mf-color-accent", "oklch(60% 0.2 40)");
    expect(themeColours(document.documentElement)).toBeNull();
  });
});

describe("how the site stands", () => {
  it("says how many are ready, and what the whole site leans on", async () => {
    open();
    expect(await screen.findByText("36 of 42 pages are ready. 6 need a look.")).toBeInTheDocument();
    const said = screen.getAllByRole("definition").map((each) => each.textContent);
    expect(said[0]).toMatch(/^Welcome/);
    expect(said[1]).toBe("SetA small kitchen.");
    expect(said[2]).toMatch(/^Missing/);
    // Settings › Site isn't an editor's to open.
    expect(screen.queryByRole("link", { name: "Change these in Settings" })).not.toBeInTheDocument();
  });

  it("says a site that's being built asks search engines to stay away, and how that ends", async () => {
    open({ [SITE]: ok(site({ hidden: true })) }, { permissions: [READ, WRITE, "kernel.settings.manage"] });
    expect(await screen.findByText("Asked to stay away")).toBeInTheDocument();
    expect(screen.getByText(/turn ROBOTS_NOINDEX off/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Change these in Settings" })).toHaveAttribute("href", "/admin/settings");
  });

  it("starts with a button, and reads the pages again once the first look is done", async () => {
    let looked = false;
    const never = site({ looked: { at: null, running: false, failed: null, left_out: 0 }, pages: 0, ready: 0, faults: {} });
    const sent = open({
      [SITE]: () => ok(looked ? site() : never),
      [LIST]: () => (looked ? list(view()) : list()),
      [LOOK]: () => {
        looked = true;
        return { status: 202, body: { ...never, looked: { ...never.looked, running: true } } };
      },
    });
    expect(await screen.findByText("Nobody has looked at the site yet.")).toBeInTheDocument();
    expect(await screen.findByText("Look at the site, and its pages show here.")).toBeInTheDocument();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTimeAsync }).click(screen.getByRole("button", { name: "Look at the site" }));
    expect(await screen.findByRole("button", { name: "Looking…" })).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(3_000));
    expect(await screen.findByText("36 of 42 pages are ready. 6 need a look.")).toBeInTheDocument();
    expect(await screen.findByRole("rowheader", { name: /Slow bread/ })).toBeInTheDocument();
    expect(asks(sent, LOOK)).toHaveLength(1);
  });

  it("says when its jobs can't read the pages, when a look broke, and when there were more", async () => {
    const failing = (failed: "not_served" | "error"): Answer => ok(site({ looked: { at: null, running: false, failed, left_out: 1 } }));
    open({ [SITE]: failing("not_served") });
    expect(await screen.findByText("The site's jobs can't read its pages")).toBeInTheDocument();
    expect(screen.getByText(/^1 more page is listed/)).toBeInTheDocument();
    vi.unstubAllGlobals();
    open({ [SITE]: failing("error") });
    expect(await screen.findByText("The last look broke before it finished")).toBeInTheDocument();
  });
});

describe("the pictures", () => {
  it("are made for every page in the site's own colours, by one switch", async () => {
    themed("#112233");
    const sent = open({ [RULE]: ok(site({}, { on: true, waiting: 4 })) });
    await userEvent.click(await screen.findByRole("switch", { name: /Make one for every page/ }));
    expect(await screen.findByText("Making 4 more…")).toBeInTheDocument();
    expect(asks(sent, RULE)[0]?.body).toEqual({ on: true, colours: { ...COLOURS, accent: "#112233" } });
  });

  it("offer to be drawn again once the site's colours have changed", async () => {
    themed("#112233");
    const sent = open({ [SITE]: ok(site({}, { on: true, made: 1 })), [RULE]: ok(site({}, { on: true, colours: { ...COLOURS, accent: "#112233" } })) });
    expect(await screen.findByText("1 page has a picture made here.")).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Draw them again" }));
    await waitFor(() => {
      expect(asks(sent, RULE)).toHaveLength(1);
    });
  });

  it("are read again once they're drawn again, though there are no more of them than before", async () => {
    let drawn = false;
    const both = (waiting: number): Answer => ok(site({}, { on: true, made: 1, waiting }));
    const page = (): Answer => list(view({ image: drawn ? "https://files.example/seo/2.png" : PICTURE, image_from: "made" }));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const sent = open({ [SITE]: () => both(drawn ? 0 : 1), [LIST]: page });
    expect(await screen.findByText("Making 1 more…")).toBeInTheDocument();
    await table();
    const before = asks(sent, LIST).length;
    drawn = true;
    await act(() => vi.advanceTimersByTimeAsync(3_000));
    await waitFor(() => {
      expect(asks(sent, LIST).length).toBeGreaterThan(before);
    });
  });

  it("say so when the site has nowhere to keep them, and aren't a reader's to turn on", async () => {
    open({ [SITE]: ok(site({}, { can: false })) });
    expect(await screen.findByText(/no public bucket to keep pictures in/)).toBeInTheDocument();
    expect(screen.getByRole("switch")).toBeDisabled();
    document.body.replaceChildren();
    open({}, { permissions: [READ] });
    expect(await screen.findByRole("switch")).toBeDisabled();
  });
});

describe("the pages", () => {
  it("say what each needs, and filter by it from the address", async () => {
    const sent = open({ [LIST]: list(view({ faults: ["title", "picture"], title: null }), view({ path: "/b", owner: "site" })) }, { path: "/admin/seo?show=title" });
    const [first, second] = within(await table()).getAllByRole("row").slice(1);
    expect(first).toHaveTextContent("(No title)/blog/breadNo titleNo pictureBlog");
    expect(second).toHaveTextContent("ReadyThe site");
    expect(asks(sent, LIST)[0]?.search).toBe("?show=title");
    const which = screen.getByRole("combobox", { name: "Which pages" });
    expect(which).toHaveValue("title");
    expect(within(which).getAllByRole("option").map((each) => each.textContent)).toEqual([
      "Every page",
      "The ones that need a look",
      "The ones that are ready",
      "No title (2)",
      "No picture (1,200)",
    ]);
    await userEvent.selectOptions(which, "ready");
    await waitFor(() => {
      expect(asks(sent, LIST).at(-1)?.search).toBe("?show=ready");
    });
  });

  it("are searched by title or address, and say when nothing's there", async () => {
    const sent = open({ [LIST]: (request) => (new URL(request.url).searchParams.has("q") ? list() : list(view())) });
    const box = await screen.findByRole("searchbox", { name: "Search by title or address" });
    await userEvent.type(box, "knives{Enter}");
    expect(await screen.findByText("Nothing here for “knives”.")).toBeInTheDocument();
    expect(asks(sent, LIST).at(-1)?.search).toBe("?q=knives");
    await userEvent.clear(box);
    expect(await screen.findByRole("rowheader", { name: /Slow bread/ })).toBeInTheDocument();
  });

  it("keep what's shown when the next ones can't be read", async () => {
    let fails = true;
    open({
      [LIST]: (request) => {
        if (!new URL(request.url).searchParams.has("cursor")) return ok({ items: [view()], next_cursor: "abc" });
        return fails ? refused(500, "kernel.internal", "Something went wrong.") : list(view({ path: "/b", title: "Knives" }));
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText(/^The other pages/)).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: /Slow bread/ })).toBeInTheDocument();
    fails = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("rowheader", { name: /Knives/ })).toBeInTheDocument();
  });

  it("stay when how the site stands can't be read", async () => {
    open({ [SITE]: refused(500, "kernel.internal", "Something went wrong.") });
    expect(await screen.findByRole("rowheader", { name: /Slow bread/ })).toBeInTheDocument();
    expect(await screen.findByText(/^How the site stands/)).toBeInTheDocument();
  });
});

describe("a page opened", () => {
  it("shows how it looks, what to fix and where", async () => {
    const { dialog } = await opened(view({ description: null, faults: ["description", "alt"], unsaid: 2, image: PICTURE, image_from: "site" }));
    expect(within(dialog).getByText("studio.example › blog › bread")).toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: "2 things to fix" })).toBeInTheDocument();
    expect(within(dialog).getAllByRole("listitem")[1]).toHaveTextContent("2 pictures on it say nothing");
    expect(within(dialog).getByText("The site's picture, since the page has none of its own.")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Edit it" })).toHaveAttribute("href", "/admin/blog/1");
    expect(within(dialog).getByRole("link", { name: "See the page" })).toHaveAttribute("href", "/blog/bread");
  });

  it("makes a picture, shows it, and takes it off", async () => {
    themed();
    const bare = view({ faults: ["picture"] });
    const { sent, dialog } = await opened(bare, { [MAKE]: ok(view({ image: PICTURE, image_from: "made" })), [OFF]: ok(bare) });
    await userEvent.click(within(dialog).getByRole("button", { name: "Make a picture" }));
    expect(await within(dialog).findByRole("img", { name: "The picture it's shared with" })).toHaveAttribute("src", PICTURE);
    expect(within(dialog).getByRole("heading", { name: "Nothing to fix" })).toBeInTheDocument();
    expect(asks(sent, MAKE)[0]?.body).toEqual({ path: "/blog/bread", colours: COLOURS });
    await userEvent.click(within(dialog).getByRole("button", { name: "Take the picture off" }));
    expect(await within(dialog).findByText("No picture", { selector: ".mf-seo-shared-picture" })).toBeInTheDocument();
    expect(asks(sent, OFF)[0]?.search).toBe("?path=/blog/bread");
  });

  it("says why when it can't, and stays open", async () => {
    const { dialog } = await opened(view(), { [MAKE]: refused(409, "seo.has_picture", "This page has a picture of its own.") });
    await userEvent.click(within(dialog).getByRole("button", { name: "Make a picture" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("This page has a picture of its own.");
    expect(within(dialog).getByRole("button", { name: "Make a picture" })).toBeEnabled();
  });

  it("offers no picture where none can be, or to someone who may only look", async () => {
    const { dialog } = await opened(view({ drawable: false }));
    expect(within(dialog).getByText("No picture can be drawn from this title")).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Make a picture" })).not.toBeInTheDocument();
    document.body.replaceChildren();
    const reader = await opened(view({ image: PICTURE, image_from: "made" }), {}, { permissions: [READ] });
    expect(within(reader.dialog).queryByRole("button", { name: /picture/ })).not.toBeInTheDocument();
    expect(within(reader.dialog).getByRole("button", { name: "Look again" })).toBeInTheDocument();
  });

  it("of one that doesn't open, shows no preview and no way to it", async () => {
    const { dialog } = await opened(view({ kind: "none", status: 404, title: null, url: null, editor: null, faults: ["closed"], drawable: false }));
    expect(within(dialog).queryByText("On Google, about like this")).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("link", { name: "See the page" })).not.toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: "One thing to fix" })).toBeInTheDocument();
  });
});
