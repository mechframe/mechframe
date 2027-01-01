/**
 * The picker's uploads and kinds on items (featured 0.2.1, the video contract's
 * §2 G, decisions 0081 and 0084): who is offered one; a file going up, then in the
 * list with its row read on until it's ready; one at a time; Cancel; a refusal's
 * words; an upload that lands after the picker closes, or while the list saves;
 * leaving while one goes; and an item's kind. The offer is a fake module's, its
 * uploader held by the test.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiProblem, defineModule, type RefReadiness, type RefUploader } from "@/kernel";
import { renderApp, testUser } from "@/kernel/testing";

import { bodyOf, changesOf, rowOf, wide, type AdminPlacement, type AdminRef, type AdminSlot, type FullSlot } from "../../web/api";
import featured from "../../web/module.web";

const TRACK = "probe.track";
const VIDEO = "makers.video";
const OLD = "11111111-1111-4111-8111-111111111111";
const NEW = "51111111-1111-4111-8111-111111111111";
const NEXT = "61111111-1111-4111-8111-111111111111";

function ref(id: string, title: string, live = true, kind: string | null = null): AdminRef {
  return { type: TRACK, id, title, line: "Unified Vibration, Vibrant Mindz", image: null, path: live ? `/music/uv/${id}` : null, live, kind };
}

function placement(id: string, title: string, kind: string | null = null): AdminPlacement {
  return { id: `p-${id}`, item: { type: TRACK, id }, ref: ref(id, title, true, kind), removed: false, link: null, starts_at: null, ends_at: null, state: "live" };
}

const SPOTLIGHT: FullSlot = {
  key: "spotlight",
  label: "Spotlight",
  accepts: [TRACK],
  kinds: [],
  on_dashboard: true,
  shows_on: null,
  version: 4,
  counts: { live: 1, scheduled: 0 },
  now: { title: "Catalyst", starts_at: null, ends_at: null },
  items: [placement(OLD, "Catalyst")],
};

const summary = (full: FullSlot): AdminSlot => ({
  key: full.key,
  label: full.label,
  accepts: full.accepts,
  kinds: full.kinds,
  on_dashboard: full.on_dashboard,
  shows_on: full.shows_on,
  version: full.version,
  counts: full.counts,
  now: full.now,
});

// --- a fake module's offer, its uploader in the test's hands ---------------------------------

type Run = {
  file: File;
  sent: (bytes: number) => void;
  signal: AbortSignal;
  waiting: ((waiting: boolean) => void) | undefined;
  resolve: (made: { id: string; title: string }) => void;
  reject: (error: unknown) => void;
};

let runs: Run[] = [];
let readiness: Map<string, RefReadiness | null> = new Map();
let asked: string[] = [];

const uploader: RefUploader = {
  upload: (file, sent, signal, waiting) =>
    new Promise((resolve, reject) => {
      runs.push({ file, sent, signal, waiting, resolve, reject });
      signal.addEventListener("abort", () => {
        reject(new DOMException("The upload was cancelled.", "AbortError"));
      });
    }),
  readiness: (id) => {
    asked.push(id);
    return Promise.resolve(readiness.has(id) ? (readiness.get(id) ?? null) : null);
  },
};

const probe = defineModule({
  id: "probe",
  routes: { public: [], member: [], admin: [] },
  slots: {
    "refs.upload": [
      {
        type: TRACK,
        label: "Upload a track",
        hint: "WAV or MP3, up to 60 MB each. Each one goes into Music as a single.",
        into: "Music",
        accept: "audio/wav,audio/mpeg",
        multiple: true,
        permission: "probe.upload",
        lazy: () => Promise.resolve({ default: uploader }),
      },
    ],
  },
});

// --- the site's answers ----------------------------------------------------------------------

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

/** What the picker's list holds, newest first: a made thing joins it. */
let things: AdminRef[] = [];

