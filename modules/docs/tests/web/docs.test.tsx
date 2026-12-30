/**
 * docs' web (`dev plans/contracts/docs.md` §2): a guide with its menu, its parts
 * and its foot, an address that moved, the search box, and the button that copies.
 * Every answer comes from a fetch that answers by method and path.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp } from "@/kernel/testing";

import type { DocsMenu, Guide } from "../../web/api";
import docs from "../../web/module.web";
import { CodeBlock } from "../../web/public";
import { REST_MS, guidesOf } from "../../web/reads";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer)>;

const MENU = "GET /api/docs/menu";
const PAGE = "GET /api/docs/page";
const SEARCH = "GET /api/kernel/search";

const SECTIONS: DocsMenu = {
  sections: [
    {
      title: "Start here",
      pages: [
        { title: "Install", path: "/docs/install", pages: [] },
        { title: "Your first cup", path: "/docs/first-cup", pages: [] },
      ],
    },
    {
      title: "Parts",
      pages: [{ title: "All the parts", path: "/docs/parts", pages: [{ title: "Whistle", path: "/docs/parts/whistle" }] }],
    },
  ],
};

function guide(overrides: Partial<Guide> = {}): Guide {
  return {
    path: "/docs/install",
    title: "Install Kettle",
    summary: "You set it up once.",
    badge: null,
    tone: "neutral",
    detail: null,
    wide: false,
    contents: [{ id: "need", title: "What you need" }],
    parts: [
      { kind: "heading", level: 2, id: "need", title: "What you need" },
      { kind: "words", html: "<p>A kettle with a <strong>USB port</strong>.</p>" },
    ],
    next: { title: "Your first cup", path: "/docs/first-cup" },
    edit: "https://example.com/edit/install.md",
    ...overrides,
  };
}

function problem(status: number, code: string): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Not now.", code } };
}

/** The guide asked for, or the module's 404. */
function guides(...all: Guide[]): (request: Request) => Answer {
  return (request) => {
    const path = new URL(request.url).searchParams.get("path");
    const found = all.find((each) => each.path === path);
    return found ? { status: 200, body: found } : problem(404, "docs.page_not_found");
  };
}

function routed(answers: Answers) {
  const sent: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => {
      const url = new URL(request.url);
      sent.push(url);
      const all: Answers = { [MENU]: { status: 200, body: SECTIONS }, ...answers };
      const found = all[`${request.method} ${url.pathname}`];
      if (!found) return Promise.reject(new TypeError("Failed to fetch"));
      const answer = typeof found === "function" ? found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return Promise.resolve(new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } }));
    }),
  );
  return sent;
}

