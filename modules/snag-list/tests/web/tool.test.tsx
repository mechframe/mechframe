/**
 * The flag on the site's own pages (`dev plans/contracts/snag-list.md` §2): who sees it, a
 * thing picked by a press and by keys without the page hearing it, the words saved with the
 * spot and kept through a move, the ones here moved on, and the flag put away. jsdom draws
 * nothing, so each thing on the page is given a box.
 */
import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { testUser } from "@/kernel/testing";

import type { SnagView } from "../../web/api";
import { ADD, CHANGE, HERE, ID, OTHER, held, here, ok, one, open, refused, user, type Answers } from "./support";

const flag = () => screen.findByRole("button", { name: /^Snag list: / });
const panel = () => screen.findByRole("dialog");
const press = async (name: string | RegExp) => {
  await userEvent.click(await within(await panel()).findByRole("button", { name }));
};
const glass = () => screen.findByRole("application", { name: "Point at what's wrong" });
const thing = (selector: string) => document.querySelector(selector) as HTMLElement;

/** Each time a thing was brought to where it can be seen. */
const brought = vi.fn();

/** Opens the page and the panel. */
async function start(answers: Answers, path = "/music") {
  const sent = open(path, answers);
  await userEvent.click(await flag());
  return sent;
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  brought.mockClear();
  document.elementsFromPoint = () => [];
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
    return this.id === "card" || this.localName === "main" ? new DOMRect(0, 0, 400, 400) : new DOMRect(100, 100, 200, 100);
  });
  Element.prototype.scrollIntoView = brought;
  window.scrollBy = vi.fn();
});