function routed(answers: Answers = {}, full: FullSlot = SPOTLIGHT) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const all: Answers = {
        "GET /api/featured/admin/slots": { status: 200, body: { items: [summary(full)], types: [{ type: TRACK, label: "Tracks" }], site_names: false } },
        "GET /api/featured/admin/slots/spotlight": { status: 200, body: full },
        "GET /api/featured/admin/slots/spotlight/pick": () => ({ status: 200, body: { items: things, next_cursor: null } }),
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

beforeEach(() => {
  runs = [];
  readiness = new Map();
  asked = [];
  things = [ref(OLD, "Catalyst")];
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const uploads = testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["featured.placement.manage", "probe.upload"] });

async function players(session = uploads) {
  const drawn = renderApp({ path: "/admin/featured", modules: [featured, probe], session, strict: true });
  const list = await screen.findByRole("list", { name: "The Spotlight, in order" });
  return { ...drawn, list };
}

async function openPicker() {
  await userEvent.click(screen.getByRole("button", { name: "Add track" }));
  const picker = await screen.findByRole("dialog", { name: "Add track" });
  await within(picker).findByRole("button", { name: "Added: Catalyst" });
  return picker;
}

function wav(name: string, bytes = 2048): File {
  return new File([new Uint8Array(bytes)], name, { type: "audio/wav" });
}

async function choose(picker: HTMLElement, ...files: File[]) {
  await userEvent.upload(within(picker).getByLabelText("Upload a track: choose files"), files);
}

const rowOfText = (within_: HTMLElement, text: string) => within(within_).getByText(text).closest("li") as HTMLElement;
const titles = (list: HTMLElement) => within(list).getAllByRole("listitem").map((row) => row.querySelector(".mf-featured-title")?.textContent);

/** The run for the `n`th file, once the uploader has it. */
async function run(n: number): Promise<Run> {
  await waitFor(() => {
    expect(runs.length).toBeGreaterThan(n);
  });
  return runs[n] as Run;
}

// --- the offer -------------------------------------------------------------------------------

describe("who is offered an upload", () => {
  it("shows the entry's button and hint at the picker's top", async () => {
    routed();
    await players();
    const picker = await openPicker();
    expect(within(picker).getByRole("button", { name: "Upload a track" })).toBeEnabled();
    expect(within(picker).getByText("WAV or MP3, up to 60 MB each. Each one goes into Music as a single.")).toBeInTheDocument();
    expect(within(picker).getByLabelText("Upload a track: choose files")).toHaveAttribute("accept", "audio/wav,audio/mpeg");
  });

  it("offers the upload of the kind its button named, and no other, whatever the player takes", async () => {
    const offer = { hint: "One at a time.", into: "Media", accept: "*/*", multiple: false, permission: "probe.upload", lazy: () => Promise.resolve({ default: uploader }) };
    const makers = defineModule({
      id: "makers",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "refs.upload": [
          { ...offer, type: VIDEO, label: "Upload a video" },
          { ...offer, type: "makers.poster", label: "Upload a poster" },
        ],
      },
    });
    const both: FullSlot = { ...SPOTLIGHT, accepts: [TRACK, VIDEO] };
    routed(
      {
        "GET /api/featured/admin/slots": {
          status: 200,
          body: { items: [summary(both)], types: [{ type: TRACK, label: "Tracks" }, { type: VIDEO, label: "Videos" }, { type: "makers.poster", label: "Posters" }], site_names: false },
        },
      },
      both,
    );
    renderApp({ path: "/admin/featured", modules: [featured, probe, makers], session: uploads, strict: true });
    await screen.findByRole("list", { name: "The Spotlight, in order" });
    const offered = (picker: HTMLElement) =>
      within(picker)
        .getAllByRole("button", { name: /^Upload a/ })
        .map((each) => each.textContent);

    expect(offered(await openPicker())).toEqual(["Upload a track"]);
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: "Add video" }));
    expect(offered(await screen.findByRole("dialog", { name: "Add video" }))).toEqual(["Upload a video"]);
  });

  it("offers none to someone without the entry's permission", async () => {
    routed();
    await players(testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["featured.placement.manage"] }));
    const picker = await openPicker();
    expect(within(picker).queryByRole("button", { name: "Upload a track" })).toBeNull();
  });
});