/** The menu beside the guide: the phone's, in "All docs pages", comes first. */
async function menu(): Promise<HTMLElement> {
  const beside = (await screen.findAllByRole("navigation", { name: "Docs" })).at(-1);
  if (!beside) throw new Error("No menu.");
  return beside;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("a guide", () => {
  it("shows its words, where it is in the menu, what's on it, and what's next", async () => {
    routed({ [PAGE]: guides(guide()) });
    renderApp({ path: "/docs/install", modules: [docs] });

    expect(await screen.findByRole("heading", { level: 1, name: "Install Kettle" })).toBeInTheDocument();
    expect(screen.getByText("You set it up once.")).toBeInTheDocument();
    expect(screen.getByText("USB port").tagName).toBe("STRONG");
    expect(screen.getByRole("heading", { level: 2, name: "What you need" })).toHaveAttribute("id", "need");
    const beside = await menu();
    expect(within(beside).getByRole("link", { name: "Install" })).toHaveAttribute("aria-current", "page");
    expect(within(beside).getByRole("link", { name: "Your first cup" })).not.toHaveAttribute("aria-current");
    const places = screen.getByRole("navigation", { name: "On this page" });
    expect(within(places).getByRole("link", { name: "What you need" })).toHaveAttribute("href", "#need");
    expect(screen.getByRole("link", { name: "Next: Your first cup" })).toHaveAttribute("href", "/docs/first-cup");
    expect(screen.getByRole("link", { name: "Suggest a change to this page" })).toHaveAttribute("href", "https://example.com/edit/install.md");
  });

  it("opens a folder in the menu only while the reader is in it", async () => {
    routed({
      [PAGE]: guides(guide(), guide({ path: "/docs/parts/whistle", title: "Whistle", badge: "Stable", tone: "success", detail: "Version 0.1.14", contents: [], next: null, edit: null })),
    });
    const first = renderApp({ path: "/docs/install", modules: [docs] });
    await screen.findByRole("heading", { level: 1, name: "Install Kettle" });
    expect(within(await menu()).queryByRole("link", { name: "Whistle" })).not.toBeInTheDocument();
    first.unmount();

    renderApp({ path: "/docs/parts/whistle", modules: [docs] });
    expect(await screen.findByRole("heading", { level: 1, name: "Whistle" })).toBeInTheDocument();
    expect(within(await menu()).getByRole("link", { name: "Whistle" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Stable")).toBeInTheDocument();
    expect(screen.getByText("Version 0.1.14")).toBeInTheDocument();
    // Nothing on it to list, nothing after it, and nowhere to suggest a change.
    expect(screen.queryByRole("navigation", { name: "On this page" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Next:/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Suggest a change to this page" })).not.toBeInTheDocument();
  });

  it("draws every kind of part", async () => {
    routed({
      [PAGE]: guides(
        guide({
          parts: [
            { kind: "heading", level: 3, id: "deeper", title: "Deeper" },
            { kind: "code", language: "bash", code: "kettle boil" },
            { kind: "picture", src: "/shots/bowl.svg", alt: "A bowl", caption: "Drawn.", width: 900, height: 600 },
            { kind: "say", text: "Boil some water.\n\nThen stop." },
            { kind: "note", careful: true, parts: [{ kind: "words", html: "<p>Fill it first.</p>" }] },
            { kind: "note", careful: false, parts: [{ kind: "words", html: "<p>Any water will do.</p>" }] },
            {
              kind: "tabs",
              label: "Your computer",
              tabs: [
                { title: "Windows", parts: [{ kind: "code", language: "", code: "kettle add --port COM3" }] },
                { title: "Mac or Linux", parts: [{ kind: "words", html: "<p>Save a file.</p>" }] },
              ],
            },
            {
              kind: "choose",
              yes: { id: "use-it-when", title: "Use it when", html: "<ul><li>You're next door</li></ul>" },
              no: { id: "or-not", title: "Pick something else when", html: "<ul><li>Someone's asleep</li></ul>" },
            },
            { kind: "rows", rows: [{ title: "For the cat", html: "<p>Nothing.</p>" }] },
          ],
        }),
      ),
    });
    renderApp({ path: "/docs/install", modules: [docs] });

    expect(await screen.findByRole("heading", { level: 3, name: "Deeper" })).toHaveAttribute("id", "deeper");
    expect(screen.getByText("kettle boil").tagName).toBe("CODE");
    expect(screen.getByRole("img", { name: "A bowl" })).toHaveAttribute("src", "/shots/bowl.svg");
    expect(screen.getByRole("figure")).toHaveTextContent("Drawn.");
    expect(screen.getByText("Boil some water.").parentElement).toHaveTextContent("Then stop.");
    const [careful, note] = screen.getAllByRole("note");
    expect(careful).toHaveTextContent("CarefulFill it first.");
    expect(note).toHaveTextContent("NoteAny water will do.");
    const tabs = screen.getByRole("tablist", { name: "Your computer" });
    expect(screen.getByText("kettle add --port COM3")).toBeInTheDocument();
    await userEvent.click(within(tabs).getByRole("tab", { name: "Mac or Linux" }));
    expect(screen.getByRole("tabpanel", { name: "Mac or Linux" })).toHaveTextContent("Save a file.");
    expect(screen.getByRole("region", { name: "Use it when" })).toHaveTextContent("You're next door");
    expect(screen.getByRole("region", { name: "Pick something else when" })).toHaveTextContent("Someone's asleep");
    expect(screen.getByText("For the cat").tagName).toBe("DT");
  });

  it("goes on to the address a guide has now", async () => {
    const now = guide();
    const sent = routed({ [PAGE]: (request) => (new URL(request.url).searchParams.get("path") === "/docs/setup" ? { status: 200, body: now } : guides(now)(request)) });
    renderApp({ path: "/docs/setup#need", modules: [docs] });

    expect(await screen.findByRole("heading", { level: 1, name: "Install Kettle" })).toBeInTheDocument();
    expect(sent.filter((url) => url.pathname === "/api/docs/page").map((url) => url.searchParams.get("path"))).toEqual(["/docs/setup", "/docs/install"]);
    expect(within(await menu()).getByRole("link", { name: "Install" })).toHaveAttribute("aria-current", "page");
  });

  it("says there's no page at an address with no guide", async () => {
    routed({ [PAGE]: guides() });
    renderApp({ path: "/docs/nothing", modules: [docs] });

    expect(await screen.findByRole("heading", { level: 1, name: /not found|no page/i })).toBeInTheDocument();
  });

  it("offers another try when the guide won't come, and keeps the menu", async () => {
    let down = true;
    routed({ [PAGE]: (request) => (down ? problem(503, "kernel.unavailable") : guides(guide())(request)) });
    renderApp({ path: "/docs/install", modules: [docs] });

    const again = await screen.findByRole("button", { name: "Try again" });
    expect(within(await menu()).getByRole("link", { name: "Your first cup" })).toBeInTheDocument();
    down = false;
    await userEvent.click(again);
    expect(await screen.findByRole("heading", { level: 1, name: "Install Kettle" })).toBeInTheDocument();
  });

  it("is read though its menu won't come", async () => {
    routed({ [PAGE]: guides(guide()), [MENU]: problem(503, "kernel.unavailable") });
    renderApp({ path: "/docs/install", modules: [docs] });

    expect(await screen.findByRole("heading", { level: 1, name: "Install Kettle" })).toBeInTheDocument();
  });
});

describe("Docs in the header", () => {
  it("is there while the site has a guide", async () => {
    routed({ [PAGE]: guides(guide()) });
    renderApp({ path: "/docs/install", modules: [docs] });

    expect(await screen.findByRole("link", { name: "Docs" })).toHaveAttribute("href", "/docs");
  });

  it("isn't while it has none", async () => {
    routed({ [PAGE]: guides(), [MENU]: { status: 200, body: { sections: [] } } });
    renderApp({ path: "/docs", modules: [docs] });

    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("link", { name: "Docs" })).not.toBeInTheDocument();
  });
});

describe("the search box", () => {
  const hit = { type: "docs.page", id: "1", title: "Whistle", path: "/docs/parts/whistle", snippet: "Three notes, set with a dial.", published_at: null };

  it("finds a guide by its name at once, then by what it says, and goes to one", async () => {
    const sent = routed({
      [PAGE]: guides(guide(), guide({ path: "/docs/parts/whistle", title: "Whistle", contents: [], next: null })),
      [SEARCH]: { status: 200, body: { items: [hit], next_cursor: null } },
    });
    renderApp({ path: "/docs/install", modules: [docs] });
    const box = await screen.findByRole("searchbox", { name: "Search the docs" });

    await userEvent.type(box, "cup");
    expect(screen.getByRole("link", { name: "Your first cup" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Docs" })).not.toBeInTheDocument();
    const found = await screen.findByRole("link", { name: /^Whistle/ }, { timeout: REST_MS * 8 });
    expect(found).toHaveTextContent("Three notes, set with a dial.");
    expect(screen.getByText("2 guides")).toBeInTheDocument();
    const asked = sent.filter((url) => url.pathname === "/api/kernel/search");
    expect(asked.map((url) => [url.searchParams.get("q"), url.searchParams.get("type")])).toEqual([["cup", "docs.page"]]);

    await userEvent.click(found);
    expect(await screen.findByRole("heading", { level: 1, name: "Whistle" })).toBeInTheDocument();
    expect(await menu()).toBeInTheDocument();
  });

  it("goes to the first one on Enter, and Escape brings the menu back", async () => {
    routed({ [PAGE]: guides(guide(), guide({ path: "/docs/first-cup", title: "Your first cup" })) });
    renderApp({ path: "/docs/install", modules: [docs] });
    const box = await screen.findByRole("searchbox", { name: "Search the docs" });

    await userEvent.type(box, "zz{Enter}");
    expect(screen.getByText("No guide says that.")).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(box).toHaveValue("");
    expect(await menu()).toBeInTheDocument();
    await userEvent.type(box, "first{Enter}");
    expect(await screen.findByRole("heading", { level: 1, name: "Your first cup" })).toBeInTheDocument();
  });

  it("still finds names when the site won't search", async () => {
    routed({ [PAGE]: guides(guide()), [SEARCH]: problem(429, "kernel.too_many_requests") });
    renderApp({ path: "/docs/install", modules: [docs] });

    await userEvent.type(await screen.findByRole("searchbox", { name: "Search the docs" }), "whist");
    expect(await screen.findByText("1 guide")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("link", { name: "Whistle" })).toHaveAttribute("href", "/docs/parts/whistle");
    });
  });

  it("says so when the search didn't go through and no name matches", async () => {
    routed({ [PAGE]: guides(guide()), [SEARCH]: problem(503, "kernel.unavailable") });
    renderApp({ path: "/docs/install", modules: [docs] });

    await userEvent.type(await screen.findByRole("searchbox", { name: "Search the docs" }), "oolong");
    expect(await screen.findByText("That search didn't go through. Try again in a moment.", {}, { timeout: REST_MS * 8 })).toBeInTheDocument();
    expect(screen.queryByText("No guide says that.")).not.toBeInTheDocument();
  });

  it("asks for as many as the site gives at once, and says when there are more", async () => {
    const hits = Array.from({ length: 50 }, (_, n) => ({ ...hit, id: String(n), title: `Tea ${String(n)}`, path: `/docs/tea-${String(n)}` }));
    const sent = routed({ [PAGE]: guides(guide()), [SEARCH]: { status: 200, body: { items: hits, next_cursor: "0.1:docs.page:x" } } });
    renderApp({ path: "/docs/install", modules: [docs] });

    await userEvent.type(await screen.findByRole("searchbox", { name: "Search the docs" }), "oolong");
    expect(await screen.findByText("The first 50 guides. Add a word to narrow it down.", {}, { timeout: REST_MS * 8 })).toBeInTheDocument();
    expect(sent.find((url) => url.pathname === "/api/kernel/search")?.searchParams.get("limit")).toBe("50");
  });

  it("knows every guide the menu names", () => {
    expect(guidesOf(SECTIONS.sections).map((each) => each.path)).toEqual(["/docs/install", "/docs/first-cup", "/docs/parts", "/docs/parts/whistle"]);
  });
});

describe("the Copy button", () => {
  it("copies the code as it's written, and says so", async () => {
    const user = userEvent.setup();
    render(<CodeBlock code={'pip install "kettle[usb]"\nkettle boil'} what="Copy the command" />);

    await user.click(screen.getByRole("button", { name: "Copy the command" }));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe('pip install "kettle[usb]"\nkettle boil');
  });

  it("selects the code when the browser won't let the page copy", async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new DOMException("No", "NotAllowedError"));
    render(<CodeBlock code="kettle boil" />);

    await user.click(screen.getByRole("button", { name: "Copy" }));
    expect(await screen.findByRole("button", { name: "Selected" })).toBeInTheDocument();
    expect(getSelection()?.toString()).toBe("kettle boil");
    expect(screen.getByRole("status")).toHaveTextContent("copy it with your keyboard");
  });
});
