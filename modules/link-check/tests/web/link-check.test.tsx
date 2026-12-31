/**
 * link-check's admin page (`dev plans/contracts/link-check.md` §2): how the links stand in
 * words, the list with its filter in the address, and a link opened: what's wrong, each page
 * it's on, and what "Check again" and "It's fine as it is" do. Every answer comes from a
 * fetch that answers by method and path.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import {
  READ,
  WHY,
  WRITE,
  isShow,
  onWords,
  opens,
  saysWords,
  standing,
  standsWords,
  type LinkOpened,
  type LinkUse,
  type LinkView,
  type Summary,
  type Why,
} from "../../web/api";
import linkCheck from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const API = "/api/link-check/admin";
const SUMMARY = `GET ${API}/summary`;
const LIST = `GET ${API}/links`;
const CHECK = `POST ${API}/check`;
const ONE = `GET ${API}/links/1`;
const AGAIN = `POST ${API}/links/1/check`;
const FINE = `PUT ${API}/links/1/fine`;
const WHEN = "2029-12-30T07:40:00+00:00";
const AWAY = "https://flour.example/mill";

function view(overrides: Partial<LinkView> = {}): LinkView {
  return {
    id: "1",
    address: AWAY,
    inside: false,
    state: "broken",
    why: "gone",
    status: 404,
    since: WHEN,
    asked_at: WHEN,
    fine: false,
    pages: 1,
    on: "Slow bread",
    kind: "link",
    says: "the mill we buy from",
    ...overrides,
  };
}

const used = (overrides: Partial<LinkUse> = {}): LinkUse => ({
  path: "/blog/bread",
  title: "Slow bread",
  owner_name: "Blog",
  kind: "link",
  says: "the mill we buy from",
  editor: "/admin/blog/1",
  ...overrides,
});
const opened = (link: LinkView = view(), ...uses: LinkUse[]): LinkOpened => ({ ...link, uses: uses.length ? uses : [used()] });

function summary(overrides: Partial<Summary> = {}, looked: Partial<Summary["looked"]> = {}): Summary {
  return {
    pages: 42,
    links: 1318,
    broken: 3,
    unsure: 12,
    fine: 1,
    waiting: 0,
    looked: { at: WHEN, running: false, failed: null, pages_over: 0, links_over: 0, ...looked },
    ...overrides,
  };
}

const ok = (body: unknown): Answer => ({ status: 200, body });
const list = (...items: LinkView[]): Answer => ok({ items, next_cursor: null });

function refused(status: number, code: string, detail: string): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code } };
}

type Sent = { asked: string; search: string; body: unknown };

function open(answers: Answers = {}, { permissions = [READ, WRITE], path = "/admin/links" }: { permissions?: string[]; path?: string } = {}): Sent[] {
  const all: Answers = { [SUMMARY]: ok(summary()), [LIST]: list(view()), [ONE]: ok(opened()), ...answers };
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname, search } = new URL(request.url);
      const asked = `${request.method} ${pathname}`;
      const words = request.method === "GET" ? "" : await request.clone().text();
      sent.push({ asked, search: decodeURIComponent(search), body: words ? (JSON.parse(words) as unknown) : undefined });
      const found = all[asked];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  renderApp({ path, modules: [linkCheck], session: testUser({ roles: ["member", "editor"], second_factor: true, permissions }) });
  return sent;
}

const table = async (): Promise<HTMLElement> => screen.findByRole("table", { name: "The site's links, the broken ones first" });
const asks = (sent: Sent[], asked: string): Sent[] => sent.filter((each) => each.asked === asked);

/** The page with one link, opened, its pages read. */
async function dialogOf(link: LinkOpened, answers: Answers = {}, options = {}): Promise<{ sent: Sent[]; dialog: HTMLElement }> {
  const sent = open({ [LIST]: list(link), [ONE]: ok(link), ...answers }, options);
  await userEvent.click(await within(await table()).findByRole("button", { name: `See where it is: ${link.address}` }));
  const dialog = await screen.findByRole("dialog", { name: link.address });
  await within(dialog).findByRole("list");
  return { sent, dialog };
}

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the words", () => {
  it("say how the links stand", () => {
    expect(standsWords(summary())).toBe("3 links go nowhere.");
    expect(standsWords(summary({ broken: 1 }))).toBe("1 link goes nowhere.");
    expect(standsWords(summary({ broken: 1204 }))).toBe("1,204 links go nowhere.");
    expect(standsWords(summary({ broken: 0 }))).toBe("Nothing's broken.");
    expect(standsWords(summary({ broken: 0, waiting: 40 }))).toBe("Nothing broken so far.");
    expect(standsWords(summary({ links: 0, broken: 0 }))).toBe("No page has a link or a picture to check.");
    expect(standsWords(summary({ broken: 0 }, { at: null }))).toBe("Nobody has checked the links yet.");
  });

  it("say where a link is and what it is there", () => {
    expect(onWords(view())).toBe("On Slow bread");
    expect(onWords(view({ pages: 2 }))).toBe("On Slow bread and 1 more page");
    expect(onWords(view({ pages: 1201 }))).toBe("On Slow bread and 1,200 more pages");
    expect(saysWords(used())).toBe("A link: “the mill we buy from”");
    expect(saysWords(used({ says: "" }))).toBe("A link with no words");
    expect(saysWords(used({ kind: "picture", says: "A loaf" }))).toBe("A picture: “A loaf”");
    expect(saysWords(used({ kind: "share", says: "" }))).toBe("The picture the page is shared with");
  });

  it("say of every trouble what whoever clicks finds, and what puts it right", () => {
    const player = view({ address: "https://www.youtube.com/watch?v=abcdefghijk" });
    for (const why of Object.keys(WHY) as Why[]) {
      expect(WHY[why].label).not.toBe("");
      expect(WHY[why].why(player)).toMatch(/\.$/);
      expect(WHY[why].fix).toMatch(/\.$/);
    }
    expect(WHY.unplayable.why(player)).toMatch(/^YouTube says/);
    expect(WHY.kept.why(view({ address: "https://vimeo.com/1" }))).toMatch(/^Vimeo won't/);
    expect(WHY.unplayable.why(view({ address: "https://soundcloud.com/a/b" }))).toMatch(/^SoundCloud/);
    expect(WHY.unplayable.why(view({ address: "https://open.spotify.com/track/1" }))).toMatch(/^Spotify/);
    expect(WHY.gone.why(view({ kind: "picture" }))).toContain("empty space");
    expect(WHY.no_page.why(view({ kind: "share" }))).toContain("no picture at that address");
    expect(WHY.down.why(view({ state: "unsure" }))).toContain("before it's called broken");
    expect(WHY.down.why(view())).toContain("for two days or more");
  });

  it("give a link its pill", () => {
    expect(standing(view())).toEqual({ tone: "danger", label: "Gone" });
    expect(standing(view({ state: "unsure", why: "turned_away" }))).toEqual({ tone: "warning", label: "Turned the check away" });
    expect(standing(view({ fine: true }))).toEqual({ tone: "neutral", label: "Fine as it is" });
    expect(standing(view({ state: "good", why: null }))).toEqual({ tone: "success", label: "Works" });
    expect(standing(view({ state: "new", why: null }))).toEqual({ tone: "neutral", label: "Not checked yet" });
  });

  it("open a path here as it's spelled in a link, and another site's as it is", () => {
    expect(opens(view({ address: "/blog/café?", inside: true }))).toBe(`${window.location.origin}/blog/caf%C3%A9%3F`);
    expect(opens(view({ address: "//flour.example/mill", inside: true }))).toBe(`${window.location.origin}//flour.example/mill`);
    expect(opens(view())).toBe(AWAY);
  });

  it("take a filter only from the ones there are", () => {
    expect([isShow("broken"), isShow("fine"), isShow("toString"), isShow(null)]).toEqual([true, true, false, false]);
  });
});

