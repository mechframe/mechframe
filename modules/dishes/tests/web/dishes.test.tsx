/**
 * dishes' web (`dev plans/contracts/dishes.md` §2, §7): the form's rules, Content ›
 * Dishes with its order, a dish's editor for whoever edits it, signs it off or
 * only reads it, and the hooks a site draws its own pages with, a draft's preview
 * among them. Every answer comes from a fetch that answers by method and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { dragRow, renderApp, renderWithKernel, testUser } from "@/kernel/testing";

import type { AdminDish, Choices, DishCard, DishPicture, LiveDish } from "../../web/api";
import { body, changed, conflictOf, formOf, merged, missingWords, moved, problems, said, settled } from "../../web/editing";
import dishes from "../../web/module.web";
import { blinkProblem } from "../../web/components/PictureField";
import { DISHES, DraftNote, dishPath, useDish, useDishes } from "../../web/public";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const ID = "11111111-1111-4111-8111-111111111111";
const OTHER = "22222222-2222-4222-8222-222222222222";
const VERSION = "33333333-3333-4333-8333-333333333333";
const MADE = "44444444-4444-4444-8444-444444444444";
const LIST = "/api/dishes/admin/dishes";
const ONE = `${LIST}/${ID}`;
const PUBLIC = "/api/dishes/dishes";
const PREVIEW = "/api/dishes/admin/preview/tomato-tart";
const ALLERGENS = "Contains wheat and milk.";

const TART: DishPicture = {
  kind: "render",
  id: "tart",
  url: "/renders/tart.webp",
  srcset: "",
  width: 1200,
  height: 900,
  alt: "A whole tomato tart",
  decorative: false,
  blink: { url: "/renders/tart-blink.webp", srcset: "", width: 1200, height: 900 },
};
const PHOTO: DishPicture = { ...TART, kind: "photo", id: "55555555-5555-4555-8555-555555555555", url: "https://files.test/tart.png", blink: null };
const CRUST: DishPicture = { ...TART, id: "crust", url: "/renders/crust.webp", alt: "", decorative: true, blink: null };
const CHOICES: Choices = {
  renders: [
    { key: "tart", label: "Tomato tart", picture: TART },
    { key: "crust", label: "Rye crust", picture: CRUST },
  ],
  colors: [{ key: "mint", label: "Mint", swatch: "#bfe8d0" }],
  home: [{ key: "wide", label: "Wide tile" }],
};

function routed(answers: Answers): Request[] {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const all: Answers = { "GET /api/dishes/admin/choices": { status: 200, body: CHOICES }, ...answers };
      const found = all[`${request.method} ${new URL(request.url).pathname}`];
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
});

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: `Refused: ${code}.`, code, ...extra } };
}

function dish(overrides: Partial<AdminDish> = {}): AdminDish {
  return {
    id: ID,
    slug: "tomato-tart",
    slug_fixed: false,
    name: "Tomato tart",
    tagline: "Late summer, on a plate.",
    summary: "A crisp open tart.",
    parts: [{ name: "Crust", job: "Stays crisp", picture: null, choice: null }],
    versions: [{ id: VERSION, name: "Dairy-free", change: "Almond cheese instead" }],
    allergens: ALLERGENS,
    picture: TART,
    choice: { render: "tart", image_id: null, blink_image_id: null },
    color: null,
    home: null,
    status: "draft",
    signed_off: null,
    missing: [],
    version: 1,
    updated_at: "2026-12-29T12:00:00+00:00",
    path: null,
    ...overrides,
  };
}

const perfected: Partial<AdminDish> = {
  status: "published",
  slug_fixed: true,
  signed_off: { by: { id: OTHER, name: "Ana Ruiz" }, at: "2026-12-14T18:00:00+00:00" },
  path: "/dishes/tomato-tart",
};

const MANAGE = "dishes.dish.manage";
const SIGN = "dishes.dish.sign_off";
const person = (...permissions: string[]) => testUser({ roles: ["member", "cook"], second_factor: true, permissions });
const owner = person(MANAGE, SIGN, "media.image.upload");
const editor = person(MANAGE);
const signer = person(SIGN);

async function json(request: Request): Promise<Record<string, unknown>> {
  return (await request.json()) as Record<string, unknown>;
}

function open(session = owner, path = `/admin/dishes/${ID}`) {
  return renderApp({ path, modules: [dishes], session });
}

describe("the form's rules", () => {
  it("sends only what changed, a version with its id and a new one without", () => {
    const saved = dish();
    const base = formOf(saved);
    const form = {
      ...base,
      tagline: " Warm. ",
      color: "mint",
      picture: null,
      versions: [{ key: "new-x", id: null, name: "Small", change: "" }, ...base.versions],
    };
    const fields = changed(form, base);
    expect(fields).toEqual(["tagline", "picture", "versions", "color"]);
    expect(body(form, fields, saved)).toEqual({
      tagline: "Warm.",
      picture: null,
      color: "mint",
      versions: [
        { name: "Small", change: "" },
        { id: VERSION, name: "Dairy-free", change: "Almond cheese instead" },
      ],
    });
  });

  it("makes a version again that someone deleted meanwhile, rather than naming one that's gone", () => {
    const form = formOf(dish());
    expect(body(form, ["versions"], dish({ versions: [] }))).toEqual({ versions: [{ name: "Dairy-free", change: "Almond cheese instead" }] });
  });

  it("gives a new version the id its save made, though it was typed in since", () => {
    const base = formOf(dish({ versions: [] }));
    const sent = { ...base, versions: [{ key: "new-x", id: null, name: "Small", change: "" }] };
    const now = { ...sent, versions: [{ key: "new-x", id: null, name: "Small plates", change: "" }] };
    const next = settled(now, sent, dish({ version: 2, versions: [{ id: MADE, name: "Small", change: "" }] }));
    expect(next.versions).toEqual([{ key: "new-x", id: MADE, name: "Small plates", change: "" }]);
  });

  it("keeps a part's key through a save, so what's typed in stays in", () => {
    const form = formOf(dish());
    expect(settled(form, form, dish({ version: 2 })).parts[0]?.key).toBe(form.parts[0]?.key);
  });

  it("marks what won't do, and what a dish on the site can't lose", () => {
    const bare = { ...formOf(dish()), name: " ", slug: "Not A Slug", summary: "", allergens: " ", picture: null };
    const form = { ...bare, parts: [{ key: "a", name: "", job: "", picture: null }], versions: [{ key: "b", id: null, name: "", change: "" }] };
    expect(Object.keys(problems(form, false)).sort()).toEqual(["name", "parts", "slug", "versions"]);
    expect(Object.keys(problems(form, true)).sort()).toEqual(["allergens", "name", "parts", "picture", "slug", "summary", "versions"]);
  });

  it("asks only about fields both changed, and says each in words", () => {
    const base = formOf(dish());
    const mine = { ...base, tagline: "Mine", color: "mint" };
    const theirs = dish({ version: 2, tagline: "Theirs", summary: "New words." });
    const asked = conflictOf("Changed.", base, mine, theirs);
    expect(asked.conflicts).toEqual([{ field: "tagline", yours: "Mine", theirs: "Theirs" }]);
    expect(merged(base, mine, theirs, new Set(["tagline"]))).toMatchObject({ tagline: "Theirs", color: "mint", summary: "New words." });
    const names = new Map([
      ["tart", "Tomato tart"],
      ["color:mint", "Mint"],
    ]);
    expect(said("picture", base.picture, names)).toBe("Tomato tart");
    expect(said("picture", null, names)).toBe("No picture");
    expect(said("picture", { choice: { render: null, image_id: ID, blink_image_id: null }, shown: PHOTO }, names)).toBe("A photo");
    expect(said("parts", base.parts, names)).toBe("Crust");
    expect(said("versions", [], names)).toBe("None");
    expect(said("color", "mint", names)).toBe("Mint");
    expect(said("home", "", names)).toBe("None");
    expect(said("tagline", "", names)).toBe("None");
  });

  it("moves one, names what's missing, and holds a blink to the picture's size", () => {
    expect(moved(["a", "b", "c"], 2, 0)).toEqual(["c", "a", "b"]);
    expect(moved(["a", "b"], 0, -1)).toEqual(["a", "b"]);
    expect(missingWords(["summary", "allergens"])).toEqual(["a summary", "the allergen line"]);
    expect(blinkProblem(PHOTO, { width: 1200, height: 900 })).toBeNull();
    expect(blinkProblem(PHOTO, { width: 1199, height: 900 })).toContain("exactly the same size, 1200 by 900");
  });
});

describe("Content › Dishes", () => {
  const items = [dish({ ...perfected, home: "wide" }), dish({ id: OTHER, slug: "broth", name: "Broth", picture: null, choice: null })];

  it("lists every dish as it stands, and saves a move", async () => {
    const orders: unknown[] = [];
    routed({
      [`GET ${LIST}`]: { status: 200, body: { items } },
      "PUT /api/dishes/admin/order": async (request) => {
        orders.push(await json(request));
        return { status: 200, body: { items: [...items].reverse() } };
      },
    });
    open(owner, "/admin/dishes");
    const list = await screen.findByRole("list", { name: "Dishes, in order" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Tomato tartPerfected");
    await waitFor(() => {
      expect(rows[0]).toHaveTextContent("Home page: Wide tile");
    });
    expect(rows[1]).toHaveTextContent("BrothDraft");
    expect(screen.getByRole("button", { name: "Move Tomato tart up" })).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(screen.getByRole("button", { name: "Move Broth up" }));
    expect(await screen.findByText("The new order is saved.")).toBeInTheDocument();
    expect(orders).toEqual([{ ids: [OTHER, ID] }]);
    dragRow(screen.getByRole("button", { name: "Move Broth" }), 1, { pointerType: "touch" });
    await waitFor(() => {
      expect(orders[1]).toEqual({ ids: [ID, OTHER] });
    });
  });

  it("puts the order back when it doesn't save", async () => {
    routed({ [`GET ${LIST}`]: { status: 200, body: { items } }, "PUT /api/dishes/admin/order": problem(422, "dishes.order_mismatch") });
    open(owner, "/admin/dishes");
    await userEvent.click(await screen.findByRole("button", { name: "Move Broth up" }));
    expect(await screen.findByText("Refused: dishes.order_mismatch.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByRole("listitem").find((each) => each.textContent.includes("Tomato tart"))?.nextElementSibling).toHaveTextContent("Broth");
    });
  });

  it("adds a dish by its name alone and opens it", async () => {
    const made: unknown[] = [];
    routed({
      [`GET ${LIST}`]: { status: 200, body: { items: [] } },
      [`POST ${LIST}`]: async (request) => {
        made.push(await json(request));
        return { status: 201, body: dish() };
      },
      [`GET ${ONE}`]: { status: 200, body: dish() },
    });
    open(owner, "/admin/dishes");
    expect(await screen.findByText("No dishes yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add a dish" }));
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByText("A dish needs a name.")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), " Tomato tart ");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Tomato tart" })).toBeInTheDocument();
    expect(made).toEqual([{ name: "Tomato tart" }]);
  });

  it("stays open while a dish is being added, so nobody's taken to one they cancelled", async () => {
    let answer: (value: Answer) => void = () => undefined;
    routed({
      [`GET ${LIST}`]: { status: 200, body: { items: [] } },
      [`POST ${LIST}`]: () =>
        new Promise<Answer>((resolve) => {
          answer = resolve;
        }),
      [`GET ${ONE}`]: { status: 200, body: dish() },
    });
    open(owner, "/admin/dishes");
    await userEvent.click(await screen.findByRole("button", { name: "Add a dish" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Tomato tart");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "Add a dish" })).toBeInTheDocument();
    answer({ status: 201, body: dish() });
    expect(await screen.findByRole("heading", { level: 1, name: "Tomato tart" })).toBeInTheDocument();
  });

  it("says when the home page's places couldn't be read, and still lists the dishes", async () => {
    routed({ [`GET ${LIST}`]: { status: 200, body: { items } }, "GET /api/dishes/admin/choices": problem(500, "kernel.internal") });
    open(owner, "/admin/dishes");
    expect(await screen.findByRole("button", { name: /try again/i })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Dishes, in order" })).toBeInTheDocument();
  });

  it("lets someone who only signs off open a dish, not move or add one", async () => {
    routed({ [`GET ${LIST}`]: { status: 200, body: { items } } });
    open(signer, "/admin/dishes");
    expect(await screen.findByRole("link", { name: "Open Broth" })).toHaveAttribute("href", `/admin/dishes/${OTHER}`);
    expect(screen.queryByRole("button", { name: "Add a dish" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Move/ })).not.toBeInTheDocument();
  });

  it("says a read that failed, with Try again", async () => {
    routed({ [`GET ${LIST}`]: problem(500, "kernel.internal") });
    open(owner, "/admin/dishes");
    expect(await screen.findByRole("button", { name: /try again/i })).toBeInTheDocument();
  });
});

describe("a dish's editor", () => {
  it("saves the words, a render, a color, and parts and versions in their order", async () => {
    const saves: Record<string, unknown>[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish({ picture: null, choice: null, missing: ["picture"] }) },
      [`PATCH ${ONE}`]: async (request) => {
        saves.push(await json(request));
        return { status: 200, body: dish({ version: 2 }) };
      },
    });
    open();
    expect(await screen.findByText("It still needs a picture.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark as perfected" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Choose a picture of the dish" }));
    const dialog = screen.getByRole("dialog", { name: "Choose a picture of the dish" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Tomato tart" }));
    expect(screen.getByText("Tomato tart, with a blink")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Mint" }));
    await userEvent.click(screen.getByRole("button", { name: "Add a part" }));
    const parts = screen.getAllByRole("textbox", { name: "Part" });
    await userEvent.type(parts[1] as HTMLElement, "Tomatoes");
    await userEvent.click(screen.getByRole("button", { name: "Move Tomatoes up" }));
    await userEvent.click(screen.getByRole("button", { name: "Add a version" }));
    await userEvent.type(screen.getAllByRole("textbox", { name: "Version" })[1] as HTMLElement, "Small");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Its place" }), "Wide tile");
    expect(screen.getByRole("region", { name: "Changes not saved" })).toHaveTextContent("5 changes not saved");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(saves).toEqual([
      {
        version: 1,
        picture: { render: "tart" },
        color: "mint",
        home: "wide",
        parts: [
          { name: "Tomatoes", job: "", picture: null },
          { name: "Crust", job: "Stays crisp", picture: null },
        ],
        versions: [
          { id: VERSION, name: "Dairy-free", change: "Almond cheese instead" },
          { name: "Small", change: "" },
        ],
      },
    ]);
  });

  it("removes a part and a version, and Discard brings them back", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: dish() } });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Remove Crust" }));
    expect(screen.getByRole("button", { name: "Add a part" })).toHaveFocus();
    await userEvent.click(screen.getByRole("button", { name: "Remove Dairy-free" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove the picture of the dish" }));
    expect(screen.getByText("No picture yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(screen.getByRole("textbox", { name: "Part" })).toHaveValue("Crust");
    expect(screen.getByRole("textbox", { name: "Version" })).toHaveValue("Dairy-free");
    expect(screen.queryByRole("region", { name: "Changes not saved" })).not.toBeInTheDocument();
  });

  it("shows the name and the allergen line once more, then signs off the dish as read", async () => {
    const signed: unknown[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish({ version: 7 }) },
      [`POST ${ONE}/sign-off`]: async (request) => {
        signed.push(await json(request));
        return { status: 200, body: dish({ ...perfected, version: 7 }) };
      },
    });
    open();
    expect(await screen.findByRole("link", { name: "See it on the site" })).toHaveAttribute("href", "/dishes/tomato-tart");
    await userEvent.click(screen.getByRole("button", { name: "Mark as perfected" }));
    const asked = screen.getByRole("dialog", { name: "Mark Tomato tart as perfected?" });
    expect(within(asked).getByText(ALLERGENS)).toBeInTheDocument();
    expect(signed).toEqual([]);
    await userEvent.click(within(asked).getByRole("button", { name: "Mark as perfected" }));
    expect(await screen.findByText("Perfected by Ana Ruiz, December 14, 2026.")).toBeInTheDocument();
    expect(signed).toEqual([{ version: 7 }]);
    expect(screen.getByRole("link", { name: "View on the site" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete this dish" })).not.toBeInTheDocument();
  });

  it("signs nothing off that was saved since, and shows it as it is now", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish() },
      [`POST ${ONE}/sign-off`]: problem(409, "dishes.changed", { dish: dish({ version: 2, allergens: "Contains nuts." }) }),
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Mark as perfected" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Mark as perfected" }));
    expect(await screen.findByText("Refused: dishes.changed.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Allergen line" })).toHaveValue("Contains nuts.");
    expect(screen.getByRole("button", { name: "Mark as perfected" })).toBeEnabled();
  });

  it("holds its fields still while a sign-off is on its way, so nothing typed meanwhile is lost", async () => {
    let answer: (value: Answer) => void = () => undefined;
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish() },
      [`POST ${ONE}/sign-off`]: () =>
        new Promise<Answer>((resolve) => {
          answer = resolve;
        }),
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Mark as perfected" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Mark as perfected" }));
    expect(screen.getByRole("textbox", { name: "Tagline" })).toBeDisabled();
    expect(screen.getByRole("combobox", { name: "Its place" })).toBeDisabled();
    answer({ status: 200, body: dish({ ...perfected, version: 2 }) });
    expect(await screen.findByText("Perfected by Ana Ruiz, December 14, 2026.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Tagline" })).toBeEnabled();
  });

  it("keeps a draft's changes, and doesn't put them on the site, when someone perfected it meanwhile", async () => {
    const saves: unknown[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish() },
      [`PATCH ${ONE}`]: async (request) => {
        const sent = await json(request);
        saves.push(sent);
        if (sent.version === 1) return problem(409, "dishes.changed", { dish: dish({ ...perfected, version: 2 }) });
        return { status: 200, body: dish({ ...perfected, version: 3, color: "mint" }) };
      },
    });
    open();
    await userEvent.click(await screen.findByRole("radio", { name: "Mint" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/marked as perfected while you were editing/)).toBeInTheDocument();
    expect(saves).toHaveLength(1);
    expect(screen.getByRole("radio", { name: "Mint" })).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Save and sign off" }));
    expect(await screen.findByText("Saved: the site shows it now.")).toBeInTheDocument();
    expect(saves[1]).toEqual({ version: 2, color: "mint" });
  });

  it("says a save onto a dish taken down meanwhile is a draft's", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish(perfected) },
      [`PATCH ${ONE}`]: async (request) => {
        const sent = await json(request);
        if (sent.version === 1) return problem(409, "dishes.changed", { dish: dish({ slug_fixed: true, version: 2 }) });
        return { status: 200, body: dish({ slug_fixed: true, version: 3, color: "mint" }) };
      },
    });
    open();
    await userEvent.click(await screen.findByRole("radio", { name: "Mint" }));
    await userEvent.click(screen.getByRole("button", { name: "Save and sign off" }));
    expect(await screen.findByText("Saved. It's a draft: someone took it down.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark as perfected" })).toBeEnabled();
  });

  it("asks for a save before a sign-off", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: dish() } });
    open();
    await userEvent.type(await screen.findByRole("textbox", { name: "Tagline" }), "!");
    expect(screen.getByRole("button", { name: "Mark as perfected" })).toBeDisabled();
    expect(screen.getByText("Save your changes first.")).toBeInTheDocument();
  });

  it("says a signer's save signs it off again, and refuses one that leaves the allergen line out", async () => {
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: dish(perfected) } });
    open();
    const line = await screen.findByRole("textbox", { name: "Allergen line" });
    expect(screen.getByRole("textbox", { name: "Address" })).toHaveAttribute("readonly");
    await userEvent.clear(line);
    await userEvent.click(screen.getByRole("button", { name: "Save and sign off" }));
    expect(await screen.findByText("A dish on the site needs its allergen line.")).toBeInTheDocument();
    expect(sent.some((each) => each.method === "PATCH")).toBe(false);
  });

  it("lets an editor who can't sign off move a published dish, take it down, and read the rest", async () => {
    const saves: unknown[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish(perfected) },
      [`PATCH ${ONE}`]: async (request) => {
        saves.push(await json(request));
        return { status: 200, body: dish({ ...perfected, home: "wide", version: 2 }) };
      },
      [`POST ${ONE}/take-down`]: { status: 200, body: dish({ slug_fixed: true, home: "wide", version: 2 }) },
    });
    open(editor);
    expect(await screen.findByText("This dish is signed off")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Allergen line" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Its place" }), "Wide tile");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves).toEqual([{ version: 1, home: "wide" }]);
    });
    await userEvent.click(await screen.findByRole("button", { name: "Take it down" }));
    await userEvent.click(within(screen.getByRole("dialog", { name: "Take Tomato tart down?" })).getByRole("button", { name: "Take it down" }));
    expect(await screen.findByText("Someone who may sign dishes off does that.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Allergen line" })).toBeEnabled();
  });

  it("lets someone who only signs off read it and sign it, and change nothing", async () => {
    const signed: unknown[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish({ version: 4 }) },
      [`POST ${ONE}/sign-off`]: async (request) => {
        signed.push(await json(request));
        return { status: 200, body: dish({ ...perfected, version: 5 }) };
      },
    });
    open(signer);
    expect(await screen.findByText("You can sign this dish off, not edit it")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Name" })).toBeDisabled();
    expect(screen.getByRole("combobox", { name: "Its place" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Delete this dish" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "History" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Mark as perfected" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Mark as perfected" }));
    expect(await screen.findByText("Perfected by Ana Ruiz, December 14, 2026.")).toBeInTheDocument();
    expect(signed).toEqual([{ version: 4 }]);
    expect(screen.getByRole("textbox", { name: "Name" })).toBeDisabled();
  });

  it("corrects a published dish's allergen line though the site has dropped its picture", async () => {
    const saves: unknown[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish({ ...perfected, picture: null, missing: ["picture"] }) },
      [`PATCH ${ONE}`]: async (request) => {
        saves.push(await json(request));
        return { status: 200, body: dish({ ...perfected, picture: null, missing: ["picture"], allergens: "Contains nuts.", version: 2 }) };
      },
    });
    open();
    const line = await screen.findByRole("textbox", { name: "Allergen line" });
    await userEvent.clear(line);
    await userEvent.type(line, "Contains nuts.");
    await userEvent.click(screen.getByRole("button", { name: "Save and sign off" }));
    expect(await screen.findByText("Saved: the site shows it now.")).toBeInTheDocument();
    expect(saves).toEqual([{ version: 1, allergens: "Contains nuts." }]);
  });

  it("asks which to keep when someone saved the same field first, and saves the rest on top", async () => {
    const saves: Record<string, unknown>[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish() },
      [`PATCH ${ONE}`]: async (request) => {
        const sent = await json(request);
        saves.push(sent);
        if (sent.version === 1) return problem(409, "dishes.changed", { dish: dish({ version: 2, tagline: "Theirs" }) });
        return { status: 200, body: dish({ version: 3, tagline: "Mine", color: "mint" }) };
      },
    });
    open();
    const tagline = await screen.findByRole("textbox", { name: "Tagline" });
    await userEvent.clear(tagline);
    await userEvent.type(tagline, "Mine");
    await userEvent.click(screen.getByRole("radio", { name: "Mint" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Theirs")).toBeInTheDocument();
    // What it asks about holds still until it's answered, so nothing typed meanwhile is lost.
    expect(tagline).toBeDisabled();
    await userEvent.click(screen.getByRole("radio", { name: /keep mine/i }));
    await userEvent.click(screen.getByRole("button", { name: /save with these choices/i }));
    await waitFor(() => {
      expect(saves[1]).toEqual({ version: 2, tagline: "Mine", color: "mint" });
    });
  });

  it("saves on top of someone's save to other fields without asking", async () => {
    const saves: Record<string, unknown>[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish() },
      [`PATCH ${ONE}`]: async (request) => {
        const sent = await json(request);
        saves.push(sent);
        if (sent.version === 1) return problem(409, "dishes.changed", { dish: dish({ version: 2, summary: "Their words." }) });
        return { status: 200, body: dish({ version: 3, summary: "Their words.", color: "mint" }) };
      },
    });
    open();
    await userEvent.click(await screen.findByRole("radio", { name: "Mint" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(saves).toEqual([
      { version: 1, color: "mint" },
      { version: 2, color: "mint" },
    ]);
    expect(screen.getByRole("textbox", { name: "Summary" })).toHaveValue("Their words.");
  });

  it("puts what the server says beside its field", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish() },
      [`PATCH ${ONE}`]: problem(409, "dishes.slug_taken", { errors: { slug: ["Another dish is at /dishes/broth."] } }),
    });
    open();
    const address = await screen.findByRole("textbox", { name: "Address" });
    await userEvent.clear(address);
    await userEvent.type(address, "broth");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Another dish is at /dishes/broth.")).toBeInTheDocument();
  });

  it("sends a draft to Trash once asked twice, and goes back to the list with Undo in the note", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: dish() },
      [`DELETE ${ONE}`]: { status: 204 },
      [`GET ${LIST}`]: { status: 200, body: { items: [] } },
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Delete this dish" }));
    const asked = screen.getByRole("dialog", { name: "Delete Tomato tart?" });
    expect(within(asked).getByText("The dish goes to Trash for 30 days with its parts and versions, and can be brought back from there.")).toBeInTheDocument();
    await userEvent.click(within(asked).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("No dishes yet")).toBeInTheDocument();
    expect(screen.getByText("“Tomato tart” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(sent.filter((each) => each.method === "DELETE")).toHaveLength(1);
  });

  it("reads the dish again once an earlier save is back, the changes not saved gone (hook 15)", async () => {
    const SAVE = "91111111-1111-4111-8111-111111111111";
    const older = { id: SAVE, number: 1, at: "2026-12-01T12:00:00+00:00", by: "Pat", too_big: false, now: false };
    const taken = { id: MADE, name: "Small plates", change: "Made four to a tray" };
    let back = false;
    const sent = routed({
      [`GET ${ONE}`]: () => ({
        status: 200,
        body: back ? dish({ ...perfected, version: 4, versions: [...dish().versions, taken] }) : dish({ ...perfected, version: 3, allergens: "Contains wheat." }),
      }),
      "GET /api/kernel/admin/revisions": {
        status: 200,
        body: { items: [{ ...older, id: "92222222-2222-4222-8222-222222222222", number: 2, now: true }, older], live: true, next_cursor: null },
      },
      [`GET /api/kernel/admin/revisions/${SAVE}`]: {
        status: 200,
        body: { ...older, live: true, changes: [{ key: "allergens", label: "Allergens", then: ALLERGENS, now: "Contains wheat." }] },
      },
      [`POST /api/kernel/admin/revisions/${SAVE}/restore`]: () => {
        back = true;
        return { status: 200, body: { version: 4, left_out: ["the picture of Crust"] } };
      },
      [`PATCH ${ONE}`]: { status: 200, body: dish({ ...perfected, version: 5, tagline: "Later." }) },
    });
    open();
    await userEvent.type(await screen.findByRole("textbox", { name: "Tagline" }), " Not saved.");
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));

    expect(await screen.findByText(/is back\. It came back without the picture of Crust\.$/)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Allergen line" })).toHaveValue(ALLERGENS);
    });
    const tagline = screen.getByRole("textbox", { name: "Tagline" });
    expect(tagline).toHaveValue("Late summer, on a plate.");
    expect(screen.getAllByRole("textbox", { name: "Version" }).map((each) => (each as HTMLInputElement).value)).toEqual(["Dairy-free", "Small plates"]);

    await userEvent.clear(tagline);
    await userEvent.type(tagline, "Later.");
    await userEvent.click(screen.getByRole("button", { name: "Save and sign off" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await (sent.find((each) => each.method === "PATCH") as Request).json()).toEqual({ version: 4, tagline: "Later." });
  });

  it("leaves out the color and the home page where the site's code names none", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: dish({ picture: PHOTO, choice: { render: null, image_id: PHOTO.id, blink_image_id: null } }) },
      "GET /api/dishes/admin/choices": { status: 200, body: { renders: [], colors: [], home: [] } },
    });
    open();
    expect(await screen.findByRole("button", { name: "Add a blink to the picture of the dish" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Color" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Its place" })).not.toBeInTheDocument();
  });

  it("says there's no such dish", async () => {
    routed({ [`GET ${ONE}`]: problem(404, "dishes.dish_not_found") });
    open();
    expect(await screen.findByRole("button", { name: /try again/i })).toBeInTheDocument();
  });
});

describe("what a site draws its own pages with", () => {
  const live: LiveDish = {
    id: ID,
    slug: "tomato-tart",
    name: "Tomato tart",
    tagline: "",
    summary: "A crisp open tart.",
    color: null,
    home: null,
    picture: TART,
    path: "/dishes/tomato-tart",
    parts: [],
    versions: [],
    allergens: ALLERGENS,
  };

  function Page() {
    const { data, error, isPending, refetch } = useDish("tomato-tart");
    if (isPending) return <p>Reading</p>;
    if (!data) return <p>{error?.status === 404 ? "Not found" : "Broken"}</p>;
    return (
      <>
        <button onClick={refetch}>Read again</button>
        <p>{`Draft: ${String(data.draft)}`}</p>
        <DraftNote dish={data} />
        <h1>{data.name}</h1>
        <p>{data.allergens}</p>
      </>
    );
  }

  it("names the list's address and a dish's", () => {
    expect([DISHES, dishPath("tomato-tart")]).toEqual(["/dishes", "/dishes/tomato-tart"]);
  });

  it("draws a published dish for anyone, with no draft's mark and no second read", async () => {
    const sent = routed({ [`GET ${PUBLIC}/tomato-tart`]: { status: 200, body: live } });
    renderWithKernel(<Page />, { session: owner });
    expect(await screen.findByRole("heading", { name: "Tomato tart" })).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Draft" })).not.toBeInTheDocument();
    expect(screen.getByText("Draft: false")).toBeInTheDocument();
    expect(sent.some((each) => each.url.includes("/admin/"))).toBe(false);
  });

  it.each([
    ["edits dishes", editor],
    ["signs them off", signer],
  ])("draws a draft, marked, for someone who %s", async (_, session) => {
    routed({ [`GET ${PUBLIC}/tomato-tart`]: problem(404, "dishes.dish_not_found"), [`GET ${PREVIEW}`]: { status: 200, body: { ...live, draft: true } } });
    renderWithKernel(<Page />, { session });
    const mark = await screen.findByRole("complementary", { name: "Draft" });
    expect(within(mark).getByRole("link", { name: "Back to the editor" })).toHaveAttribute("href", `/admin/dishes/${ID}`);
    expect(screen.getByText(ALLERGENS)).toBeInTheDocument();
    expect(screen.queryByText("Not found")).not.toBeInTheDocument();
  });

  it.each([
    ["a visitor", null],
    ["a member", testUser()],
  ])("tells %s there's no such page, and never asks for the draft", async (_, session) => {
    const sent = routed({ [`GET ${PUBLIC}/tomato-tart`]: problem(404, "dishes.dish_not_found") });
    renderWithKernel(<Page />, { session });
    expect(await screen.findByText("Not found")).toBeInTheDocument();
    expect(sent.some((each) => each.url.includes("/admin/"))).toBe(false);
  });

  it("puts a draft away once its reader may no longer see it, and keeps it through a read that only failed", async () => {
    const answers: Answer[] = [{ status: 200, body: { ...live, draft: true } }, problem(500, "kernel.internal"), problem(403, "kernel.forbidden")];
    let reads = 0;
    routed({
      [`GET ${PUBLIC}/tomato-tart`]: problem(404, "dishes.dish_not_found"),
      [`GET ${PREVIEW}`]: () => {
        reads += 1;
        return answers.shift() ?? problem(403, "kernel.forbidden");
      },
    });
    renderWithKernel(<Page />, { session: editor });
    expect(await screen.findByText(ALLERGENS)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Read again" }));
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    expect(screen.getByText(ALLERGENS)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Read again" }));
    expect(await screen.findByText("Broken")).toBeInTheDocument();
    expect(screen.queryByText(ALLERGENS)).not.toBeInTheDocument();
  });

  it("tells an editor too when there's no dish there at all", async () => {
    routed({ [`GET ${PUBLIC}/tomato-tart`]: problem(404, "dishes.dish_not_found"), [`GET ${PREVIEW}`]: problem(404, "dishes.dish_not_found") });
    renderWithKernel(<Page />, { session: editor });
    expect(await screen.findByText("Not found")).toBeInTheDocument();
  });

  it("lists the dishes, and those with a place on the home page", async () => {
    const card: DishCard = { id: ID, slug: "tomato-tart", name: "Tomato tart", tagline: "", summary: "", color: null, home: "wide", picture: null, path: "/dishes/tomato-tart" };
    const asked: string[] = [];
    routed({
      [`GET ${PUBLIC}`]: (request) => {
        asked.push(new URL(request.url).search);
        return { status: 200, body: { items: [card] } };
      },
    });
    function Lists() {
      const all = useDishes();
      const home = useDishes({ home: true });
      return <p>{`${String(all.data?.items.length)} and ${String(home.data?.items.length)}`}</p>;
    }
    renderWithKernel(<Lists />);
    expect(await screen.findByText("1 and 1")).toBeInTheDocument();
    expect(asked.sort()).toEqual(["", "?home=true"]);
  });
});