// --- a file going up -------------------------------------------------------------------------

describe("a file from the picker", () => {
  it("goes up with its percent, joins the list, and reads on until it's ready", async () => {
    routed();
    const { list } = await players();
    const picker = await openPicker();
    await choose(picker, wav("take one.wav"), wav("take two.wav", 3 * 1024 * 1024));
    const first = await run(0);
    expect(first.file.name).toBe("take one.wav");
    expect(rowOfText(picker, "take one.wav")).toHaveTextContent("0% of 2 KB. It's added to the list and to Music when it's in.");
    expect(rowOfText(picker, "take two.wav")).toHaveTextContent("0% of 3 MB. It's added to the list and to Music when it's in.");
    first.sent(1024);
    await waitFor(() => {
      expect(within(picker).getByRole("progressbar", { name: "Uploading take one.wav" })).toHaveAttribute("aria-valuenow", "50");
    });
    expect(runs).toHaveLength(1); // One at a time.

    readiness.set(NEW, { percent: 64, words: "A new single in Music. Making the stream file 64%: it's on the site once that's done.", failed: false });
    things = [ref(NEW, "take one", false), ...things];
    first.resolve({ id: NEW, title: "take one" });
    expect(await within(picker).findByRole("button", { name: "Added: take one" })).toBeDisabled();
    expect(await within(picker).findByText(/Making the stream file 64%/)).toBeInTheDocument();
    expect(within(picker).getByRole("progressbar", { name: "Getting take one ready" })).toHaveAttribute("aria-valuenow", "64");
    // Listed once: its own row, not the picker's page too.
    expect(within(picker).getAllByText("take one")).toHaveLength(1);
    await run(1);
    expect(titles(list)).toEqual(["Catalyst", "take one"]);
    expect(within(list).getByText("Not on the site")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Changes not saved", hidden: true })).toHaveTextContent("1 change not saved: take one added");

    // Ready: asked again, its row in the list reads it live.
    things = [ref(NEW, "take one", true), ref(OLD, "Catalyst")];
    readiness.set(NEW, null);
    await waitFor(
      () => {
        expect(within(list).queryByText("Not on the site")).toBeNull();
      },
      { timeout: 5000 },
    );
    expect(asked.filter((each) => each === NEW).length).toBeGreaterThan(1);
    expect(rowOfText(picker, "take one")).toHaveTextContent("Unified Vibration, Vibrant Mindz");
  }, 10_000);

  it("stops a file on Cancel, and never starts one cancelled while waiting", async () => {
    routed();
    const { list } = await players();
    const picker = await openPicker();
    await choose(picker, wav("one.wav"), wav("two.wav"));
    const first = await run(0);
    await userEvent.click(within(picker).getByRole("button", { name: "Cancel the upload of two.wav" }));
    await userEvent.click(within(picker).getByRole("button", { name: "Cancel the upload of one.wav" }));
    expect(first.signal.aborted).toBe(true);
    expect(within(picker).queryByText("one.wav")).toBeNull();
    expect(within(picker).queryByText("two.wav")).toBeNull();
    await new Promise((done) => setTimeout(done, 20));
    expect(runs).toHaveLength(1);
    expect(titles(list)).toEqual(["Catalyst"]);
  });

  it("can't be cancelled once every byte is in", async () => {
    routed();
    await players();
    const picker = await openPicker();
    await choose(picker, wav("one.wav"));
    (await run(0)).sent(2048);
    await waitFor(() => {
      expect(within(picker).getByRole("button", { name: "Cancel the upload of one.wav" })).toBeDisabled();
    });
  });

  it("says the connection dropped while a file waits to be sent again, then its percent", async () => {
    routed();
    await players();
    const picker = await openPicker();
    await choose(picker, wav("one.wav"), wav("two.wav"));
    const first = await run(0);
    const row = rowOfText(picker, "one.wav");
    // There and empty from the start: a screen reader says what's put into it (WCAG's ARIA22).
    const status = within(row).getByRole("status");
    expect(status).toBeEmptyDOMElement();
    first.sent(512);
    first.waiting?.(true);

    await waitFor(() => {
      expect(status).toHaveTextContent(/^Connection dropped\. Trying again\.$/);
    });
    expect(within(row).getByRole("status")).toBe(status);
    // The words it had keep their place under these, so the row keeps its height, and no one hears them.
    expect(within(row).getByText(/^25% of 2 KB\. /)).toHaveAttribute("aria-hidden", "true");
    // The bar stays where it was, and the file can still be cancelled.
    expect(within(row).getByRole("progressbar", { name: "Uploading one.wav" })).toHaveAttribute("aria-valuenow", "25");
    expect(within(row).getByRole("button", { name: "Cancel the upload of one.wav" })).toBeEnabled();
    // The next file only waits its turn.
    expect(rowOfText(picker, "two.wav")).toHaveTextContent("0% of 2 KB. It's added to the list and to Music when it's in.");

    first.sent(1024);
    first.waiting?.(false);
    await waitFor(() => {
      expect(row).toHaveTextContent("50% of 2 KB. It's added to the list and to Music when it's in.");
    });
    expect(within(row).getByText(/^50% of 2 KB\. /)).not.toHaveAttribute("aria-hidden");
    expect(within(row).getByRole("status")).toBe(status);
    expect(status).toBeEmptyDOMElement();

    // Given up on: the words why take the place of the ones that said it was trying.
    first.waiting?.(true);
    await within(row).findByText("Connection dropped. Trying again.");
    first.reject(new ApiProblem({ type: "urn:mechframe:problem:probe.stopped", title: "Stopped", status: 503, detail: "The upload stopped before it finished.", code: "probe.stopped" }));
    expect(await within(row).findByRole("alert")).toHaveTextContent("The upload stopped before it finished.");
    expect(row).not.toHaveTextContent("Trying again");
  });

  it("says why a refused one was refused, and goes on to the next", async () => {
    routed();
    await players();
    const picker = await openPicker();
    await choose(picker, wav("long.wav"), wav("two.wav"));
    (await run(0)).reject(new ApiProblem({ type: "urn:mechframe:problem:probe.too_long", title: "Refused", status: 422, detail: "That's over an hour long.", code: "probe.too_long" }));
    expect(await within(picker).findByText("That's over an hour long.")).toBeInTheDocument();
    await run(1);
    await userEvent.click(within(picker).getByRole("button", { name: "Dismiss long.wav" }));
    expect(within(picker).queryByText("That's over an hour long.")).toBeNull();
  });

  it("keeps a failed thing's words on its row, and stops asking", async () => {
    routed();
    await players();
    const picker = await openPicker();
    await choose(picker, wav("one.wav"));
    readiness.set(NEW, { percent: null, words: "A new single in Music, kept as a draft. The stream file couldn't be made.", failed: true });
    things = [ref(NEW, "one", false), ...things];
    (await run(0)).resolve({ id: NEW, title: "one" });
    expect(await within(picker).findByText(/kept as a draft/)).toBeInTheDocument();
    const times = asked.length;
    await new Promise((done) => setTimeout(done, 2200));
    expect(asked.length).toBe(times);
  }, 10_000);

  it("joins the list after the picker closes, and asks before the page is left while it goes", async () => {
    routed();
    const { list, router } = await players();
    const picker = await openPicker();
    await choose(picker, wav("late.wav"));
    const first = await run(0);
    await userEvent.click(within(picker).getByRole("button", { name: "Done" }));
    void router.navigate("/admin");
    const asking = await screen.findByRole("dialog", { name: "A file is still going up" });
    expect(asking).toHaveTextContent("If you leave now, it stops.");
    await userEvent.click(within(asking).getByRole("button", { name: "Stay" }));
    expect(first.signal.aborted).toBe(false);
    expect(router.state.location.pathname).toBe("/admin/featured");
    things = [ref(NEW, "late"), ...things];
    first.resolve({ id: NEW, title: "late" });
    await waitFor(() => {
      expect(titles(list)).toEqual(["Catalyst", "late"]);
    });
    // In, and not saved yet: now it's the list's changes a leave would lose.
    void router.navigate("/admin");
    const unsaved = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    expect(unsaved).toHaveTextContent("These players have changes that aren't saved.");
  });

  // The file that lands is itself a change that isn't saved: a person pressing Stay then still presses Stay (VM Website's UP5).
  it("keeps the question's two buttons once the file is up", async () => {
    routed();
    const { router } = await players();
    const picker = await openPicker();
    await choose(picker, wav("late.wav"));
    const first = await run(0);
    await userEvent.click(within(picker).getByRole("button", { name: "Done" }));
    void router.navigate("/admin");
    const [stay, leave] = within(await screen.findByRole("dialog", { name: "A file is still going up" })).getAllByRole("button");
    things = [ref(NEW, "late"), ...things];
    first.resolve({ id: NEW, title: "late" });

    const over = await screen.findByRole("dialog", { name: "No file is going up" });
    await waitFor(() => {
      expect(over).toHaveTextContent("If you leave now, the changes you haven't saved are lost.");
    });
    expect(within(over).getByRole("button", { name: "Stay" })).toBe(stay);
    expect(within(over).getByRole("button", { name: "Leave anyway" })).toBe(leave);
    await userEvent.click(within(over).getByRole("button", { name: "Stay" }));
    expect(router.state.location.pathname).toBe("/admin/featured");
  });

  // Of two files, the first to land adds "and the changes…" while the second still goes: room for that from the start.
  it("holds the room of its longest words from the start (CodeRabbit on #300)", async () => {
    routed();
    const { router } = await players();
    const picker = await openPicker();
    await choose(picker, wav("late.wav"), wav("later.wav"));
    const first = await run(0);
    await userEvent.click(within(picker).getByRole("button", { name: "Done" }));
    void router.navigate("/admin");
    const asking = await screen.findByRole("dialog", { name: "A file is still going up" });
    const longest = "If you leave now, it stops, and the changes you haven't saved are lost.";
    expect(within(asking).getByText("If you leave now, it stops.").parentElement).toHaveAttribute("data-room", longest);
    things = [ref(NEW, "late"), ...things];
    first.resolve({ id: NEW, title: "late" });
    expect(await within(asking).findByText(longest)).toBeInTheDocument();
  });

  it("says nothing is lost when the file fails while it's asking", async () => {
    routed();
    const { router } = await players();
    const picker = await openPicker();
    await choose(picker, wav("late.wav"));
    const first = await run(0);
    await userEvent.click(within(picker).getByRole("button", { name: "Done" }));
    void router.navigate("/admin");
    await screen.findByRole("dialog", { name: "A file is still going up" });
    first.reject(new Error("The upload stopped before it finished."));
    const over = await screen.findByRole("dialog", { name: "No file is going up" });
    // No note says how it went over the question here, so its own words are read out as they change (CodeRabbit on #300).
    expect(within(over).getByText("Stay to see how it went.").closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
  });

  it("stops what's going up when the page is left", async () => {
    routed();
    const { router } = await players();
    const picker = await openPicker();
    await userEvent.click(within(picker).getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove Catalyst" }));
    await userEvent.click(screen.getByRole("button", { name: "Add track" }));
    const again = await screen.findByRole("dialog", { name: "Add track" });
    await choose(again, wav("late.wav"));
    const first = await run(0);
    await userEvent.click(within(again).getByRole("button", { name: "Done" }));
    void router.navigate("/admin");
    const asking = await screen.findByRole("dialog", { name: "A file is still going up" });
    expect(asking).toHaveTextContent("If you leave now, it stops, and the changes you haven't saved are lost.");
    await userEvent.click(within(asking).getByRole("button", { name: "Leave anyway" }));
    await waitFor(() => {
      expect(first.signal.aborted).toBe(true);
    });
  });

  it("keeps what lands while the list saves, to be saved next at the new version", async () => {
    let finish: (answer: Answer) => void = () => undefined;
    const saved: FullSlot = { ...SPOTLIGHT, version: 5, items: [placement(OLD, "Catalyst"), placement(NEXT, "Gather Around")] };
    const site = { slot: SPOTLIGHT };
    const sent = routed({
      "GET /api/featured/admin/slots/spotlight": () => ({ status: 200, body: site.slot }),
      "PUT /api/featured/admin/slots/spotlight/placements": () => new Promise<Answer>((resolve) => (finish = resolve)),
    });
    things = [ref(NEXT, "Gather Around"), ref(OLD, "Catalyst")];
    const { list } = await players();
    let picker = await openPicker();
    await userEvent.click(within(picker).getByRole("button", { name: "Add Gather Around" }));
    await choose(picker, wav("late.wav"));
    const first = await run(0);
    await userEvent.click(within(picker).getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: "Save and go live" }));
    await waitFor(() => {
      expect(sent.some((request) => request.method === "PUT")).toBe(true);
    });
    things = [ref(NEW, "late"), ...things];
    first.resolve({ id: NEW, title: "late" });
    await waitFor(() => {
      expect(titles(list)).toEqual(["Catalyst", "Gather Around", "late"]);
    });
    site.slot = saved;
    finish({ status: 200, body: saved });
    const bar = await screen.findByRole("region", { name: "Changes not saved" });
    await waitFor(() => {
      expect(bar).toHaveTextContent("1 change not saved: late added");
    });
    expect(titles(list)).toEqual(["Catalyst", "Gather Around", "late"]);
    await userEvent.click(within(bar).getByRole("button", { name: "Save and go live" }));
    await waitFor(() => {
      expect(sent.filter((request) => request.method === "PUT")).toHaveLength(2);
    });
    const body = (await sent.filter((request) => request.method === "PUT")[1]?.json()) as { version: number; items: { id?: string; ref?: { id: string } }[] };
    expect(body.version).toBe(5);
    expect(body.items.map((each) => [each.id, each.ref?.id])).toEqual([
      [`p-${OLD}`, OLD],
      [`p-${NEXT}`, NEXT],
      [undefined, NEW],
    ]);
    site.slot = { ...saved, version: 6, items: [...saved.items, placement(NEW, "late")] };
    finish({ status: 200, body: site.slot });
    picker = await openPicker();
    expect(within(picker).getByRole("button", { name: "Added: late" })).toBeDisabled();
  });
});

// --- ready while the list saves --------------------------------------------------------------

describe("a thing made ready while its list saves", () => {
  const stale = (version: number): FullSlot => ({
    ...SPOTLIGHT,
    version,
    items: [placement(OLD, "Catalyst"), { ...placement(NEW, "late"), ref: ref(NEW, "late", false), state: "hidden" }],
  });

  /** An upload made and not ready, then a save held on its way until it is. */
  async function saving(...files: string[]) {
    let finish: (answer: Answer) => void = () => undefined;
    const site = { slot: SPOTLIGHT };
    const sent = routed({
      "GET /api/featured/admin/slots/spotlight": () => ({ status: 200, body: site.slot }),
      "PUT /api/featured/admin/slots/spotlight/placements": () => new Promise<Answer>((resolve) => (finish = resolve)),
    });
    const { list } = await players();
    const picker = await openPicker();
    await choose(picker, ...files.map((name) => wav(name)));
    readiness.set(NEW, { percent: 10, words: "Making the stream file 10%", failed: false });
    things = [ref(NEW, "late", false), ref(OLD, "Catalyst")];
    (await run(0)).resolve({ id: NEW, title: "late" });
    await within(picker).findByRole("button", { name: "Added: late" });
    await userEvent.click(within(picker).getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: "Save and go live" }));
    await waitFor(() => {
      expect(sent.some((request) => request.method === "PUT")).toBe(true);
    });
    things = [ref(NEW, "late"), ref(OLD, "Catalyst")];
    readiness.set(NEW, null);
    await waitFor(
      () => {
        expect(within(list).queryByText("Not on the site")).toBeNull();
      },
      { timeout: 5000 },
    );
    return {
      list,
      site,
      answer: (answer: Answer) => {
        finish(answer);
      },
    };
  }

  it("shows live once the save answers with what it saw before", async () => {
    const { list, site, answer } = await saving("late.wav");
    // What a read answers from now on, and what the save, sent earlier, answers.
    site.slot = { ...stale(5), items: [placement(OLD, "Catalyst"), placement(NEW, "late")] };
    answer({ status: 200, body: stale(5) });
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: "Changes not saved" })).toBeNull();
    });
    await waitFor(() => {
      expect(within(list).queryByText("Not on the site")).toBeNull();
    });
    expect(titles(list)).toEqual(["Catalyst", "late"]);
  }, 10_000);

  it("stays live in a list another upload changed meanwhile", async () => {
    const { list, site, answer } = await saving("late.wav", "later.wav");
    things = [ref(NEXT, "later"), ref(NEW, "late"), ref(OLD, "Catalyst")];
    (await run(1)).resolve({ id: NEXT, title: "later" });
    await waitFor(() => {
      expect(titles(list)).toEqual(["Catalyst", "late", "later"]);
    });
    site.slot = { ...stale(5), items: [placement(OLD, "Catalyst"), placement(NEW, "late")] };
    answer({ status: 200, body: stale(5) });
    await waitFor(() => {
      expect(screen.getByRole("region", { name: "Changes not saved" })).toHaveTextContent("1 change not saved: later added");
    });
    expect(within(list).queryByText("Not on the site")).toBeNull();
  }, 10_000);
});

