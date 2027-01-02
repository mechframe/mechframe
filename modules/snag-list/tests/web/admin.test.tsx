/**
 * The Snag list, /admin/snags (`dev plans/contracts/snag-list.md` §2): each state's, moved on by
 * its own buttons, opened where it is; one's words changed or the whole of it taken off; all of
 * what's to fix as text; and the flag brought back.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { askedFor, narrower, plural, screenWords, seenAt, themeWords, thingWords, type SnagView } from "../../web/api";
import { CHANGE, ID, LIST, OTHER, READ, REMOVE, TEXT, held, list, ok, one, open, refused } from "./support";

const PAGE = "/admin/snags";
const table = (name = "To fix, newest first") => screen.findByRole("table", { name });
/** What the browser does with what's copied. */
const clipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
};
const press = async (name: string | RegExp) => {
  await userEvent.click(await screen.findByRole("button", { name }));
};

const themes = (given: Record<string, string>) => {
  for (const name of ["theme", "themeLight", "themeDark"]) Reflect.deleteProperty(document.documentElement.dataset, name);
  Object.assign(document.documentElement.dataset, given);
};

beforeEach(() => {
  localStorage.clear();
});
afterEach(() => {
  themes({});
});

describe("the words", () => {
  it("say the thing, the screen and the theme", () => {
    expect(thingWords(one())).toBe("Picture “Catalyst”");
    expect(thingWords(one({ thing: "page", says: "" }))).toBe("The whole page");
    expect(screenWords(one())).toBe("390 by 844, Safari on iPhone");
    expect(screenWords(one({ device: "" }))).toBe("390 by 844");
    expect(themeWords("machined-light")).toBe("Machined light");
    expect([plural(1, "thing"), plural(1204, "thing")]).toEqual(["1 thing", "1,204 things"]);
    expect([narrower(one(), 1280), narrower(one(), 490), narrower(one(), 491)]).toEqual([true, false, true]);
  });

  it("make an address that shows one, and read it back", () => {
    const there = seenAt(one({ query: "?page=2" }));
    expect(there).toBe(`/music?page=2#snag=${ID}`);
    expect(askedFor(there.slice(there.indexOf("#")))).toBe(ID);
    for (const not of ["", "#main", "#snag=", "#snag=../x", ID]) expect(askedFor(not)).toBeNull();
  });
});

