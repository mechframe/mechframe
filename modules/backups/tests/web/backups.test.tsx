/**
 * backups' admin page (`dev plans/contracts/backups.md` §2 and §7): the four states
 * and what each says, the copies in words, the two buttons and what they send, that
 * someone who may only look has neither, and that there's no way to download or
 * restore a copy. Every answer comes from a fetch that answers by method and path.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { MANAGE, READ, copyFiles, filesWords, keptWords, size, went, type Copy, type Status } from "../../web/api";
import backups from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer)>;

const STATUS = "GET /api/backups/admin/status";
const LIST = "GET /api/backups/admin/copies";
const NOW = "POST /api/backups/admin/copies";
const ID = "11111111-1111-4111-8111-111111111111";
const TEST = `POST /api/backups/admin/copies/${ID}/test`;
const HOUR = 3_600_000;

const ago = (hours: number): string => new Date(Date.now() - hours * HOUR).toISOString();

function copy(overrides: Partial<Copy> = {}): Copy {
  return {
    id: ID,
    started_at: ago(5),
    finished_at: ago(5),
    state: "done",
    reason: null,
    bytes: 95_392,
    tested_at: ago(4),
    test_state: "passed",
    test_reason: null,
    files_at: ago(4),
    files_reason: null,
    kept: ["daily", "weekly", "monthly"],
    ...overrides,
  };
}

function status(overrides: Partial<Status> = {}): Status {
  return {
    state: "working",
    since: null,
    why: null,
    last_copy: copy(),
    last_test: copy(),
    copying: false,
    testing: false,
    files: 302,
    files_bytes: 2_148_128_510,
    next_at: "2029-12-30T08:15:00+00:00",
    missing: [],
    problems: [],
    test_copy: false,
    same_address: false,
    ...overrides,
  };
}

const ok = (body: unknown): Answer => ({ status: 200, body });
const list = (...items: Copy[]): Answer => ok({ items, next_cursor: null });

function refused(code: string, detail: string): Answer {
  return { status: 409, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status: 409, detail, code } };
}

function routed(answers: Answers): string[] {
  const sent: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => {
      const asked = `${request.method} ${new URL(request.url).pathname}`;
      sent.push(asked);
      const found = answers[asked];
      if (!found) return Promise.reject(new TypeError("Failed to fetch"));
      const answer = typeof found === "function" ? found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return Promise.resolve(new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } }));
    }),
  );
  return sent;
}

function open(answers: Answers, permissions: string[] = [READ, MANAGE]) {
  const sent = routed({ [LIST]: list(copy()), ...answers });
  const drawn = renderApp({ path: "/admin/backups", modules: [backups], session: testUser({ roles: ["member", "admin"], second_factor: true, permissions }) });
  return { sent, drawn };
}

const card = async (name: string): Promise<HTMLElement> => screen.findByRole("region", { name });

beforeEach(() => {
  vi.stubEnv("TZ", "UTC");
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.useRealTimers();
});

describe("the state on top", () => {
  it("says it works, with the last copy, the last test and the files", async () => {
    open({ [STATUS]: ok(status()) });
    const top = await card("How it's going");
    expect(within(top).getByText("Working")).toBeInTheDocument();
    expect(within(top).getByText("5 hours ago")).toBeInTheDocument();
    expect(top).toHaveTextContent("Last copy5 hours ago, 93 KB");
    expect(top).toHaveTextContent("Last testPassed 4 hours ago");
    expect(top).toHaveTextContent("Files copied302 files, 2.0 GB");
    expect(top).toHaveTextContent("Next copyDec 30, 2029, 8:15 AM");
    expect(screen.queryByText("Problem")).not.toBeInTheDocument();
  });

  it("says it fails, since when and why", async () => {
    open({ [STATUS]: ok(status({ state: "failing", since: "2029-12-27T08:15:00+00:00", why: "The second store refused the key." })) });
    expect(await screen.findByText("Backups haven't worked since Dec 27, 2029, 8:15 AM")).toBeInTheDocument();
    expect(screen.getByText("The second store refused the key.")).toBeInTheDocument();
    expect(within(await card("How it's going")).getByText("Failing")).toBeInTheDocument();
  });

  it("never calls a copy tested before one was", async () => {
    const untested = copy({ tested_at: null, test_state: null });
    const { drawn } = open({ [STATUS]: ok(status({ state: "not_tested", last_copy: untested, last_test: null })) });
    const top = await card("How it's going");
    expect(within(top).getByText("Not tested yet")).toBeInTheDocument();
    expect(top).toHaveTextContent("nothing has yet shown that it can be put back");
    expect(top).toHaveTextContent("Last testNone yet");
    drawn.unmount();

    // One that couldn't be run says why, and is no pass.
    const unable = copy({ test_state: "unable", test_reason: "The database's user may not make a database." });
    open({
      [STATUS]: ok(status({ state: "not_tested", why: "The database's user may not make a database.", last_copy: unable, last_test: null })),
      [LIST]: list(unable),
    });
    expect(await screen.findByText("The last test couldn't be run")).toBeInTheDocument();
    expect(within(await card("How it's going")).getByText("Not tested yet")).toBeInTheDocument();
    expect(await screen.findByText("Couldn't test")).toBeInTheDocument();
    expect(screen.queryByText("Working")).not.toBeInTheDocument();
  });

  it("says when the first copy comes", async () => {
    open({ [STATUS]: ok(status({ state: "not_tested", last_copy: null, last_test: null, files: 0, files_bytes: 0 })), [LIST]: list() });
    const top = await card("How it's going");
    expect(top).toHaveTextContent("No copy has been made yet");
    expect(top).toHaveTextContent("Files copiedNone yet");
    expect(await screen.findByText("No copies yet.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Test the newest copy" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Back up now" })).toBeEnabled();
  });

  it("gives the steps while it isn't set up, names what's missing, and offers no button", async () => {
    open({
      [STATUS]: ok(
        status({
          state: "not_set_up",
          last_copy: null,
          last_test: null,
          missing: ["BACKUPS_BUCKET", "BACKUPS_KEY"],
          problems: ["BACKUPS_ENDPOINT_URL isn't an https:// address."],
        }),
      ),
      [LIST]: list(),
    });
    const steps = await card("Set up backups");
    expect(within(steps).getByText("Not set up")).toBeInTheDocument();
    expect(within(steps).getByText("BACKUPS_BUCKET")).toBeInTheDocument();
    expect(within(steps).getByText("BACKUPS_KEY")).toBeInTheDocument();
    expect(within(steps).getByText("One variable isn't right")).toBeInTheDocument();
    expect(within(steps).getByText("BACKUPS_ENDPOINT_URL isn't an https:// address.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Back up now" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Test the newest copy" })).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "The copies" })).not.toBeInTheDocument();
    });
  });

  it("says a test copy of the site makes none, in place of the steps", async () => {
    open({
      [STATUS]: ok(status({ state: "not_set_up", last_copy: null, last_test: null, missing: ["BACKUPS_BUCKET"], test_copy: true })),
      [LIST]: list(),
    });
    const said = await card("No backups on a test copy");
    expect(within(said).getByText(/The live site goes on making its own/)).toBeInTheDocument();
    expect(screen.queryByText("BACKUPS_BUCKET")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Back up now" })).not.toBeInTheDocument();
  });

  it("warns when the copies share the files' storage account", async () => {
    open({ [STATUS]: ok(status({ same_address: true })) });
    expect(await screen.findByText("The copies are kept in the same place as the site's files")).toBeInTheDocument();
  });

  it("offers another try when the site can't say", async () => {
    let down = true;
    open({ [STATUS]: () => (down ? refused("kernel.refused", "Not now.") : ok(status())) });
    const again = await screen.findByRole("button", { name: "Try again" });
    down = false;
    await userEvent.click(again);
    expect(await card("How it's going")).toBeInTheDocument();
  });
});

describe("the copies", () => {
  it("says how each went, and why where it didn't", async () => {
    open({
      [STATUS]: ok(status()),
      [LIST]: list(
        copy({ id: "1", state: "running", finished_at: null, bytes: null, tested_at: null, test_state: null, files_at: null, kept: [] }),
        copy({ id: "2", state: "failed", reason: "The second store didn't answer.", bytes: null, tested_at: null, test_state: null, files_at: null, kept: [] }),
        copy({ id: "3", started_at: "2029-12-28T08:15:00+00:00" }),
        copy({ id: "4", test_state: "failed", test_reason: "Fewer rows came back.", files_at: null, files_reason: "2 files weren't copied.", kept: [] }),
      ),
    });
    const table = await screen.findByRole("table", { name: "The copies, newest first" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(4);
    const [making, failed, good, bad] = rows;
    expect(making).toHaveTextContent("Being made");
    expect(failed).toHaveTextContent("Not madeThe second store didn't answer.");
    expect(within(table).getByRole("rowheader", { name: "Dec 28, 2029, 8:15 AM" })).toBeInTheDocument();
    expect(good).toHaveTextContent("Tested");
    expect(good).toHaveTextContent("93 KB");
    expect(good).toHaveTextContent("All copied");
    expect(good).toHaveTextContent("Daily, weekly and monthly");
    expect(bad).toHaveTextContent("Failed its testFewer rows came back.");
    expect(bad).toHaveTextContent("2 files weren't copied.");
  });

  it("shows more when asked", async () => {
    open({
      [STATUS]: ok(status()),
      [LIST]: (request) =>
        new URL(request.url).searchParams.get("cursor") === "more"
          ? list(copy({ id: "2", started_at: "2029-11-30T08:15:00+00:00" }))
          : ok({ items: [copy()], next_cursor: "more" }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByRole("rowheader", { name: "Nov 30, 2029, 8:15 AM" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    let up = false;
    open({
      [STATUS]: ok(status()),
      [LIST]: (request) =>
        !new URL(request.url).searchParams.get("cursor") ? ok({ items: [copy()], next_cursor: "more" }) : up ? list(copy({ id: "2", started_at: "2029-11-30T08:15:00+00:00" })) : { status: 500, body: {} },
    });

    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The older copies couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getAllByRole("rowheader")[0] as HTMLElement).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();

    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("rowheader", { name: "Nov 30, 2029, 8:15 AM" })).toBeInTheDocument();
    expect(screen.getAllByRole("rowheader")[0] as HTMLElement).toBeInTheDocument();
    expect(screen.queryByText("The older copies couldn't be loaded.")).toBeNull();
  });

  it("are said in words", () => {
    expect([0, 1, 5, 900 * 1024, 48 * 1024 ** 2, 2_148_128_510, 3 * 1024 ** 4].map(size)).toEqual([
      "0 bytes",
      "1 byte",
      "5 bytes",
      "900 KB",
      "48 MB",
      "2.0 GB",
      "3.0 TB",
    ]);
    expect([filesWords(0, 0), filesWords(1, 5), filesWords(12_000, 1024)]).toEqual(["None yet", "1 file, 5 bytes", "12,000 files, 1.0 KB"]);
    expect(keptWords(copy({ kept: ["recent"] }))).toBe("Two days");
    expect(keptWords(copy({ kept: ["monthly"] }))).toBe("Monthly");
    expect(keptWords(copy({ kept: [] }))).toBe("Until the next copy");
    expect(copyFiles(copy({ files_at: null }))).toBe("Still being copied");
    expect(went(copy({ test_state: null })).label).toBe("Not tested");
    expect(went(copy({ test_state: "running" })).label).toBe("Being tested");
  });
});

describe("the two buttons", () => {
  it("asks for a copy, says it's being made, and hears when it's done", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    let now = status();
    const { sent } = open({ [STATUS]: () => ok(now), [NOW]: { status: 202, body: { id: ID } } });
    const press = await screen.findByRole("button", { name: "Back up now" });
    now = status({ copying: true });
    await user.click(press);
    expect(await screen.findByText("The copy has begun. This page says when it's done.")).toBeInTheDocument();
    await screen.findByText("A copy is being made now.");
    expect(press).toBeDisabled();
    expect(sent.filter((each) => each === NOW)).toHaveLength(1);

    const listed = sent.filter((each) => each === LIST).length;
    now = status({ last_copy: copy({ id: "2", finished_at: ago(0) }) });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6_000);
    });
    await waitFor(() => {
      expect(press).toBeEnabled();
    });
    expect(screen.queryByText("A copy is being made now.")).not.toBeInTheDocument();
    // The list was read again with it, and nothing is asked once nothing goes on.
    expect(sent.filter((each) => each === LIST).length).toBeGreaterThan(listed);
    const quiet = sent.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
    });
    expect(sent).toHaveLength(quiet);
  });

  it("asks for a test of the newest copy", async () => {
    let now = status();
    const { sent } = open({ [STATUS]: () => ok(now), [TEST]: { status: 202, body: { id: ID } } });
    const press = await screen.findByRole("button", { name: "Test the newest copy" });
    now = status({ testing: true, last_copy: copy({ test_state: "running" }) });
    await userEvent.click(press);
    expect(await screen.findByText(/A copy is being tested now/)).toBeInTheDocument();
    expect(press).toBeDisabled();
    expect(screen.getByRole("button", { name: "Back up now" })).toBeEnabled();
    expect(sent).toContain(TEST);
  });

  it("shows in the list how a test went that was over before the page looked again", async () => {
    const why = "The site's database user can't make a database to try the copy in.";
    let now = copy();
    open({ [STATUS]: () => ok(status({ last_copy: now, last_test: now })), [LIST]: () => list(now), [TEST]: { status: 202, body: { id: ID } } });
    const rows = await screen.findByRole("table", { name: "The copies, newest first" });
    await waitFor(() => {
      expect(rows).toHaveTextContent("Tested");
    });
    const press = screen.getByRole("button", { name: "Test the newest copy" });
    now = { ...now, tested_at: ago(0), test_state: "unable", test_reason: why };
    await userEvent.click(press);
    await waitFor(() => {
      expect(screen.getByRole("table", { name: "The copies, newest first" })).toHaveTextContent(why);
    });
  });

  it("says why when it's refused", async () => {
    open({ [STATUS]: ok(status()), [NOW]: refused("backups.busy", "A copy is being made already.") });
    await userEvent.click(await screen.findByRole("button", { name: "Back up now" }));
    expect(await screen.findByText("A copy is being made already.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Back up now" })).toBeEnabled();
  });

  it("aren't there for someone who may only look", async () => {
    open({ [STATUS]: ok(status()) }, [READ]);
    await card("How it's going");
    expect(screen.queryByRole("button", { name: "Back up now" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Test the newest copy" })).not.toBeInTheDocument();
  });
});

it("has no way to download or restore a copy, and says how the site is put back", async () => {
  open({ [STATUS]: ok(status()) });
  const back = await card("Putting the site back");
  expect(back).toHaveTextContent("python -m backups restore");
  const page = screen.getByRole("main");
  expect(within(page).queryAllByRole("link")).toEqual([]);
  expect(within(page).getAllByRole("button").map((each) => each.textContent)).toEqual(["Test the newest copy", "Back up now"]);
  expect(await card("Two keys to keep")).toHaveTextContent("ENCRYPTION_KEYS");
});