describe("how the links stand", () => {
  it("says how many go nowhere, of how many, and how often it looks", async () => {
    open();
    expect(await screen.findByText("3 links go nowhere.")).toBeInTheDocument();
    expect(screen.getByText(/^1,318 links and pictures on 42 pages\. Last checked/)).toHaveTextContent(/each night/);
    expect(screen.getByRole("button", { name: "Check now" })).toBeEnabled();
  });

  it("starts with a button, follows the check, and reads the links again as it goes", async () => {
    let step = 0;
    const never = summary({ pages: 0, links: 0, broken: 0, unsure: 0, fine: 0 }, { at: null });
    const steps = [never, summary({ broken: 0, waiting: 7 }), summary()];
    const sent = open({
      [SUMMARY]: () => ok(steps[step]),
      [LIST]: () => (step === 2 ? list(view()) : list()),
      [CHECK]: () => ({ status: 202, body: { ...never, looked: { ...never.looked, running: true } } }),
    });
    expect(await screen.findByText("Nobody has checked the links yet.")).toBeInTheDocument();
    expect(await screen.findByText("Check the links, and they show here.")).toBeInTheDocument();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTimeAsync }).click(screen.getByRole("button", { name: "Check the links" }));
    expect(await screen.findByRole("button", { name: "Checking…" })).toBeDisabled();
    step = 1;
    await act(() => vi.advanceTimersByTimeAsync(3_000));
    expect(await screen.findByText(/^Asking other sites about 7 more\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Checking…" })).toBeDisabled();
    step = 2;
    await act(() => vi.advanceTimersByTimeAsync(3_000));
    expect(await screen.findByRole("rowheader", { name: new RegExp(AWAY) })).toBeInTheDocument();
    expect(asks(sent, CHECK)).toHaveLength(1);
  });

  it("says when its jobs can't read the pages, when a check broke, and when there was more", async () => {
    const failing = (failed: "not_served" | "error"): Answer => ok(summary({}, { failed, pages_over: 1, links_over: 2000 }));
    open({ [SUMMARY]: failing("not_served") });
    expect(await screen.findByText("The site's jobs can't read its pages")).toBeInTheDocument();
    expect(screen.getByText(/^There were 1 page and 2,000 addresses more/)).toBeInTheDocument();
    document.body.replaceChildren();
    open({ [SUMMARY]: failing("error") });
    expect(await screen.findByText("The last check broke before it finished")).toBeInTheDocument();
  });

  it("says why a check couldn't be asked for", async () => {
    open({ [CHECK]: refused(429, "kernel.rate_limited", "Too many at once. Wait a minute.") });
    await userEvent.click(await screen.findByRole("button", { name: "Check now" }));
    expect(await screen.findByText("Too many at once. Wait a minute.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check now" })).toBeEnabled();
  });
});