describe("the list", () => {
  it("says what's wrong, where, on what screen and who said it", async () => {
    open(PAGE, { [LIST]: list([one(), one({ id: OTHER, words: "All of it.", selector: null, thing: "page", says: "", width: 5000, title: "", theme: "", by: null })]) });
    const [, first, second] = await within(await table()).findAllByRole("row");
    for (const said of ["It's cut off.", "Picture “Catalyst”", "/music", "390 by 844, Safari on iPhone", "Ana"]) expect(first).toHaveTextContent(said);
    expect(second).toHaveTextContent("The whole page");
    expect(within(first as HTMLElement).getByRole("link", { name: "See it there: It's cut off." })).toHaveAttribute("href", `/music#snag=${ID}`);
    const wide = vi.spyOn(window, "open").mockReturnValue(null);
    await press("Open it that wide: It's cut off.");
    expect(wide).toHaveBeenCalledWith(`/music#snag=${ID}`, "_blank", "popup,noopener,width=390,height=844");
    expect(within(second as HTMLElement).queryByRole("button", { name: /^Open it that wide/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Done 1,204" })).toHaveAttribute("aria-pressed", "false");
  });

  it.each([
    ["on a site that offers two", { theme: "machined-light", themeLight: "machined-light", themeDark: "machined-dark" }, true],
    ["but not on a site with one", { theme: "machined-light" }, false],
  ])("names the theme it was seen in %s", async (_, offered, named) => {
    vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: () => undefined, removeEventListener: () => undefined }));
    themes(offered);
    open(PAGE, { [LIST]: list([one()]) });
    expect(await screen.findByText("390 by 844, Safari on iPhone")).toBeVisible();
    expect(screen.queryAllByText("Machined light")).toHaveLength(named ? 1 : 0);
  });

  it("breaks a long address at its parts, and keeps a first one whole", async () => {
    open(PAGE, { [LIST]: list([one({ path: "/a/long/way/", title: "" }), one({ id: OTHER, path: "/", title: "" })]) });
    const [long, home] = within(await table()).getAllByRole("cell", { name: /^\// });
    expect(long?.querySelector(".mf-snag-where > span")?.innerHTML).toBe("/a/<wbr>long/<wbr>way/<wbr>");
    expect(home).toHaveTextContent(/^\/$/);
  });

  it("moves one on, and shows each state's", async () => {
    let state: SnagView["state"] = "fix";
    const sent = open(PAGE, {
      [LIST]: (request) => {
        const asked = new URL(request.url).searchParams.get("state") as SnagView["state"];
        return list(asked === state ? [one({ state })] : []);
      },
      [CHANGE]: async (request) => {
        ({ state } = (await request.json()) as SnagView);
        return ok(one({ state }));
      },
    });
    await press("Mark fixed: It's cut off.");
    expect(await screen.findByText("It's to be checked now.")).toBeVisible();
    expect(await screen.findByText(/^Nothing to fix\./)).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^To fix/ })).toHaveFocus();
    });
    await press(/^To check/);
    await press("It's good: It's cut off.");
    expect(await screen.findByText(/^Nothing to look at\./)).toBeVisible();
    await press(/^Done/);
    await press("Open again: It's cut off.");
    expect(await screen.findByText(/^Nothing done yet\./)).toBeVisible();
    expect(sent.filter(({ asked }) => asked === CHANGE).map(({ body }) => (body as SnagView).state)).toEqual(["check", "done", "fix"]);
  });

  it("opens at the state its address says, and reads on", async () => {
    open(`${PAGE}?show=check`, {
      [LIST]: (request) =>
        new URL(request.url).searchParams.has("cursor") ? list([one({ id: OTHER, state: "check", words: "The second." })]) : list([one({ state: "check" })], { next_cursor: "more" }),
    });
    const shown = await table("To check, newest first");
    await press("Show more");
    expect(await within(shown).findByText("The second.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });

  it("says it when somebody else got there first, and when it can't be read", async () => {
    let broken = true;
    open(PAGE, {
      [LIST]: () => (broken ? refused(403, "kernel.forbidden", "Not for you.") : list([one()])),
      [CHANGE]: refused(409, "snag-list.changed", "Someone else changed it meanwhile."),
    });
    expect(await screen.findByText("Not for you.")).toBeVisible();
    broken = false;
    await press("Try again");
    await press("Mark fixed: It's cut off.");
    expect(await screen.findByText("Someone else changed it meanwhile.")).toBeVisible();
  });

  it("brings the flag back", async () => {
    localStorage.setItem("snag-list.flag", "hidden");
    open(PAGE, { [LIST]: list([]) });
    await press("Show it again");
    expect(await screen.findByText("The flag is back on the site's pages.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Show it again" })).toBeNull();
    expect(localStorage).toHaveLength(0);
  });
});

describe("changing one", () => {
  it("saves its words, and says what's refused", async () => {
    let words = "It's cut off.";
    const sent = open(PAGE, {
      [LIST]: () => list([one({ words })]),
      [CHANGE]: async (request) => {
        const asked = (await request.json()) as SnagView;
        if (asked.words === "Mine.") return refused(409, "snag-list.full", "Not now.");
        words = asked.words;
        return ok(one({ words }));
      },
    });
    await press("Change it: It's cut off.");
    const box = await screen.findByRole("textbox", { name: "What's wrong?" });
    expect(screen.getByRole("dialog")).toHaveTextContent("Picture “Catalyst”, on /music. Seen on 390 by 844, Safari on iPhone.");
    await userEvent.clear(box);
    await press("Save");
    expect(await screen.findByText("Say what's wrong.")).toBeVisible();
    await userEvent.type(box, "Mine.");
    await press("Save");
    expect(await screen.findByText("Not now.")).toBeVisible();
    await userEvent.clear(box);
    await userEvent.type(box, "Cut off on a phone.");
    await press("Save");
    expect(await within(await table()).findByText("Cut off on a phone.")).toBeVisible();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(sent.filter(({ asked }) => asked === CHANGE).at(-1)?.body).toEqual({ words: "Cut off on a phone.", state: "fix", version: 3 });
  });

  it("says what someone else made of it, keeps what's typed, and saves that over theirs", async () => {
    let held = one({ words: "Cut off at the top.", state: "check", version: 4 });
    const sent = open(PAGE, {
      [LIST]: () => list([one()]),
      [READ]: () => ok(held),
      [CHANGE]: async (request) => {
        const asked = (await request.json()) as SnagView;
        if (asked.version !== held.version) return refused(409, "snag-list.changed", "Someone changed it since.");
        held = one({ ...asked, version: held.version + 1 });
        return ok(held);
      },
    });
    await press("Change it: It's cut off.");
    const box = await screen.findByRole("textbox", { name: "What's wrong?" });
    await userEvent.type(box, " On a phone.");
    await press("Save");
    expect(await screen.findByText("Someone changed it since. Save again to put your words in place of theirs.")).toBeVisible();
    expect(screen.getByText("Now, under To check: “Cut off at the top.”")).toBeVisible();
    expect(box).toHaveValue("It's cut off. On a phone.");
    await press("Save");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    // It stays where they moved it.
    expect(sent.filter(({ asked }) => asked === CHANGE).at(-1)?.body).toEqual({ words: "It's cut off. On a phone.", state: "check", version: 4 });
  });

  it("says it's gone when someone took it off meanwhile", async () => {
    open(PAGE, {
      [LIST]: list([one()]),
      [READ]: refused(404, "snag-list.snag_not_found", "It isn't on the list any more."),
      [CHANGE]: refused(409, "snag-list.changed", "Someone changed it since."),
    });
    await press("Change it: It's cut off.");
    await press("Save");
    expect(await screen.findByText("It isn't on the list any more.")).toBeVisible();
  });

  it("takes one off for good, once asked twice", async () => {
    let gone = false;
    const sent = open(PAGE, {
      [LIST]: () => list(gone ? [] : [one()]),
      [REMOVE]: () => {
        gone = true;
        return { status: 204 };
      },
    });
    await press("Change it: It's cut off.");
    await press("Take it off the list");
    await press("Keep it");
    expect(await screen.findByRole("textbox", { name: "What's wrong?" })).toHaveValue("It's cut off.");
    await press("Take it off the list");
    expect(sent.some(({ asked }) => asked === REMOVE)).toBe(false);
    await press("Take it off");
    expect(await screen.findByText("It's off the list.")).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^To fix/ })).toHaveFocus();
    });
  });
});

