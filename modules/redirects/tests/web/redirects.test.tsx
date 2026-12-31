/**
 * redirects' admin page (`dev plans/contracts/redirects.md` §2): what was asked for and isn't
 * here, sent on or left; the old addresses, searched, with what's wrong said; one added,
 * changed and taken away, each refusal at its field; and a pasted list, read before it's
 * saved, whose bad lines stay. Every answer comes from a fetch that answers by method and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiProblem } from "@/kernel";
import { renderApp, testUser } from "@/kernel/testing";

import { MANAGE, askedWords, example, leftOver, saidOf, takesWords, typed, type MissedView, type PastedList, type RedirectView } from "../../web/api";
import redirects from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const API = "/api/redirects/admin";
const LIST = `GET ${API}/redirects`;
const ADD = `POST ${API}/redirects`;
const CHANGE = `PUT ${API}/redirects/1`;
const REMOVE = `DELETE ${API}/redirects/1`;
const PASTE = `POST ${API}/list`;
const MISSED = `GET ${API}/missed`;
const LEAVE = `POST ${API}/missed/leave`;
const WHEN = "2029-12-30T07:40:00+00:00";

const one = (overrides: Partial<RedirectView> = {}): RedirectView => ({
  id: "1",
  old: "/about-us",
  to: "/about",
  under: false,
  rest: false,
  used: 12,
  used_at: WHEN,
  version: 3,
  trouble: null,
  ...overrides,
});
const asked = (overrides: Partial<MissedView> = {}): MissedView => ({ path: "/old menu", people: 9, searches: 1, first_at: WHEN, last_at: WHEN, ...overrides });

const ok = (body: unknown): Answer => ({ status: 200, body });
const list = (...items: RedirectView[]): Answer => ok({ items, next_cursor: null });
const missed = (...items: MissedView[]): Answer => ok({ items });
const refused = (status: number, code: string, detail: string, errors?: Record<string, string[]>): Answer => ({
  status,
  body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...(errors ? { errors } : {}) },
});

type Sent = { asked: string; search: string; body: unknown };

function open(answers: Answers = {}): Sent[] {
  const all: Answers = { [LIST]: list(one()), [MISSED]: missed(asked()), ...answers };
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname, search } = new URL(request.url);
      const words = request.method === "GET" ? "" : await request.clone().text();
      const key = `${request.method} ${pathname}`;
      sent.push({ asked: key, search: decodeURIComponent(search), body: words ? (JSON.parse(words) as unknown) : undefined });
      const found = all[key];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      if (answer.status === 204) return new Response(null, { status: 204 });
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  renderApp({ path: "/admin/redirects", modules: [redirects], session: testUser({ roles: ["member", "editor"], second_factor: true, permissions: [MANAGE] }) });
  return sent;
}

const sentOn = async () => screen.findByRole("table", { name: "Old addresses and where each goes, newest first" });
const wanted = async () => screen.findByRole("table", { name: "Addresses asked for that aren't here, the most asked first" });
const asks = (sent: Sent[], key: string): Sent[] => sent.filter((each) => each.asked === key);
const press = async (name: string | RegExp, inside?: HTMLElement) => {
  await userEvent.click(await (inside ? within(inside) : screen).findByRole("button", { name }));
};

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the words", () => {
  it("say who asked, and how often", () => {
    expect(askedWords({ people: 1204, searches: 0 })).toBe("1,204 times by people");
    expect(askedWords({ people: 1, searches: 3 })).toBe("Once by people, 3 times by search engines");
    expect(askedWords({ people: 0, searches: 1 })).toBe("Once by search engines");
  });

  it("say what else an address takes, with an example of its own", () => {
    expect(takesWords({ under: false, rest: false })).toBe("");
    expect(takesWords({ under: true, rest: false })).toBe("And everything under it");
    expect(takesWords({ under: true, rest: true })).toBe("And everything under it, with the rest of its address");
    expect(example("", "")).toBe("/journal/spring goes to /blog/spring.");
    expect(example(" https://old.example/News/?x=1", "/articles/#top")).toBe("/News/spring goes to /articles/spring.");
    expect(example("/news", "https://other.example/")).toBe("/news/spring goes to https://other.example/spring.");
    expect(example("https://old.example", "blog")).toBe("/journal/spring goes to /blog/spring.");
  });

  it("keep the lines that can't be used as they were pasted", () => {
    const lines = [
      { number: 1, old: "/a", to: "/b", problem: null },
      { number: 3, old: "c", to: "", problem: "Start it with /, or paste the whole address." },
    ];
    expect(leftOver("/a, /b\r\n\r\n  c d e ", lines)).toBe("  c d e ");
    expect(leftOver("/a, /b", lines.slice(0, 1))).toBe("");
  });

  it("spell out in a kept address only what would be read as something else", () => {
    expect(typed("/old menu/caf\u00e9")).toBe("/old menu/caf\u00e9");
    // The server reads this one back in tests/backend/test_addresses.py.
    expect(typed("/100%/caf\u00e9/a#b?c ")).toBe("/100%25/caf\u00e9/a%23b%3Fc%20");
  });

  it("say a refusal at its field, and anything else of the whole", () => {
    const problem = (code: string, errors: Record<string, string[]>) =>
      new ApiProblem({ type: "", title: "Refused", status: 422, detail: "Not that.", code, errors });
    expect(saidOf(problem("redirects.not_usable", { old: ["A.", "B."] }))).toEqual({ old: "A. B.", to: "", whole: "" });
    expect(saidOf(problem("redirects.not_usable", { to: ["C."] }))).toEqual({ old: "", to: "C.", whole: "" });
    expect(saidOf(problem("redirects.changed", {})).whole).toBe("Not that.");
  });
});

describe("the old addresses", () => {
  it("say where each goes, how often it was used, and what's wrong", async () => {
    open({
      [LIST]: list(
        one({ under: true, rest: true }),
        one({ id: "2", old: "/shop", trouble: "not_used", used: 0, used_at: null }),
        one({ id: "3", old: "/lost", to: "https://other.example/x", trouble: "nowhere", used: 1 }),
      ),
    });
    const rows = await waitFor(async () => {
      const found = within(await sentOn()).getAllByRole("row");
      expect(found).toHaveLength(4);
      return found;
    });
    expect(rows[1]).toHaveTextContent("And everything under it, with the rest of its address");
    expect(rows[1]).toHaveTextContent("12 times");
    expect(rows[2]).toHaveTextContent("Not used: this site has a page there");
    expect(rows[2]).toHaveTextContent("Not yet");
    expect(rows[3]).toHaveTextContent("Goes nowhere: there's no page there");
    expect(rows[3]).toHaveTextContent("Once");
    expect(screen.getByRole("link", { name: "https://other.example/x" })).toHaveAttribute("rel", "noreferrer");
  });

  it("are searched, and shown whole again once the box is empty", async () => {
    const sent = open({ [LIST]: (request) => (new URL(request.url).searchParams.has("q") ? list() : list(one())) });
    await within(await sentOn()).findByText("/about-us");
    await userEvent.type(screen.getByRole("searchbox", { name: "Search by either address" }), "menu{Enter}");
    expect(await screen.findByText("Nothing here for “menu”.")).toBeInTheDocument();
    expect(asks(sent, LIST).at(-1)?.search).toBe("?q=menu");
    await userEvent.clear(screen.getByRole("searchbox"));
    expect(await within(await sentOn()).findByText("/about-us")).toBeInTheDocument();
  });

  it("come a page at a time, and a page that fails leaves the rest", async () => {
    let fails = true;
    open({
      [LIST]: (request) => {
        if (!new URL(request.url).searchParams.has("cursor")) return ok({ items: [one()], next_cursor: "abc" });
        if (!fails) return list(one({ id: "2", old: "/second" }));
        fails = false;
        return refused(500, "kernel.internal", "Something broke.");
      },
    });
    await press("Show more");
    expect(await screen.findByText(/The other addresses/)).toBeInTheDocument();
    expect(screen.getByText("/about-us")).toBeInTheDocument();
    await press("Try again");
    expect(await screen.findByText("/second")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });

  it("say when there are none, and when they can't be read", async () => {
    let fails = true;
    open({
      [MISSED]: missed(),
      [LIST]: () => {
        if (!fails) return list();
        fails = false;
        return refused(500, "kernel.internal", "Something broke.");
      },
    });
    expect(await screen.findByText("Nothing so far.")).toBeInTheDocument();
    expect(await screen.findByText(/The old addresses/)).toBeInTheDocument();
    await press("Try again");
    expect(await screen.findByText(/^None yet\./)).toBeInTheDocument();
  });
});

describe("one", () => {
  it("is added with its switches, and the rest only goes along with the folder", async () => {
    const sent = open({ [ADD]: { status: 201, body: one({ id: "2" }) } });
    await press("Add one");
    const dialog = await screen.findByRole("dialog", { name: "Add an old address" });
    expect(within(dialog).queryByRole("switch", { name: "Keep the rest of the address" })).toBeNull();
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Old address" }), "/journal");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Where it goes" }), "/articles");
    const folder = within(dialog).getByRole("switch", { name: "Everything under it too" });
    await userEvent.click(folder);
    await userEvent.click(within(dialog).getByRole("switch", { name: "Keep the rest of the address" }));
    expect(within(dialog).getByText("For a section that moved whole: /journal/spring goes to /articles/spring.")).toBeInTheDocument();
    await userEvent.click(folder);
    await press("Add it", dialog);
    expect(await screen.findByText("It's on. Old links to it land from now on.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(asks(sent, ADD)[0]?.body).toEqual({ old: "/journal", to: "/articles", under: false, rest: false });
    await waitFor(() => {
      expect(asks(sent, LIST)).toHaveLength(2);
      expect(asks(sent, MISSED)).toHaveLength(2);
    });
  });

  it("that can't be used says why at its field, which has the focus", async () => {
    let field = "old";
    open({ [ADD]: () => refused(422, "redirects.not_usable", "Why not.", { [field]: [`Not that ${field}.`] }) });
    await press("Add one");
    const dialog = await screen.findByRole("dialog");
    await press("Add it", dialog);
    const old = within(dialog).getByRole("textbox", { name: "Old address" });
    await waitFor(() => {
      expect(old).toHaveAccessibleDescription(/Not that old\./);
    });
    expect(old).toHaveFocus();
    field = "to";
    await press("Add it", dialog);
    const to = within(dialog).getByRole("textbox", { name: "Where it goes" });
    await waitFor(() => {
      expect(to).toHaveFocus();
    });
    expect(to).toBeInvalid();
    expect(old).toBeValid();
    await press("Cancel", dialog);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("is changed at the version it was read at, and opens at the new one once someone else got there first", async () => {
    let kept = one({ version: 3 });
    const sent = open({
      [LIST]: () => list(kept),
      [CHANGE]: async (request) => {
        const { version } = (await request.clone().json()) as { version: number };
        if (version !== kept.version) return refused(409, "redirects.changed", "Someone changed it since. Close it and open it again.");
        return ok(one({ version: version + 1 }));
      },
    });
    await press("Change it: /about-us");
    const dialog = await screen.findByRole("dialog", { name: "Change an old address" });
    const to = within(dialog).getByRole("textbox", { name: "Where it goes" });
    await userEvent.clear(to);
    await userEvent.type(to, "/who");
    kept = one({ version: 4, to: "/team" });
    await press("Save", dialog);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Close it and open it again.");
    expect(asks(sent, CHANGE)[0]?.body).toEqual({ old: "/about-us", to: "/who", under: false, rest: false, version: 3 });
    // What was typed stays until it's closed, with the list behind it read again.
    expect(await screen.findByText("/team")).toBeInTheDocument();
    expect(to).toHaveValue("/who");
    await press("Cancel", dialog);
    await press("Change it: /about-us");
    const again = await screen.findByRole("dialog", { name: "Change an old address" });
    expect(within(again).getByRole("textbox", { name: "Where it goes" })).toHaveValue("/team");
    await press("Save", again);
    expect(await screen.findByText(/^It's changed\./)).toBeInTheDocument();
    expect(asks(sent, CHANGE)[1]?.body).toMatchObject({ to: "/team", version: 4 });
  });

  it("keeps its old address when only where it goes is changed, whatever is in it", async () => {
    const sent = open({ [LIST]: list(one({ old: "/old?part" })), [CHANGE]: ok(one({ version: 4 })) });
    await press("Change it: /old?part");
    const dialog = await screen.findByRole("dialog", { name: "Change an old address" });
    expect(within(dialog).getByRole("textbox", { name: "Old address" })).toHaveValue("/old%3Fpart");
    await press("Save", dialog);
    expect(await screen.findByText(/^It's changed\./)).toBeInTheDocument();
    expect(asks(sent, CHANGE)[0]?.body).toMatchObject({ old: "/old%3Fpart" });
  });

  it("is taken away once it's asked twice", async () => {
    let first = true;
    let gone = false;
    open({
      [LIST]: () => (gone ? list() : list(one())),
      [REMOVE]: () => {
        gone = !first;
        if (!first) return { status: 204 };
        first = false;
        return refused(409, "redirects.needed", "Without this one, /b would go round in a circle.");
      },
    });
    await press("Change it: /about-us");
    await press("Take it away", await screen.findByRole("dialog"));
    const sure = await screen.findByRole("dialog", { name: "Take /about-us away?" });
    await press("Keep it", sure);
    await press("Take it away", await screen.findByRole("dialog", { name: "Change an old address" }));
    const again = await screen.findByRole("dialog", { name: "Take /about-us away?" });
    await press("Take it away", again);
    expect(await within(again).findByRole("alert")).toHaveTextContent("Without this one, /b would go round in a circle.");
    await press("Take it away", again);
    expect(await screen.findByText("It's off the list.")).toBeInTheDocument();
    // The row it was opened from is gone.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Add one" })).toHaveFocus();
    });
  });
});

describe("what was asked for and isn't here", () => {
  it("is sent on with its address filled in", async () => {
    open();
    expect(await within(await wanted()).findByText("9 times by people, once by search engines")).toBeInTheDocument();
    await press("Send it on: /old menu");
    const dialog = await screen.findByRole("dialog", { name: "Add an old address" });
    expect(within(dialog).getByRole("textbox", { name: "Old address" })).toHaveValue("/old menu");
  });

  it("is left, and says so when it can't be", async () => {
    let first = true;
    let left = false;
    const sent = open({
      [MISSED]: () => (left ? missed() : missed(asked())),
      [LEAVE]: () => {
        if (first) {
          first = false;
          return refused(500, "kernel.internal", "Something broke.");
        }
        left = true;
        return { status: 204 };
      },
    });
    await press("Leave it: /old menu");
    expect(await screen.findByText(/Something broke\./)).toBeInTheDocument();
    await press("Leave it: /old menu");
    expect(await screen.findByText("/old menu isn't said again.")).toBeInTheDocument();
    expect(await screen.findByText("Nothing so far.")).toBeInTheDocument();
    expect(asks(sent, LEAVE)[0]?.body).toEqual({ path: "/old menu" });
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Asked for, and not here" })).toHaveFocus();
    });
  });

  it("says when it can't be read", async () => {
    let fails = true;
    open({
      [MISSED]: () => {
        if (!fails) return missed();
        fails = false;
        return refused(500, "kernel.internal", "Something broke.");
      },
    });
    expect(await screen.findByText(/What was asked for/)).toBeInTheDocument();
    await press("Try again");
    expect(await screen.findByText("Nothing so far.")).toBeInTheDocument();
  });
});

describe("a pasted list", () => {
  const READ: PastedList = {
    lines: [
      { number: 1, old: "/a", to: "/about", problem: null },
      { number: 2, old: "b", to: "/blog", problem: "Start it with /, or paste the whole address." },
    ],
    good: 1,
    saved: 0,
  };

  it("is read first, saved after, and its bad lines stay to be put right", async () => {
    const sent = open({ [PASTE]: async (request) => ok(((await request.clone().json()) as { save: boolean }).save ? { ...READ, saved: 1 } : READ) });
    await press("Add a list");
    const dialog = await screen.findByRole("dialog", { name: "Add a list" });
    expect(within(dialog).getByRole("button", { name: "Read it" })).toBeDisabled();
    const box = within(dialog).getByRole("textbox", { name: "The list" });
    await userEvent.click(box);
    await userEvent.paste("/a, /about\nb, /blog");
    await press("Read it", dialog);

    expect(await within(dialog).findByRole("heading", { name: "1 line can't be used" })).toBeInTheDocument();
    expect(within(dialog).getByRole("list", { name: "1 line can't be used" })).toHaveTextContent("Line 2: bStart it with /");
    expect(within(dialog).getByRole("list", { name: "1 old address to add" })).toHaveTextContent("/aGoes to /about");
    expect(within(dialog).getByRole("heading", { name: "Look it over" })).toHaveFocus();
    await press("Change the list", dialog);
    expect(within(dialog).getByRole("textbox", { name: "The list" })).toHaveValue("/a, /about\nb, /blog");
    await press("Read it", dialog);
    await press("Add it", dialog);

    expect(await screen.findByText("1 old address added.")).toBeInTheDocument();
    expect(within(dialog).getByRole("textbox", { name: "The lines that weren't added" })).toHaveValue("b, /blog");
    expect(asks(sent, PASTE).map((each) => (each.body as { save: boolean }).save)).toEqual([false, false, true]);
    await press("Done", dialog);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("holds still while it's read and saved, and lets a newer dialog be", async () => {
    const waiting: ((found: Answer) => void)[] = [];
    open({
      [PASTE]: () =>
        new Promise<Answer>((done) => {
          waiting.push(done);
        }),
    });
    const asked = async (times: number) => {
      await waitFor(() => {
        expect(waiting).toHaveLength(times);
      });
    };
    await press("Add a list");
    const dialog = await screen.findByRole("dialog", { name: "Add a list" });
    const box = within(dialog).getByRole("textbox", { name: "The list" });
    await userEvent.click(box);
    await userEvent.paste("/a, /about");
    await press("Read it", dialog);
    expect(box).toBeDisabled();
    const found = { lines: READ.lines.slice(0, 1), good: 1, saved: 0 };
    await asked(1);
    waiting[0]?.(ok(found));
    await press("Add it", dialog);
    expect(within(dialog).getByRole("button", { name: "Change the list" })).toBeDisabled();
    await asked(2);
    // Closed before the answer's in, and another opened.
    await userEvent.keyboard("{Escape}");
    await press("Add one");
    const newer = await screen.findByRole("dialog", { name: "Add an old address" });
    await userEvent.type(within(newer).getByRole("textbox", { name: "Old address" }), "/mine");
    waiting[1]?.(ok({ ...found, saved: 1 }));
    expect(await screen.findByText("1 old address added.")).toBeInTheDocument();
    expect(within(newer).getByRole("textbox", { name: "Old address" })).toHaveValue("/mine");
  });

  it("closes once every line is in", async () => {
    const lines = ["/a", "/b"].map((old, at) => ({ number: at + 1, old, to: "/about", problem: null }));
    open({ [PASTE]: async (request) => ok({ lines, good: 2, saved: ((await request.clone().json()) as { save: boolean }).save ? 2 : 0 }) });
    await press("Add a list");
    await userEvent.click(await screen.findByRole("textbox", { name: "The list" }));
    await userEvent.paste("/a /about\n/b /about");
    await press("Read it");
    await press("Add all 2");
    expect(await screen.findByText("2 old addresses added.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("with no good line can't be added, and one too long says so", async () => {
    let long = true;
    open({
      [PASTE]: () => {
        if (!long) return ok({ lines: READ.lines.slice(1), good: 0, saved: 0 });
        long = false;
        return refused(422, "redirects.list_too_long", "That's 1,001 lines. Paste 1,000 at a time.");
      },
    });
    await press("Add a list");
    await userEvent.type(await screen.findByRole("textbox", { name: "The list" }), "b");
    await press("Read it");
    expect(await screen.findByRole("alert")).toHaveTextContent("Paste 1,000 at a time.");
    await press("Read it");
    expect(await screen.findByRole("button", { name: "Nothing to add" })).toBeDisabled();
  });
});