describe("the links", () => {
  it("say what's wrong with each, and filter by it from the address", async () => {
    const sent = open({ [LIST]: list(view(), view({ id: "2", address: "/about", inside: true, state: "good", why: null, since: null, pages: 3 })) }, { path: "/admin/links?show=broken" });
    const [first, second] = within(await table()).getAllByRole("row").slice(1);
    expect(first).toHaveTextContent(`${AWAY}On Slow breadGone`);
    expect(second).toHaveTextContent("/aboutOn Slow bread and 2 more pagesWorks");
    expect(asks(sent, LIST)[0]?.search).toBe("?show=broken");
    const which = screen.getByRole("combobox", { name: "Which links" });
    expect(which).toHaveValue("broken");
    expect(within(which).getAllByRole("option").map((each) => each.textContent)).toEqual(["Every link", "Broken (3)", "Couldn't tell (12)", "Fine as they are (1)"]);
    await userEvent.selectOptions(which, "");
    await waitFor(() => {
      expect(asks(sent, LIST).at(-1)?.search).toBe("");
    });
  });

  it("say what an empty list means", async () => {
    const empty = { [LIST]: list() };
    for (const [show, words] of [
      ["broken", "Nothing's broken."],
      ["unsure", "Every site gave a clear answer."],
      ["fine", "Nobody has called a link fine as it is."],
      ["other", "No page has a link or a picture to check."],
    ] as const) {
      open(empty, { path: `/admin/links?show=${show}` });
      expect(await screen.findByText(words, { selector: ".mf-link-check-empty" })).toBeInTheDocument();
      document.body.replaceChildren();
    }
  });

  it("are searched by address, and say when nothing's there", async () => {
    const sent = open({ [LIST]: (request) => (new URL(request.url).searchParams.has("q") ? list() : list(view())) });
    const box = await screen.findByRole("searchbox", { name: "Search by address" });
    await userEvent.type(box, " knives {Enter}");
    expect(await screen.findByText("Nothing here for “knives”.")).toBeInTheDocument();
    expect(asks(sent, LIST).at(-1)?.search).toBe("?q=knives");
    await userEvent.clear(box);
    expect(await screen.findByRole("rowheader", { name: new RegExp(AWAY) })).toBeInTheDocument();
  });

  it("keep what's shown when the next ones can't be read", async () => {
    let fails = true;
    open({
      [LIST]: (request) => {
        if (!new URL(request.url).searchParams.has("cursor")) return ok({ items: [view()], next_cursor: "abc" });
        return fails ? refused(500, "kernel.internal", "Something went wrong.") : list(view({ id: "2", address: "/knives" }));
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText(/^The other links/)).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: new RegExp(AWAY) })).toBeInTheDocument();
    fails = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("rowheader", { name: /knives/ })).toBeInTheDocument();
  });

  it("stay when how they stand can't be read", async () => {
    open({ [SUMMARY]: refused(500, "kernel.internal", "Something went wrong.") });
    expect(await screen.findByRole("rowheader", { name: new RegExp(AWAY) })).toBeInTheDocument();
    expect(await screen.findByText(/^How the links stand/)).toBeInTheDocument();
  });
});

