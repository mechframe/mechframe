/**
 * licensing 0.1.3's public pages (`dev plans/contracts/licensing.md` §2): the store and
 * what it's found by, a beat's page and buying it (the agreement read, accepted and paid
 * for), the request form, a license's check, and a buyer's licenses in their account and
 * behind a mailed key. Every answer comes from a fetch that answers by path.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { browser } from "../../web/api";
import licensing from "../../web/module.web";
import {
  LOST, ON_HOLD,
  blocksOf,
  dayOf,
  drawnLineOf,
  findingFrom,
  lineOf,
  makersOf,
  queueOf,
  searchOf,
  sells,
  temposOf,
  type BeatFilters,
  type BeatOffer,
  type LicenseCheck,
  type LiveBeat,
  type MyLicense,
} from "../../web/store";
import { L, calls, held, json, owner, problem, routed, type Answer, type Answers } from "./support";

const WORKS = "/api/licensing/works";
const ONE = `${WORKS}/night-drive`;
const NUMBER = "LIC-ABCD-EFGH-JKLM-NPQR";
const HASH = "ab".repeat(32);

function offer(overrides: Partial<BeatOffer> = {}): BeatOffer {
  return { key: "basic", name: "Basic", price: 4999, files: ["wav"], exclusive: false, available: true, testable: false, ...overrides };
}

const EXCLUSIVE = offer({ key: "exclusive", name: "Exclusive", price: 60000, files: ["wav", "stems", "mp3"], exclusive: true });

function live(overrides: Partial<LiveBeat> = {}): LiveBeat {
  return {
    slug: "night-drive",
    title: "Night Drive",
    bpm: 92,
    key: "A minor",
    genre: { slug: "trap", label: "Trap" },
    moods: [{ slug: "dark", label: "Dark" }],
    producers: ["Ada Keys", "Bo Drums"],
    cover: null,
    preview: "https://files.example.test/night-drive.mp3",
    currency: "usd",
    held: false,
    tiers: [offer(), EXCLUSIVE],
    ...overrides,
  };
}

const OTHER = live({ slug: "low-tide", title: "Low Tide", bpm: 140, key: "F# minor", genre: null, moods: [], tiers: [offer({ price: 2500 })] });

const FILTERS: BeatFilters = {
  genres: [
    { slug: "trap", label: "Trap" },
    { slug: "boom-bap", label: "Boom bap" },
  ],
  moods: [
    { slug: "dark", label: "Dark" },
    { slug: "warm", label: "Warm" },
  ],
  keys: ["A minor", "F# minor"],
  bpm_min: 92,
  bpm_max: 140,
};

const ok = (body: unknown, status = 200): Answer => ({ status, body });
const page = (...items: LiveBeat[]) => ok({ items, next_cursor: null });

function open(path: string, answers: Answers = {}, session: ReturnType<typeof testUser> | null = null) {
  const sent = routed({ [`GET ${WORKS}`]: page(live(), OTHER), "GET /api/licensing/filters": ok(FILTERS), [`GET ${ONE}`]: ok(live()), ...answers });
  return { sent, ...renderApp({ path, modules: [licensing], session }) };
}

let went: string[] = [];

beforeEach(() => {
  went = [];
  vi.spyOn(browser, "go").mockImplementation((url) => {
    went.push(url);
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

// --- the words ---------------------------------------------------------------------------------

describe("the words", () => {
  it("says a beat, and what it's found by, as the store writes them", () => {
    expect(lineOf(live())).toBe("Trap, 92 BPM, A minor");
    expect(lineOf(live({ bpm: null, genre: null }))).toBe("A minor");
    // Drawn, "92 BPM" and "A minor" each stay whole where the line wraps.
    expect(drawnLineOf(live())).toBe("Trap, 92\u00A0BPM, A\u00A0minor");
    expect(drawnLineOf(live({ bpm: null, key: null }))).toBe("Trap");
  });

  it("dates a license as its agreement does, wherever it's read", () => {
    // The PDF's day is UTC's. One of these is another day anywhere else.
    expect(dayOf("2026-12-30T00:30:00+00:00")).toBe("December 30, 2026");
    expect(dayOf("2026-12-30T23:30:00+00:00")).toBe("December 30, 2026");
    expect([makersOf(live()), makersOf(live({ producers: [] }))]).toEqual(["Produced by Ada Keys and Bo Drums", ""]);
    expect(findingFrom(new URLSearchParams("genre=trap&tempo=80-99&key=A+minor"))).toEqual({ genre: "trap", mood: "", key: "A minor", tempo: "80-99" });
    // A tempo nobody offers is left out, not sent.
    expect(findingFrom(new URLSearchParams("tempo=7-9")).tempo).toBe("");
    expect(searchOf({ genre: "trap", mood: "", key: "A minor", tempo: "" })).toBe("?genre=trap&key=A+minor");
    expect(searchOf({ genre: "", mood: "", key: "", tempo: "" })).toBe("");
  });

  it("offers only the tempos some beat has", () => {
    expect(temposOf({ bpm_min: 92, bpm_max: 140 }).map((each) => each.value)).toEqual(["80-99", "100-119", "120-139", "140-"]);
    expect(temposOf({ bpm_min: 100, bpm_max: 100 }).map((each) => each.value)).toEqual(["100-119"]);
    expect(temposOf({ bpm_min: null, bpm_max: null })).toEqual([]);
  });

  it("reads an agreement's headings and paragraphs as its PDF does", () => {
    expect(blocksOf('## Parties\nBetween A\nand B.\n\n  ## Work\n"Night Drive".\n\n\nEnd.\n')).toEqual([
      { heading: true, words: "Parties" },
      { heading: false, words: "Between A\nand B." },
      { heading: true, words: "Work" },
      { heading: false, words: '"Night Drive".' },
      { heading: false, words: "End." },
    ]);
  });

  it("sells a license that's open, or one staff may try, and never one with no price", () => {
    const shut = offer({ available: false, testable: true });
    expect([sells(offer(), false), sells(shut, false), sells(shut, true)]).toEqual([true, false, true]);
    expect(sells(offer({ price: null, available: false }), true)).toBe(false);
  });

  it("queues only the beats with a preview", () => {
    expect(queueOf([live(), live({ slug: "silent", preview: null }), OTHER]).map((each) => [each.key, each.path])).toEqual([
      ["licensing:night-drive", "/beats/night-drive"],
      ["licensing:low-tide", "/beats/low-tide"],
    ]);
  });
});

// --- the store ---------------------------------------------------------------------------------

describe("the store", () => {
  it("lists the beats, each to hear and to license", async () => {
    open("/beats");
    expect(await screen.findByRole("heading", { level: 1, name: "Beat store" })).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Beats" });
    expect(within(list).getAllByRole("heading", { level: 2 }).map((each) => each.textContent)).toEqual(["Night Drive", "Low Tide"]);
    expect(within(list).getByText("Trap, 92 BPM, A minor, Dark")).toBeInTheDocument();
    expect(within(list).getByRole("button", { name: "Play Night Drive" })).toBeInTheDocument();
    expect(within(list).getByRole("link", { name: "License Low Tide" })).toHaveAttribute("href", "/beats/low-tide");
    expect(document.title).toContain("Beat store");
  });

  it("shows the licenses of the beat picked, and goes on to its page with the one chosen", async () => {
    const person = userEvent.setup();
    open("/beats");
    const first = await screen.findByRole("complementary", { name: "Licenses for Night Drive" });
    expect(within(first).getByRole("radio", { name: "Basic WAV $49.99" })).toBeChecked();
    await person.click(within(first).getByRole("radio", { name: /Exclusive/ }));
    expect(within(first).getByRole("link", { name: "Continue" })).toHaveAttribute("href", "/beats/night-drive?license=exclusive");
    await person.click(screen.getByRole("button", { name: "License Low Tide" }));
    const second = screen.getByRole("complementary", { name: "Licenses for Low Tide" });
    expect(screen.getByRole("button", { name: "License Low Tide" })).toHaveAttribute("aria-pressed", "true");
    // Another beat's choice starts from its own first license.
    expect(within(second).getByRole("link", { name: "Continue" })).toHaveAttribute("href", "/beats/low-tide?license=basic");
    expect(within(second).getByText("$25.00")).toBeInTheDocument();
  });

  it("finds beats by genre, tempo, key and mood, each in the address", async () => {
    const person = userEvent.setup();
    const { sent, router } = open("/beats");
    await person.click(await screen.findByRole("link", { name: "Trap" }));
    await person.selectOptions(screen.getByRole("combobox", { name: "Tempo" }), "80 to 99 BPM");
    await person.selectOptions(screen.getByRole("combobox", { name: "Key" }), "A minor");
    await person.selectOptions(screen.getByRole("combobox", { name: "Mood" }), "Dark");
    await waitFor(() => {
      expect(new URL(calls(sent, "GET", WORKS).at(-1)?.url ?? "").search).toBe("?genre=trap&mood=dark&key=A%20minor&bpm_min=80&bpm_max=99");
    });
    expect(router.state.location.search).toBe("?genre=trap&mood=dark&key=A+minor&tempo=80-99");
    expect(screen.getByRole("link", { name: "Trap" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "All" })).toHaveAttribute("href", "/beats?mood=dark&key=A+minor&tempo=80-99");
  });

  it("says when nothing matches, with a way back to every beat", async () => {
    const person = userEvent.setup();
    const { router } = open("/beats?genre=drill", { [`GET ${WORKS}`]: (request) => (new URL(request.url).searchParams.has("genre") ? page() : page(live())) });
    expect(await screen.findByText("No beats match that.")).toBeInTheDocument();
    await person.click(screen.getByRole("button", { name: "Show every beat" }));
    expect(await screen.findByRole("list", { name: "Beats" })).toHaveTextContent("Night Drive");
    expect(router.state.location.search).toBe("");
  });

  it("says when nothing is for sale yet, with no empty filters", async () => {
    open("/beats", { [`GET ${WORKS}`]: page(), "GET /api/licensing/filters": ok({ genres: [], moods: [], keys: [], bpm_min: null, bpm_max: null }) });
    expect(await screen.findByText("No beats are for sale yet.")).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Genre" })).toBeNull();
  });

  // Codex on #350: tempo, key and mood are optional, so one choice can still narrow the list.
  it("offers a filter with one choice while there's more than one beat", async () => {
    const some = ok({ genres: [], moods: [{ slug: "dark", label: "Dark" }], keys: ["A minor"], bpm_min: 92, bpm_max: 92 });
    open("/beats", { [`GET ${WORKS}`]: page(live(), live({ slug: "bare", title: "Bare", bpm: null, key: null, genre: null, moods: [] })), "GET /api/licensing/filters": some });
    expect(within(await screen.findByRole("combobox", { name: "Key" })).getAllByRole("option").map((each) => each.textContent)).toEqual(["Any key", "A minor"]);
    expect(screen.getByRole("combobox", { name: "Tempo" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Mood" })).toBeInTheDocument();
  });

  it("offers none for a store of one beat", async () => {
    open("/beats", { [`GET ${WORKS}`]: page(live()), "GET /api/licensing/filters": ok({ ...FILTERS, moods: FILTERS.moods.slice(0, 1), keys: ["A minor"], bpm_max: 92 }) });
    expect(await screen.findByRole("list", { name: "Beats" })).toHaveTextContent("Night Drive");
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("says when the next page can't be read, the first still there, and reads it again", async () => {
    let up = false;
    const person = userEvent.setup();
    open("/beats", {
      [`GET ${WORKS}`]: (request) => {
        if (!new URL(request.url).searchParams.get("cursor")) return ok({ items: [live()], next_cursor: "more" });
        return up ? page(OTHER) : problem(500, "kernel.internal", "Broken.");
      },
    });
    await person.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByText("The next beats couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Beats" })).toHaveTextContent("Night Drive");
    up = true;
    await person.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 2, name: "Low Tide" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("reads the next page after the first", async () => {
    const person = userEvent.setup();
    open("/beats", { [`GET ${WORKS}`]: (request) => (new URL(request.url).searchParams.get("cursor") ? page(OTHER) : ok({ items: [live()], next_cursor: "more" })) });
    await person.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("heading", { level: 2, name: "Low Tide" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("offers to try again when the beats can't be read", async () => {
    let up = false;
    const person = userEvent.setup();
    open("/beats", { [`GET ${WORKS}`]: () => (up ? page(live()) : problem(500, "kernel.internal", "Broken.")) });
    expect(await screen.findByText("The beats couldn't be loaded.")).toBeInTheDocument();
    up = true;
    await person.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("list", { name: "Beats" })).toHaveTextContent("Night Drive");
  });

  it("says why no license can be bought", async () => {
    const shut = [offer({ available: false }), offer({ ...EXCLUSIVE, available: false })];
    open("/beats", { [`GET ${WORKS}`]: page(live({ held: true, tiers: shut })) });
    const panel = await screen.findByRole("complementary", { name: "Licenses for Night Drive" });
    expect(within(panel).getByText(/Someone is paying for this beat's exclusive license right now/)).toBeInTheDocument();
    expect(within(panel).queryByRole("link", { name: "Continue" })).toBeNull();
    for (const each of within(panel).getAllByRole("radio")) expect(each).toBeDisabled();
  });
});

// --- a beat's page and buying it -----------------------------------------------------------------

const AGREED = { text: "## Parties\nBetween Vibrant Mindz and Grace Hopper.", hash: HASH, price: 4999, currency: "usd" };

async function fill(person: ReturnType<typeof userEvent.setup>) {
  await person.type(await screen.findByLabelText("Your legal name"), "Grace Hopper");
  await person.type(screen.getByLabelText("Artist name"), "DJ Compiler");
  const buy = screen.getByRole("form", { name: "Who the license is for" });
  const email = within(buy).getByLabelText("Email");
  if (!(email as HTMLInputElement).value) await person.type(email, "grace@example.test");
}

async function readIt(person: ReturnType<typeof userEvent.setup>) {
  await person.click(screen.getByRole("button", { name: "Read the agreement" }));
  return screen.findByRole("dialog", { name: "Your agreement" });
}

describe("a beat's page", () => {
  it("shows the beat, its makers and its licenses, the one they came for picked", async () => {
    open("/beats/night-drive?license=exclusive");
    expect(await screen.findByRole("heading", { level: 1, name: "Night Drive" })).toBeInTheDocument();
    expect(screen.getByText("Produced by Ada Keys and Bo Drums")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Exclusive/ })).toBeChecked();
    expect(screen.getByText(/Sold once, to one artist/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All beats" })).toHaveAttribute("href", "/beats");
  });

  it("isn't there for a beat that isn't for sale", async () => {
    open("/beats/nothing", { [`GET ${WORKS}/nothing`]: problem(404, "licensing.work_not_found", "There's no such beat.") });
    expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
  });

  it("sells a license: who it's for, its agreement read and accepted, then Stripe's page", async () => {
    const person = userEvent.setup();
    const { sent } = open("/beats/night-drive", { [`POST ${ONE}/agreement`]: ok(AGREED), [`POST ${ONE}/checkout`]: ok({ url: "https://checkout.stripe.test/c/1" }, 201) });
    await fill(person);
    const dialog = await readIt(person);
    expect(await json(calls(sent, "POST", `${ONE}/agreement`)[0])).toEqual({ tier: "basic", legal_name: "Grace Hopper", artist_name: "DJ Compiler" });
    expect(within(dialog).getByRole("heading", { level: 3, name: "Parties" })).toBeInTheDocument();
    expect(within(dialog).getByText("Between Vibrant Mindz and Grace Hopper.")).toBeInTheDocument();

    // Nothing is paid for before it's accepted.
    const box = within(dialog).getByRole("checkbox", { name: "I’ve read this agreement and I accept it" });
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Accept the agreement first.");
    expect(box).toHaveFocus();
    expect(calls(sent, "POST", `${ONE}/checkout`)).toHaveLength(0);

    await person.click(box);
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    await waitFor(() => {
      expect(went).toEqual(["https://checkout.stripe.test/c/1"]);
    });
    expect(await json(calls(sent, "POST", `${ONE}/checkout`)[0])).toEqual({
      tier: "basic",
      legal_name: "Grace Hopper",
      artist_name: "DJ Compiler",
      email: "grace@example.test",
      hash: HASH,
      accepted: true,
    });
    // Until the browser has left, pressing again pays for nothing more.
    await person.click(within(dialog).getByRole("button", { name: "Taking you to Stripe…" }));
    expect(calls(sent, "POST", `${ONE}/checkout`)).toHaveLength(1);
    // Brought back by the browser as it was, the page can be used again.
    act(() => {
      window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
    });
    expect(within(dialog).getByRole("button", { name: "Pay $49.99" })).toBeInTheDocument();
  });

  it("has each name and the address before it draws an agreement", async () => {
    const person = userEvent.setup();
    const { sent } = open("/beats/night-drive");
    await person.click(await screen.findByRole("button", { name: "Read the agreement" }));
    const legal = screen.getByLabelText("Your legal name");
    expect(legal).toHaveFocus();
    expect(legal).toHaveAccessibleDescription(/Enter your legal name/);
    expect(screen.getByLabelText("Artist name")).toHaveAccessibleDescription(/Your own name is fine/);
    expect(calls(sent, "POST", `${ONE}/agreement`)).toHaveLength(0);
  });

  it("knows a signed-in buyer's address, theirs to change", async () => {
    const person = userEvent.setup();
    const buyer = testUser({ email: "ada@example.test" });
    open("/beats/night-drive", {}, buyer);
    const form = await screen.findByRole("form", { name: "Who the license is for" });
    const email = within(form).getByLabelText("Email");
    expect(email).toHaveValue("ada@example.test");
    await person.clear(email);
    expect(email).toHaveValue("");
  });

  it("reads the new agreement when it changed since, to be accepted again", async () => {
    const person = userEvent.setup();
    let version = 0;
    const { sent } = open("/beats/night-drive", {
      [`POST ${ONE}/agreement`]: () => {
        version += 1;
        return ok({ ...AGREED, text: `Words, version ${String(version)}.`, hash: String(version).repeat(64) });
      },
      [`POST ${ONE}/checkout`]: async (request) =>
        ((await json(request.clone())).hash as string).startsWith("1") ? problem(409, "licensing.terms_changed", "Read it again.") : ok({ url: "https://checkout.stripe.test/c/2" }, 201),
    });
    await fill(person);
    const dialog = await readIt(person);
    await person.click(within(dialog).getByRole("checkbox"));
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    expect(await within(dialog).findByText("Words, version 2.")).toBeInTheDocument();
    expect(within(dialog).getByRole("alert")).toHaveTextContent("The agreement changed since you read it. This is the new one.");
    expect(within(dialog).getByRole("checkbox")).not.toBeChecked();
    await person.click(within(dialog).getByRole("checkbox"));
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    await waitFor(() => {
      expect(went).toEqual(["https://checkout.stripe.test/c/2"]);
    });
    expect((await json(calls(sent, "POST", `${ONE}/checkout`)[1])).hash).toBe("2".repeat(64));
  });

  it("asks for the price in the agreement, whatever the page read before it", async () => {
    const person = userEvent.setup();
    // The page still says $49.99: the price changed as the agreement was drawn (CodeRabbit on #350).
    open("/beats/night-drive", { [`POST ${ONE}/agreement`]: ok({ ...AGREED, price: 9999 }) });
    await fill(person);
    const dialog = await readIt(person);
    expect(within(dialog).getByText("Night Drive, Basic, $99.99. You get it as a PDF too.")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Pay $99.99" })).toBeInTheDocument();
  });

  it("stays shut once it's closed, whatever Stripe's page answers after", async () => {
    const person = userEvent.setup();
    const late = held(problem(409, "licensing.terms_changed", "Read it again."));
    const { sent } = open("/beats/night-drive", { [`POST ${ONE}/agreement`]: ok(AGREED), [`POST ${ONE}/checkout`]: late.when });
    await fill(person);
    const dialog = await readIt(person);
    await person.click(within(dialog).getByRole("checkbox"));
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    // It says it's on its way before the answer.
    expect(await within(dialog).findByRole("button", { name: "Taking you to Stripe…" })).toBeInTheDocument();
    await person.click(within(dialog).getByRole("button", { name: "Close" }));
    const before = calls(sent, "GET", ONE).length;
    late.go();
    // The refusal is in: the beat behind it was read again.
    await waitFor(() => {
      expect(calls(sent, "GET", ONE).length).toBeGreaterThan(before);
    });
    expect(calls(sent, "POST", `${ONE}/agreement`)).toHaveLength(1);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("puts a name the agreement can't print at its field", async () => {
    const person = userEvent.setup();
    open("/beats/night-drive", {
      [`POST ${ONE}/agreement`]: problem(422, "kernel.validation_failed", "Check the fields.", { errors: { "body.artist_name": ["The agreement can't print 夢."] } }),
    });
    await fill(person);
    await person.click(screen.getByRole("button", { name: "Read the agreement" }));
    const artist = screen.getByLabelText("Artist name");
    await waitFor(() => {
      expect(artist).toHaveAccessibleDescription(/The agreement can't print 夢/);
    });
    expect(artist).toHaveFocus();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("puts an address the checkout refuses at its field, the agreement shut", async () => {
    const person = userEvent.setup();
    open("/beats/night-drive", {
      [`POST ${ONE}/agreement`]: ok(AGREED),
      [`POST ${ONE}/checkout`]: problem(422, "kernel.validation_failed", "Check the fields.", { errors: { "body.email": ["That isn't an email address."] } }),
    });
    await fill(person);
    const dialog = await readIt(person);
    await person.click(within(dialog).getByRole("checkbox"));
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    const form = await screen.findByRole("form", { name: "Who the license is for" });
    await waitFor(() => {
      expect(within(form).getByLabelText("Email")).toHaveFocus();
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(within(form).getByLabelText("Email")).toHaveAccessibleDescription(/isn't an email address/);
  });

  it.each([
    ["licensing.busy", 503, /Someone else is checking out this beat/],
    ["payments.closed", 503, /The store isn't open yet/],
    ["payments.stripe_failed", 502, /Nothing was charged/],
    ["kernel.rate_limited", 429, /That's a lot of tries/],
  ])("says why it didn't go to Stripe (%s), the agreement still open", async (what, status, words) => {
    const person = userEvent.setup();
    open("/beats/night-drive", { [`POST ${ONE}/agreement`]: ok(AGREED), [`POST ${ONE}/checkout`]: problem(status, what, "No.") });
    await fill(person);
    const dialog = await readIt(person);
    await person.click(within(dialog).getByRole("checkbox"));
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(words);
    expect(went).toEqual([]);
  });

  it("shuts the agreement of a license that can't be bought any more, and says so", async () => {
    const person = userEvent.setup();
    let sold = false;
    open("/beats/night-drive", {
      [`GET ${ONE}`]: () => ok(live(sold ? { held: true, tiers: [offer({ available: false }), offer({ ...EXCLUSIVE, available: false })] } : {})),
      [`POST ${ONE}/agreement`]: ok(AGREED),
      [`POST ${ONE}/checkout`]: () => {
        sold = true;
        return problem(409, "licensing.unavailable", "No.");
      },
    });
    await fill(person);
    const dialog = await readIt(person);
    await person.click(within(dialog).getByRole("checkbox"));
    await person.click(within(dialog).getByRole("button", { name: "Pay $49.99" }));
    expect(await screen.findByText(/Someone is paying for this beat's exclusive license right now/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("alert")).toHaveTextContent("That license can't be bought right now.");
  });

  it("says a beat sold for good while it's read isn't for sale any more", async () => {
    const person = userEvent.setup();
    let sold = false;
    open("/beats/night-drive", {
      [`GET ${ONE}`]: () => (sold ? problem(404, "licensing.work_not_found", "There's no such beat.") : ok(live())),
      [`POST ${ONE}/agreement`]: () => problem(404, "licensing.work_not_found", "There's no such beat."),
    });
    await fill(person);
    sold = true;
    await person.click(screen.getByRole("button", { name: "Read the agreement" }));
    expect(await screen.findByText("This beat isn’t for sale any more.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Night Drive" })).toBeInTheDocument();
  });

  it("closes the agreement with nothing sent, and gives the focus back", async () => {
    const person = userEvent.setup();
    const { sent } = open("/beats/night-drive", { [`POST ${ONE}/agreement`]: ok(AGREED) });
    await fill(person);
    const dialog = await readIt(person);
    await person.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("button", { name: "Read the agreement" })).toHaveFocus();
    expect(calls(sent, "POST", `${ONE}/checkout`)).toHaveLength(0);
  });

  it("lets staff try a sale while the store is shut, and says a live key charges", async () => {
    const shut = live({ tiers: [offer({ available: false, testable: true }), offer({ ...EXCLUSIVE, price: null, available: false })] });
    open("/beats/night-drive", { [`GET ${ONE}`]: ok(shut) }, owner);
    expect(await screen.findByText(/only you can buy this, to try a sale/)).toHaveTextContent("your card is really charged");
    expect(screen.getByRole("radio", { name: /Basic/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /Exclusive/ })).toBeDisabled();
    expect(screen.getByText("Not offered")).toBeInTheDocument();
  });

  it("sells nothing to a visitor while the store is shut", async () => {
    open("/beats/night-drive", { [`GET ${ONE}`]: ok(live({ tiers: [offer({ available: false, testable: true })] })) });
    expect(await screen.findByText("This beat's licenses aren't on sale right now.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Read the agreement" })).toBeNull();
  });

  it("ends the checkout they came back from, once, and doesn't say more than it knows", async () => {
    const end = held({ status: 204 });
    const { sent, router } = open("/beats/night-drive?back=a-back-key-of-the-right-length", { "POST /api/licensing/checkout/end": end.when });
    expect(await screen.findByRole("heading", { level: 1, name: "Night Drive" })).toBeInTheDocument();
    expect(screen.queryByText(/came back/)).toBeNull();
    end.go();
    // Paid in another tab, or Stripe out of reach: the site answers the same 204.
    expect(await screen.findByText("You came back from Stripe’s page. If you didn’t pay there, nothing was charged.")).toBeInTheDocument();
    expect(router.state.location.search).toBe("");
    const ended = calls(sent, "POST", "/api/licensing/checkout/end");
    expect(ended).toHaveLength(1);
    expect(await json(ended[0])).toEqual({ key: "a-back-key-of-the-right-length" });
    // The beat is read again: what it held is free.
    expect(calls(sent, "GET", ONE).length).toBeGreaterThan(1);
  });
});

// --- "Request a license" -----------------------------------------------------------------------

describe("the request form", () => {
  const form = () => screen.findByRole("form", { name: "Request a license" });

  it("asks for a license, and thanks them", async () => {
    const person = userEvent.setup();
    const { sent } = open("/beats/night-drive", { "POST /api/licensing/requests": ok({ received: true }, 202) });
    const ask = within(await form());
    await person.type(ask.getByLabelText("Name"), "Grace Film");
    await person.type(ask.getByLabelText("Email"), "grace@example.test");
    await person.selectOptions(ask.getByLabelText("What it's for"), "A film");
    await person.type(ask.getByLabelText("Project (optional)"), "Low Tide");
    await person.click(ask.getByRole("button", { name: "Send request" }));
    const thanks = (await screen.findByRole("heading", { level: 3, name: "Request sent" })).parentElement;
    expect(thanks).toHaveFocus();
    const body = await json(calls(sent, "POST", "/api/licensing/requests")[0]);
    expect(body).toMatchObject({ work: "night-drive", name: "Grace Film", email: "grace@example.test", use: "film", project: "Low Tide", company: "", budget: "", message: "" });
    expect(body.bot).toMatchObject({ website: "" });
    await person.click(screen.getByRole("button", { name: "Send another" }));
    // Who they are stays; what they asked for doesn't.
    expect(within(await form()).getByLabelText("Name")).toHaveValue("Grace Film");
    expect(within(await form()).getByLabelText("What it's for")).toHaveValue("");
  });

  it("says what's missing at each field, and sends nothing", async () => {
    const person = userEvent.setup();
    const { sent } = open("/beats/night-drive");
    const ask = within(await form());
    await person.click(ask.getByRole("button", { name: "Send request" }));
    expect(ask.getByLabelText("Name")).toHaveFocus();
    expect(ask.getByLabelText("What it's for")).toHaveAccessibleDescription("Choose what it's for.");
    expect(calls(sent, "POST", "/api/licensing/requests")).toHaveLength(0);
  });

  it("says when it didn't send, their words kept", async () => {
    open("/beats/night-drive", { "POST /api/licensing/requests": problem(429, "kernel.rate_limited", "Slow down.") });
    const ask = within(await form());
    fireEvent.change(ask.getByLabelText("Name"), { target: { value: "Grace" } });
    fireEvent.change(ask.getByLabelText("Email"), { target: { value: "grace@example.test" } });
    fireEvent.change(ask.getByLabelText("What it's for"), { target: { value: "game" } });
    fireEvent.click(ask.getByRole("button", { name: "Send request" }));
    expect(await ask.findByRole("alert")).toHaveTextContent("Too many requests in a short time.");
    expect(ask.getByLabelText("Name")).toHaveValue("Grace");
  });

  it("sends once however often it's pressed, and keeps the focus when it didn't send", async () => {
    const person = userEvent.setup();
    const wait = held(problem(500, "kernel.internal", "Broken."));
    const { sent } = open("/beats/night-drive", { "POST /api/licensing/requests": wait.when });
    const ask = within(await form());
    fireEvent.change(ask.getByLabelText("Name"), { target: { value: "Grace" } });
    fireEvent.change(ask.getByLabelText("Email"), { target: { value: "grace@example.test" } });
    fireEvent.change(ask.getByLabelText("What it's for"), { target: { value: "game" } });
    await person.click(ask.getByRole("button", { name: "Send request" }));
    await person.click(await ask.findByRole("button", { name: "Sending…" }));
    wait.go();
    expect(await ask.findByRole("alert")).toHaveTextContent("Your request didn't send.");
    expect(ask.getByRole("button", { name: "Send request" })).toHaveFocus();
    expect(calls(sent, "POST", "/api/licensing/requests")).toHaveLength(1);
  });
});

// --- a license's check ---------------------------------------------------------------------------

describe("the license check", () => {
  const check = (overrides: Partial<LicenseCheck> = {}): LicenseCheck => ({
    license_id: NUMBER,
    beat: "Night Drive",
    tier: "Basic",
    artist_name: "DJ Compiler",
    issued_at: "2026-12-28T12:00:00+00:00",
    status: "active",
    held: false,
    ...overrides,
  });

  it.each([
    ["active", "Valid", "This license is real, and it stands."],
    ["revoked", "Not valid", "This license was refunded or ended. It no longer gives any rights."],
    ["test", "Test", "This license was made to try the store with a test card. It gives no rights."],
  ] as const)("says how a license stands (%s)", async (status, pill, words) => {
    open(`/license/${NUMBER}`, { [`GET /api/licensing/licenses/${NUMBER}`]: ok(check({ status })) });
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.getByText(pill)).toBeInTheDocument();
    expect(screen.getByText("DJ Compiler")).toBeInTheDocument();
    expect(screen.getByText("December 28, 2026")).toBeInTheDocument();
  });

  // Decision 0153. Anyone may read this page, so it says no more of the buyer than that.
  it("says a license is on hold, and not why", async () => {
    open(`/license/${NUMBER}`, { [`GET /api/licensing/licenses/${NUMBER}`]: ok(check({ held: true })) });
    expect(await screen.findByText("This license is on hold, so it gives no rights right now. Ask whoever holds it.")).toBeInTheDocument();
    expect(screen.getByText("On hold")).toBeInTheDocument();
    expect(screen.queryByText(/bank/)).not.toBeInTheDocument();
  });

  it("reads a number typed in small letters, and says when a name was removed", async () => {
    open(`/license/${NUMBER.toLowerCase()}`, { [`GET /api/licensing/licenses/${NUMBER}`]: ok(check({ artist_name: null })) });
    expect(await screen.findByText("Name removed")).toBeInTheDocument();
  });

  it("says when there's no such license", async () => {
    open("/license/LIC-NOPE", { "GET /api/licensing/licenses/LIC-NOPE": problem(404, "licensing.license_not_found", "No.") });
    expect(await screen.findByText(/There’s no license with that number/)).toBeInTheDocument();
  });
});

// --- a buyer's licenses ----------------------------------------------------------------------------

describe("a buyer's licenses", () => {
  const mine = (overrides: Partial<MyLicense> = {}): MyLicense => ({
    id: L,
    license_id: NUMBER,
    beat: "Night Drive",
    tier: "Basic",
    exclusive: false,
    issued_at: "2026-12-28T12:00:00+00:00",
    status: "active",
    held: false,
    lost: false,
    files: ["wav", "agreement"],
    ...overrides,
  });
  const KEY = "a-mailed-key-that-opens-one";

  it("are in the account, each file behind a fresh link", async () => {
    const person = userEvent.setup();
    open(
      "/account",
      {
        "GET /api/licensing/mine": ok({ items: [mine(), mine({ id: "x", license_id: "LIC-REVO", tier: "Premium", status: "revoked" })], next_cursor: null }),
        [`POST /api/licensing/licenses/${L}/files/wav/link`]: ok({ url: "https://files.example.test/signed", expires_at: "2026-12-28T12:05:00+00:00" }),
      },
      testUser(),
    );
    // The account's page and its parts load on demand, slowly the first time on a busy machine.
    const list = await screen.findByRole("list", { name: "Your licenses" }, { timeout: 10_000 });
    expect(within(list).getByRole("link", { name: NUMBER })).toHaveAttribute("href", `/license/${NUMBER}`);
    expect(within(list).getByText("Refunded or ended")).toBeInTheDocument();
    // The one that ended has nothing to download.
    expect(within(list).getAllByRole("button").map((each) => each.textContent)).toEqual(["Download WAV for Night Drive, Basic", "Download agreement for Night Drive, Basic"]);
    await person.click(within(list).getByRole("button", { name: /Download WAV/ }));
    await waitFor(() => {
      expect(went).toEqual(["https://files.example.test/signed"]);
    });
  });

  it("say one is on hold while its buyer's bank has the payment, with nothing to download", async () => {
    open("/account", { "GET /api/licensing/mine": ok({ items: [mine({ held: true, files: [] })], next_cursor: null }) }, testUser());
    const list = await screen.findByRole("list", { name: "Your licenses" }, { timeout: 10_000 });
    expect(within(list).getByText(ON_HOLD)).toBeInTheDocument();
    expect(within(list).queryByText("Refunded or ended")).not.toBeInTheDocument();
    expect(within(list).queryByRole("button")).not.toBeInTheDocument();
  });

  // Decision 0164: the bank has decided, so "is looking into" would be false.
  it("say one is closed once the bank gave its buyer the money back", async () => {
    open("/account", { "GET /api/licensing/mine": ok({ items: [mine({ held: true, lost: true, files: [] })], next_cursor: null }) }, testUser());
    const list = await screen.findByRole("list", { name: "Your licenses" }, { timeout: 10_000 });
    expect(within(list).getByText(LOST)).toBeInTheDocument();
    expect(within(list).queryByText(ON_HOLD)).not.toBeInTheDocument();
    expect(within(list).queryByRole("button")).not.toBeInTheDocument();
  });

  it("say so when the bank decided after the page was read", async () => {
    const person = userEvent.setup();
    const refused = problem(409, "licensing.held", "Closed.");
    open(
      "/account",
      {
        "GET /api/licensing/mine": ok({ items: [mine()], next_cursor: null }),
        [`POST /api/licensing/licenses/${L}/files/wav/link`]: { ...refused, body: { ...(refused.body as object), lost: true } },
      },
      testUser(),
    );
    const list = await screen.findByRole("list", { name: "Your licenses" }, { timeout: 10_000 });
    await person.click(within(list).getByRole("button", { name: /Download WAV/ }));
    expect(await screen.findByText(LOST)).toBeInTheDocument();
    expect(went).toEqual([]);
  });

  it("say so when the bank asked after the page was read", async () => {
    const person = userEvent.setup();
    open(
      "/account",
      {
        "GET /api/licensing/mine": ok({ items: [mine()], next_cursor: null }),
        [`POST /api/licensing/licenses/${L}/files/wav/link`]: problem(409, "licensing.held", "On hold."),
      },
      testUser(),
    );
    const list = await screen.findByRole("list", { name: "Your licenses" }, { timeout: 10_000 });
    await person.click(within(list).getByRole("button", { name: /Download WAV/ }));
    expect(await screen.findByText(ON_HOLD)).toBeInTheDocument();
    expect(went).toEqual([]);
  });

  it("say they're on their way while they're read", async () => {
    const slow = held(ok({ items: [mine()], next_cursor: null }));
    open("/account", { "GET /api/licensing/mine": slow.when }, testUser());
    expect(await screen.findByText("Loading your licenses…")).toBeInTheDocument();
    slow.go();
    expect(await screen.findByRole("list", { name: "Your licenses" })).toBeInTheDocument();
    expect(screen.queryByText("Loading your licenses…")).toBeNull();
  });

  it("say a file is on its way, and ask for it once", async () => {
    const person = userEvent.setup();
    const slow = held(ok({ url: "https://files.example.test/signed", expires_at: "2026-12-28T12:05:00+00:00" }));
    const { sent } = open(`/beats/files/${KEY}`, { [`GET /api/licensing/keys/${KEY}`]: ok(mine()), [`POST /api/licensing/keys/${KEY}/files/wav/link`]: slow.when });
    await person.click(await screen.findByRole("button", { name: /Download WAV/ }));
    const button = await screen.findByRole("button", { name: /Preparing WAV…/ });
    expect(button).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent("Preparing your WAV…");
    await person.click(button);
    slow.go();
    await waitFor(() => {
      expect(went).toEqual(["https://files.example.test/signed"]);
    });
    expect(await screen.findByRole("button", { name: /Download WAV/ })).toHaveFocus();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    expect(calls(sent, "POST", `/api/licensing/keys/${KEY}/files/wav/link`)).toHaveLength(1);
  });

  it("say when more of them can't be read, the first still there", async () => {
    const person = userEvent.setup();
    open("/account", { "GET /api/licensing/mine": (request) => (new URL(request.url).searchParams.get("cursor") ? problem(500, "kernel.internal", "Broken.") : ok({ items: [mine()], next_cursor: "more" })) }, testUser());
    await person.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByText("Your next licenses couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Your licenses" })).toHaveTextContent("Night Drive");
  });

  it("say so in the account while there are none", async () => {
    open("/account", { "GET /api/licensing/mine": ok({ items: [], next_cursor: null }) }, testUser());
    expect(await screen.findByText("No licenses yet")).toBeInTheDocument();
  });

  it("open by the mailed key", async () => {
    const person = userEvent.setup();
    open(`/beats/files/${KEY}`, {
      [`GET /api/licensing/keys/${KEY}`]: ok(mine()),
      [`POST /api/licensing/keys/${KEY}/files/agreement/link`]: ok({ url: "https://files.example.test/agreement", expires_at: "2026-12-28T12:05:00+00:00" }),
    });
    await person.click(await screen.findByRole("button", { name: /Download agreement/ }));
    await waitFor(() => {
      expect(went).toEqual(["https://files.example.test/agreement"]);
    });
  });

  it("are closed once refunded, by the key too", async () => {
    const person = userEvent.setup();
    let ended = false;
    open(`/beats/files/${KEY}`, {
      [`GET /api/licensing/keys/${KEY}`]: () => ok(mine(ended ? { status: "revoked" } : {})),
      [`POST /api/licensing/keys/${KEY}/files/wav/link`]: () => {
        ended = true;
        return problem(410, "licensing.revoked", "Closed.");
      },
    });
    await person.click(await screen.findByRole("button", { name: /Download WAV/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This license was refunded or ended, so its files are closed.");
  });

  it("aren't opened by a key nobody mailed", async () => {
    open("/beats/files/not-a-key", { "GET /api/licensing/keys/not-a-key": problem(422, "kernel.validation_failed", "No.") });
    expect(await screen.findByText(/This link doesn’t open a license/)).toBeInTheDocument();
  });

  it("are on their way on the thank-you page", async () => {
    open("/beats/thanks", {}, testUser());
    expect(await screen.findByRole("heading", { level: 1, name: "Thank you" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "your account" })).toHaveAttribute("href", "/account");
  });
});
