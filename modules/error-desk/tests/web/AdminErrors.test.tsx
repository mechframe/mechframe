/**
 * Page errors, /admin/errors (`dev plans/contracts/error-desk.md` §4): what broke, where and how
 * often; one opened, with its line of code; each marked fixed, ignored or open again; and the
 * open ones as text.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { MANAGE, moreWords, pageWords, shortPlace, whoseWords, type FaultOpened, type FaultView, type Faults } from "../../web/api";
import errorDesk from "../../web/module.web";

const PAGE = "/admin/errors";
const API = "/api/error-desk/admin";
const LIST = `GET ${API}/errors`;
const TEXT = `GET ${API}/text`;
const ID = "11111111-1111-4111-8111-111111111111";
const OTHER = "22222222-2222-4222-8222-222222222222";
const READ = `GET ${API}/errors/${ID}`;
const MOVE = `PUT ${API}/errors/${ID}`;
const SAID = "TypeError: Cannot read properties of undefined (reading 'length')";

const one = (more: Partial<FaultView> = {}): FaultView => ({
  id: ID,
  state: "open",
  saw: "nothing",
  name: "TypeError",
  message: "Cannot read properties of undefined (reading 'length')",
  part: "",
  file: "src/modules/shop/Cart.tsx",
  line: 88,
  column: 14,
  mapped: true,
  page: "/cart",
  more_pages: 0,
  browser: "Chrome 141 on Android",
  more_browsers: 0,
  times: 1,
  first_at: "2029-12-28T07:40:00+00:00",
  last_at: "2029-12-30T07:40:00+00:00",
  back_at: null,
  ...more,
});
const whole = (more: Partial<FaultOpened> = {}): FaultOpened => ({
  ...one(),
  code: "return cart.lines.length;",
  frames: [
    { file: "src/modules/shop/Cart.tsx", line: 88, column: 14, own: true },
    { file: "node_modules/react-dom/index.js", line: 12, column: 3, own: false },
  ],
  pages: [
    { which: "/cart", times: 1200 },
    { which: "*", times: 1 },
  ],
  browsers: [{ which: "Chrome 141 on Android", times: 1201 }],
  build: "index-CsO2uJtx.js",
  text: "1 error on https://site.test.\n\n1. TypeError",
  ...more,
});

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;
const ok = (body: unknown): Answer => ({ status: 200, body });
const list = (items: FaultView[], more: Partial<Faults> = {}): Answer => ok({ items, next_cursor: null, counts: { open: items.length, fixed: 2, ignored: 1204 }, ...more });
const refused = (status: number, code: string, detail: string): Answer => ({ status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code } });

/** Opens the page, every request answered by its method and path; gives the states it was asked for. */
function open(answers: Answers, path = PAGE, permissions = [MANAGE]): unknown[] {
  const moved: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const key = `${request.method} ${new URL(request.url).pathname}`;
      if (request.method === "PUT") moved.push(((await request.clone().json()) as FaultView).state);
      const found = answers[key];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  renderApp({ path, modules: [errorDesk], session: testUser({ roles: ["member", "admin"], second_factor: true, permissions }) });
  return moved;
}
const clipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
};
const press = async (name: string | RegExp) => {
  await userEvent.click(await screen.findByRole("button", { name }));
};

describe("the words", () => {
  it("say whose code it's in, in a site and here", () => {
    const whose = (file: string, mapped = true) => whoseWords({ file, mapped });
    expect(whose("src/modules/audio-player/Dock.tsx")).toBe("In the module Audio player");
    expect(whose("modules/shop/web/Cart.tsx")).toBe("In the module Shop");
    expect([whose("src/kernel/app/App.tsx"), whose("kernel/web/src/app/App.tsx")]).toEqual(["In MechFrame's core", "In MechFrame's core"]);
    expect(whose("src/site/Home.tsx")).toBe("In the site's own pages");
    expect(whose("node_modules/react-dom/index.js")).toBe("In a library");
    expect(whose("assets/index-CsO2uJtx.js", false)).toBe("");
  });

  it("say a place, a page and how many more", () => {
    expect([shortPlace(one()), shortPlace(one({ file: "", line: null }))]).toEqual(["Cart.tsx, line 88", ""]);
    expect([pageWords("/cart"), pageWords(""), pageWords("*")]).toEqual(["/cart", "A page that isn't known", "An address with no page"]);
    expect([moreWords(0, "page"), moreWords(1, "page"), moreWords(1204, "browser")]).toEqual(["", "And 1 more page", "And 1,204 more browsers"]);
  });
});