describe("the flag", () => {
  it("is staff's alone, and says how many are open here", async () => {
    open("/music", { [HERE]: here() }, testUser({ roles: ["member"] }));
    await screen.findByRole("heading", { name: "Music" });
    expect(screen.queryByRole("complementary", { name: "Snag list" })).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("asks about the page that's open", async () => {
    const sent = open("/music", { [HERE]: here(one(), one({ id: OTHER, state: "check" })) });
    await waitFor(async () => {
      expect(await flag()).toHaveAccessibleName("Snag list: 2 things open on this page");
    });
    expect(sent).toEqual([{ asked: HERE, search: "?path=/music", body: undefined }]);
  });

  it("isn't there for staff the site doesn't let in yet, and is when the list can't be read", async () => {
    open("/music", { [HERE]: refused(403, "auth.second_factor_required", "Set up a second factor first.") });
    await waitFor(() => {
      expect(fetch).toHaveBeenCalled();
    });
    await waitFor(() => {
      expect(screen.queryByRole("complementary", { name: "Snag list" })).toBeNull();
    });
  });

  it("can be put away in this browser, and the panel closes with Escape", async () => {
    await start({ [HERE]: here() });
    expect(await screen.findByRole("heading", { name: "Snag list" })).toHaveFocus();
    expect(await screen.findByText("Nothing is open on this page.")).toBeVisible();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(await flag()).toHaveFocus();
    await userEvent.click(await flag());
    await press("Hide the flag");
    expect(await screen.findByText(/^The flag is hidden in this browser/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Snag list: / })).toBeNull();
    expect(localStorage.getItem("snag-list.flag")).toBe("hidden");
    // The admin page's, in another tab, brings it back.
    act(() => {
      localStorage.removeItem("snag-list.flag");
      window.dispatchEvent(new StorageEvent("storage"));
    });
    expect(await flag()).toBeVisible();
  });
});

describe("pointing", () => {
  it("picks what's under the press, says it back, and saves it with the spot", async () => {
    let made: SnagView[] = [];
    const sent = await start({
      [HERE]: () => here(...made),
      [ADD]: () => {
        made = [one()];
        return { status: 201, body: one() };
      },
    }, "/music?page=2");
    document.documentElement.dataset.theme = "machined-light";
    document.title = "Music";
    await press("Point at it");
    expect(await glass()).toHaveFocus();
    document.elementsFromPoint = () => [thing("[role=application]"), thing("#cover"), document.body];
    fireEvent.pointerMove(await glass(), { clientX: 150, clientY: 175, pointerType: "mouse" });
    expect(await screen.findByText("Picture “Catalyst”")).toBeInTheDocument();
    fireEvent.click(await glass(), { clientX: 150, clientY: 175 });

    const box = within(await panel()).getByRole("textbox", { name: "What's wrong?" });
    expect(box).toHaveFocus();
    expect(within(await panel()).getByText("Picture “Catalyst”")).toBeVisible();
    await press("Save");
    expect(await screen.findByText("Say what's wrong first.")).toBeVisible();
    await userEvent.type(box, "It's cut off.");
    await press("Save");
    expect(await screen.findByText("It's on the list.")).toBeVisible();
    expect(sent.find(({ asked }) => asked === ADD)?.body).toEqual({
      words: "It's cut off.",
      path: "/music",
      query: "?page=2",
      title: "Music",
      selector: "#cover",
      thing: "picture",
      says: "Catalyst",
      at_x: 0.25,
      at_y: 0.75,
      width: window.innerWidth,
      height: window.innerHeight,
      theme: "machined-light",
    });
    expect(await within(await panel()).findByRole("list", { name: "On this page" })).toHaveTextContent("It's cut off.");
    await waitFor(async () => {
      expect(within(await panel()).getByRole("button", { name: "Point at it" })).toHaveFocus();
    });
    expect(sessionStorage).toHaveLength(0);
  });

  it("goes through the page by keys, and stops with Escape wherever the focus is", async () => {
    await start({ [HERE]: here() });
    await press("Point at it");
    await userEvent.keyboard("{Enter}"); // nothing picked yet
    await userEvent.keyboard("{End}{ArrowUp}");
    const said = await screen.findByRole("status");
    const names = [said.textContent];
    await userEvent.keyboard("{Home}{ArrowRight}");
    names.push(said.textContent);
    expect(names).toEqual(["Link “About us”", "Header “Test Site Your account Admin Sign out”"]);
    await userEvent.keyboard("{Home}");
    expect(said).toHaveTextContent("Link “Skip to the content”");
    await userEvent.keyboard("{End}{ArrowLeft}");
    await userEvent.keyboard(" ");
    expect(await within(await panel()).findByText("Link “About us”")).toBeVisible();
    await press("Point again");
    const bar = await screen.findByRole("button", { name: "Move this up" });
    await userEvent.click(bar);
    expect(screen.getByRole("button", { name: "Move this down" })).toBeVisible();
    expect(await glass()).toHaveFocus();
    screen.getByRole("button", { name: "Stop" }).focus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("application")).toBeNull();
    expect(within(await panel()).getByText("Link “About us”")).toBeVisible(); // as it was
  });

  it("keeps Tab among its own, so no link on the page is reached and followed", async () => {
    await start({ [HERE]: here() });
    await press("Point at it");
    const stops = [await glass(), ...["Stop", "The whole page", "Move this up"].map((name) => screen.getByRole("button", { name }))];
    for (const stop of [...stops.slice(1), stops[0]]) {
      await userEvent.tab();
      expect(stop).toHaveFocus();
    }
    await userEvent.tab({ shift: true });
    expect(stops[3]).toHaveFocus();
  });

  it("saves what was sent once, however the panel is shut and opened while it's on its way", async () => {
    const slow = held(() => ({ status: 201, body: one() }));
    const sent = await start({ [HERE]: here(), [ADD]: slow.answer });
    await press("The whole page");
    await userEvent.type(await screen.findByRole("textbox", { name: "What's wrong?" }), "All of it.");
    await press("Save");
    // Nothing said now would be in what was sent.
    const locked = () => {
      expect(screen.getByRole("textbox", { name: "What's wrong?" })).toHaveAttribute("readonly");
      for (const name of ["Saving…", "Point again", "Cancel"]) expect(screen.getByRole("button", { name })).toBeDisabled();
    };
    locked();
    await press("Close the snag list");
    await userEvent.click(await flag());
    await screen.findByRole("textbox", { name: "What's wrong?" });
    locked();
    slow.go();
    expect(await screen.findByText("Nothing is open on this page.")).toBeVisible();
    expect(sent.filter(({ asked }) => asked === ADD)).toHaveLength(1);
    expect(sessionStorage).toHaveLength(0);
  });

  it("takes what's around it, or the whole page, and keeps the words", async () => {
    await start({ [HERE]: here() });
    await press("Point at it");
    document.elementsFromPoint = () => [thing("#cover")];
    fireEvent.click(await glass(), { clientX: 100, clientY: 100 });
    await userEvent.type(await screen.findByRole("textbox", { name: "What's wrong?" }), "Too close.");
    await press("Take what's around it");
    expect(within(await panel()).getByText("Part of the page “Catalyst”")).toBeVisible();
    expect(screen.getByRole("textbox", { name: "What's wrong?" })).toHaveValue("Too close.");
    expect(within(await panel()).queryByRole("button", { name: "Take what's around it" })).toBeNull();
    await press("Point again");
    document.elementsFromPoint = () => [document.body];
    fireEvent.click(await glass(), { clientX: 1, clientY: 1 });
    expect(within(await panel()).getByText("The whole page")).toBeVisible();
    expect(screen.getByRole("textbox", { name: "What's wrong?" })).toHaveValue("Too close.");
    await press("Cancel");
    expect(await screen.findByText("Nothing is open on this page.")).toBeVisible();
    expect(sessionStorage).toHaveLength(0);
  });

  it("says why it wasn't saved, and keeps the words through a reload", async () => {
    const answers = { [HERE]: here(), [ADD]: refused(409, "snag-list.full", "The list is full. Work through some of it first.") };
    await start(answers);
    await press("The whole page");
    await userEvent.type(await screen.findByRole("textbox", { name: "What's wrong?" }), "All of it.");
    await press("Save");
    expect(await screen.findByText("The list is full. Work through some of it first.")).toBeVisible();
    await press("Close the snag list");
    expect(await flag()).toHaveAccessibleName("Snag list: nothing open on this page, and one not saved");
    expect(JSON.parse(sessionStorage.getItem(`snag-list.draft.${user.id}`) ?? "null")).toMatchObject({ thing: "page", words: "All of it." });
    cleanup(); // the page is left, and opened again
    await start(answers);
    expect(await screen.findByRole("textbox", { name: "What's wrong?" })).toHaveValue("All of it.");
    expect(within(await panel()).getByText("The whole page")).toBeVisible();
  });
});