describe("where the focus goes, and whose dialog closes", () => {
  it("is back on the row's own button, a look at taking it off among the way", async () => {
    open(PAGE, { [LIST]: list([one()]) });
    await press("Change it: It's cut off.");
    await press("Take it off the list");
    expect(await screen.findByRole("heading", { name: "Take it off the list?" })).toHaveFocus();
    await press("Keep it");
    expect(await screen.findByRole("heading", { name: "Change it" })).toHaveFocus();
    await press("Cancel");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Change it: It's cut off." })).toHaveFocus();
    });
  });

  it("leaves another one's dialog, and its words, when a save left behind is in", async () => {
    const slow = held(() => ok(one({ version: 4 })));
    open(PAGE, { [LIST]: list([one(), one({ id: OTHER, words: "Too small." })]), [CHANGE]: slow.answer });
    await press("Change it: It's cut off.");
    await press("Save");
    await press("Cancel");
    await press("Change it: Too small.");
    const box = await screen.findByRole("textbox", { name: "What's wrong?" });
    await userEvent.type(box, " To read.");
    slow.go();
    expect(await screen.findByText("It's changed.")).toBeVisible();
    await new Promise((settled) => setTimeout(settled, 20));
    expect(screen.getByRole("textbox", { name: "What's wrong?" })).toHaveValue("Too small. To read.");
  });
});

describe("the text", () => {
  it("is all there is to fix, copied in one press", async () => {
    const copied = vi.fn(() => Promise.resolve());
    clipboard(copied);
    open(PAGE, { [LIST]: list([one()]), [TEXT]: ok({ text: "1. /music", count: 200, total: 1204 }) });
    await press("Copy as text");
    expect(await screen.findByRole("textbox", { name: "The first 200 of 1,204 things" })).toHaveValue("1. /music");
    await press("Copy it");
    expect(copied).toHaveBeenCalledWith("1. /music");
    expect(await screen.findByText("It's copied.")).toBeVisible();
  });

  it("is selected when the browser won't copy it", async () => {
    clipboard(() => Promise.reject(new Error("No.")));
    open(PAGE, { [LIST]: list([one()]), [TEXT]: ok({ text: "1. /music", count: 1, total: 1 }) });
    await press("Copy as text");
    await press("Copy it");
    expect(await screen.findByText(/^Your browser didn't copy it\./)).toBeVisible();
    const box = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "1 thing" });
    expect([box.selectionStart, box.selectionEnd]).toEqual([0, 9]);
  });

  it("says there's nothing, and when it can't be read", async () => {
    let broken = true;
    open(PAGE, { [LIST]: list([]), [TEXT]: () => (broken ? refused(403, "kernel.forbidden", "Not for you.") : ok({ text: "", count: 0, total: 0 })) });
    await press("Copy as text");
    expect(await screen.findByText("The text couldn't be loaded.")).toBeVisible();
    broken = false;
    await press("Try again");
    expect(await screen.findByText("There's nothing to fix.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Copy it" })).toBeNull();
    await press("Close");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