describe("the list", () => {
  it("says what broke, what visitors saw, where and how often", async () => {
    open({
      [LIST]: list([
        one({ saw: "page", more_pages: 2, more_browsers: 1, times: 1204, back_at: "2029-12-30T07:40:00+00:00" }),
        one({ id: OTHER, name: "ChunkError", message: "", file: "", line: null, column: null, mapped: false, page: "" }),
      ]),
    });
    const table = await screen.findByRole("table", { name: "Open, the last seen first" });
    const [, first, second] = await within(table).findAllByRole("row");
    for (const said of [SAID, "Cart.tsx, line 88 · In the module Shop", "Marked fixed, and came back", "The whole page failed", "/cart", "And 2 more pages", "And 1 more browser", "1,204 times"])
      expect(first).toHaveTextContent(said);
    for (const said of ["ChunkError", "Maybe nothing", "A page that isn't known", "1 time"]) expect(second).toHaveTextContent(said);
    expect(second).not.toHaveTextContent("line");
    expect(screen.getByRole("button", { name: "Ignored 1,204" })).toHaveAttribute("aria-pressed", "false");
  });

  it("moves one on from its row, and shows each state's", async () => {
    let state: FaultView["state"] = "open";
    const moved = open({
      [LIST]: (request) => list(new URL(request.url).searchParams.get("state") === state ? [one({ state })] : []),
      [MOVE]: async (request) => {
        ({ state } = (await request.json()) as FaultView);
        return ok(whole({ state }));
      },
    });
    await press(`Mark fixed: ${SAID}`);
    expect(await screen.findByText(/^It's with the fixed ones\./)).toBeVisible();
    expect(await screen.findByText(/^No errors\./)).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Open \d/ })).toHaveFocus();
    });
    await press(/^Fixed/);
    await press(`Open again: ${SAID}`);
    expect(await screen.findByText(/^Nothing is marked fixed\./)).toBeVisible();
    await press(/^Open \d/);
    await press(`Ignore: ${SAID}`);
    await press(/^Ignored/);
    expect(await screen.findByRole("button", { name: `Open again: ${SAID}` })).toBeVisible();
    expect(moved).toEqual(["fixed", "open", "ignored"]);
  });

  it("opens at the state its address says, and reads on", async () => {
    open(
      {
        [LIST]: (request) =>
          new URL(request.url).searchParams.has("cursor")
            ? list([one({ id: OTHER, state: "ignored", name: "RangeError" })])
            : list([one({ state: "ignored" })], { next_cursor: "more" }),
      },
      `${PAGE}?show=ignored`,
    );
    const table = await screen.findByRole("table", { name: "Ignored, the last seen first" });
    await press("Show more");
    expect(await within(table).findByText(/^RangeError/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });

  it("says it when it can't be read, and when one has gone", async () => {
    let broken = true;
    open({
      [LIST]: () => (broken ? refused(403, "kernel.forbidden", "Not for you.") : list([one()])),
      [MOVE]: refused(404, "error-desk.error_not_found", "That error isn't on the list any more."),
    });
    expect(await screen.findByText("Not for you.")).toBeVisible();
    broken = false;
    await press("Try again");
    await press(`Ignore: ${SAID}`);
    expect(await screen.findByText("That error isn't on the list any more.")).toBeVisible();
  });
});