// --- an item's kind --------------------------------------------------------------------------

describe("an item's kind", () => {
  const kinds = [
    { key: "music-video", label: "Music video" },
    { key: "poetry", label: "Poetry" },
  ];
  const KINDED: FullSlot = { ...SPOTLIGHT, kinds, items: [placement(OLD, "Catalyst", "poetry")] };

  it("is chosen on the row and saved with the item", async () => {
    const sent = routed({ "PUT /api/featured/admin/slots/spotlight/placements": { status: 200, body: KINDED } }, KINDED);
    const { list } = await players();
    const select = within(list).getByRole("combobox", { name: "Kind of Catalyst" });
    expect(select).toHaveValue("poetry");
    await userEvent.selectOptions(select, "music-video");
    const bar = screen.getByRole("region", { name: "Changes not saved" });
    expect(bar).toHaveTextContent("1 change not saved: Catalyst's kind changed");
    await userEvent.click(within(bar).getByRole("button", { name: "Save and go live" }));
    await waitFor(() => {
      expect(sent.some((request) => request.method === "PUT")).toBe(true);
    });
    const body = (await sent.find((request) => request.method === "PUT")?.json()) as { items: { ref: unknown }[] };
    expect(body.items[0]?.ref).toEqual({ type: TRACK, id: OLD, kind: "music-video" });
  });

  it("isn't asked where the player has no kinds", async () => {
    routed();
    const { list } = await players();
    expect(within(list).queryByRole("combobox", { name: "Kind of Catalyst" })).toBeNull();
  });

  it("is left out of a save for an item that isn't there to show, so the site keeps it", () => {
    const off = rowOf({ ...placement(OLD, "Catalyst", "poetry"), ref: null });
    expect(bodyOf([off])[0]?.ref).toEqual({ type: TRACK, id: OLD });
    const shown = rowOf(placement(OLD, "Catalyst", null));
    expect(bodyOf([shown])[0]?.ref).toEqual({ type: TRACK, id: OLD, kind: null });
    expect(changesOf([shown], [{ ...shown, kind: "poetry" }])).toEqual(["Catalyst's kind changed"]);
  });
});

describe("featured's upload words", () => {
  it("knows a video's type", () => {
    expect([wide("media.video"), wide("discography.track"), wide("video.clip")]).toEqual([true, false, false]);
  });
});
