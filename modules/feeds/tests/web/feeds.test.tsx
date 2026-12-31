/**
 * feeds' admin page (`dev plans/contracts/feeds.md` §2): the addresses, copied; a kind put
 * in or taken out, how much is said and how many, each saved as it's made, one after the
 * other; and one that somebody else changed first. Every answer comes from a fetch that
 * answers by method.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { FEEDS, MANAGE, PAGE, chosen, sizes, turned, type FeedsSave, type FeedsView, type KindView } from "../../web/api";
import feeds from "../../web/module.web";

type Answer = { status: number; body: unknown };

const SITE = "https://studio.example";
const kind = (type: string, name: string, on = true, newest: KindView["newest"] = null): KindView => {
  const [module = ""] = type.split(".");
  return { type, name, module, on, url: `${SITE}/feed/${module}`, newest };
};
const view = (more: Partial<FeedsView> = {}): FeedsView => ({
  version: 3,
  url: `${SITE}/feed`,
  kinds: [
    kind("discography.release", "Albums"),
    kind("pages.page", "Pages", false),
    kind("blog.post", "Posts", true, { title: "Spring menu", url: `${SITE}/blog/spring-menu`, at: "2029-12-30T07:40:00+00:00" }),
  ],
  whole: true,
  most: 20,
  ...more,
});
const refused = (status: number, code: string, detail: string): Answer => ({
  status,
  body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code },
});

/** Opens the page on a site that keeps what's saved; `answer` may refuse a save instead. */
function open(start: FeedsView = view(), answer: (sent: FeedsSave, held: FeedsView) => Answer | undefined = () => undefined) {
  const site = { held: start, sent: [] as FeedsSave[], reads: 0 };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      if (new URL(request.url).pathname !== FEEDS) throw new TypeError("Failed to fetch");
      let found: Answer;
      if (request.method === "PUT") {
        const body = (await request.clone().json()) as FeedsSave;
        site.sent.push(body);
        found = answer(body, site.held) ?? { status: 200, body: null };
        if (found.status === 200) {
          const { kinds, whole, most } = body;
          site.held = { ...site.held, version: body.version + 1, whole, most, kinds: site.held.kinds.map((each) => ({ ...each, on: kinds.includes(each.type) })) };
          found.body = site.held;
        }
      } else {
        site.reads += 1;
        found = { status: 200, body: site.held };
      }
      const type = found.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(found.body), { status: found.status, headers: { "content-type": type } });
    }),
  );
  renderApp({ path: PAGE, modules: [feeds], session: testUser({ roles: ["member", "editor"], second_factor: true, permissions: [MANAGE] }) });
  return site;
}

const turn = async (name: string) => {
  await userEvent.click(await screen.findByRole("switch", { name }));
};

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the choices", () => {
  it("are read from the page, with one put in or taken out", () => {
    expect(chosen(view())).toEqual({ kinds: ["discography.release", "blog.post"], whole: true, most: 20 });
    expect(turned(view(), "pages.page", true).kinds).toEqual(["discography.release", "blog.post", "pages.page"]);
    expect(turned(view(), "blog.post", true).kinds).toEqual(["discography.release", "blog.post"]);
    expect(turned(view(), "blog.post", false).kinds).toEqual(["discography.release"]);
  });

  it("offer the number that's kept among the others", () => {
    expect(sizes(20)).toEqual([10, 20, 30, 50]);
    expect(sizes(15)).toEqual([10, 15, 20, 30, 50]);
  });
});

