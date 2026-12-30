// The Moderation queue and its log (decision 0078; contract
// `dev plans/contracts/moderation-queue.md`), drawn to VM Website's AdminModeration
// board: each row's words, only the actions the server allows, the line an action
// leaves, Ban asking first, the tabs' counts, the Filters card and its Edit, the
// moderators' log, the sidebar's place and the Dashboard's card.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "../../testing";
import { defineModule } from "../modules";
import { StatCard } from "../ui/StatCard";
import type { components } from "../api/schema";
import { problem, routedFetch, type Answer } from "../test-fetch";
import { by, waiting, who, why } from "./Moderation";
import { actorOf, happened, reasonOf } from "./ModerationLog";

type Case = components["schemas"]["Case"];
type Entry = components["schemas"]["ModerationLogEntry"];

beforeAll(async () => {
  await import("./Moderation");
  await import("./ModerationLog");
});

const editor = testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["kernel.moderation.act"] });
const admin = testUser({
  roles: ["member", "admin"],
  second_factor: true,
  permissions: ["kernel.moderation.act", "kernel.settings.manage", "auth.user.suspend"],
});

const CASES = "GET /api/kernel/admin/moderation/cases";
const ACT = (id: string) => `POST /api/kernel/admin/moderation/cases/${id}/actions`;

function made(id: string, fields: Partial<Case> = {}): Case {
  return {
    id,
    target: { type: "community.message", id: "m1" },
    source: "report",
    status: "open",
    author_id: "00000000-0000-4000-8000-0000000000a1",
    excerpt: "[What they posted]",
    link: "/community/general#m-1",
    report_count: 3,
    reasons: { harassment: 3 },
    opened_at: "2026-12-01T10:00:00Z",
    last_report_at: "2026-12-02T10:00:00Z",
    closed_at: null,
    closed_by: null,
    outcome: null,
    what: "A message in #general",
    author: { name: "Moya Brown", guest: false, earlier: 2 },
    reason: "harassment",
    note: null,
    held: [],
    actions: ["dismiss", "hide", "delete", "time_out"],
    ...fields,
  };
}

const MESSAGE = made("c1");
const GUEST = made("c2", {
  what: "A comment on Catalyst",
  author: { name: "Sam", guest: true, earlier: 0 },
  author_id: null,
  report_count: 1,
  reasons: { spam: 1 },
  reason: "spam",
  actions: ["dismiss", "hide", "delete"],
});

const FILTERS = { terms: 12, domains: 1, max_links: 2 };

function cases(items: Case[], counts = { open: items.length, handled: 0 }, before = 1, filters = FILTERS): Answer {
  const oldest = items.find((item) => item.status === "open")?.opened_at ?? null;
  return { status: 200, body: { items, counts, reported_before: before, filters, oldest_open_at: oldest, next_cursor: null } };
}

const BASE = {
  "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
};

/** The queue's answers by status: the open list, else the handled one. */
function byStatus(open: Answer, handled: Answer = cases([], { open: 0, handled: 0 })) {
  return (request: Request): Answer => (new URL(request.url).searchParams.get("status") === "handled" ? handled : open);
}

async function opened(session = editor, path = "/admin/moderation") {
  renderApp({ path, session });
  await screen.findByRole("heading", { level: 1, name: "Moderation queue" });
  return within(await screen.findByRole("list", { name: "Reports" }));
}