describe("a link opened", () => {
  it("says what's wrong, and each page it's on with the way to its editor", async () => {
    const link = opened(
      view({ pages: 5 }),
      used(),
      used({ kind: "picture", says: "A loaf" }),
      used({ path: "/about", title: "About us", owner_name: "Site", editor: null, says: "" }),
    );
    const { dialog } = await dialogOf(link);
    expect(within(dialog).getByText("Gone")).toBeInTheDocument();
    expect(within(dialog).getByText("The other site says it has no such page any more.")).toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: "The 5 pages it's on" })).toBeInTheDocument();
    const [first, second, ...rest] = within(dialog).getAllByRole("listitem");
    expect(rest).toEqual([]);
    expect(first).toHaveTextContent("Slow breadA link: “the mill we buy from”A picture: “A loaf”");
    expect(within(first as HTMLElement).getByRole("link", { name: "Edit the page: Slow bread" })).toHaveAttribute("href", "/admin/blog/1");
    expect(within(second as HTMLElement).getByRole("link", { name: "About us" })).toHaveAttribute("href", "/about");
    expect(second).toHaveTextContent("Written in the site's own code");
    expect(within(dialog).getByText("And 3 more pages.")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Open it" })).toHaveAttribute("href", AWAY);
  });

  it("is asked again, and says how it is now", async () => {
    const { sent, dialog } = await dialogOf(opened(), { [AGAIN]: ok({ link: opened(view({ state: "good", why: null, since: null })) }) });
    const before = asks(sent, LIST).length;
    await userEvent.click(within(dialog).getByRole("button", { name: "Check again" }));
    expect(await within(dialog).findByText("Works")).toBeInTheDocument();
    expect(within(dialog).getByText("That's how it is now.")).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: /fine/ })).not.toBeInTheDocument();
    await waitFor(() => {
      expect(asks(sent, LIST).length).toBeGreaterThan(before);
    });
  });

  it("closes once it's off every page, and says so", async () => {
    const { dialog } = await dialogOf(opened(), { [AGAIN]: ok({ link: null }) });
    await userEvent.click(within(dialog).getByRole("button", { name: "Check again" }));
    expect(await screen.findByText("It's off every page now, so it's off the list.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("can be fine as it is, and not again", async () => {
    let fine = false;
    const { sent, dialog } = await dialogOf(opened(), {
      [FINE]: async (request) => {
        fine = ((await request.json()) as { fine: boolean }).fine;
        return ok(opened(view({ fine })));
      },
    });
    await userEvent.click(within(dialog).getByRole("button", { name: "It's fine as it is" }));
    expect(await within(dialog).findByText("Fine as it is")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "It isn't fine" }));
    expect(await within(dialog).findByText("Gone")).toBeInTheDocument();
    expect(asks(sent, FINE).map((each) => each.body)).toEqual([{ fine: true }, { fine: false }]);
  });

  it("opened again, still says how it is now", async () => {
    let reads = 0;
    const { dialog } = await dialogOf(opened(), {
      [ONE]: () => (reads++ === 0 ? ok(opened()) : new Promise<Answer>(() => undefined)), // the next read never comes
      [FINE]: ok(opened(view({ fine: true }))),
    });
    await userEvent.click(within(dialog).getByRole("button", { name: "It's fine as it is" }));
    await within(dialog).findByText("Fine as it is");
    await userEvent.click(within(dialog).getByRole("button", { name: "Done" }));
    await userEvent.click(within(await table()).getByRole("button", { name: `See where it is: ${AWAY}` }));
    const again = await screen.findByRole("dialog", { name: AWAY });
    expect(within(again).getByText("Fine as it is")).toBeInTheDocument();
    expect(within(again).getByRole("button", { name: "It isn't fine" })).toBeInTheDocument();
  });

  it("gives the focus to the list's heading once its row is gone", async () => {
    for (const [button, answers] of [
      ["It's fine as it is", { [FINE]: ok(opened(view({ fine: true }))) }],
      ["Check again", { [AGAIN]: ok({ link: null }) }],
    ] as const) {
      let lists = 0;
      const { dialog } = await dialogOf(opened(), { ...answers, [LIST]: () => (lists++ === 0 ? list(view()) : list()) }, { path: "/admin/links?show=broken" });
      await userEvent.click(within(dialog).getByRole("button", { name: button }));
      await screen.findByText("Nothing's broken.", { selector: ".mf-link-check-empty" });
      if (dialog.isConnected) await userEvent.click(within(dialog).getByRole("button", { name: "Done" }));
      await waitFor(() => {
        expect(screen.getByRole("heading", { name: "The links" })).toHaveFocus();
      });
      document.body.replaceChildren();
    }
  });

  it("says why when it can't, and stays open", async () => {
    const { dialog } = await dialogOf(opened(), { [AGAIN]: refused(429, "kernel.rate_limited", "Too many at once. Wait a minute.") });
    await userEvent.click(within(dialog).getByRole("button", { name: "Check again" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Too many at once. Wait a minute.");
    expect(within(dialog).getByRole("button", { name: "Check again" })).toBeEnabled();
  });

  it("may be looked at, not called fine, by someone who may only read", async () => {
    const { dialog } = await dialogOf(opened(), {}, { permissions: [READ] });
    expect(within(dialog).queryByRole("button", { name: /fine/ })).not.toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Check again" })).toBeInTheDocument();
  });

  it("says when its pages can't be read, and tries again", async () => {
    let fails = true;
    open({ [ONE]: () => (fails ? refused(500, "kernel.internal", "Something went wrong.") : ok(opened())) });
    await userEvent.click(await within(await table()).findByRole("button", { name: `See where it is: ${AWAY}` }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(/^The pages it's on/)).toBeInTheDocument();
    fails = false;
    await userEvent.click(within(dialog).getByRole("button", { name: "Try again" }));
    expect(await within(dialog).findByRole("link", { name: "Slow bread" })).toBeInTheDocument();
  });
});