describe("the ones on this page", () => {
  it("are shown where they are, and one whose spot went says so", async () => {
    await start({ [HERE]: here(one({ thing: "picture" }), one({ id: OTHER, words: "Gone.", selector: "#lost", width: 3000 }), one({ id: "3", words: "All.", selector: null, thing: "page", says: "" })) });
    const items = await within(await screen.findByRole("list", { name: "On this page" })).findAllByRole("listitem");
    await waitFor(() => {
      expect(items[0]).toHaveTextContent("Picture “Catalyst”Seen on a narrower screen: 390 by 844, Safari on iPhone");
    });
    expect(items[1]).toHaveTextContent("The spot isn't here now.");
    expect(items[1]).not.toHaveTextContent("narrower");
    expect(items[2]).toHaveTextContent("The whole page");
    expect(items[2]).not.toHaveTextContent("isn't here");
    const pin = await waitFor(() => {
      const found = document.querySelector<HTMLElement>(".mf-snag-pin");
      if (!found) throw new Error("No pin yet.");
      return found;
    });
    expect(pin).toHaveTextContent("1");
    await userEvent.click(pin);
    expect(within(items[0] as HTMLElement).getByRole("button", { name: /^1/ })).toHaveAttribute("aria-current", "true");
    await waitFor(() => {
      expect(brought).toHaveBeenCalled();
    });
    await userEvent.click(within(items[0] as HTMLElement).getByRole("button", { name: /^1/ }));
  });

  it("move on, each by its own button, and one done goes", async () => {
    let now = one();
    const sent = await start({
      [HERE]: () => here(...(now.state === "done" ? [] : [now])),
      [CHANGE]: async (request) => {
        const body = (await request.json()) as { state: SnagView["state"]; words: string };
        now = { ...now, ...body, version: now.version + 1 };
        return ok(now);
      },
    });
    await press("Mark fixed: It's cut off.");
    expect(await screen.findByText("Fixed, to check")).toBeVisible();
    await waitFor(() => {
      expect(document.activeElement).toHaveAttribute("data-snag", ID);
    });
    await press("Still wrong: It's cut off.");
    await press("Mark fixed: It's cut off.");
    await press("It's good: It's cut off.");
    expect(await screen.findByText("Nothing is open on this page.")).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Snag list" })).toHaveFocus();
    });
    const moves = sent.filter(({ asked }) => asked === CHANGE).map(({ body }) => body);
    expect(moves).toEqual(
      ["check", "fix", "check", "done"].map((state, at) => ({ words: "It's cut off.", state, version: 3 + at })),
    );
  });

  it("leave the focus with a new one being said when the last press is only now in", async () => {
    const slow = held(() => ok(one({ state: "check", version: 4 })));
    await start({ [HERE]: here(one()), [CHANGE]: slow.answer });
    await press("Mark fixed: It's cut off.");
    await press("The whole page");
    await userEvent.type(await screen.findByRole("textbox", { name: "What's wrong?" }), "All");
    slow.go();
    expect(await screen.findByText("Marked fixed. Look at it here, then say if it's good.")).toBeVisible();
    await userEvent.keyboard(" of it.");
    expect(screen.getByRole("textbox", { name: "What's wrong?" })).toHaveValue("All of it.");
  });

  it("say it when somebody else got there first, and are read again", async () => {
    let reads = 0;
    await start({
      [HERE]: () => {
        reads += 1;
        return here(one({ words: reads === 1 ? "It's cut off." : "Theirs." }));
      },
      [CHANGE]: refused(409, "snag-list.changed", "Someone else changed it meanwhile."),
    });
    await press("Mark fixed: It's cut off.");
    expect(await screen.findByText("Someone else changed it meanwhile.")).toBeVisible();
    expect(await screen.findByText("Theirs.")).toBeVisible();
  });

  it("open at the one an address asks for, or say it's gone", async () => {
    open(`/music#snag=${ID}`, { [HERE]: here(one()) });
    expect(await within(await panel()).findByRole("button", { name: /^1/ })).toHaveAttribute("aria-current", "true");
    await waitFor(() => {
      expect(brought).toHaveBeenCalled();
    });
  });

  it("say when the one asked for is done", async () => {
    localStorage.setItem("snag-list.flag", "hidden"); // it opens all the same
    open(`/music#snag=${OTHER}`, { [HERE]: here(one()) });
    expect(await screen.findByText("The one you asked for is done, or off the list.")).toBeVisible();
    expect(within(await panel()).queryByRole("button", { name: "Hide the flag" })).toBeNull();
  });

  it("say when the one asked for may be past the ones shown", async () => {
    const many = Array.from({ length: 100 }, (_, at) => one({ id: String(at) }));
    open(`/music#snag=${OTHER}`, { [HERE]: here(...many) });
    expect(await screen.findByText("The one you asked for isn't among the first 100 here. If it's still open, the whole list has it.")).toBeVisible();
  });

  it("can be asked for again when they couldn't be read", async () => {
    let broken = true;
    await start({ [HERE]: () => (broken ? refused(500, "kernel.error", "Something went wrong.") : here(one())) });
    expect(await screen.findByText("What's open on this page couldn't be loaded.", {}, { timeout: 12_000 })).toBeVisible();
    broken = false;
    await press("Try again");
    expect(await screen.findByText("It's cut off.")).toBeVisible();
  });
});