describe("the Moderation queue", () => {
  it("says what each report is, why, how many, who wrote it and what they posted", async () => {
    routedFetch({ ...BASE, [CASES]: byStatus(cases([MESSAGE, GUEST])) });
    const list = await opened();
    const [first, second] = list.getAllByRole("listitem");
    const row = within(first as HTMLElement);
    expect(row.getByRole("link", { name: "A message in #general" })).toHaveAttribute("href", "/community/general#m-1");
    expect(row.getByText("Harassment")).toBeInTheDocument();
    expect(row.getByText(/^Reported by 3 people,/)).toBeInTheDocument();
    expect(row.getByText("Moya Brown, 2 earlier reports")).toBeInTheDocument();
    expect(row.getByText("[What they posted]")).toBeInTheDocument();
    // The board's order, filtered by what the server allows; Hide the primary (VM Website's Q1 and Q2).
    expect(row.getAllByRole("button").map((button) => button.textContent)).toEqual(["Hide", "Delete", "Time out for a day", "Dismiss"]);
    expect(row.getByRole("button", { name: "Hide" })).toHaveClass("mf-button--primary");
    expect(row.getByRole("button", { name: "Dismiss" })).toHaveClass("mf-button--secondary");
    const guest = within(second as HTMLElement);
    expect(guest.getByText("Sam, a guest, No earlier reports")).toBeInTheDocument();
    expect(guest.queryByRole("button", { name: "Time out for a day" })).toBeNull();
    expect(screen.getByRole("tab", { name: "Open (2)" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Handled (0)" })).toBeInTheDocument();
  });

  it("says reports are waiting, who has been reported before, and starts with the oldest", async () => {
    const { sent } = routedFetch({ ...BASE, [CASES]: byStatus(cases([MESSAGE])) });
    await opened();
    expect(screen.getByText("Reports are waiting")).toBeInTheDocument();
    expect(screen.getByText("Reported posts stay up until someone acts. One member has been reported before.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start with the oldest" })).toHaveAttribute("href", "/admin/moderation?order=oldest#oldest");
    await userEvent.click(screen.getByRole("link", { name: "Start with the oldest" }));
    await waitFor(() => {
      expect(sent.some((request) => new URL(request.url).searchParams.get("order") === "oldest")).toBe(true);
    });
    // And back again (CodeRabbit on #202): the order says itself, with a way back.
    expect(await screen.findByText("Oldest first.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show newest first" }));
    await waitFor(() => {
      expect(screen.queryByText("Oldest first.")).toBeNull();
    });
    expect(screen.queryByRole("button", { name: "Show newest first" })).toBeNull();
    expect(await screen.findByRole("list", { name: "Reports" })).toBeInTheDocument();
  });

  it("lists newest first again on another tab", async () => {
    const { sent } = routedFetch({ ...BASE, [CASES]: byStatus(cases([MESSAGE])) });
    await opened(editor, "/admin/moderation?order=oldest");
    expect(screen.getByRole("button", { name: "Show newest first" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /^Handled/ }));
    await waitFor(() => {
      const last = sent.filter((request) => new URL(request.url).searchParams.get("status") === "handled").at(-1);
      expect(last ? new URL(last.url).searchParams.get("order") : null).toBe("newest");
    });
  });

  it("holds the filters' fields while a save is on its way (CodeRabbit on #202)", async () => {
    const { fetch: routed } = routedFetch({
      ...BASE,
      [CASES]: byStatus(cases([MESSAGE])),
      "GET /api/kernel/admin/settings/kernel.moderation": {
        status: 200,
        body: { version: 3, values: { held_terms: ["scam"], blocked_domains: [], max_links: 2 } },
      },
      "GET /api/kernel/admin/settings/kernel.moderation/history": { status: 200, body: { items: [], names: {}, next_cursor: null } },
    });
    let answer: (response: Response) => void = () => undefined;
    vi.stubGlobal("fetch", (request: Request) =>
      request.method === "PUT"
        ? new Promise<Response>((resolve) => {
            answer = resolve;
          })
        : routed(request),
    );
    await opened(admin);
    await userEvent.click(screen.getByRole("button", { name: "Edit the filters" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Filters" }));
    const words = await dialog.findByRole("textbox", { name: /Blocked words/ });
    await userEvent.type(words, "{Enter}fake");
    await userEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(words).toBeDisabled();
    });
    expect(dialog.getByRole("textbox", { name: /Blocked sites/ })).toBeDisabled();
    expect(dialog.getByRole("spinbutton", { name: /Most links/ })).toBeDisabled();
    answer(new Response(JSON.stringify({ version: 4, changed: ["held_terms"], merged: [] }), { status: 200, headers: { "content-type": "application/json" } }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("acts at one click and leaves the board's line where the buttons stood", async () => {
    let open = 1;
    const { sent } = routedFetch({
      ...BASE,
      [CASES]: () => cases([MESSAGE], { open, handled: 1 - open }),
      [ACT("c1")]: () => {
        open = 0;
        return { status: 200, body: { ...MESSAGE, status: "actioned", outcome: "hide", actions: [], reports: [] } };
      },
    });
    const list = await opened();
    await userEvent.click(list.getByRole("button", { name: "Hide" }));
    expect(await list.findByRole("status")).toHaveTextContent("Hidden. The author can still see it.");
    // The button pressed is gone, so focus goes to the line that took its place (CodeRabbit on #202).
    expect(list.getByRole("status")).toHaveFocus();
    expect(list.queryByRole("button", { name: "Delete" })).toBeNull();
    const posted = sent.find((request) => request.method === "POST");
    expect(await posted?.json()).toEqual({ action: "hide" });
    expect(await screen.findByRole("tab", { name: "Open (0)" })).toBeInTheDocument();
  });

  it("times out for a day", async () => {
    const { sent } = routedFetch({
      ...BASE,
      [CASES]: byStatus(cases([MESSAGE])),
      [ACT("c1")]: { status: 200, body: { ...MESSAGE, status: "actioned", outcome: "time_out", actions: [], reports: [] } },
    });
    const list = await opened();
    await userEvent.click(list.getByRole("button", { name: "Time out for a day" }));
    expect(await list.findByRole("status")).toHaveTextContent("Timed out for a day.");
    expect(await sent.find((request) => request.method === "POST")?.json()).toEqual({ action: "time_out", minutes: 1440 });
  });

  it("asks before a ban, and Cancel sends nothing", async () => {
    const banned = made("c3", { actions: ["dismiss", "hide", "delete", "time_out", "ban"] });
    const { sent } = routedFetch({
      ...BASE,
      [CASES]: byStatus(cases([banned])),
      [ACT("c3")]: { status: 200, body: { ...banned, status: "actioned", outcome: "ban", actions: [], reports: [] } },
    });
    const list = await opened(admin);
    expect(list.getAllByRole("button").map((button) => button.textContent)).toEqual(["Hide", "Delete", "Time out for a day", "Ban", "Dismiss"]);
    await userEvent.click(list.getByRole("button", { name: "Ban" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Ban Moya Brown?" }));
    expect(dialog.getByText("They're signed out everywhere and can't sign in again until an admin restores them.")).toBeInTheDocument();
    // As every other dialog's: the way back first, then what it does, together at the right.
    const cancel = dialog.getByRole("button", { name: "Cancel" });
    expect(cancel.nextElementSibling).toBe(dialog.getByRole("button", { name: "Ban" }));
    expect(cancel.parentElement).toHaveClass("mf-dialog-actions");
    await userEvent.click(dialog.getByRole("button", { name: "Cancel" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(list.getByRole("button", { name: "Ban" })).toHaveFocus();
    expect(sent.some((request) => request.method === "POST")).toBe(false);
    await userEvent.click(list.getByRole("button", { name: "Ban" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Ban" }));
    expect(await list.findByRole("status")).toHaveTextContent("Banned and signed out.");
    await waitFor(() => {
      expect(list.getByRole("status")).toHaveFocus();
    });
  });

  it("says why an action didn't go through, and reads the queue again", async () => {
    const { sent } = routedFetch({ ...BASE, [CASES]: byStatus(cases([MESSAGE])), [ACT("c1")]: problem(409, "kernel.case_closed") });
    const list = await opened();
    const reads = () => sent.filter((request) => request.method === "GET" && new URL(request.url).pathname.endsWith("/cases")).length;
    const before = reads();
    await userEvent.click(list.getByRole("button", { name: "Dismiss" }));
    expect(await screen.findByText(/The queue is read again\.$/)).toBeInTheDocument();
    await waitFor(() => {
      expect(reads()).toBeGreaterThan(before);
    });
  });

  it("keeps what was decided on Handled, with its line alone (VM Website's Q10)", async () => {
    const hidden = made("c4", { status: "actioned", outcome: "hide", closed_at: "2026-12-02T11:00:00Z", actions: [] });
    routedFetch({ ...BASE, [CASES]: byStatus(cases([MESSAGE], { open: 1, handled: 1 }), cases([hidden], { open: 1, handled: 1 })) });
    const list = await opened(editor, "/admin/moderation?tab=handled");
    expect(screen.getByRole("tab", { name: "Handled (1)" })).toHaveAttribute("aria-selected", "true");
    expect(list.getByRole("status").textContent).toBe("Hidden. The author can still see it.");
    expect(list.getByText("A message in #general").tagName).toBe("SPAN");
    expect(list.queryAllByRole("button")).toHaveLength(0);
  });

  it("says when there's nothing to review, and nothing handled yet", async () => {
    routedFetch({ ...BASE, [CASES]: byStatus(cases([], { open: 0, handled: 0 }, 0)) });
    renderApp({ path: "/admin/moderation", session: editor });
    expect(await screen.findByText("Nothing to review")).toBeInTheDocument();
    expect(screen.getByText("New reports will show up here.")).toBeInTheDocument();
    expect(screen.queryByText("Reports are waiting")).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: "Handled (0)" }));
    expect(await screen.findByText("Nothing handled yet")).toBeInTheDocument();
    expect(screen.getByText("Reports you act on show up here.")).toBeInTheDocument();
  });

  it("counts what the filters hold, and what each action does; Edit only for who may change settings", async () => {
    routedFetch({ ...BASE, [CASES]: byStatus(cases([MESSAGE])) });
    await opened();
    const filters = within(screen.getByRole("region", { name: "Filters" }));
    expect(filters.getByText("12 words")).toBeInTheDocument();
    expect(filters.getByText("1 site")).toBeInTheDocument();
    expect(filters.getByText("More than 2 in one post is held")).toBeInTheDocument();
    expect(filters.queryByRole("button", { name: /Edit/ })).toBeNull();
    const legend = within(screen.getByRole("region", { name: "What each action does" }));
    expect(legend.getByText("Removes it for good")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Activity log" })).toHaveAttribute("href", "/admin/moderation/log");
  });

  it("edits the filters, a word or a site a line, and the card counts them again (Codex on #202)", async () => {
    let saved = false;
    const { sent } = routedFetch({
      ...BASE,
      [CASES]: () => cases([MESSAGE], undefined, 1, saved ? { terms: 2, domains: 1, max_links: 2 } : FILTERS),
      "GET /api/kernel/admin/settings/kernel.moderation": {
        status: 200,
        body: { version: 3, values: { held_terms: ["scam"], blocked_domains: [], max_links: 2 } },
      },
      "GET /api/kernel/admin/settings/kernel.moderation/history": { status: 200, body: { items: [], names: {}, next_cursor: null } },
      "PUT /api/kernel/admin/settings/kernel.moderation": () => {
        saved = true;
        return { status: 200, body: { version: 4, changed: ["held_terms"], merged: [] } };
      },
    });
    await opened(admin);
    await userEvent.click(screen.getByRole("button", { name: "Edit the filters" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Filters" }));
    const words = await dialog.findByRole("textbox", { name: /Blocked words/ });
    expect(words).toHaveValue("scam");
    // As every other dialog's: the way back first, then what it does, together at the right.
    const cancel = dialog.getByRole("button", { name: "Cancel" });
    expect(cancel.nextElementSibling).toBe(dialog.getByRole("button", { name: "Save" }));
    expect(cancel.parentElement).toHaveClass("mf-dialog-actions");
    await userEvent.type(words, "{Enter}{Enter}  fake tickets ");
    await userEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    const put = sent.find((request) => request.method === "PUT");
    expect(await put?.json()).toEqual({ version: 3, changes: { held_terms: ["scam", "fake tickets"] } });
    expect(await within(screen.getByRole("region", { name: "Filters" })).findByText("2 words")).toBeInTheDocument();
  });
});

describe("its words", () => {
  it("say why, by whom and who wrote it", () => {
    expect(why(made("x", { reason: "other", note: "Too loud" }))).toBe("Something else: Too loud");
    expect(why(made("x", { reason: "filter", held: ["term", "links"] }))).toBe("A blocked word, too many links");
    expect(why(made("x", { reason: "filter", held: ["new_member", "repeat"] }))).toBe(
      "A new member's link, the same words again",
    );
    expect(by(made("x", { report_count: 1 }))).toBe("Reported by 1 person");
    expect(by(made("x", { source: "filter", report_count: 1 }))).toBe("Held by the filters");
    expect(by(made("x", { source: "filter", report_count: 3 }))).toBe("Reported by 2 people");
    expect(who({ name: "Moya", guest: false, earlier: 1 })).toBe("Moya, 1 earlier report");
    expect(waiting(0)).toBe("Reported posts stay up until someone acts.");
    expect(waiting(3)).toBe("Reported posts stay up until someone acts. 3 members have been reported before.");
  });
});

const ANN = "00000000-0000-4000-8000-0000000000a1";
const BO = "00000000-0000-4000-8000-0000000000b2";

function logEntry(id: number, fields: Partial<Entry>): Entry {
  return { id, at: "2026-12-02T12:00:00Z", action: "kernel.moderation.hidden", result: "success", actor_id: ANN, subject_id: BO, target: null, details: { reason: "spam" }, ...fields };
}

describe("the moderators' log", () => {
  it("names who did what to whom, and why", async () => {
    routedFetch({
      ...BASE,
      "GET /api/kernel/admin/moderation/log": {
        status: 200,
        body: {
          items: [logEntry(2, { action: "kernel.moderation.timed_out", details: { reason: "harassment" } }), logEntry(1, { actor_id: null })],
          people: { [ANN]: { name: "Ann Editor" }, [BO]: { name: "A member" } },
          next_cursor: null,
        },
      },
    });
    renderApp({ path: "/admin/moderation/log", session: editor });
    await screen.findByRole("heading", { level: 1, name: "Moderation log" });
    // The breadcrumb ends in the page's own name, as other sub-pages' do (VM Website's Q14).
    const crumbs = within(screen.getByRole("navigation", { name: "Breadcrumb" }));
    await waitFor(() => {
      expect(crumbs.getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Admin", "Community", "Moderation log"]);
    });
    const table = within(await screen.findByRole("table", { name: "Moderation actions, newest first" }));
    await waitFor(() => {
      expect(table.getAllByRole("row")).toHaveLength(3);
    });
    const cells = table
      .getAllByRole("row")
      .slice(1)
      .map((row) => within(row).getAllByRole("cell").slice(1).map((cell) => cell.textContent));
    expect(cells).toEqual([
      ["Ann Editor", "Timed out A member", "Harassment"],
      ["MechFrame", "Hid something reported", "Spam"],
    ]);
    expect(actorOf(logEntry(3, { actor_id: "gone" }), {})).toBe("A former member");
    expect(happened(logEntry(3, { result: "failure" }), {})).toBe("Hid something reported (didn't go through)");
    expect(reasonOf(logEntry(3, { details: {} }))).toBe("");
  });
});

describe("where it sits", () => {
  it("is the Community section's Moderation queue, for moderators only", async () => {
    routedFetch({ ...BASE, [CASES]: byStatus(cases([MESSAGE])), "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } }, "GET /api/kernel/admin/setup": { status: 200, body: { items: [] } } });
    renderApp({ path: "/admin/moderation", session: editor });
    const nav = await screen.findByRole("navigation", { name: "Admin" });
    const community = within(within(nav).getByRole("list", { name: "Community" }));
    expect(community.getByRole("link", { name: "Moderation queue" })).toHaveAttribute("href", "/admin/moderation");
  });

  it("puts the board's Moderation card on the Dashboard: clear, or how many wait", async () => {
    routedFetch({
      ...BASE,
      [CASES]: byStatus(cases([], { open: 0, handled: 0 }, 0)),
      "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } },
      "GET /api/kernel/admin/setup": { status: 200, body: { items: [] } },
    });
    renderApp({ path: "/admin", session: editor });
    const card = within(await screen.findByRole("region", { name: "Moderation" }));
    expect(card.getByText("Clear")).toBeInTheDocument();
    expect(card.getByText("0 open reports")).toBeInTheDocument();
    expect(card.getByText("Nothing waiting in the queue")).toBeInTheDocument();
    expect(card.getByRole("link", { name: /Community/ })).toHaveAttribute("href", "/admin/moderation");
  });

  it("says how many wait and when the longest-waiting one came in", async () => {
    routedFetch({
      ...BASE,
      [CASES]: byStatus(cases([made("c9", { opened_at: new Date(Date.now() - 3 * 86_400_000).toISOString() })])),
      "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } },
      "GET /api/kernel/admin/setup": { status: 200, body: { items: [] } },
    });
    renderApp({ path: "/admin", session: editor });
    const card = within(await screen.findByRole("region", { name: "Moderation" }));
    expect(card.getByText("Waiting")).toBeInTheDocument();
    expect(card.getByText("1 open report")).toBeInTheDocument();
    expect(card.getByText("The oldest came in 3 days ago")).toBeInTheDocument();
  });

  it("comes after the modules' cards (VM Website's Q12)", async () => {
    routedFetch({
      ...BASE,
      [CASES]: byStatus(cases([], { open: 0, handled: 0 }, 0)),
      "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } },
      "GET /api/kernel/admin/setup": { status: 200, body: { items: [] } },
    });
    const music = defineModule({
      id: "music",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "admin.dashboard.widget": [{ lazy: () => Promise.resolve({ default: () => <StatCard label="Plays this week" value="1,284" /> }) }],
      },
    });
    const { container } = renderApp({ path: "/admin", session: editor, modules: [music] });
    await screen.findByRole("region", { name: "Plays this week" });
    await screen.findByRole("region", { name: "Moderation" });
    const cards = [...(container.querySelector(".mf-dashboard-cards")?.querySelectorAll(".mf-stat") ?? [])];
    expect(cards.map((card) => card.querySelector(".mf-stat-label")?.textContent)).toEqual(["Plays this week", "Moderation"]);
  });

  it("leaves the card off for someone who doesn't moderate", async () => {
    routedFetch({ ...BASE, "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } }, "GET /api/kernel/admin/setup": { status: 200, body: { items: [] } } });
    renderApp({ path: "/admin", session: testUser({ roles: ["member", "admin"], second_factor: true, permissions: [] }) });
    await screen.findByText("Nothing needs you right now.");
    expect(screen.queryByRole("region", { name: "Moderation" })).toBeNull();
    expect(within(screen.getByRole("navigation", { name: "Admin" })).queryByRole("link", { name: "Moderation queue" })).toBeNull();
  });
});
