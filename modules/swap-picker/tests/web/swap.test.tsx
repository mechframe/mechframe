/**
 * swap-picker's web (`dev plans/contracts/swap-picker.md` §2, §7): the hook and
 * the plain picker a page draws, by mouse and by keyboard, and Content › Swap
 * picker with its editor, for someone who may only edit, someone who may put
 * one live, and both. Every answer comes from a fetch that answers by method
 * and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp, renderWithKernel, testUser } from "@/kernel/testing";

import type { AdminChoice, AdminPicker, AdminPickers, LiveChoice, LivePicker, SwapPicture } from "../../web/api";
import { body, changed, formOf, lackWords, merged, moved, newChoice, problems, problemsIn, said, settled } from "../../web/editing";
import swap from "../../web/module.web";
import { SwapPicker, useSwapPicker } from "../../web/public";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const BASE = "/api/swap-picker";
const LIVE = `${BASE}/pickers/base`;
const LIST = `${BASE}/admin/pickers`;
const ONE = `${LIST}/base`;
const ABOUT = `${BASE}/admin/about`;
const OAT = "11111111-1111-4111-8111-111111111111";
const PICK = "51111111-1111-4111-8111-111111111111";
const RYE = "22222222-2222-4222-8222-222222222222";
const TART = "91111111-1111-4111-8111-111111111111";
const SIGNED = "2026-12-01T15:30:00+00:00";
const LATER = "2026-12-20T15:30:00+00:00";

function picture(id: string): SwapPicture {
  const frame = { srcset: "", width: 1200, height: 900 };
  return { kind: "render", id, url: `/renders/${id}.svg`, ...frame, alt: `A ${id} loaf`, decorative: false, blink: null };
}

function liveChoice(overrides: Partial<LiveChoice> = {}): LiveChoice {
  return {
    id: OAT,
    name: "Oat base",
    picture: picture("oat"),
    color: "mint",
    notes: [{ heading: "What changes", text: "Oats in place of wheat." }, { heading: "", text: "Chewier." }],
    allergens: { heading: "Allergens", text: "Contains oats and sesame." },
    about: { type: "dishes.version", id: TART, title: "Oat tart", path: "/dishes/tart" },
    ...overrides,
  };
}

/** What the first choice is, as the editor reads it. */
const TARTS: NonNullable<AdminChoice["about"]> = { type: "dishes.version", id: TART, title: "Oat tart", line: "A dish's version", state: "live", path: "/dishes/tart", caution: "Contains wheat, milk and oats.", changed: SIGNED, changed_since: false };

const PICKER: LivePicker = {
  place: "base",
  title: "Pick your base",
  lead: "The filling stays the same.",
  choices: [
    liveChoice(),
    liveChoice({ id: RYE, name: "Rye base", picture: picture("rye"), color: null, notes: [], allergens: { heading: "", text: "Contains rye." }, about: null }),
    liveChoice({ id: "3", name: "Corn base", picture: null, color: null, notes: [], allergens: { heading: "Allergens", text: "Nothing to warn about." }, about: null }),
  ],
};

function choice(overrides: Partial<AdminChoice> = {}): AdminChoice {
  return {
    id: OAT,
    name: "Oat base",
    picture: picture("oat"),
    held: { render: "oat", image_id: null, blink_image_id: null },
    color: "mint",
    notes: [{ heading: "What changes", text: "Oats in place of wheat." }],
    allergens: { heading: "Allergens", text: "Contains oats and sesame." },
    about: TARTS,
    ...overrides,
  };
}

function rye(overrides: Partial<AdminChoice> = {}): AdminChoice {
  return choice({ id: RYE, name: "Rye base", picture: picture("rye"), held: { render: "rye", image_id: null, blink_image_id: null }, color: null, notes: [], allergens: { heading: "", text: "Contains rye." }, about: null, ...overrides });
}

function picker(overrides: Partial<AdminPicker> = {}): AdminPicker {
  return { id: PICK, place: "base", title: "Pick your base", lead: "", choices: [choice(), rye()], status: "draft", missing: [], needs_look: false, version: 3, updated_at: "2026-12-14T12:00:00+00:00", ...overrides };
}