describe("one of them", () => {
  it("says the line, what led there, and each page and browser", async () => {
    open({ [LIST]: list([one()]), [READ]: ok(whole({ saw: "part", part: "shop's part of site.footer", times: 1201, back_at: "2029-12-30T07:40:00+00:00" })) });
    await press(`Open it: ${SAID}`);
    const dialog = await screen.findByRole("dialog", { name: "An error in a visitor's browser" });
    expect(await within(dialog).findByText("return cart.lines.length;")).toBeVisible();
    for (const said of [
      SAID,
      "src/modules/shop/Cart.tsx:88:14",
      "In the module Shop",
      "What visitors saw: a part of the page was missing. The rest of it was there. It was shop's part of site.footer.",
      "in the build index-CsO2uJtx.js",
      "It was marked fixed, and came back",
      "node_modules/react-dom/index.js:12:3",
      "/cart1,200 times",
      "An address with no page1 time",
      "Chrome 141 on Android1,201 times",
    ])
      expect(dialog).toHaveTextContent(said);
    expect(dialog).not.toHaveTextContent("more page");
  });

  it("says how many pages and browsers it doesn't name", async () => {
    open({ [LIST]: list([one()]), [READ]: ok(whole({ more_pages: 24, more_browsers: 1 })) });
    await press(`Open it: ${SAID}`);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("And 23 more pages")).toBeVisible();
    expect(within(dialog).getByText("And 1 more browser")).toBeVisible();
  });

  it("is marked fixed from there, which closes it", async () => {
    let fixed = false;
    const moved = open({
      [LIST]: () => list(fixed ? [] : [one()]),
      [READ]: ok(whole()),
      [MOVE]: () => {
        fixed = true;
        return ok(whole({ state: "fixed" }));
      },
    });
    await press(`Open it: ${SAID}`);
    await press("Mark fixed");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Open \d/ })).toHaveFocus();
    });
    expect(moved).toEqual(["fixed"]);
  });

  it("closes when it has gone meanwhile, and says so", async () => {
    let gone = false;
    open({
      [LIST]: () => list(gone ? [] : [one()]),
      [READ]: ok(whole()),
      [MOVE]: () => {
        gone = true;
        return refused(404, "error-desk.error_not_found", "It isn't on the list any more.");
      },
    });
    await press(`Open it: ${SAID}`);
    await press("Mark fixed");
    expect(await screen.findByText("It isn't on the list any more.")).toBeVisible();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("stays open when it couldn't be moved, and when another's move is done", async () => {
    let answer: (given: Answer) => void = () => undefined;
    open({
      [LIST]: list([one(), one({ id: OTHER, name: "RangeError" })]),
      [READ]: ok(whole()),
      [MOVE]: refused(403, "kernel.forbidden", "Not for you."),
      [`PUT ${API}/errors/${OTHER}`]: () =>
        new Promise((later) => {
          answer = later;
        }),
    });
    await press(/^Mark fixed: RangeError/);
    await press(`Open it: ${SAID}`);
    await screen.findByText("return cart.lines.length;");
    answer(ok(whole({ id: OTHER, state: "fixed" })));
    expect(await screen.findByText(/^It's with the fixed ones\./)).toBeVisible();
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Mark fixed" }));
    expect(await screen.findByText("Not for you.")).toBeVisible();
    expect(dialog).toBeVisible();
  });

  it("without source maps, says how to have them", async () => {
    const built = { file: "assets/index-CsO2uJtx.js", line: 1, column: 48213, mapped: false };
    open({ [LIST]: list([one(built)]), [READ]: ok(whole({ ...built, code: "", frames: [] })) });
    await press(`Open it: ${SAID}`);
    expect(await screen.findByText(/Add sourcemap: "hidden" to build in the site's web\/vite\.config\.ts/)).toBeVisible();
    expect(screen.queryByText("What led there")).toBeNull();
  });

  it("says nothing of a place when nothing says where it was", async () => {
    open({ [LIST]: list([one()]), [READ]: ok(whole({ file: "", line: null, column: null, code: "", mapped: false, frames: [] })) });
    await press(`Open it: ${SAID}`);
    expect(await screen.findByRole("heading", { name: "Pages" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Where it is" })).toBeNull();
  });

  it("is copied as text, or shown to copy by hand", async () => {
    const wrote = vi.fn<(text: string) => Promise<void>>().mockResolvedValueOnce().mockRejectedValue(new Error("No."));
    open({ [LIST]: list([one()]), [READ]: ok(whole()) });
    await press(`Open it: ${SAID}`);
    await screen.findByText("return cart.lines.length;");
    clipboard(wrote);
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Copy as text" }));
    expect(await screen.findByText("It's copied.")).toBeVisible();
    expect(wrote).toHaveBeenCalledWith(whole().text);
    expect(screen.queryByRole("textbox", { name: "As text" })).toBeNull();
    await userEvent.click(within(dialog).getByRole("button", { name: "Copy as text" }));
    const box = await screen.findByRole<HTMLTextAreaElement>("textbox", { name: "As text" });
    const selected = () => box.value.slice(box.selectionStart, box.selectionEnd);
    expect(box).toHaveFocus();
    expect(selected()).toBe(whole().text);
    // And each time after.
    box.setSelectionRange(0, 0);
    await userEvent.click(within(dialog).getByRole("button", { name: "Copy as text" }));
    await waitFor(() => {
      expect(box).toHaveFocus();
    });
    expect(selected()).toBe(whole().text);
  });

  it("says it when it can't be read", async () => {
    open({ [LIST]: list([one()]), [READ]: refused(404, "error-desk.error_not_found", "That error isn't on the list any more.") });
    await press(`Open it: ${SAID}`);
    expect(await within(await screen.findByRole("dialog")).findByText("That error isn't on the list any more.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Mark fixed" })).toBeNull();
  });
});

describe("the open ones as text", () => {
  it("are copied, or selected to copy by hand", async () => {
    const wrote = vi.fn<(text: string) => Promise<void>>().mockResolvedValueOnce().mockRejectedValue(new Error("No."));
    open({ [LIST]: list([one()]), [TEXT]: ok({ text: "All of them.", count: 50, total: 1204 }) });
    await press("Copy as text");
    const box = await screen.findByRole<HTMLTextAreaElement>("textbox", { name: "The last 50 of 1,204 errors" });
    clipboard(wrote);
    await press("Copy it");
    expect(await screen.findByText("It's copied.")).toBeVisible();
    await press("Copy it");
    expect(await screen.findByText("Your browser didn't copy it. It's selected: copy it yourself.")).toBeVisible();
    expect(box).toHaveFocus();
    await press("Close");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says when there are none, and when they can't be read", async () => {
    let broken = true;
    open({ [LIST]: list([]), [TEXT]: () => (broken ? refused(500, "kernel.internal", "It broke here.") : ok({ text: "", count: 0, total: 0 })) });
    await press("Copy as text");
    const dialog = await screen.findByRole("dialog");
    broken = false;
    await userEvent.click(await within(dialog).findByRole("button", { name: "Try again" }));
    expect(await within(dialog).findByText("There are no open errors.")).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: "Copy it" })).toBeNull();
  });
});

it("is admin's alone", async () => {
  open({ [LIST]: list([one()]) }, PAGE, []);
  await waitFor(() => {
    expect(screen.queryByText("Loading…")).toBeNull();
  });
  expect(screen.queryByRole("heading", { name: "Page errors" })).toBeNull();
});