describe("the page", () => {
  it("gives each feed's address, and none for a kind that's out", async () => {
    open();
    expect(await screen.findByRole("textbox", { name: "Its address" })).toHaveValue(`${SITE}/feed`);
    expect(screen.getByRole("link", { name: `${SITE}/feed/blog` })).toHaveAttribute("href", `${SITE}/feed/blog`);
    expect(screen.queryByRole("link", { name: `${SITE}/feed/pages` })).toBeNull();
    expect(screen.getByRole("switch", { name: "Posts" })).toHaveAccessibleDescription(/^Newest: Spring menu, /);
    expect(screen.getByRole("switch", { name: "Albums" })).toHaveAccessibleDescription("Nothing live yet");
  });

  it("copies an address, and says when the browser won't", async () => {
    const user = userEvent.setup();
    const write = vi.spyOn(navigator.clipboard, "writeText");
    open();
    await user.click(await screen.findByRole("button", { name: "Copy the address of Posts" }));
    expect(await screen.findByText("The address is copied.")).toBeInTheDocument();
    expect(write).toHaveBeenLastCalledWith(`${SITE}/feed/blog`);
    write.mockRejectedValue(new DOMException("No."));
    await user.click(screen.getByRole("button", { name: "Copy the address of the site's feed" }));
    expect(await screen.findByText(/^Your browser didn't copy it\./)).toBeInTheDocument();
    expect(write).toHaveBeenLastCalledWith(`${SITE}/feed`);
  });

  it("saves each choice as it's made, one on top of the other", async () => {
    const site = open();
    await turn("Pages");
    await turn("Albums");
    await turn("The whole text of each post");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "How many things a feed holds" }), "50");
    await waitFor(() => {
      expect(site.sent).toHaveLength(4);
    });
    expect(site.sent.map((each) => each.version)).toEqual([3, 4, 5, 6]);
    expect(site.sent[3]).toEqual({ version: 6, kinds: ["pages.page", "blog.post"], whole: false, most: 50 });
    expect(await screen.findByText("Each feed holds the newest 50.")).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Pages" })).toBeChecked();
    expect(screen.getByRole("switch", { name: "Albums" })).not.toBeChecked();
    expect(screen.getByRole("link", { name: `${SITE}/feed/pages` })).toBeInTheDocument();
  });

  it("shows what someone else saved first, and leaves a save that failed as it was", async () => {
    let first = true;
    const site = open(view(), () => {
      if (!first) return refused(500, "kernel.internal", "Something broke.");
      first = false;
      site.held = { ...site.held, version: 9, most: 30 };
      return refused(409, "kernel.settings_conflict", "Someone else saved these settings.");
    });
    await turn("Posts");
    expect(await screen.findByText(/^Someone else changed this just now\./)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("combobox")).toHaveValue("30");
    });
    expect(screen.getByRole("switch", { name: "Posts" })).toBeChecked();
    await turn("Posts");
    await waitFor(() => {
      expect(site.sent.map((each) => each.version)).toEqual([3, 9]);
    });
    expect(await screen.findByText(/Something broke/)).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Posts" })).toBeChecked();
  });

  it("says when nothing is in, and when there's nothing to put in", async () => {
    open(view({ kinds: [kind("blog.post", "Posts")] }));
    await turn("Posts");
    expect(await screen.findByText("Nothing is in it now. Turn something on below.")).toBeInTheDocument();
  });

  it("says so on a site that publishes nothing", async () => {
    open(view({ kinds: [] }));
    expect(await screen.findByText("Nothing to put in a feed yet")).toBeInTheDocument();
    expect(screen.queryByText(/^Nothing is in it now/)).toBeNull();
  });

  it("says when it can't be read, and reads it again", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(new Response("{}", { status: 500 })));
    renderApp({ path: PAGE, modules: [feeds], session: testUser({ roles: ["member", "editor"], second_factor: true, permissions: [MANAGE] }) });
    const failed = (await screen.findByText(/The feeds/)).closest<HTMLElement>("[role=alert]");
    vi.stubGlobal("fetch", () => Promise.resolve(new Response(JSON.stringify(view()), { status: 200, headers: { "content-type": "application/json" } })));
    if (!failed) throw new Error("No failure is said.");
    await userEvent.click(within(failed).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("switch", { name: "Posts" })).toBeInTheDocument();
  });
});