function pickers(now: AdminPicker | null, where: string | null = "the home page, under Pick your base"): AdminPickers {
  return {
    places: [{ place: "base", name: "Base", where, picker: now }],
    renders: [
      { key: "oat", label: "Oat loaf", picture: picture("oat") },
      { key: "rye", label: "Rye loaf", picture: picture("rye") },
    ],
    colors: [{ key: "mint", label: "Mint", swatch: "#bfe8d0" }],
  };
}

const THING = { type: "dishes.version", id: TART, title: "Oat tart", line: "A dish's version", live: true, caution: "Contains wheat, milk and oats.", changed: SIGNED };

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const url = new URL(request.url);
      const all: Answers = {
        [`GET ${ABOUT}`]: { status: 200, body: { types: [{ type: "dishes.version", label: "Dish versions" }], items: url.searchParams.get("type") ? [THING] : [], next_cursor: null } },
        ...answers,
      };
      const found = all[`${request.method} ${url.pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Someone saved this picker since you opened it. Here is how it reads now.", code, ...extra } };
}

function staff(...permissions: string[]) {
  return testUser({ name: "A. Baker", roles: ["member", "editor"], second_factor: true, permissions });
}
const MANAGE = "swap-picker.picker.manage";
const PUBLISH = "swap-picker.picker.publish";
const both = staff(MANAGE, PUBLISH);

async function json(request: Request | undefined): Promise<Record<string, unknown>> {
  if (!request) throw new Error("That request was never sent.");
  return (await request.json()) as Record<string, unknown>;
}

function called(sent: readonly Request[], method: string, path: string): Request[] {
  return sent.filter((each) => each.method === method && new URL(each.url).pathname === path);
}

function edit(session = both) {
  return renderApp({ path: "/admin/swap-picker/base", modules: [swap], session });
}

const radio = (name: string) => screen.getByRole("radio", { name });

describe("the picker on a page", () => {
  it("opens on the first choice, and a press changes the picture, the words and the allergen line", async () => {
    routed({ [`GET ${LIVE}`]: { status: 200, body: PICKER } });
    renderWithKernel(<SwapPicker place="base" />);
    const section = await screen.findByRole("region", { name: "Pick your base" });
    expect(within(section).getByText("The filling stays the same.")).toBeInTheDocument();
    expect(screen.getByRole("radiogroup", { name: "Pick your base" })).toBeInTheDocument();
    expect(radio("Oat base")).toBeChecked();
    expect(radio("Oat base")).toHaveAttribute("data-color", "mint");
    expect(screen.getByRole("img", { name: "A oat loaf" })).toHaveAttribute("src", "/renders/oat.svg");
    expect(screen.getByText(/Oats in place of wheat/)).toHaveTextContent("What changes: Oats in place of wheat.");
    expect(screen.getByText(/Contains oats/)).toHaveTextContent("Allergens: Contains oats and sesame.");
    expect(screen.getByRole("link", { name: "More about Oat tart" })).toHaveAttribute("href", "/dishes/tart");
    const panel = screen.getByRole("heading", { level: 3, name: "Oat base" }).closest("[aria-live]");
    expect(panel).toHaveAttribute("aria-atomic", "true");
    expect(panel).toHaveAttribute("data-color", "mint");

    await userEvent.click(radio("Rye base"));
    expect(radio("Rye base")).toBeChecked();
    expect(radio("Oat base")).not.toBeChecked();
    expect(screen.getByRole("img", { name: "A rye loaf" })).toBeInTheDocument();
    expect(screen.queryByText(/Contains oats/)).not.toBeInTheDocument();
    // The panel itself stays, so a screen reader hears what's new in it.
    expect(panel).toBeInTheDocument();
    expect(panel).toHaveTextContent("Rye baseContains rye.");
    expect(panel).not.toHaveAttribute("data-color");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("moves by the arrow keys, round the ends, one stop for Tab", async () => {
    routed({ [`GET ${LIVE}`]: { status: 200, body: PICKER } });
    renderWithKernel(<SwapPicker place="base" level={3} />);
    await screen.findByRole("heading", { level: 3, name: "Pick your base" });
    await userEvent.tab();
    expect(radio("Oat base")).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}");
    expect(radio("Rye base")).toHaveFocus();
    expect(radio("Rye base")).toBeChecked();
    expect(radio("Oat base")).toHaveAttribute("tabindex", "-1");
    await userEvent.keyboard("{ArrowUp}{ArrowLeft}");
    expect(radio("Corn base")).toBeChecked();
    expect(screen.getByRole("heading", { level: 4, name: "Corn base" })).toBeInTheDocument();
    await userEvent.keyboard("{ArrowDown}");
    expect(radio("Oat base")).toHaveFocus();
    await userEvent.keyboard("{End}");
    expect(radio("Corn base")).toHaveFocus();
    await userEvent.keyboard("{Home}a{Control>}{ArrowRight}{/Control}");
    expect(radio("Oat base")).toBeChecked();
  });

  it("draws nothing while the place has no picker on the site", async () => {
    const sent = routed({ [`GET ${LIVE}`]: { status: 200, body: { empty: true } } });
    function Page() {
      const { picker, picked, isPending, error } = useSwapPicker("base");
      return <p>{isPending ? "Reading" : `${picker === null && picked === null ? "Nothing" : "Something"}, ${String(error?.status)}`}</p>;
    }
    const { container } = renderWithKernel(
      <>
        <Page />
        <SwapPicker place="base" className="own" />
      </>,
    );
    expect(await screen.findByText("Nothing, undefined")).toBeInTheDocument();
    expect(container.querySelector(".mf-swap")).toBeNull();
    expect(called(sent, "GET", LIVE).length).toBeGreaterThan(0);
  });
});

describe("the list", () => {
  it("shows each place, where it is and how it stands", async () => {
    const answer = pickers(null);
    const row = (place: string, now: AdminPicker | null, where: string | null = "the menu") => ({ place, name: place, where, picker: now && { ...now, place } });
    answer.places.push(
      row("ready", picker()),
      row("lacking", picker({ missing: [{ choice: OAT, what: "allergens" }, { choice: null, what: "title" }] })),
      row("lacks-one", picker({ missing: [{ choice: null, what: "choices" }] })),
      row("live", picker({ status: "published" })),
      row("moved", picker({ status: "published", needs_look: true })),
      row("dropped", picker({ status: "published" }), null),
    );
    routed({ [`GET ${LIST}`]: { status: 200, body: answer } });
    renderApp({ path: "/admin/swap-picker", modules: [swap], session: both });
    const said = async (name: string) => within(await screen.findByRole("row", { name: new RegExp(`^${name}`) }));
    expect((await said("Base")).getByText("On the home page, under Pick your base")).toBeInTheDocument();
    expect((await said("Base")).getByText("Not set up")).toBeInTheDocument();
    expect((await said("Base")).getByRole("link", { name: "Set up Base" })).toHaveAttribute("href", "/admin/swap-picker/base");
    expect((await said("ready")).getByText("Ready to go on the site.")).toBeInTheDocument();
    expect((await said("lacking")).getByText("Oat base needs an allergen line. And 1 more.")).toBeInTheDocument();
    expect((await said("lacks-one")).getByText("The picker needs at least 2 choices.")).toBeInTheDocument();
    expect((await said("live")).getByText("Live")).toBeInTheDocument();
    expect((await said("moved")).getByText("Look again")).toBeInTheDocument();
    expect((await said("dropped")).getByText(/Take it down, then delete it/)).toBeInTheDocument();
  });

  it("offers nothing to set up to someone who may only put one live, and says when it can't be read", async () => {
    let up = false;
    routed({ [`GET ${LIST}`]: () => (up ? { status: 200, body: pickers(null) } : problem(503, "kernel.unavailable")) });
    renderApp({ path: "/admin/swap-picker", modules: [swap], session: staff(PUBLISH) });
    const again = await screen.findByRole("button", { name: /try again/i });
    up = true;
    await userEvent.click(again);
    expect(await screen.findByText("Not set up")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Set up Base" })).not.toBeInTheDocument();
  });
});

describe("the editor", () => {
  it("fills in an empty place: a choice with its picture, color, notes, allergen line and dish", async () => {
    const sent = routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(null) },
      [`PUT ${ONE}`]: { status: 200, body: picker({ version: 1, choices: [choice()], missing: [{ choice: null, what: "choices" }] }) },
    });
    edit();
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Pick your base");
    expect(screen.queryByRole("button", { name: "Delete this picker" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add a choice" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Oat base");
    await userEvent.click(screen.getByRole("button", { name: "Choose a picture of Oat base" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Oat loaf" }));
    await userEvent.click(screen.getByRole("radio", { name: "Mint" }));
    await userEvent.type(screen.getByRole("textbox", { name: "First note's words" }), "Oats in place of wheat.");
    await userEvent.type(screen.getByRole("textbox", { name: "Allergen line" }), "Contains oats and sesame.");
    await userEvent.click(await screen.findByRole("button", { name: "Say which one Oat base is" }));
    const things = screen.getByRole("dialog", { name: "What is Oat base?" });
    expect(await within(things).findByText("Its own allergen line: Contains wheat, milk and oats.")).toBeInTheDocument();
    await userEvent.click(within(things).getByRole("button", { name: "Choose Oat tart" }));
    // The dish's own line stays beside the choice's, and never goes in it.
    expect(screen.getByText("Contains wheat, milk and oats.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Allergen line" })).toHaveValue("Contains oats and sesame.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(called(sent, "PUT", ONE)).toHaveLength(1);
    });
    expect(await json(called(sent, "PUT", ONE)[0])).toEqual({
      version: 0,
      title: "Pick your base",
      lead: "",
      choices: [
        {
          name: "Oat base",
          picture: { render: "oat" },
          color: "mint",
          notes: [{ heading: "", text: "Oats in place of wheat." }],
          allergens: { heading: "Allergens", text: "Contains oats and sesame." },
          about: { type: "dishes.version", id: TART, seen: SIGNED },
        },
      ],
    });
    expect(await screen.findByText("The picker needs at least 2 choices.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Put it live" })).toBeDisabled();
  });

  it("reads every allergen line once more before it goes live, with what was seen of each dish", async () => {
    const sent = routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker()) },
      [`POST ${ONE}/publish`]: { status: 200, body: picker({ status: "published", version: 4 }) },
    });
    edit();
    await userEvent.click(await screen.findByRole("button", { name: "Put it live" }));
    const asked = screen.getByRole("dialog", { name: "Put Pick your base live?" });
    const lines = within(asked).getAllByRole("listitem");
    expect(lines[0]).toHaveTextContent("Oat baseContains oats and sesame.Oat tart's own line says: Contains wheat, milk and oats.");
    expect(lines[1]).toHaveTextContent("Rye baseContains rye.");
    await userEvent.click(within(asked).getByRole("button", { name: "Put it live" }));
    expect(await screen.findByText("Visitors see it now.")).toBeInTheDocument();
    expect(await json(called(sent, "POST", `${ONE}/publish`)[0])).toEqual({ version: 3, seen: { [OAT]: SIGNED } });
  });

  it("won't put live a picker someone saved meanwhile, and shows it as it is now", async () => {
    routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker()) },
      [`POST ${ONE}/publish`]: problem(409, "swap-picker.changed", { picker: picker({ version: 5, title: "Pick one" }) }),
    });
    edit();
    await userEvent.click(await screen.findByRole("button", { name: "Put it live" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Put it live" }));
    expect(await screen.findByText(/Someone saved this picker since you opened it/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Pick one");
    expect(screen.getByRole("button", { name: "Put it live" })).toBeEnabled();
  });

  it("asks for another look when a dish has changed, and clears it for the dish as it's read here", async () => {
    const moving = choice({ about: { ...TARTS, changed: LATER, changed_since: true, caution: "Contains wheat, milk, oats and soy." } });
    const sent = routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker({ status: "published", needs_look: true, choices: [moving, rye()] })) },
      [`POST ${ONE}/still-right`]: { status: 200, body: picker({ status: "published" }) },
    });
    edit();
    expect(await screen.findByText("Oat tart has changed since this picker was last approved")).toBeInTheDocument();
    expect(screen.getByText("Oat tart's own line now says: Contains wheat, milk, oats and soy.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "It’s still right" }));
    await waitFor(() => {
      expect(screen.queryByText(/has changed since this picker/)).not.toBeInTheDocument();
    });
    expect(await json(called(sent, "POST", `${ONE}/still-right`)[0])).toEqual({ version: 3, seen: { [OAT]: LATER } });
  });

  it("lets someone who may only edit take a live one down, not change it", async () => {
    const sent = routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker({ status: "published" })) },
      [`POST ${ONE}/unpublish`]: { status: 200, body: picker({ version: 4 }) },
    });
    edit(staff(MANAGE));
    expect(await screen.findByText("This picker is on the site")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toBeDisabled();
    expect(screen.getAllByRole("textbox", { name: "Allergen line" })).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Take it down" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Take it down" }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Title" })).toBeEnabled();
    });
    expect(called(sent, "POST", `${ONE}/unpublish`)).toHaveLength(1);
    expect(screen.getByText("Someone who may put pickers live does that.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Put it live" })).not.toBeInTheDocument();
  });

  it("lets someone who may only put one live read it and nothing more", async () => {
    const sent = routed({ [`GET ${LIST}`]: { status: 200, body: pickers(picker()) } });
    edit(staff(PUBLISH));
    expect(await screen.findByText("You can put this picker live, not edit it")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Delete this picker" })).not.toBeInTheDocument();
    // Every choice stands open to read: nothing to press, and nothing kept behind a press.
    expect(screen.getAllByRole("textbox", { name: "Allergen line" }).map((each) => (each as HTMLTextAreaElement).value)).toEqual(["Contains oats and sesame.", "Contains rye."]);
    for (const name of [/^(Edit|Close) /, /^Move /, "Remove Oat base", "Remove Rye base", "Add a choice"]) expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Put it live" })).toBeEnabled();
    expect(called(sent, "GET", ABOUT)).toHaveLength(0);
  });

  it("keeps the dishes and says so when the next page can't be read, and reads it again", async () => {
    const types = [{ type: "dishes.version", label: "Dish versions" }];
    let up = false;
    routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker()) },
      [`GET ${ABOUT}`]: (request) =>
        !new URL(request.url).searchParams.get("cursor")
          ? { status: 200, body: { types, items: [THING], next_cursor: "next" } }
          : up
            ? { status: 200, body: { types, items: [{ ...THING, id: "2", title: "Rye tart" }], next_cursor: null } }
            : problem(500, "kernel.internal"),
    });
    edit();
    await userEvent.click(await screen.findByRole("button", { name: "Edit Oat base" }));
    await userEvent.click(await screen.findByRole("button", { name: /^(Change what|Say which one) Oat base is$/ }));
    const things = within(screen.getByRole("dialog"));
    await userEvent.click(await things.findByRole("button", { name: "Load more" }));
    expect(await things.findByText("The next ones couldn't be loaded.")).toBeInTheDocument();
    expect(things.getByRole("button", { name: "Choose Oat tart" })).toBeInTheDocument();

    up = true;
    await userEvent.click(things.getByRole("button", { name: "Try again" }));
    expect(await things.findByRole("button", { name: "Choose Rye tart" })).toBeInTheDocument();
    expect(things.queryByText("The next ones couldn't be loaded.")).toBeNull();
  });

  it("moves and removes choices, and marks what's wrong before anything is sent", async () => {
    const sent = routed({ [`GET ${LIST}`]: { status: 200, body: pickers(picker({ status: "published" })) } });
    edit();
    await userEvent.click(await screen.findByRole("button", { name: "Move Rye base up" }));
    const names = () => within(screen.getByRole("list", { name: "Choices" })).getAllByRole("listitem").map((each) => /Oat base|Rye base/.exec(each.textContent)?.[0]);
    expect(names()).toEqual(["Rye base", "Oat base"]);
    await userEvent.click(screen.getByRole("button", { name: "Edit Rye base" }));
    await userEvent.clear(screen.getByRole("textbox", { name: "Allergen line" }));
    await userEvent.click(screen.getByRole("button", { name: "Close Rye base" }));
    await userEvent.click(screen.getByRole("button", { name: "Update the site" }));
    // The choice opens by itself, with what's wrong beside its field.
    expect(await screen.findByText("A picker on the site needs an allergen line for each choice.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove Rye base" }));
    expect(screen.getByRole("button", { name: "Add a choice" })).toHaveFocus();
    await userEvent.click(screen.getByRole("button", { name: "Update the site" }));
    expect(await screen.findByText("A picker on the site needs at least 2 choices.")).toBeInTheDocument();
    expect(called(sent, "PUT", ONE)).toHaveLength(0);
  });

  it("puts the server's own refusal beside the choice it's about", async () => {
    routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker()) },
      [`PUT ${ONE}`]: problem(422, "swap-picker.about_not_found", { errors: { "choices.0.about": ["That isn't there any more."] } }),
    });
    edit();
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "!");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("That isn't there any more.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Close Oat base" })).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(screen.getByRole("button", { name: "Unlink Oat base from Oat tart" }));
    expect(screen.queryByText("Contains wheat, milk and oats.")).not.toBeInTheDocument();
  });

  it("asks which to keep when two people changed the same thing, and holds the fields while it does", async () => {
    let calls = 0;
    const theirs = picker({ version: 4, title: "Choose a base", lead: "Theirs." });
    const sent = routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker()) },
      [`PUT ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "swap-picker.changed", { picker: theirs }) : { status: 200, body: { ...theirs, version: 5, title: "Pick yours" } };
      },
    });
    edit();
    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Pick yours");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await userEvent.click(await screen.findByRole("radio", { name: /keep mine/i }));
    expect(title).toBeDisabled();
    await userEvent.click(within(screen.getByRole("group", { name: "The picker Base" })).getByRole("button", { name: /save/i }));
    await waitFor(() => {
      expect(called(sent, "PUT", ONE)).toHaveLength(2);
    });
    expect(await json(called(sent, "PUT", ONE)[1])).toMatchObject({ version: 4, title: "Pick yours", lead: "Theirs." });
    await waitFor(() => {
      expect(title).toBeEnabled();
    });
  });

  it("keeps words typed on a draft off the site when someone put it live meanwhile", async () => {
    let calls = 0;
    const theirs = picker({ version: 4, status: "published" });
    const sent = routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker()) },
      [`PUT ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "swap-picker.changed", { picker: theirs }) : { status: 200, body: { ...theirs, version: 5, title: "Pick yours" } };
      },
    });
    edit();
    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Pick yours");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/was put live while you were editing\. Your changes are still here, and not on the site: Update the site puts them there/)).toBeInTheDocument();
    expect(called(sent, "PUT", ONE)).toHaveLength(1);
    expect(title).toHaveValue("Pick yours");
    await userEvent.click(screen.getByRole("button", { name: "Update the site" }));
    expect(await screen.findByText("Saved: the site shows it now.")).toBeInTheDocument();
  });

  it("keeps your words when someone deleted the picker, and Save makes it again", async () => {
    let calls = 0;
    const sent = routed({
      [`GET ${LIST}`]: { status: 200, body: pickers(picker()) },
      [`PUT ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "swap-picker.changed", { picker: null }) : { status: 200, body: picker({ version: 1, title: "Pick your base!" }) };
      },
    });
    edit();
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "!");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Someone deleted this picker while you were editing/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(called(sent, "PUT", ONE)).toHaveLength(2);
    });
    const again = await json(called(sent, "PUT", ONE)[1]);
    expect(again).toMatchObject({ version: 0, title: "Pick your base!" });
    expect(JSON.stringify(again)).not.toContain(OAT);
  });

  it("sends a deleted draft to the trash, with Undo in the note (hook 15), and the place is empty", async () => {
    let deleted = false;
    const sent = routed({
      [`GET ${LIST}`]: () => ({ status: 200, body: pickers(deleted ? null : picker()) }),
      [`DELETE ${ONE}`]: () => {
        deleted = true;
        return { status: 204 };
      },
    });
    const { router } = edit();
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "!");
    await userEvent.click(screen.getByRole("button", { name: "Delete this picker" }));
    const dialog = screen.getByRole("dialog", { name: "Delete the picker in Base?" });
    expect(
      within(dialog).getByText("The place is empty again. The picker goes to Trash for 30 days with its choices, and can be brought back from there."),
    ).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("“Base” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(called(sent, "DELETE", ONE)).toHaveLength(1);
    expect(router.state.location.pathname).toBe("/admin/swap-picker");
    expect(await screen.findByRole("link", { name: "Set up Base" })).toBeInTheDocument();
  });

  it("goes on to its place's address from a link by its id, as the trash gives one (hook 15)", async () => {
    routed({ [`GET ${LIST}`]: { status: 200, body: pickers(picker()) } });
    const { router } = renderApp({ path: `/admin/swap-picker/${PICK}`, modules: [swap], session: both });
    expect(await screen.findByRole("textbox", { name: "Title" })).toHaveValue("Pick your base");
    expect(router.state.location.pathname).toBe("/admin/swap-picker/base");
  });

  it("reads the picker again once a version is back, the edits not saved gone (hook 15)", async () => {
    const VERSION = "81111111-1111-4111-8111-111111111111";
    const older = { id: VERSION, number: 1, at: "2026-12-01T12:00:00+00:00", by: "Pat", too_big: false, now: false };
    let back = false;
    const sent = routed({
      [`GET ${LIST}`]: () => ({ status: 200, body: pickers(back ? picker({ version: 4, choices: [rye(), choice()] }) : picker({ choices: [rye()] })) }),
      "GET /api/kernel/admin/revisions": {
        status: 200,
        body: { items: [{ ...older, id: "82222222-2222-4222-8222-222222222222", number: 2, now: true }, older], live: false, next_cursor: null },
      },
      [`GET /api/kernel/admin/revisions/${VERSION}`]: {
        status: 200,
        body: { ...older, live: false, changes: [{ key: "choices", label: "Choices", then: "Rye base\n\nOat base", now: "Rye base" }] },
      },
      [`POST /api/kernel/admin/revisions/${VERSION}/restore`]: () => {
        back = true;
        return { status: 200, body: { version: 4, left_out: ["the picture of Oat base"] } };
      },
      [`PUT ${ONE}`]: { status: 200, body: picker({ version: 5, title: "Pick yours" }) },
    });
    edit();
    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.type(title, " now");
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));

    expect(await screen.findByText(/is back\. It came back without the picture of Oat base\.$/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Edit Oat base" })).toBeInTheDocument();
    expect(title).toHaveValue("Pick your base");
    expect(called(sent, "PUT", ONE)).toHaveLength(0);

    await userEvent.clear(title);
    await userEvent.type(title, "Pick yours");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(called(sent, "PUT", ONE)).toHaveLength(1);
    });
    const next = await json(called(sent, "PUT", ONE)[0]);
    expect(next).toMatchObject({ version: 4, title: "Pick yours" });
    expect((next.choices as { id: string }[]).map((each) => each.id)).toEqual([RYE, OAT]);
  });

  it("has no History where there's no picker yet, nor for someone who may only put one live", async () => {
    routed({ [`GET ${LIST}`]: { status: 200, body: pickers(null) } });
    const first = edit();
    expect(await screen.findByRole("textbox", { name: "Title" })).toHaveValue("");
    expect(screen.queryByRole("button", { name: "History" })).not.toBeInTheDocument();
    first.unmount();
    routed({ [`GET ${LIST}`]: { status: 200, body: pickers(picker()) } });
    edit(staff(PUBLISH));
    expect(await screen.findByRole("textbox", { name: "Title" })).toHaveValue("Pick your base");
    expect(screen.queryByRole("button", { name: "History" })).not.toBeInTheDocument();
  });

  it("says what to do with a picker whose place the site's code has dropped", async () => {
    routed({ [`GET ${LIST}`]: { status: 200, body: pickers(picker({ status: "published" }), null) } });
    edit();
    expect(await screen.findByText("The site's code no longer has this place")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Take it down" })).toBeEnabled();
  });

  it("knows a place the site hasn't", async () => {
    routed({ [`GET ${LIST}`]: { status: 200, body: { ...pickers(null), places: [] } } });
    edit();
    expect(await screen.findByText("The site has no place of that name for a picker.")).toBeInTheDocument();
  });
});

