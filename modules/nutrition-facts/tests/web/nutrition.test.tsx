/**
 * nutrition-facts' web (`dev plans/contracts/nutrition-facts.md` §2): the panel
 * as a page draws it, the read behind it, and Content › Nutrition facts with
 * its editor, for someone who may only edit, someone who may put one live, and
 * both. Every answer comes from a fetch that answers by method and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp, renderWithKernel, testUser } from "@/kernel/testing";

import { missingWords, type AdminPanel, type LivePanel, type Nutrient, type PanelRow } from "../../web/api";
import { amountOf, body, changed, fieldOf, formOf, problems, said } from "../../web/editing";
import nutrition from "../../web/module.web";
import { NutritionPanel, useNutrition } from "../../web/public";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const BASE = "/api/nutrition-facts";
const LIST = `GET ${BASE}/admin/panels`;
const ABOUT = `GET ${BASE}/admin/about`;
const ID = "11111111-1111-4111-8111-111111111111";
const DISH = "91111111-1111-4111-8111-111111111111";
const ONE = `${BASE}/admin/panels/${ID}`;
const SIGNED = "2026-12-01T15:30:00+00:00";

const NUTRIENTS: Nutrient[] = [
  { key: "calories", name: "Calories", unit: "", level: 0, section: "main", within: null, usual: true },
  { key: "total_fat", name: "Total Fat", unit: "g", level: 0, section: "main", within: null, usual: true },
  { key: "saturated_fat", name: "Saturated Fat", unit: "g", level: 1, section: "main", within: "total_fat", usual: true },
  { key: "zinc", name: "Zinc", unit: "mg", level: 0, section: "vitamins", within: null, usual: false },
];

function row(overrides: Partial<PanelRow> = {}): PanelRow {
  return { key: "total_fat", name: "Total Fat", amount: "12 g", percent: 15, estimated: false, level: 0, section: "main", ...overrides };
}

const ROWS: PanelRow[] = [
  row({ key: "calories", name: "Calories", amount: "230", percent: null }),
  row({ estimated: true }),
  row({ key: "added_sugars", name: "Added Sugars", amount: "10 g", percent: 20, estimated: true, level: 2 }),
  row({ key: "iron", name: "Iron", amount: "2.5 mg", percent: 15, section: "vitamins" }),
  row({ key: "omega_3", name: "Omega-3", amount: "120 mg", percent: null, estimated: true, section: "below" }),
];

function live(overrides: Partial<LivePanel> = {}): LivePanel {
  return {
    about: { type: "dishes.version", id: DISH },
    serving: "1 slice (55 g)",
    sources: [{ kind: "database", words: "A food database", name: "USDA FoodData Central", url: "https://fdc.nal.usda.gov/", date: "2026-11-30" }],
    rows: ROWS,
    any_estimated: true,
    ...overrides,
  };
}

function panel(overrides: Partial<AdminPanel> = {}): AdminPanel {
  return {
    id: ID,
    about: { type: "dishes.version", id: DISH, title: "Chocolate tart", line: "The original", state: "live", path: "/dishes/tart", changed: SIGNED },
    status: "draft",
    missing: [],
    needs_look: false,
    version: 3,
    updated_at: "2026-12-14T12:00:00+00:00",
    serving: "1 slice (55 g)",
    sources: [{ kind: "lab", words: "A lab's analysis", name: "Acme Labs", url: null, date: null }],
    values: { calories: { amount: 231.4, estimated: false }, total_fat: { amount: 12.345, estimated: true } },
    all_estimated: false,
    rows: [row({ key: "calories", name: "Calories", amount: "230", percent: null }), row({ estimated: true })],
    ...overrides,
  };
}

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const all: Answers = {
        [`GET ${BASE}/admin/nutrients`]: { status: 200, body: { items: NUTRIENTS } },
        [ABOUT]: { status: 200, body: { types: [{ type: "dishes.version", label: "Dish versions" }], items: [], next_cursor: null } },
        [LIST]: { status: 200, body: { items: [] } },
        ...answers,
      };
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
  window.localStorage.clear();
});

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Someone saved this panel since you opened it. Here is how it reads now.", code, ...extra } };
}

function staff(...permissions: string[]) {
  return testUser({ name: "A. Baker", roles: ["member", "editor"], second_factor: true, permissions });
}
const MANAGE = "nutrition-facts.panel.manage";
const PUBLISH = "nutrition-facts.panel.publish";
const both = staff(MANAGE, PUBLISH);

async function json(request: Request | undefined): Promise<Record<string, unknown>> {
  if (!request) throw new Error("That request was never sent.");
  return (await request.json()) as Record<string, unknown>;
}

function called(sent: readonly Request[], method: string, path: string): Request[] {
  return sent.filter((each) => each.method === method && new URL(each.url).pathname === path);
}

function edit(session = both) {
  return renderApp({ path: `/admin/nutrition-facts/${ID}`, modules: [nutrition], session });
}

describe("the panel", () => {
  it("names each amount by its nutrient, and says what's an estimate and where the numbers came from", () => {
    renderWithKernel(<NutritionPanel panel={live()} />);
    expect(screen.getByRole("region", { name: "Nutrition Facts" })).toBeInTheDocument();
    const [label, below] = screen.getAllByRole("table");
    if (!label || !below) throw new Error("There should be two tables.");
    expect(within(label).getByRole("row", { name: "Calories 230" })).toBeInTheDocument();
    expect(within(label).getByRole("rowheader", { name: "Total Fat" }).closest("tr")).toHaveTextContent("Total Fat12 g est.15%");
    expect(within(label).getByRole("rowheader", { name: "Includes 10 g Added Sugars est." }).closest("tr")).toHaveTextContent("20%");
    expect(within(label).queryByText("Omega-3")).not.toBeInTheDocument();
    expect(within(below).getByRole("rowheader", { name: "Omega-3" }).closest("tr")).toHaveTextContent("120 mg est.");
    expect(screen.getByText(/“est.” marks an estimate/)).toBeInTheDocument();
    expect(screen.getByText(/2,000 calories a day is used for general nutrition advice/)).toBeInTheDocument();
    const source = within(screen.getByRole("list", { name: "Source" })).getByRole("listitem");
    expect(source).toHaveTextContent("A food database: USDA FoodData Central, November 30, 2026");
    expect(within(source).getByRole("link")).toHaveAttribute("href", "https://fdc.nal.usda.gov/");
  });

  it("leaves out what it doesn't need: the percents, the estimate's words, a link", () => {
    const calories = ROWS.slice(0, 1);
    renderWithKernel(<NutritionPanel panel={live({ rows: calories, any_estimated: false, sources: [{ kind: "lab", words: "A lab's analysis", name: "Acme Labs", url: null, date: null }] })} name="The original" level={3} />);
    expect(screen.getByRole("heading", { level: 3, name: "Nutrition Facts The original" })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "% Daily Value" })).not.toBeInTheDocument();
    expect(screen.queryByText(/marks an estimate/)).not.toBeInTheDocument();
    expect(screen.queryByText(/contributes to a daily diet/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("is read once for all a page's things, and never for none", async () => {
    const sent = routed({ [`GET ${BASE}/panels`]: { status: 200, body: { items: [live()] } } });
    function Page({ ids }: { ids: string[] }) {
      const found = useNutrition("dishes.version", ids);
      return <>{found.data?.items.map((each) => <NutritionPanel key={each.about.id} panel={each} />)}</>;
    }
    const first = renderWithKernel(<Page ids={[]} />);
    await new Promise((done) => setTimeout(done, 20));
    expect(sent).toHaveLength(0);
    first.unmount();

    renderWithKernel(<Page ids={[DISH, ID]} />);
    expect(await screen.findByRole("heading", { name: "Nutrition Facts" })).toBeInTheDocument();
    expect(sent).toHaveLength(1);
    const asked = new URL(sent[0]?.url ?? "").searchParams;
    expect([asked.get("type"), asked.getAll("ids")]).toEqual(["dishes.version", [DISH, ID]]);
  });
});

describe("the form", () => {
  it("takes a number as people type one, and nothing else", () => {
    expect(["230", " 1,300 ", ".5", "12.345", "0", "100000"].map(amountOf)).toEqual([230, 1300, 0.5, 12.345, 0, 100000]);
    expect(["", ".", "1,3", "12.3456", "-1", "1e3", "12 g", "100001", "12,34.5"].map(amountOf)).toEqual(Array(9).fill(null));
  });

  it("knows what changed, and sends every number when one did", () => {
    const base = formOf(panel());
    expect(changed({ ...base, values: { ...base.values, zinc: { text: " ", estimated: false }, calories: { text: "231.40", estimated: false } } }, base)).toEqual([]);
    const next = { ...base, values: { ...base.values, total_fat: { text: "12.345", estimated: false }, zinc: { text: "1,000", estimated: true } } };
    expect(changed(next, base)).toEqual(["value.total_fat", "value.zinc"]);
    expect(body(next, changed(next, base))).toEqual({
      values: { calories: { amount: 231.4, estimated: false }, total_fat: { amount: 12.345, estimated: false }, zinc: { amount: 1000, estimated: true } },
    });
    expect(body({ ...base, serving: " 1 cup " }, ["serving"])).toEqual({ serving: "1 cup" });
    expect(problems({ ...base, values: { zinc: { text: "lots", estimated: true } } })).toHaveProperty(["value.zinc"]);
  });

  it("puts a refusal's words beside the field they're about", () => {
    expect(["serving", "about", "source", "sources.0.url", "calories", "values.total_fat.amount"].map(fieldOf)).toEqual([
      "serving",
      "about",
      "sources",
      "sources",
      "value.calories",
      "value.total_fat",
    ]);
  });

  it("says a field and what's missing in words", () => {
    const form = formOf(panel());
    expect(said("value.total_fat", form, NUTRIENTS)).toBe("12.345 g, an estimate");
    expect(said("value.zinc", form, NUTRIENTS)).toBe("Not on the panel");
    expect(said("sources", form, NUTRIENTS)).toBe("A lab's analysis: Acme Labs");
    expect(said("sources", { ...form, sources: [] }, NUTRIENTS)).toBe("None");
    expect(said("sources", { ...form, sources: [{ kind: "", name: "Acme Labs", url: "", date: "" }] }, NUTRIENTS)).toBe("No kind picked: Acme Labs");
    expect(missingWords([])).toBe("");
    expect(missingWords(["serving", "source", "calories"])).toBe("a serving size, a complete source and its calories");
  });
});

describe("Content › Nutrition facts", () => {
  it("lists each panel with how it stands, and searches by name", async () => {
    const sent = routed({
      [LIST]: {
        status: 200,
        body: {
          items: [
            panel({ missing: ["source", "calories"] }),
            panel({ id: "2", status: "published", needs_look: true, about: { ...panel().about, title: "Loaf", line: "" } }),
            panel({ id: "3", status: "published", about: { ...panel().about, title: "Pie", state: "hidden", path: null } }),
            panel({ id: "4", status: "published", about: { ...panel().about, title: null, line: "", state: "gone", path: null } }),
          ],
        },
      },
    });
    renderApp({ path: "/admin/nutrition-facts", modules: [nutrition], session: both });

    expect(await screen.findByRole("row", { name: /Chocolate tart/ })).toHaveTextContent("DraftNeeds a complete source and its calories.");
    expect(screen.getByRole("row", { name: /Loaf/ })).toHaveTextContent("Check the numbers");
    expect(screen.getByRole("row", { name: /Pie/ })).toHaveTextContent("LiveShows once what it's for is on the site.");
    expect(screen.getByRole("row", { name: /Something that's been deleted/ })).toHaveTextContent("What it's for was deleted.");
    expect(screen.getByRole("link", { name: "Open Chocolate tart" })).toHaveAttribute("href", `/admin/nutrition-facts/${ID}`);
    await userEvent.type(screen.getByRole("searchbox", { name: "Search panels" }), "loaf{Enter}");
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("q") === "loaf")).toBe(true);
    });
  });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    const types = [{ type: "dishes.version", label: "Dish versions" }];
    const choice = { type: "dishes.version", id: DISH, title: "Chocolate tart", line: "The original", live: false, panel: null };
    let up = false;
    routed({
      [ABOUT]: (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { types, items: [choice], next_cursor: "next" } } : up ? { status: 200, body: { types, items: [{ ...choice, id: "2", title: "Loaf" }], next_cursor: null } } : problem(500, "kernel.internal"),
    });
    renderApp({ path: "/admin/nutrition-facts", modules: [nutrition], session: both });
    await userEvent.click(await screen.findByRole("button", { name: "Add a panel" }));
    const picker = within(await screen.findByRole("dialog", { name: "What's the panel for?" }));

    await userEvent.click(await picker.findByRole("button", { name: "Load more" }));
    expect(await picker.findByText("The next ones couldn't be loaded.")).toBeInTheDocument();
    expect(picker.getByRole("button", { name: "Choose Chocolate tart" })).toBeInTheDocument();
    expect(picker.queryByRole("button", { name: "Load more" })).toBeNull();

    up = true;
    await userEvent.click(picker.getByRole("button", { name: "Try again" }));
    expect(await picker.findByRole("button", { name: "Choose Loaf" })).toBeInTheDocument();
    expect(picker.getByRole("button", { name: "Choose Chocolate tart" })).toBeInTheDocument();
    expect(picker.queryByText("The next ones couldn't be loaded.")).toBeNull();
  });

  it("adds a panel for one of the site's own things, or opens the one it has", async () => {
    const choice = { type: "dishes.version", id: DISH, title: "Chocolate tart", line: "The original", live: false, panel: null };
    const sent = routed({
      [ABOUT]: (request) => ({
        status: 200,
        body: {
          types: [{ type: "dishes.version", label: "Dish versions" }],
          items: new URL(request.url).searchParams.get("type") ? [choice, { ...choice, id: "2", title: "Loaf", live: true, panel: "7" }] : [],
          next_cursor: null,
        },
      }),
      [`POST ${BASE}/admin/panels`]: { status: 201, body: panel() },
      [`GET ${ONE}`]: { status: 200, body: panel() },
    });
    const { router } = renderApp({ path: "/admin/nutrition-facts", modules: [nutrition], session: both });

    await userEvent.click(await screen.findByRole("button", { name: "Add a panel" }));
    const picker = await screen.findByRole("dialog", { name: "What's the panel for?" });
    expect(await within(picker).findByRole("link", { name: "Open Loaf's panel" })).toHaveAttribute("href", "/admin/nutrition-facts/7");
    expect(within(picker).getByText("The original · Not on the site yet")).toBeInTheDocument();
    await userEvent.click(within(picker).getByRole("button", { name: "Choose Chocolate tart" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/nutrition-facts/${ID}`);
    });
    expect(await json(called(sent, "POST", `${BASE}/admin/panels`)[0])).toEqual({ about: { type: "dishes.version", id: DISH } });
  });

  it("offers Add only to someone who may edit, and says when there's nothing to be for", async () => {
    routed({});
    const first = renderApp({ path: "/admin/nutrition-facts", modules: [nutrition], session: staff(PUBLISH) });
    expect(await screen.findByText("No panels yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add a panel" })).not.toBeInTheDocument();
    first.unmount();

    routed({ [ABOUT]: { status: 200, body: { types: [], items: [], next_cursor: null } } });
    renderApp({ path: "/admin/nutrition-facts", modules: [nutrition], session: both });
    expect(await screen.findByText(/nothing for a panel to be for yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add a panel" })).not.toBeInTheDocument();
  });
});

describe("the editor", () => {
  it("saves a number as typed, an estimate until someone says it isn't", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel({ values: {}, rows: [], missing: ["calories"] }) },
      [`PATCH ${ONE}`]: { status: 200, body: panel({ version: 4 }) },
    });
    edit();
    expect(await screen.findByText("Nobody sees it yet. It still needs its calories.")).toBeInTheDocument();
    expect(screen.getByText("Nothing yet: save an amount and the panel shows here.")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: "Calories is an estimate" })).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Calories" }), "231.4");
    const box = screen.getByRole("checkbox", { name: "Calories is an estimate" });
    expect(box).toBeChecked();
    await userEvent.type(screen.getByRole("textbox", { name: "Total Fat (g)" }), "12.345");
    await userEvent.click(box);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("region", { name: "Nutrition Facts" })).toBeInTheDocument();
    expect(await json(called(sent, "PATCH", ONE)[0])).toEqual({
      version: 3,
      values: { calories: { amount: 231.4, estimated: false }, total_fat: { amount: 12.345, estimated: true } },
    });
  });

  it("marks what isn't a number before anything is sent, and the server's word beside its own row", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`PATCH ${ONE}`]: problem(422, "nutrition-facts.doesnt_add_up", { errors: { saturated_fat: ["More than Total Fat, which it's a part of."], total_fat: ["Less than Saturated Fat, which is a part of it."] } }),
    });
    edit();
    const part = await screen.findByRole("textbox", { name: "Saturated Fat (g)" });
    await userEvent.type(part, "lots");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(part).toBeInvalid();
    expect(part).toHaveAccessibleDescription("A number, with up to 3 decimals.");
    expect(called(sent, "PATCH", ONE)).toHaveLength(0);

    await userEvent.clear(part);
    await userEvent.type(part, "20");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(part).toHaveAccessibleDescription("More than Total Fat, which it's a part of.");
    });
    expect(screen.getByRole("textbox", { name: "Total Fat (g)" })).toBeInvalid();
  });

  it("starts a new source with no kind picked, and saves it as one nobody has said", async () => {
    const draft = panel({ sources: [], missing: ["source"] });
    const unsaid = { kind: null, words: null, name: "Acme Labs", url: null, date: null };
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: draft }, [`PATCH ${ONE}`]: { status: 200, body: panel({ version: 4, missing: ["source"], sources: [unsaid] }) } });
    renderApp({ path: `/admin/nutrition-facts/${ID}`, modules: [nutrition], session: both });
    await userEvent.click(await screen.findByRole("button", { name: "Add a source" }));
    const source = within(screen.getByRole("group", { name: "Source" }));
    expect(source.getByLabelText("Kind")).toHaveDisplayValue("Choose one");
    await userEvent.type(source.getByLabelText("Name"), "Acme Labs");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toHaveLength(1);
    });
    expect(await json(called(sent, "PATCH", ONE)[0])).toEqual({ version: 3, sources: [{ kind: null, name: "Acme Labs", url: null, date: null }] });
    expect(await screen.findByText("Nobody sees it yet. It still needs a complete source.")).toBeInTheDocument();
    expect(screen.getByLabelText("Kind")).toHaveDisplayValue("Choose one");
    // What visitors would see names no source that says nothing of its kind.
    expect(within(screen.getByRole("region", { name: "Nutrition Facts" })).queryByText(/Acme Labs/)).toBeNull();
  });

  it("says what a source lacks beside it when the panel can't go on the site", async () => {
    const draft = panel({ sources: [{ kind: null, words: null, name: "Acme Labs", url: null, date: null }], missing: ["source"] });
    const words = "Say where the numbers came from: each source's kind and its name.";
    routed({ [`GET ${ONE}`]: { status: 200, body: draft }, [`POST ${ONE}/publish`]: problem(422, "nutrition-facts.not_ready", { errors: { source: [words] } }) });
    renderApp({ path: `/admin/nutrition-facts/${ID}`, modules: [nutrition], session: both });
    await userEvent.click(await screen.findByRole("button", { name: "Put it on the site" }));
    expect(await screen.findByText(words)).toBeInTheDocument();
  });

  it("makes every number an estimate while a food database is a source", async () => {
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: panel() }, [`PATCH ${ONE}`]: { status: 200, body: panel({ version: 4 }) } });
    edit();
    await userEvent.click(await screen.findByRole("button", { name: "Add a second source" }));
    expect(screen.queryByRole("button", { name: /Add a/ })).not.toBeInTheDocument();
    const second = screen.getByRole("group", { name: "Source 2" });
    await userEvent.selectOptions(within(second).getByRole("combobox", { name: "Kind" }), "A food database");
    await userEvent.type(within(second).getByRole("textbox", { name: "Name" }), "USDA");
    const box = screen.getByRole("checkbox", { name: "Calories is an estimate" });
    expect(box).toBeChecked();
    expect(box).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toHaveLength(1);
    });
    expect(await json(called(sent, "PATCH", ONE)[0])).toEqual({
      version: 3,
      sources: [
        { kind: "lab", name: "Acme Labs", url: null, date: null },
        { kind: "database", name: "USDA", url: null, date: null },
      ],
    });
  });

  it("saves, then puts the panel on the site as it was read, and says what it still needs", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`PATCH ${ONE}`]: { status: 200, body: panel({ version: 4, serving: "" }) },
      [`POST ${ONE}/publish`]: problem(422, "nutrition-facts.not_ready", { errors: { serving: ["Say what one serving is."] } }),
    });
    edit();
    await userEvent.clear(await screen.findByRole("textbox", { name: "Serving size" }));
    await userEvent.click(screen.getByRole("button", { name: "Put it on the site" }));
    expect(await screen.findByText("Say what one serving is.")).toBeInTheDocument();
    expect(await json(called(sent, "PATCH", ONE)[0])).toEqual({ version: 3, serving: "" });
    expect(await json(called(sent, "POST", `${ONE}/publish`)[0])).toEqual({ version: 4, seen: SIGNED });
  });

  it("flags a live panel whose dish has changed until someone says the numbers are right", async () => {
    const flagged = panel({ status: "published", needs_look: true });
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: flagged },
      [`POST ${ONE}/still-right`]: { status: 200, body: panel({ status: "published" }) },
    });
    edit();
    expect(await screen.findByText("Chocolate tart has changed since someone last said these numbers are right")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "The numbers are still right" }));
    await waitFor(() => {
      expect(screen.queryByText(/has changed since someone last said/)).not.toBeInTheDocument();
    });
    expect(await json(called(sent, "POST", `${ONE}/still-right`)[0])).toEqual({ version: 3, seen: SIGNED });
  });

  it("sends what was seen with a live panel's save, and takes it down", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel({ status: "published" }) },
      [`PATCH ${ONE}`]: { status: 200, body: panel({ status: "published", version: 4, serving: "1 cup" }) },
      [`POST ${ONE}/unpublish`]: { status: 200, body: panel({ version: 4, serving: "1 cup" }) },
    });
    edit();
    expect(await screen.findByRole("link", { name: "See the page" })).toHaveAttribute("href", "/dishes/tart");
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    const serving = screen.getByRole("textbox", { name: "Serving size" });
    await userEvent.clear(serving);
    await userEvent.type(serving, "1 cup");
    await userEvent.click(screen.getByRole("button", { name: "Update" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toHaveLength(1);
    });
    expect(await json(called(sent, "PATCH", ONE)[0])).toEqual({ version: 3, serving: "1 cup", seen: SIGNED });
    await userEvent.click(screen.getByRole("button", { name: "Take it down" }));
    expect(await screen.findByRole("button", { name: "Put it on the site" })).toBeInTheDocument();
  });

  it("answers for the dish as it was read, though the save before it hears that it moved on", async () => {
    const LATER = "2026-12-20T09:00:00+00:00";
    const moved = { ...panel().about, changed: LATER };
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`PATCH ${ONE}`]: { status: 200, body: panel({ version: 4, serving: "1 cup", about: moved }) },
      [`POST ${ONE}/publish`]: { status: 200, body: panel({ version: 5, status: "published", serving: "1 cup", about: moved, needs_look: true }) },
    });
    edit();
    const serving = await screen.findByRole("textbox", { name: "Serving size" });
    await userEvent.clear(serving);
    await userEvent.type(serving, "1 cup");
    await userEvent.click(screen.getByRole("button", { name: "Put it on the site" }));
    expect(await screen.findByText("Chocolate tart has changed since someone last said these numbers are right")).toBeInTheDocument();
    expect(await json(called(sent, "POST", `${ONE}/publish`)[0])).toEqual({ version: 4, seen: SIGNED });
  });

  it("saves a live panel on top of someone else's for the dish as it was read, not as it is by then", async () => {
    const LATER = "2026-12-20T09:00:00+00:00";
    const theirs = panel({ status: "published", version: 4, serving: "Theirs", about: { ...panel().about, changed: LATER } });
    let calls = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel({ status: "published" }) },
      [`PATCH ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "nutrition-facts.changed", { panel: theirs }) : { status: 200, body: { ...theirs, version: 5, needs_look: true } };
      },
    });
    edit();
    await userEvent.type(await screen.findByRole("textbox", { name: "Saturated Fat (g)" }), "7");
    await userEvent.click(screen.getByRole("button", { name: "Update" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toHaveLength(2);
    });
    expect(await json(called(sent, "PATCH", ONE)[1])).toMatchObject({ version: 4, seen: SIGNED });
  });

  it("gives each permission its own part", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: panel() } });
    const checker = edit(staff(PUBLISH));
    expect(await screen.findByText("You can put this panel on the site, not edit it")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Serving size" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Put it on the site" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "History" })).not.toBeInTheDocument();
    checker.unmount();

    routed({ [`GET ${ONE}`]: { status: 200, body: panel({ status: "published", needs_look: true }) } });
    edit(staff(MANAGE));
    expect(await screen.findByText("This panel is on the site")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Serving size" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: /still right/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Take it down" })).toBeEnabled();
  });

  it("merges two people's numbers row by row, and asks only about the row both changed", async () => {
    let calls = 0;
    const theirs = panel({ version: 4, values: { calories: { amount: 250, estimated: false }, total_fat: { amount: 12.345, estimated: true }, zinc: { amount: 2, estimated: true } } });
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`PATCH ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "nutrition-facts.changed", { panel: theirs }) : { status: 200, body: panel({ version: 5 }) };
      },
    });
    edit();
    const calories = await screen.findByRole("textbox", { name: "Calories" });
    await userEvent.clear(calories);
    await userEvent.type(calories, "240");
    await userEvent.type(screen.getByRole("textbox", { name: "Saturated Fat (g)" }), "7");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asking = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    expect(within(asking).getByText("250")).toBeInTheDocument();
    expect(within(asking).queryByText(/Zinc|Saturated/)).not.toBeInTheDocument();
    await userEvent.click(within(asking).getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(within(asking).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toHaveLength(2);
    });
    expect(await json(called(sent, "PATCH", ONE)[1])).toEqual({
      version: 4,
      values: {
        calories: { amount: 240, estimated: false },
        total_fat: { amount: 12.345, estimated: true },
        saturated_fat: { amount: 7, estimated: true },
        zinc: { amount: 2, estimated: true },
      },
    });
  });

  it("saves yours on top of theirs with nothing to ask when you changed different things", async () => {
    let calls = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`PATCH ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "nutrition-facts.changed", { panel: panel({ version: 4, serving: "Theirs" }) }) : { status: 200, body: panel({ version: 5, serving: "Theirs" }) };
      },
    });
    edit();
    await userEvent.type(await screen.findByRole("textbox", { name: "Saturated Fat (g)" }), "7");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Serving size" })).toHaveValue("Theirs");
    });
    expect(Object.keys(await json(called(sent, "PATCH", ONE)[1])).sort()).toEqual(["values", "version"]);
  });

  it("keeps numbers typed on a draft off the site when someone put it live meanwhile", async () => {
    let calls = 0;
    const theirs = panel({ version: 4, status: "published" });
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`PATCH ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "nutrition-facts.changed", { panel: theirs }) : { status: 200, body: panel({ version: 5, status: "published", serving: "1 cup" }) };
      },
    });
    edit();
    const serving = await screen.findByRole("textbox", { name: "Serving size" });
    await userEvent.clear(serving);
    await userEvent.type(serving, "1 cup");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/went on the site while you were editing\. Your changes are still here, and not on the site: Update puts them there/)).toBeInTheDocument();
    expect(called(sent, "PATCH", ONE)).toHaveLength(1);
    expect(serving).toHaveValue("1 cup");
    await userEvent.click(screen.getByRole("button", { name: "Update" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toHaveLength(2);
    });
    expect(await json(called(sent, "PATCH", ONE)[1])).toEqual({ version: 4, serving: "1 cup", seen: SIGNED });
  });

  it("shows what someone saved meanwhile rather than putting it on the site unread", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`POST ${ONE}/publish`]: problem(409, "nutrition-facts.changed", { panel: panel({ version: 4, serving: "Theirs" }) }),
    });
    edit();
    await userEvent.click(await screen.findByRole("button", { name: "Put it on the site" }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Serving size" })).toHaveValue("Theirs");
    });
    expect(screen.getByText("Draft")).toBeInTheDocument();
  });

  it("sends a deleted draft to the trash after asking, with Undo in the note (hook 15)", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel() },
      [`DELETE ${ONE}`]: { status: 204 },
    });
    const { router } = edit();
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    const asking = await screen.findByRole("dialog", { name: "Delete this panel?" });
    expect(
      within(asking).getByText("The panel goes to Trash for 30 days with its numbers, and can be brought back from there. What it’s for stays as it is."),
    ).toBeInTheDocument();
    await userEvent.click(within(asking).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("“Chocolate tart” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(called(sent, "DELETE", ONE)).toHaveLength(1);
    expect(router.state.location.pathname).toBe("/admin/nutrition-facts");
  });

  it("reads the panel again once a version is back, the edits not saved gone (hook 15)", async () => {
    const VERSION = "81111111-1111-4111-8111-111111111111";
    const older = { id: VERSION, number: 1, at: "2026-12-01T12:00:00+00:00", by: "Pat", too_big: false, now: false };
    let back = false;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: back ? panel({ status: "published", needs_look: true, version: 4, serving: "1 bar (40 g)" }) : panel({ status: "published" }) }),
      "GET /api/kernel/admin/revisions": {
        status: 200,
        body: { items: [{ ...older, id: "82222222-2222-4222-8222-222222222222", number: 2, now: true }, older], live: true, next_cursor: null },
      },
      [`GET /api/kernel/admin/revisions/${VERSION}`]: {
        status: 200,
        body: { ...older, live: true, changes: [{ key: "serving", label: "Serving size", then: "1 bar (40 g)", now: "1 slice (55 g)" }] },
      },
      [`POST /api/kernel/admin/revisions/${VERSION}/restore`]: () => {
        back = true;
        return { status: 200, body: { version: 4, left_out: [] } };
      },
      [`PATCH ${ONE}`]: { status: 200, body: panel({ status: "published", version: 5, serving: "1 cup" }) },
    });
    edit();
    const serving = await screen.findByRole("textbox", { name: "Serving size" });
    await userEvent.type(serving, " or so");
    await userEvent.type(screen.getByRole("textbox", { name: "Calories" }), "9");
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));

    expect(await screen.findByText(/^The version from .* is back\.$/)).toBeInTheDocument();
    await waitFor(() => {
      expect(serving).toHaveValue("1 bar (40 g)");
    });
    expect(screen.getByRole("textbox", { name: "Calories" })).toHaveValue("231.4");
    // The numbers were typed for the dish as it was then: the panel asks for a look.
    expect(screen.getByRole("button", { name: "The numbers are still right" })).toBeInTheDocument();
    expect(called(sent, "PATCH", ONE), "History's buttons never send the form").toHaveLength(0);

    await userEvent.clear(serving);
    await userEvent.type(serving, "1 cup");
    await userEvent.click(screen.getByRole("button", { name: "Update" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toHaveLength(1);
    });
    expect(await json(called(sent, "PATCH", ONE)[0])).toEqual({ version: 4, serving: "1 cup", seen: SIGNED });
  });

  it("deletes a draft after asking, and warns when what it's for has gone", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: panel({ missing: ["about"], about: { ...panel().about, title: null, line: "", state: "gone", path: null, changed: null } }) },
      [`DELETE ${ONE}`]: { status: 204 },
    });
    const { router } = edit();
    expect(await screen.findByText("What this panel is for has been deleted")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    const asking = await screen.findByRole("dialog", { name: "Delete this panel?" });
    await userEvent.click(within(asking).getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/nutrition-facts");
    });
    expect(called(sent, "DELETE", ONE)).toHaveLength(1);
  });

  it("says when the panel or the nutrients can't be read", async () => {
    routed({ [`GET ${ONE}`]: problem(400, "kernel.refused") });
    const first = edit();
    expect(await screen.findByText("The panel couldn't be loaded.")).toBeInTheDocument();
    first.unmount();
    routed({ [`GET ${ONE}`]: { status: 200, body: panel() }, [`GET ${BASE}/admin/nutrients`]: problem(400, "kernel.refused") });
    edit();
    expect(await screen.findByText("The nutrients couldn't be loaded.")).toBeInTheDocument();
  });
});
