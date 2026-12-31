/**
 * licensing 0.1.1's Beats (`dev plans/contracts/licensing.md` §2): the list, with
 * what's in the way of a sale; the editor's save, its 409 (which holds no copy of
 * the beat, so the page reads it again), its files, which go up by themselves, and
 * putting a beat on sale. Every answer comes from a fetch that answers by path.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp } from "@/kernel/testing";

import { agreementName, amountFrom, amountText, filesOf, keyFrom, lawyerMarks, money, priceOf, sizeOf } from "../../web/admin";
import { needs } from "../../web/components/PricesField";
import { reasonsFor, titleFor } from "../../web/components/StoreNotes";
import { MAX_MAKERS, MAX_MOODS, blank, body, created, formOf, moodsFrom, problems, slugFor, type Form } from "../../web/editing";
import licensing from "../../web/module.web";
import { stopUploads } from "../../web/uploads";
import { B, U, artist, beat, calls, held, json, owner, problem, routed, store, type Answer } from "./support";

const WORKS = "/api/licensing/admin/works";
const ONE = `${WORKS}/${B}`;
const ALL = { tiers: true, payments: true };

function open(path: string, session = owner) {
  return renderApp({ path, modules: [licensing], session });
}

afterEach(() => {
  act(() => {
    stopUploads();
  });
  vi.unstubAllGlobals();
});

// --- the words ---------------------------------------------------------------------------------

describe("the words", () => {
  it("reads prices, files, sizes and names as people write them", () => {
    const dollars = (text: string) => amountFrom(text, "usd");
    expect(["49.99", "$1,200", "50", "free", "1.999"].map(dollars)).toEqual([4999, 120000, 5000, null, null]);
    // A comma is read only where one marks thousands: 49,99 is no $4,999.
    expect(["1,200.50", "$1,234,567", "49,99", "1,,2", "12,34,567", "1,2000", ",500", "0,500"].map(dollars)).toEqual([120050, 123456700, null, null, null, null, null, null]);
    expect(filesOf(["wav", "stems", "mp3"])).toBe("WAV, stems and MP3");
    expect([sizeOf(900), sizeOf(48 * 1024 ** 2), sizeOf(1.5 * 1024 ** 3)]).toEqual(["1 KB", "48 MB", "1.5 GB"]);
    expect(priceOf({ price: 49900, per_work: true }, "usd")).toBe("Set per beat, from $499.00");
    expect(agreementName("film_and-tv")).toBe("Film and tv");
    expect([keyFrom("Premium Plus"), keyFrom("2 Tracks"), keyFrom("Édition"), keyFrom("99")]).toEqual(["premium-plus", "tracks", "edition", ""]);
    // Marks past the common ones go too, as the server drops them.
    expect([keyFrom("Pre\u1dc4mium"), slugFor("Ga\u20d7ther a\u1dc4round")]).toEqual(["premium", "gather-around"]);
    expect(lawyerMarks("One [LAWYER: the term.] two [ lawyer : ] three")).toEqual(["the term.", "Words to write"]);
  });

  it("reads and says a price in the currency's own units", () => {
    // Yen has no hundredths: 500 is 500 yen, not 50,000 (CodeRabbit on #327).
    expect(["500", "4,999", "49.99", "12345678"].map((text) => amountFrom(text, "jpy"))).toEqual([500, 4999, null, 12345678]);
    expect([amountText(4999, "jpy"), amountText(4999, "usd")]).toEqual(["4999", "49.99"]);
    // Stripe still takes the krona in hundredths, though it has none.
    expect([money(4999, "jpy"), money(4999, "usd"), money(500000, "isk")].map((each) => each.replace(/\s/g, " "))).toEqual(["¥4,999", "$49.99", "ISK 5,000.00"]);
  });

  it("says each thing in the way of a sale, and sends only someone who may to its page", () => {
    expect(reasonsFor(store(), ALL)).toEqual([]);
    const all = reasonsFor(store({ unfinished: ["exclusive", "lease"], seller: "", open: false }), ALL);
    expect(all.map((each) => each.words)).toEqual([
      "The Exclusive and Lease agreements aren't in use yet: they need a lawyer's words first.",
      "The seller has no name, and every agreement prints it.",
      "The Marketplace isn't open.",
    ]);
    expect(all.map((each) => each.action?.to)).toEqual(["/admin/licensing/agreements", "/admin/payments", "/admin/payments"]);
    expect(reasonsFor(store({ unfinished: ["lease"], seller: "Mindz 夢", unprintable: "夢", connected: false, open: false }), { tiers: false, payments: false })).toEqual([
      { key: "agreements", words: "The Lease agreement isn't in use yet: it needs a lawyer's words first." },
      { key: "seller", words: "Agreements can't print 夢, which is in the seller's name." },
      { key: "payments", words: "Stripe isn't connected, so nobody can pay." },
    ]);
    const none = reasonsFor(store({ tiers: [] }), ALL);
    expect(none[0]?.words).toBe("There's no license on offer.");
    // An agreement holds back its own licenses; the rest hold back every beat.
    expect(titleFor(reasonsFor(store({ unfinished: ["lease"] }), ALL))).toBe("Some licenses can't be sold yet");
    expect([titleFor(all), titleFor(none)]).toEqual(["No beat can be sold yet", "No beat can be sold yet"]);
  });

  it("says what a beat still needs for each license", () => {
    const [basic, exclusive] = store().tiers;
    if (!basic || !exclusive) throw new Error("The store has two licenses.");
    expect(needs(basic, beat())).toBe("");
    expect(needs(exclusive, beat())).toBe("Not offered yet: it needs its stems and MP3 and a price.");
    expect(needs(exclusive, null)).toBe("");
  });
});

// --- the form ----------------------------------------------------------------------------------

describe("the beat's form", () => {
  const sells = store().tiers;
  const filled = (overrides: Partial<Form>): Form => ({ ...blank(), title: "Night Drive", slug: "night-drive", ...overrides });

  it("sends only what's filled in for a new beat", () => {
    expect(created(filled({}), false, sells, "usd")).toEqual({ title: "Night Drive" });
    expect(created(filled({ bpm: "92", splits: [{ key: "a", name: " Ada ", share: "100" }], prices: { basic: "", exclusive: "$600" } }), true, sells, "usd")).toEqual({
      title: "Night Drive",
      slug: "night-drive",
      bpm: 92,
      splits: [{ name: "Ada", share: 100 }],
      prices: { exclusive: 60000 },
    });
  });

  it("clears what's emptied, and leaves out a price for a license that's gone", () => {
    const form = { ...formOf(beat({ prices: { gone: 100, basic: 5000 } })), bpm: "", key: "", genre: "", moods: [] };
    expect(body(form, ["bpm", "key", "genre", "moods", "cover", "prices"], sells, "usd")).toEqual({ bpm: null, key: null, genre: null, moods: [], cover: null, prices: { basic: 5000 } });
  });

  it("marks what's wrong before anything is sent", () => {
    const said = (overrides: Partial<Form>, saved = beat()) => problems(filled(overrides), saved, sells, "usd");
    expect(said({ splits: [{ key: "a", name: "Ada", share: "100" }] })).toEqual({});
    expect(said({ title: " " }).title).toBe("A beat needs a title.");
    expect(said({ slug: "Night Drive" }).slug).toMatch(/lowercase letters/);
    expect(said({ slug: "files" }).slug).toBe("The store uses that address itself. Pick another.");
    expect(said({ bpm: "9000" }).bpm).toBe("A whole number from 20 to 400.");
    expect(said({ splits: [{ key: "a", name: "Ada", share: "60" }] }).splits).toBe("The shares add up to 60%. They have to make 100%.");
    expect(said({ splits: [{ key: "a", name: "", share: "0" }] }).maker).toEqual({ a: { name: "Whose share is it?", share: "A whole number from 1 to 100." } });
    expect(said({}, beat({ state: "for_sale" })).splits).toBe("A beat on sale names who made it.");
    expect(said({ prices: { exclusive: "100", basic: "free" } }).price).toEqual({ exclusive: "Exclusive starts at $499.00.", basic: "A price such as 50 or 49.99." });
    expect(problems(filled({ slug: "" }), null, sells, "usd")).toEqual({});
  });

  it("checks the prices only when a save sends them", () => {
    // The license's lowest price went up after this beat's was set: its title still saves.
    const old = beat({ prices: { exclusive: 10000 } });
    const form = { ...formOf(old), title: "Low Tide" };
    expect(problems(form, old, sells, "usd")).toEqual({});
    expect(problems({ ...form, prices: { ...form.prices, basic: "50" } }, old, sells, "usd").price).toEqual({ exclusive: "Exclusive starts at $499.00." });
  });

  it("takes prices whole in a currency without hundredths", () => {
    const saved = beat({ currency: "jpy", prices: { basic: 5000 } });
    const form = formOf(saved);
    expect(form.prices).toEqual({ basic: "5000" });
    expect(body(form, ["prices"], sells, "jpy")).toEqual({ prices: { basic: 5000 } });
    expect(problems({ ...form, prices: { basic: "49.99", exclusive: "400" } }, saved, sells, "jpy").price).toEqual({
      basic: "A whole number, such as 5000.",
      exclusive: "Exclusive starts at ¥49,900.",
    });
  });

  it("says what's too many, or too long, for the server to take", () => {
    const makers = (count: number) => Array.from({ length: count }, (_, at) => ({ key: String(at), name: `Maker ${String(at)}`, share: at < 80 ? "5" : "0" }));
    expect(problems(filled({ splits: makers(MAX_MAKERS) }), beat(), sells, "usd")).toEqual({});
    expect(problems(filled({ splits: makers(MAX_MAKERS + 1) }), beat(), sells, "usd").splits).toBe("A beat names 20 people at most.");
    const words = Array.from({ length: MAX_MOODS + 1 }, (_, at) => `Mood ${String(at)}`);
    expect(moodsFrom(words.join(","), [])).toHaveLength(MAX_MOODS + 1);
    expect(problems(filled({ moods: moodsFrom(words.slice(1).join(","), []) }), beat(), sells, "usd")).toEqual({});
    expect(problems(filled({ moods: moodsFrom(words.join(","), []) }), beat(), sells, "usd").moods).toBe("A beat has 10 moods at most.");
    expect(problems(filled({ moods: moodsFrom("a".repeat(80), []) }), beat(), sells, "usd")).toEqual({});
    expect(problems(filled({ moods: moodsFrom("a".repeat(81), []) }), beat(), sells, "usd").moods).toBe("A mood is 80 characters at most.");
  });

  it("reads moods from words, keeping the ones the site knows", () => {
    expect(moodsFrom("dark, Late night, DARK,", [{ slug: "dark", label: "Dark" }])).toEqual([
      { slug: "dark", label: "Dark" },
      { slug: "late-night", label: "Late night" },
    ]);
  });
});

// --- the list ----------------------------------------------------------------------------------

describe("the Beats list", () => {
  it("lists each beat with its sound, its licenses, its sales and its state", async () => {
    routed({ [`GET ${WORKS}`]: { status: 200, body: { items: [beat({ state: "for_sale", sold: 4 })], next_cursor: null } } });
    open("/admin/licensing/beats");
    const row = await screen.findByRole("row", { name: /Night Drive/ });
    expect(within(row).getByRole("link", { name: "Night Drive" })).toHaveAttribute("href", `/admin/licensing/beats/${B}`);
    for (const words of ["92 BPM, A minor", "1 of 2", "4", "On sale"]) expect(within(row).getByText(words)).toBeInTheDocument();
    expect(screen.queryByText(/aren't in use yet|isn't open/)).not.toBeInTheDocument();
  });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    let up = false;
    routed({
      [`GET ${WORKS}`]: (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { items: [beat()], next_cursor: "next" } } : up ? { status: 200, body: { items: [beat({ id: U, title: "Second Page" })], next_cursor: null } } : problem(500, "kernel.internal", "Broken."),
    });
    open("/admin/licensing/beats");

    await userEvent.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByText("The next beats couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: beat().title })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();

    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "Second Page" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: beat().title })).toBeInTheDocument();
    expect(screen.queryByText("The next beats couldn't be loaded.")).toBeNull();
  });

  it("searches, and loads the next page", async () => {
    const sent = routed({
      [`GET ${WORKS}`]: (request) => {
        const query = new URL(request.url).searchParams;
        if (query.get("cursor") === "next") return { status: 200, body: { items: [beat({ id: U, title: "Second Page" })], next_cursor: null } };
        return { status: 200, body: { items: [beat()], next_cursor: query.get("q") ? "next" : null } };
      },
    });
    open("/admin/licensing/beats");
    await userEvent.type(await screen.findByRole("searchbox", { name: "Search beats" }), "night{Enter}");
    await userEvent.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("link", { name: "Second Page" })).toBeInTheDocument();
    expect(calls(sent, "GET", WORKS).map((each) => new URL(each.url).search)).toEqual(["", "?q=night", "?q=night&cursor=next"]);
  });

  it("tells an artist these are theirs, and that a lawyer's words are missing, with no way to a page they can't open", async () => {
    routed({
      "GET /api/licensing/admin/store": { status: 200, body: store({ unfinished: ["lease"] }) },
      [`GET ${WORKS}`]: { status: 200, body: { items: [], next_cursor: null } },
    });
    open("/admin/licensing/beats", artist);
    expect(await screen.findByText("The beats you've added.")).toBeInTheDocument();
    expect(await screen.findByText("Some licenses can't be sold yet")).toBeInTheDocument();
    expect(screen.getByText("The Lease agreement isn't in use yet: it needs a lawyer's words first.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Go to Agreements" })).not.toBeInTheDocument();
    expect(await screen.findByText("No beats yet")).toBeInTheDocument();
  });
});

// --- the editor --------------------------------------------------------------------------------

describe("the beat editor", () => {
  it("makes a beat from what's typed and moves to its own address", async () => {
    const made = beat({ title: "Low Tide", slug: "low-tide", files: [], missing: ["preview"] });
    const sent = routed({ [`POST ${WORKS}`]: { status: 201, body: made }, [`GET ${ONE}`]: { status: 200, body: made } });
    const { router } = open("/admin/licensing/beats/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Low Tide");
    expect(screen.getByRole("textbox", { name: "Address" })).toHaveValue("low-tide");
    expect(screen.getByText("Save the beat first, then add its files.")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Tempo" }), "92");
    await userEvent.click(screen.getByRole("button", { name: "Add a maker" }));
    expect(screen.getByRole("textbox", { name: "Share, %" })).toHaveValue("100");
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Ada Keys");
    await userEvent.type(await screen.findByRole("textbox", { name: "Exclusive price" }), "600");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/licensing/beats/${B}`);
    });
    expect(await json(calls(sent, "POST", WORKS)[0])).toEqual({ title: "Low Tide", bpm: 92, splits: [{ name: "Ada Keys", share: 100 }], prices: { exclusive: 60000 } });
    expect(await screen.findByRole("button", { name: "Add the Tagged preview" })).toBeInTheDocument();
  });

  it("saves a new beat and goes where the person was going", async () => {
    const made = beat({ title: "Low Tide", slug: "low-tide", files: [] });
    const sent = routed({
      [`POST ${WORKS}`]: { status: 201, body: made },
      [`GET ${WORKS}`]: { status: 200, body: { items: [made], next_cursor: null } },
      [`GET ${ONE}`]: { status: 200, body: made },
    });
    const { router } = open("/admin/licensing/beats/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Low Tide");
    await userEvent.click(screen.getByRole("link", { name: "All beats" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Save and leave" }));
    expect(await screen.findByRole("link", { name: "Low Tide" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin/licensing/beats");
    expect(calls(sent, "POST", WORKS)).toHaveLength(1);
  });

  /** A new beat titled, its Save pressed and not yet answered, and All beats pressed. */
  async function leavingWhileMade() {
    const made = beat({ title: "Low Tide", slug: "low-tide", files: [] });
    const saving = held({ status: 201, body: made });
    const sent = routed({
      [`POST ${WORKS}`]: saving.when,
      [`GET ${WORKS}`]: { status: 200, body: { items: [made], next_cursor: null } },
      [`GET ${ONE}`]: { status: 200, body: made },
      [`PATCH ${ONE}`]: { status: 200, body: { ...made, version: 4, bpm: 140 } },
    });
    const { router } = open("/admin/licensing/beats/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Low Tide");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(calls(sent, "POST", WORKS)).toHaveLength(1);
    });
    const press = async (name: string) => {
      await userEvent.click(within(await screen.findByRole("dialog", { name: "You have changes that aren't saved" })).getByRole("button", { name }));
    };
    return { saving, sent, router, press };
  }

  it("makes one beat when a leave is saved while the first save is on its way", async () => {
    const { saving, sent, router, press } = await leavingWhileMade();
    await userEvent.clear(screen.getByRole("textbox", { name: "Tempo" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Tempo" }), "140");
    await userEvent.click(screen.getByRole("link", { name: "All beats" }));
    await press("Save and leave");
    act(() => {
      saving.go();
    });
    expect(await screen.findByRole("link", { name: "Low Tide" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin/licensing/beats");
    expect(calls(sent, "POST", WORKS)).toHaveLength(1);
    // What was typed since is the beat's next change, not a second beat.
    expect(await Promise.all(calls(sent, "PATCH", ONE).map(json))).toEqual([{ version: 3, bpm: 140 }]);
  });

  it("stays where the person went when a save they left behind is answered", async () => {
    const { saving, router, press } = await leavingWhileMade();
    await userEvent.click(screen.getByRole("link", { name: "All beats" }));
    await press("Leave without saving");
    expect(await screen.findByRole("link", { name: "Low Tide" })).toBeInTheDocument();
    act(() => {
      saving.go();
    });
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin/licensing/beats");
  });

  it("moves a beat made while a leave was being asked about to its address once the person stays", async () => {
    const { saving, sent, router, press } = await leavingWhileMade();
    await userEvent.click(screen.getByRole("link", { name: "All beats" }));
    await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    act(() => {
      saving.go();
    });
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin/licensing/beats/new");
    await press("Stay");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/licensing/beats/${B}`);
    });
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Low Tide");
    expect(calls(sent, "POST", WORKS)).toHaveLength(1);
  });

  it("moves a beat to its address when the person stays while a leave's save is on its way", async () => {
    const made = beat({ title: "Low Tide", slug: "low-tide", files: [] });
    const saving = held({ status: 201, body: made });
    const sent = routed({ [`POST ${WORKS}`]: saving.when, [`GET ${ONE}`]: { status: 200, body: made } });
    const { router } = open("/admin/licensing/beats/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Low Tide");
    await userEvent.click(screen.getByRole("link", { name: "All beats" }));
    const asked = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    await userEvent.click(within(asked).getByRole("button", { name: "Save and leave" }));
    await userEvent.click(within(asked).getByRole("button", { name: "Stay" }));
    act(() => {
      saving.go();
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/licensing/beats/${B}`);
    });
    expect(calls(sent, "POST", WORKS)).toHaveLength(1);
  });

  it("puts a new beat on sale in one go, at the address it's given", async () => {
    const made = beat({ missing: [] });
    const sent = routed({
      [`POST ${WORKS}`]: { status: 201, body: made },
      [`GET ${ONE}`]: { status: 200, body: made },
      [`POST ${ONE}/publish`]: { status: 200, body: { ...made, state: "for_sale" } },
    });
    const { router } = open("/admin/licensing/beats/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Night Drive");
    await userEvent.click(screen.getByRole("button", { name: "Put on sale" }));
    expect(await screen.findByRole("button", { name: "Take off sale" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/admin/licensing/beats/${B}`);
    expect(calls(sent, "POST", WORKS)).toHaveLength(1);
  });

  it("asks before it loses a new beat that has no title yet", async () => {
    routed({ [`GET ${WORKS}`]: { status: 200, body: { items: [], next_cursor: null } } });
    const { router } = open("/admin/licensing/beats/new");
    const leave = await screen.findByRole("link", { name: "All beats" });
    await userEvent.type(screen.getByRole("textbox", { name: "Tempo" }), "92");
    await userEvent.click(leave);
    const asked = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    await userEvent.click(within(asked).getByRole("button", { name: "Stay" }));
    // With nothing typed there's nothing to ask about.
    await userEvent.clear(screen.getByRole("textbox", { name: "Tempo" }));
    await userEvent.click(leave);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/licensing/beats");
    });
  });

  it("adds no more makers than a beat can name", async () => {
    const splits = Array.from({ length: MAX_MAKERS }, (_, at) => ({ name: `Maker ${String(at)}`, share: 5 }));
    routed({ [`GET ${ONE}`]: { status: 200, body: beat({ splits }) } });
    open(`/admin/licensing/beats/${B}`);
    expect(await screen.findByRole("button", { name: "Add a maker" })).toBeDisabled();
    expect(screen.getByText("A beat names 20 people at most.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove Maker 3" }));
    expect(screen.getByRole("button", { name: "Add a maker" })).toBeEnabled();
  });

  it("clears no genre or mood for a name it can't use", async () => {
    // CodeRabbit on #327: each was saved as none at all, and "Saved." was said.
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: beat() }, [`PATCH ${ONE}`]: { status: 200, body: beat({ version: 4 }) } });
    open(`/admin/licensing/beats/${B}`);
    const moods = await screen.findByRole("textbox", { name: "Moods" });
    await userEvent.clear(moods);
    await userEvent.type(moods, "夜");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Genre" }), "A new genre…");
    const save = screen.getByRole("button", { name: "Save" });
    await userEvent.click(save);
    const genre = screen.getByRole("textbox", { name: "The new genre's name" });
    expect(genre).toHaveAccessibleDescription(/Name the new genre, or pick None\./);
    expect(moods).toHaveAccessibleDescription(/A mood needs a letter from A to Z, or a digit\./);
    await userEvent.type(genre, "中文");
    await userEvent.click(save);
    expect(genre).toHaveAccessibleDescription(/Its name needs a letter from A to Z, or a digit\./);
    expect(calls(sent, "PATCH", ONE)).toHaveLength(0);

    // An empty box, and None, still clear them.
    await userEvent.clear(moods);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Genre" }), "None");
    await userEvent.click(save);
    await waitFor(() => {
      expect(calls(sent, "PATCH", ONE)).toHaveLength(1);
    });
    expect(await json(calls(sent, "PATCH", ONE)[0])).toEqual({ version: 3, genre: null, moods: [] });
  });

  it("clears no genre when a new one is begun while a save is on its way, and theirs is merged in", async () => {
    // They changed only the tempo: theirs is taken, with yours on top, and saved again by itself.
    const first = held(problem(409, "licensing.changed", "Someone saved this beat since you opened it."));
    let reads = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => {
        reads += 1;
        return { status: 200, body: reads === 1 ? beat() : beat({ version: 4, bpm: 99 }) };
      },
      [`PATCH ${ONE}`]: () => first.when(),
    });
    open(`/admin/licensing/beats/${B}`);
    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.type(title, " (new)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(calls(sent, "PATCH", ONE)).toHaveLength(1);
    });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Genre" }), "A new genre…");
    act(() => {
      first.go();
    });
    expect(await screen.findByText(/Name the new genre, or pick None\./)).toBeInTheDocument();
    expect(calls(sent, "PATCH", ONE)).toHaveLength(1);
  });

  it("counts a name it can't use as something typed, on a beat with none saved", async () => {
    const bare = beat({ genre: null, moods: [] });
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: bare } });
    open(`/admin/licensing/beats/${B}`);
    const save = await screen.findByRole("button", { name: "Save" });
    await userEvent.type(screen.getByRole("textbox", { name: "Moods" }), "夜");
    expect(save).toBeEnabled();
    await userEvent.clear(screen.getByRole("textbox", { name: "Moods" }));
    expect(save).toBeDisabled();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Genre" }), "A new genre…");
    expect(save).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox", { name: "The new genre's name" }), "中文");
    expect(save).toBeEnabled();
    await userEvent.click(screen.getByRole("link", { name: "All beats" }));
    expect(await screen.findByRole("dialog", { name: "You have changes that aren't saved" })).toBeInTheDocument();
    expect(calls(sent, "PATCH", ONE)).toHaveLength(0);
  });

  it("sends nothing while a field needs fixing", async () => {
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: beat() } });
    open(`/admin/licensing/beats/${B}`);
    const share = await screen.findByRole("textbox", { name: "Share, %" });
    await userEvent.clear(share);
    await userEvent.type(share, "60");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("The shares add up to 60%. They have to make 100%.")).toBeInTheDocument();
    expect(calls(sent, "PATCH", ONE)).toHaveLength(0);
  });

  it("reads the beat again when someone saved first, and asks about the field both changed", async () => {
    const theirs = beat({ version: 4, title: "Night Drive (theirs)", bpm: 100 });
    let reads = 0;
    let saves = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: (reads += 1) === 1 ? beat() : theirs }),
      [`PATCH ${ONE}`]: () => ((saves += 1) === 1 ? problem(409, "licensing.changed", "Someone saved this beat since you opened it.") : { status: 200, body: beat({ version: 5, title: "Night Drive (mine)", bpm: 100 }) }),
    });
    open(`/admin/licensing/beats/${B}`);
    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.type(title, " (mine)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    const field = within(asked).getByRole("group", { name: "Title" });
    expect(field).toHaveTextContent("Night Drive (theirs)");
    await userEvent.click(within(field).getByRole("radio", { name: /mine/i }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(saves).toBe(2);
    });
    expect(await json(calls(sent, "PATCH", ONE)[1])).toEqual({ version: 4, title: "Night Drive (mine)" });
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Tempo" })).toHaveValue("100");
    });
  });

  it("saves the rest when theirs is kept over a new genre, and theirs is none", async () => {
    // The shop's fault (CodeRabbit on #342), here too: the name let go was still asked for, and nothing was saved.
    let reads = 0;
    let saves = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: (reads += 1) === 1 ? beat() : beat({ version: 4, genre: null }) }),
      "POST /api/kernel/admin/terms": problem(409, "kernel.term_exists", "That term is there already."),
      [`PATCH ${ONE}`]: () =>
        (saves += 1) === 1 ? problem(409, "licensing.changed", "Someone saved this beat since you opened it.") : { status: 200, body: beat({ version: 5, title: "Night Drive (mine)", genre: null }) },
    });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), " (mine)");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Genre" }), "A new genre…");
    await userEvent.type(screen.getByRole("textbox", { name: "The new genre's name" }), "Lo-fi");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    await userEvent.click(within(within(asked).getByRole("group", { name: "Genre" })).getByRole("radio", { name: /theirs/i }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(saves).toBe(2);
    });
    expect(await json(calls(sent, "PATCH", ONE)[1])).toEqual({ version: 4, title: "Night Drive (mine)" });
  });

  it("keeps a new genre's box, opened while a save is on its way, for a beat that has none", async () => {
    const first = held({ status: 200, body: beat({ version: 4, title: "Night Drive (new)", genre: null }) });
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: beat({ genre: null }) }, [`PATCH ${ONE}`]: () => first.when() });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), " (new)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(calls(sent, "PATCH", ONE)).toHaveLength(1);
    });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Genre" }), "A new genre…");
    act(() => {
      first.go();
    });
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "The new genre's name" })).toBeInTheDocument();
  });

  it("puts the question away when theirs is kept for all of it, with nothing left to send", async () => {
    let reads = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: (reads += 1) === 1 ? beat() : beat({ version: 4, title: "Night Drive (theirs)" }) }),
      [`PATCH ${ONE}`]: problem(409, "licensing.changed", "Someone saved this beat."),
    });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), " (mine)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    await userEvent.click(within(asked).getByRole("radio", { name: /theirs/i }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Saved by someone else since you opened it" })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Night Drive (theirs)");
    expect(calls(sent, "PATCH", ONE)).toHaveLength(1);
  });

  it("keeps their change and yours when they're to different fields, without asking", async () => {
    let reads = 0;
    let saves = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: (reads += 1) === 1 ? beat() : beat({ version: 4, key: "C minor" }) }),
      [`PATCH ${ONE}`]: () => ((saves += 1) === 1 ? problem(409, "licensing.changed", "Someone saved this beat.") : { status: 200, body: beat({ version: 5, key: "C minor", bpm: 93 }) }),
    });
    open(`/admin/licensing/beats/${B}`);
    const tempo = await screen.findByRole("textbox", { name: "Tempo" });
    await userEvent.clear(tempo);
    await userEvent.type(tempo, "93");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(await json(calls(sent, "PATCH", ONE)[1])).toEqual({ version: 4, bpm: 93 });
    expect(screen.getByRole("textbox", { name: "Key" })).toHaveValue("C minor");
  });

  it("stops when a refused save finds nothing newer to put it on", async () => {
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: beat() }, [`PATCH ${ONE}`]: problem(409, "licensing.changed", "Someone saved this beat.") });
    open(`/admin/licensing/beats/${B}`);
    const tempo = await screen.findByRole("textbox", { name: "Tempo" });
    await userEvent.clear(tempo);
    await userEvent.type(tempo, "93");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Someone saved this beat.")).toBeInTheDocument();
    expect(calls(sent, "PATCH", ONE)).toHaveLength(1);
    expect(tempo).toHaveValue("93");
  });

  it("puts a beat on sale, saving first, and takes it off again", async () => {
    const ready = beat({ missing: [] });
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: ready },
      [`PATCH ${ONE}`]: { status: 200, body: { ...ready, version: 4, bpm: 93 } },
      [`POST ${ONE}/publish`]: { status: 200, body: { ...ready, version: 4, bpm: 93, state: "for_sale" } },
      [`POST ${ONE}/withdraw`]: { status: 200, body: { ...ready, version: 4, bpm: 93, state: "withdrawn" } },
    });
    open(`/admin/licensing/beats/${B}`);
    const tempo = await screen.findByRole("textbox", { name: "Tempo" });
    await userEvent.clear(tempo);
    await userEvent.type(tempo, "93");
    await userEvent.click(screen.getByRole("button", { name: "Put on sale" }));
    await userEvent.click(await screen.findByRole("button", { name: "Take off sale" }));
    expect(await screen.findByText("Off sale")).toBeInTheDocument();
    expect(sent.filter((each) => each.method !== "GET").map((each) => `${each.method} ${new URL(each.url).pathname}`)).toEqual([`PATCH ${ONE}`, `POST ${ONE}/publish`, `POST ${ONE}/withdraw`]);
  });

  it("still asks about what someone else changed when a beat comes off sale with changes typed", async () => {
    const theirs = beat({ version: 4, title: "Night Drive (theirs)", missing: [], state: "withdrawn" });
    let off = false;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: off ? theirs : beat({ missing: [], state: "for_sale" }) }),
      [`POST ${ONE}/withdraw`]: () => {
        off = true;
        return { status: 200, body: theirs };
      },
      [`PATCH ${ONE}`]: problem(409, "licensing.changed", "Someone saved this beat."),
    });
    open(`/admin/licensing/beats/${B}`);
    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.type(title, " (mine)");
    await userEvent.click(screen.getByRole("button", { name: "Take off sale" }));
    expect(await screen.findByText("Off sale")).toBeInTheDocument();
    expect(title).toHaveValue("Night Drive (mine)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    expect(within(asked).getByRole("group", { name: "Title" })).toHaveTextContent("Night Drive (theirs)");
    expect(await json(calls(sent, "PATCH", ONE)[0])).toEqual({ version: 3, title: "Night Drive (mine)" });
  });

  it("schedules a beat for a time, sent as UTC", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: beat({ missing: [] }) },
      [`POST ${ONE}/publish`]: { status: 200, body: beat({ missing: [], state: "scheduled", publish_at: "2027-01-05T17:00:00+00:00" }) },
    });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.click(await screen.findByRole("button", { name: "Schedule" }));
    fireEvent.change(screen.getByLabelText("Goes on sale at"), { target: { value: "2027-01-05T12:00" } });
    await userEvent.click(screen.getByRole("button", { name: "Schedule it" }));
    expect(await screen.findByRole("button", { name: "Cancel the date" })).toBeInTheDocument();
    expect(await json(calls(sent, "POST", `${ONE}/publish`)[0])).toEqual({ at: new Date("2027-01-05T12:00").toISOString() });
  });

  it("offers no sale for a beat whose exclusive is sold, and says why a sold beat stays", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: beat({ state: "sold_exclusive", missing: [], sold: 1 }) } });
    open(`/admin/licensing/beats/${B}`);
    expect(await screen.findByText("Its exclusive license is sold, so nobody else can buy it.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Put on sale|Schedule|Take off sale/ })).not.toBeInTheDocument();
    expect(screen.getByText(/^1 license is sold, so it can.t be deleted/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });

  it("asks before it deletes a beat", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: beat() },
      [`DELETE ${ONE}`]: { status: 204 },
      [`GET ${WORKS}`]: { status: 200, body: { items: [], next_cursor: null } },
    });
    const { router } = open(`/admin/licensing/beats/${B}`);
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    expect(calls(sent, "DELETE", ONE)).toHaveLength(0);
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Delete Night Drive?" })).getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/licensing/beats");
    });
    expect(calls(sent, "DELETE", ONE)).toHaveLength(1);
  });
});

// --- the files ---------------------------------------------------------------------------------

/** XMLHttpRequest, as the kernel's sender uses it: a PUT that answers 200 once `land` is called. */
function bucket() {
  const puts: { url: string; land: () => void }[] = [];
  class FakeXhr {
    upload: { onprogress: ((event: { loaded: number }) => void) | null } = { onprogress: null };
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    onabort: (() => void) | null = null;
    status = 0;
    private url = "";
    open(_method: string, url: string) {
      this.url = url;
    }
    setRequestHeader() {
      // The bucket's own headers aren't looked at here.
    }
    abort() {
      this.onabort?.();
    }
    send(sent: Blob) {
      puts.push({
        url: this.url,
        land: () => {
          this.upload.onprogress?.({ loaded: sent.size });
          this.status = 200;
          this.onload?.();
        },
      });
    }
  }
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  return puts;
}

const TICKET: Answer = { status: 201, body: { id: U, url: "https://bucket.test/put", headers: {}, expires_at: "2026-12-29T00:00:00+00:00", parts: null } };

describe("a beat's files", () => {
  const preview = () => new File([new Uint8Array(1024)], "tagged.mp3", { type: "audio/mpeg" });
  const kept = beat({ version: 4, missing: [], files: [...beat().files, { format: "preview", filename: "tagged.mp3", bytes: 1024, added_at: "2026-12-28T13:00:00+00:00" }] });

  it("goes up by itself and is kept, with what's typed meanwhile still there and still to save", async () => {
    const puts = bucket();
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: beat() },
      [`POST ${ONE}/uploads`]: TICKET,
      [`POST ${ONE}/files`]: { status: 201, body: kept },
      [`PATCH ${ONE}`]: { status: 200, body: { ...kept, version: 5, bpm: 93 } },
    });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.upload(await screen.findByLabelText("Tagged preview file"), preview());
    await waitFor(() => {
      expect(puts).toHaveLength(1);
    });
    expect(await json(calls(sent, "POST", `${ONE}/uploads`)[0])).toEqual({ format: "preview", filename: "tagged.mp3", size: 1024 });
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);
    const tempo = screen.getByRole("textbox", { name: "Tempo" });
    await userEvent.clear(tempo);
    await userEvent.type(tempo, "93");

    act(() => {
      puts[0]?.land();
    });
    expect(await screen.findByRole("button", { name: "Replace the Tagged preview" })).toBeInTheDocument();
    expect(await json(calls(sent, "POST", `${ONE}/files`)[0])).toEqual({ format: "preview", upload_id: U });
    expect(screen.queryByText("Before it can go on sale it needs:")).not.toBeInTheDocument();
    expect(tempo).toHaveValue("93");
    // The file raised the beat's version: the save goes at the new one, and meets no refusal.
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(calls(sent, "PATCH", ONE)).toHaveLength(1);
    });
    expect(await json(calls(sent, "PATCH", ONE)[0])).toEqual({ version: 4, bpm: 93 });
  });

  it("goes on while another admin page is open, its row there again on the way back", async () => {
    const puts = bucket();
    routed({
      [`GET ${ONE}`]: { status: 200, body: beat() },
      [`GET ${WORKS}`]: { status: 200, body: { items: [beat()], next_cursor: null } },
      [`POST ${ONE}/uploads`]: TICKET,
      [`POST ${ONE}/files`]: { status: 201, body: kept },
    });
    const { queryClient } = open(`/admin/licensing/beats/${B}`);
    await userEvent.upload(await screen.findByLabelText("Tagged preview file"), preview());
    await waitFor(() => {
      expect(puts).toHaveLength(1);
    });
    await userEvent.click(screen.getByRole("link", { name: "All beats" }));
    await userEvent.click(await screen.findByRole("link", { name: "Night Drive" }));
    expect(await screen.findByRole("progressbar", { name: "Uploading tagged.mp3" })).toBeInTheDocument();
    act(() => {
      puts[0]?.land();
    });
    expect(await screen.findByRole("button", { name: "Replace the Tagged preview" })).toBeInTheDocument();
    // It's in, and nothing's typed: closing the tab asks nothing now.
    const after = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(after);
    expect(after.defaultPrevented).toBe(false);
    // The list says what a beat still needs, so it's read again when it's next opened.
    const lists = queryClient.getQueryCache().findAll({ queryKey: ["get", WORKS] });
    expect(lists.map((each) => each.state.isInvalidated)).toEqual([true]);
  });

  it("stays when a save that began before it is answered after it", async () => {
    const puts = bucket();
    const both = { ...kept, version: 5, bpm: 93 };
    const saving = held({ status: 200, body: beat({ version: 4, bpm: 93 }) });
    let saves = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: beat() },
      [`POST ${ONE}/uploads`]: TICKET,
      [`POST ${ONE}/files`]: { status: 201, body: both },
      [`PATCH ${ONE}`]: () => ((saves += 1) === 1 ? saving.when() : { status: 200, body: { ...both, version: 6, key: "C minor" } }),
    });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.upload(await screen.findByLabelText("Tagged preview file"), preview());
    await waitFor(() => {
      expect(puts).toHaveLength(1);
    });
    const tempo = screen.getByRole("textbox", { name: "Tempo" });
    await userEvent.clear(tempo);
    await userEvent.type(tempo, "93");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves).toBe(1);
    });
    act(() => {
      puts[0]?.land();
    });
    expect(await screen.findByRole("button", { name: "Replace the Tagged preview" })).toBeInTheDocument();
    act(() => {
      saving.go();
    });
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Replace the Tagged preview" })).toBeInTheDocument();
    // The next save goes at the newest version, and meets no refusal.
    const key = screen.getByRole("textbox", { name: "Key" });
    await userEvent.clear(key);
    await userEvent.type(key, "C minor");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves).toBe(2);
    });
    expect(await json(calls(sent, "PATCH", ONE)[1])).toEqual({ version: 5, key: "C minor" });
  });

  it("leaves what they changed too for the save to ask about, when a file brings the beat's new version", async () => {
    const puts = bucket();
    // Someone else saved the tempo while the file was on its way.
    const theirs = { ...kept, version: 5, bpm: 120 };
    let landed = false;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: landed ? theirs : beat() }),
      [`POST ${ONE}/uploads`]: TICKET,
      [`POST ${ONE}/files`]: () => {
        landed = true;
        return { status: 201, body: theirs };
      },
      [`PATCH ${ONE}`]: problem(409, "licensing.changed", "Someone saved this beat."),
    });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.upload(await screen.findByLabelText("Tagged preview file"), preview());
    await waitFor(() => {
      expect(puts).toHaveLength(1);
    });
    const tempo = screen.getByRole("textbox", { name: "Tempo" });
    await userEvent.clear(tempo);
    await userEvent.type(tempo, "93");
    act(() => {
      puts[0]?.land();
    });
    expect(await screen.findByRole("button", { name: "Replace the Tagged preview" })).toBeInTheDocument();
    expect(tempo).toHaveValue("93");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    expect(within(asked).getByRole("group", { name: "Tempo" })).toHaveTextContent("120");
    expect(await json(calls(sent, "PATCH", ONE)[0])).toEqual({ version: 3, bpm: 93 });
  });

  it("stops at a cancel, giving the ticket up, and says why one was refused", async () => {
    const puts = bucket();
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: beat() },
      [`POST ${ONE}/uploads`]: TICKET,
      [`DELETE /api/licensing/admin/uploads/${U}`]: { status: 204 },
      [`POST ${ONE}/files`]: problem(422, "licensing.wrong_kind", "That isn't an MP3."),
    });
    open(`/admin/licensing/beats/${B}`);
    await userEvent.upload(await screen.findByLabelText("Tagged preview file"), preview());
    await waitFor(() => {
      expect(puts).toHaveLength(1);
    });
    await userEvent.click(screen.getByRole("button", { name: "Cancel tagged.mp3" }));
    expect(await screen.findByRole("button", { name: "Add the Tagged preview" })).toHaveFocus();
    await waitFor(() => {
      expect(calls(sent, "DELETE", `/api/licensing/admin/uploads/${U}`)).toHaveLength(1);
    });
    expect(calls(sent, "POST", `${ONE}/files`)).toHaveLength(0);

    await userEvent.upload(screen.getByLabelText("Tagged preview file"), preview());
    await waitFor(() => {
      expect(puts).toHaveLength(2);
    });
    act(() => {
      puts[1]?.land();
    });
    expect(await screen.findByText("tagged.mp3 wasn't kept. That isn't an MP3.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Add the Tagged preview" })).toBeInTheDocument();
  });

  it("refuses a file that's too large before it asks for a ticket", async () => {
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: beat() } });
    open(`/admin/licensing/beats/${B}`);
    const big = preview();
    Object.defineProperty(big, "size", { value: 51 * 1024 ** 2 });
    await userEvent.upload(await screen.findByLabelText("Tagged preview file"), big);
    expect(await screen.findByText(/tagged\.mp3 is too large\. An MP3 with your tag on it, up to 50 MB/)).toBeInTheDocument();
    expect(calls(sent, "POST", `${ONE}/uploads`)).toHaveLength(0);
  });
});