describe("the form", () => {
  it("keeps what was typed after a save was sent, with the ids it made", () => {
    const sent = { ...formOf(picker()), choices: [...formOf(picker()).choices, { ...newChoice(), name: "Corn" }] };
    const now = { ...sent, choices: sent.choices.map((each) => (each.name === "Corn" ? { ...each, name: "Corn base" } : each)) };
    const answer = picker({ version: 4, choices: [choice(), rye(), rye({ id: "33333333-3333-4333-8333-333333333333", name: "Corn" })] });
    const next = settled(now, sent, answer);
    expect(next.choices.map((each) => [each.id?.slice(0, 2), each.name])).toEqual([["11", "Oat base"], ["22", "Rye base"], ["33", "Corn base"]]);
    expect(changed(next, formOf(answer))).toEqual(["choices"]);
    // What a dish says of itself isn't an edit of the picker's.
    const elsewhere = choice({ about: { ...TARTS, changed: LATER } });
    expect(changed(formOf(picker({ choices: [elsewhere, rye()] })), formOf(picker()))).toEqual([]);
  });

  it("doesn't answer for a dish that moved on, on choices it takes from someone else's save", () => {
    const mine = { ...formOf(picker()), title: "Pick yours" };
    const seen = (theirs: AdminPicker, fields: Parameters<typeof merged>[3]) => body(merged(mine, theirs, new Set(), fields), theirs).choices[0]?.about?.seen;
    const flagged = picker({ version: 4, status: "published", choices: [choice({ about: { ...TARTS, changed: LATER, changed_since: true } }), rye()] });
    expect(seen(flagged, ["title"])).toBeNull();
    // One they put right stays right, and your own choices answer for what you read.
    expect(seen(picker({ version: 4, status: "published", choices: [choice({ about: { ...TARTS, changed: LATER } }), rye()] }), ["title"])).toBe(LATER);
    expect(seen(flagged, ["title", "choices"])).toBe(SIGNED);
  });

  it("sends a choice someone removed meanwhile as a new one", () => {
    const sent = body(formOf(picker()), picker({ version: 9, choices: [rye()] }));
    expect(sent.version).toBe(9);
    expect(sent.choices.map((each) => each.id)).toEqual([undefined, RYE]);
  });

  it("checks a draft for its names and a live one for all a picker needs", () => {
    const blank = { ...newChoice(), notes: [{ heading: "What changes", text: "" }, { heading: "", text: "" }] };
    const form = { title: "", lead: "", choices: [blank] };
    expect(problems(form, false)).toEqual({ each: { [blank.key]: { name: "A choice needs a name.", notes: "Give the note its words, or clear its heading." } } });
    const live = problems(form, true);
    expect(live.title).toMatch(/needs a title/);
    expect(live.choices).toMatch(/at least 2/);
    expect(Object.keys(live.each[blank.key] ?? {})).toEqual(["name", "notes", "picture", "allergens"]);
  });

  it("puts each refusal where it belongs", () => {
    const form = formOf(picker());
    const key = form.choices[1]?.key ?? "";
    expect(problemsIn({ "body.choices.1.name": ["Too long."], "choices.1.picture": ["Gone."], title: ["No."], choices: ["Two."], "body.lead": [], seen: ["x"], "choices.7.name": ["Lost."] }, form)).toEqual({
      title: "No.",
      lead: "That isn't right.",
      choices: "Lost.",
      each: { [key]: { name: "Too long.", picture: "Gone." } },
    });
  });

  it("says what's missing and what a choice says", () => {
    expect(lackWords(picker({ missing: [{ choice: null, what: "title" }, { choice: RYE, what: "picture" }, { choice: "x", what: "allergens" }] }))).toEqual([
      "The picker needs a title.",
      "Rye base needs a picture.",
      "A choice needs an allergen line.",
    ]);
    expect(said("")).toBe("None");
    expect(said([])).toBe("None");
    expect(said([...formOf(picker()).choices, newChoice()])).toBe("Oat base: Contains oats and sesame. Oats in place of wheat. · Rye base: Contains rye. · Unnamed: no allergen line");
    expect(moved(["a", "b"], 0, 1)).toEqual(["b", "a"]);
    expect(moved(["a", "b"], 0, -1)).toEqual(["a", "b"]);
  });
});
