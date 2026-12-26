/**
 * comments' web (`dev plans/contracts/comments.md` §7): the section as the Post board
 * draws it, a guest's form and a member's, closed, a removed comment keeping its reply,
 * posting a comment that waits, Report, the hearts read once for the page, and Comments
 * to approve with its banner, tabs, actions and empty states. Every answer comes from a
 * fetch that answers by method and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CommentParts } from "@/kernel";
import { renderWithKernel, testUser } from "@/kernel/testing";

import type { Queue, Thread, ThreadComment } from "../../web/api";
import comments from "../../web/module.web";
import AdminComments, { waited } from "../../web/pages/AdminComments";
import reactions from "../../../reactions/web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const POST = "22222222-2222-4222-8222-222222222222";
const SITE = "https://mechframe.test/";

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const found = answers[`${request.method} ${new URL(request.url).pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), {
        status: answer.status,
        headers: { "content-type": type },
      });
    }),
  );
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

function one(id: string, given: Partial<ThreadComment> = {}): ThreadComment {
  return {
    id,
    name: "Ama",
    badge: null,
    at: "2026-11-26T12:00:00Z",
    html: `<p>Words of ${id}</p>`,
    removed: false,
    hearts: 0,
    replies: [],
    ...given,
  };
}

function thread(items: ThreadComment[], given: Partial<Thread> = {}): Answer {
  const body: Thread = { items, open: true, guests: true, waits: true, next_cursor: null, ...given };
  return { status: 200, body };
}

function hearts(request: Request): Answer {
  const ids = new URL(request.url).searchParams.getAll("id");
  return {
    status: 200,
    body: {
      palette: [
        { key: "fire", label: "Fire" },
        { key: "love", label: "Love" },
        { key: "mind_blown", label: "Mind blown" },
      ],
      items: ids.map((id) => ({ id, counts: { fire: 0, love: id === "c1" ? 3 : 0, mind_blown: 0 }, mine: [] })),
    },
  };
}

function draw(answers: Answers, session: ReturnType<typeof testUser> | null = null) {
  const sent = routed({ "GET /api/reactions": hearts, ...answers });
  renderWithKernel(<CommentParts type="blog.post" id={POST} />, { modules: [comments, reactions], session });
  return sent;
}

describe("the comments section", () => {
  it("draws the Post board's section for a guest", async () => {
    draw({ "GET /api/comments": thread([one("c1", { badge: "Artist", replies: [one("c2", { name: "Kofi" })] })]) });
    expect(await screen.findByRole("heading", { name: "Comments" })).toBeInTheDocument();
    const sort = screen.getByRole("group", { name: "Sort comments" });
    expect(within(sort).getByRole("button", { name: "Top" })).toHaveAttribute("aria-pressed", "true");
    const form = screen.getByRole("form", { name: "Add a comment" });
    expect(within(form).getByLabelText("Your comment")).toBeInTheDocument();
    expect(within(form).getByLabelText("Name")).toBeInTheDocument();
    expect(within(form).getByRole("textbox", { name: /^Email/ })).toBeInTheDocument();
    expect(within(form).getByText("(never shown)")).toBeInTheDocument();
    expect(within(form).getByRole("checkbox", { name: "Email me replies" })).not.toBeChecked();
    expect(within(form).getByText(/Comments from guests, and anyone's first comment, show once a moderator approves them\./)).toBeInTheDocument();
    expect(within(form).getByRole("link", { name: "Sign in" })).toBeInTheDocument();
    const first = await screen.findByRole("article", { name: "Ama's comment" });
    expect(within(first).getByText("Artist")).toBeInTheDocument();
    expect(within(first).getByText("Words of c1")).toBeInTheDocument();
    expect(first.querySelector("time")).toHaveAttribute("datetime", "2026-11-26T12:00:00Z");
    expect(await within(first).findByRole("button", { name: "Love, 3" })).toBeInTheDocument();
    expect(within(first).queryByRole("button", { name: /^Fire/ })).toBeNull();
    expect(within(first).getByRole("button", { name: "Reply" })).toBeInTheDocument();
    expect(within(first).getByRole("button", { name: "Report" })).toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Kofi's comment" })).toHaveClass("mf-comment--reply");
  });

  it("reads every heart on the page at once", async () => {
    const sent = draw({ "GET /api/comments": thread([one("c1", { replies: [one("c2")] }), one("c3")]) });
    await screen.findByRole("button", { name: "Love, 3" });
    const reads = sent.filter((request) => new URL(request.url).pathname === "/api/reactions");
    expect(reads).toHaveLength(1);
    expect(new URL(reads[0]?.url ?? SITE).searchParams.getAll("id")).toEqual(["c1", "c2", "c3"]);
    expect(new URL(reads[0]?.url ?? SITE).searchParams.get("type")).toBe("comments.comment");
  });

  it("reads Newest, then More comments, at the next cursor", async () => {
    const user = userEvent.setup();
    const sent = draw({
      "GET /api/comments": (request) => {
        const query = new URL(request.url).searchParams;
        if (query.get("cursor") === "20") return thread([one("c9", { name: "Kofi" })]);
        return thread([one(query.get("sort") === "newest" ? "c2" : "c1")], { next_cursor: "20" });
      },
    });
    await screen.findByText("Words of c1");
    await user.click(screen.getByRole("button", { name: "Newest" }));
    expect(await screen.findByText("Words of c2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Newest" })).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "More comments" }));
    expect(await screen.findByText("Words of c9")).toBeInTheDocument();
    const more = sent.filter((request) => new URL(request.url).searchParams.get("cursor") === "20");
    expect(new URL(more[0]?.url ?? SITE).searchParams.get("sort")).toBe("newest");
  });

  it("keeps the shown comments while another sort loads (B1)", async () => {
    const user = userEvent.setup();
    let release: () => void = () => undefined;
    const held = new Promise<void>((done) => {
      release = done;
    });
    draw({
      "GET /api/comments": async (request) => {
        if (new URL(request.url).searchParams.get("sort") !== "newest") return thread([one("c1")]);
        await held;
        return thread([one("c2")]);
      },
    });
    await screen.findByText("Words of c1");
    await user.click(screen.getByRole("button", { name: "Newest" }));
    expect(screen.getByRole("button", { name: "Newest" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("heading", { name: "Comments" })).toBeInTheDocument();
    expect(screen.getByText("Words of c1")).toBeInTheDocument();
    release();
    expect(await screen.findByText("Words of c2")).toBeInTheDocument();
    expect(screen.queryByText("Words of c1")).toBeNull();
  });

  it("answers a reply under a removed comment with the reply's own id", async () => {
    const user = userEvent.setup();
    const sent = draw(
      {
        "GET /api/comments": thread([one("c1", { removed: true, name: null, html: null, replies: [one("c2", { name: "Kofi" })] })], { waits: false }),
        "POST /api/comments": { status: 201, body: { id: "c3", shown: true } },
      },
      testUser(),
    );
    const reply = await screen.findByRole("article", { name: "Kofi's comment" });
    await user.click(within(reply).getByRole("button", { name: "Reply" }));
    const form = screen.getByRole("form", { name: "Reply to this comment" });
    await user.type(within(form).getByLabelText("Your reply"), "Me too");
    await user.click(within(form).getByRole("button", { name: "Post reply" }));
    await waitFor(() => {
      expect(sent.some((request) => request.method === "POST")).toBe(true);
    });
    const posted = sent.find((request) => request.method === "POST");
    expect(await posted?.json()).toMatchObject({ parent_id: "c2", body: "Me too" });
  });

  it("keeps a removed comment's reply", async () => {
    draw({ "GET /api/comments": thread([one("c1", { removed: true, name: null, html: null, replies: [one("c2", { name: "Kofi" })] })]) });
    expect(await screen.findByText("This comment was removed.")).toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Kofi's comment" })).toBeInTheDocument();
  });

  it("draws a member's form without a name or address, its note only while theirs would wait", async () => {
    draw({ "GET /api/comments": thread([], { waits: false }) }, testUser());
    const form = await screen.findByRole("form", { name: "Add a comment" });
    expect(within(form).queryByLabelText("Name")).toBeNull();
    expect(within(form).queryByText(/moderator approves/)).toBeNull();
  });

  it("says comments are closed and takes no more", async () => {
    draw({ "GET /api/comments": thread([one("c1")], { open: false }) });
    expect(await screen.findByText("Comments are closed.")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Add a comment" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Reply" })).toBeNull();
  });

  it("draws closed as a box where the form was, and guests off as a line (C14)", async () => {
    draw({ "GET /api/comments": thread([one("c1")], { open: false }) });
    const closed = await screen.findByText("Comments are closed.");
    expect(closed).toHaveClass("mf-comments-closed");
    expect(closed.previousElementSibling).toHaveClass("mf-comments-top");
  });

  it("asks a guest to sign in when guests may not comment, not in the closed box", async () => {
    draw({ "GET /api/comments": thread([one("c1")], { guests: false }) });
    const line = (await screen.findByRole("link", { name: "Sign in" })).closest("p");
    expect(line).toHaveTextContent("Sign in to comment.");
    expect(line).not.toHaveClass("mf-comments-closed");
  });

  it("thanks a guest whose comment waits", async () => {
    const user = userEvent.setup();
    const sent = draw({
      "GET /api/comments": thread([]),
      "POST /api/comments": { status: 201, body: { id: "c9", shown: false } },
    });
    const form = await screen.findByRole("form", { name: "Add a comment" });
    await user.click(within(form).getByRole("button", { name: "Post comment" }));
    expect(within(form).getByText("Write your comment.")).toBeInTheDocument();
    await user.type(within(form).getByLabelText("Your comment"), "Loved it");
    await user.type(within(form).getByLabelText("Name"), "Ama");
    await user.type(within(form).getByRole("textbox", { name: /^Email/ }), "ama@example.test");
    await user.click(within(form).getByRole("checkbox", { name: "Email me replies" }));
    await user.click(within(form).getByRole("button", { name: "Post comment" }));
    const waiting = await within(form).findByRole("status");
    expect(waiting).toHaveTextContent("Thanks. Your comment shows once a moderator approves it.");
    // C15: the accent's check before the words, drawn for the eye alone.
    expect(waiting.firstElementChild?.tagName.toLowerCase()).toBe("span");
    expect(waiting.firstElementChild).toHaveAttribute("aria-hidden", "true");
    expect(waiting.querySelector("svg")).not.toBeNull();
    const posted = sent.find((request) => request.method === "POST");
    expect(await posted?.json()).toMatchObject({ type: "blog.post", id: POST, body: "Loved it", name: "Ama", email: "ama@example.test", email_replies: true });
  });

  // The box keeps what was typed, so its note says what didn't happen (VM Website's KS17, the
  // owner, 2026-12-25); what the site words itself still shows as it's worded.
  it.each<[string, () => Answer]>([
    [
      "the connection drops",
      () => {
        throw new TypeError("Failed to fetch");
      },
    ],
    ["a host answers for the site (502)", () => ({ status: 502 })],
    ["a proxy refuses it (413)", () => ({ status: 413 })],
  ])("says a comment didn't post, and keeps it, when %s", async (_, fails) => {
    const user = userEvent.setup();
    let answer = fails;
    draw({ "GET /api/comments": thread([]), "POST /api/comments": () => answer() }, testUser());
    const form = await screen.findByRole("form", { name: "Add a comment" });
    const box = within(form).getByLabelText("Your comment");
    await user.type(box, "Loved it");
    await user.click(within(form).getByRole("button", { name: "Post comment" }));
    expect(await within(form).findByText("Your comment didn't post. Try again in a moment.")).toBeInTheDocument();
    expect(box).toHaveValue("Loved it");
    answer = () => ({
      status: 409,
      body: { type: "urn:mechframe:problem:comments.closed", title: "Closed", status: 409, detail: "Comments are closed here.", code: "comments.closed" },
    });
    await user.click(within(form).getByRole("button", { name: "Post comment" }));
    expect(await within(form).findByText("Comments are closed here.")).toBeInTheDocument();
  });

  it("reports a comment with a reason to the kernel's queue", async () => {
    const user = userEvent.setup();
    const sent = draw(
      {
        "GET /api/comments": thread([one("c1")]),
        "POST /api/kernel/moderation/reports": { status: 202, body: {} },
      },
      testUser(),
    );
    const first = await screen.findByRole("article", { name: "Ama's comment" });
    await user.click(within(first).getByRole("button", { name: "Report" }));
    const dialog = await screen.findByRole("dialog", { name: "Report this comment" });
    // D4: the note's label says "(optional)" beside it, not a hint under it.
    expect(within(dialog).getByRole("textbox", { name: "Anything else a moderator should know (optional)" })).not.toHaveAccessibleDescription();
    expect(within(dialog).queryByText("Optional.")).toBeNull();
    await user.click(within(dialog).getByRole("radio", { name: "Spam" }));
    await user.click(within(dialog).getByRole("button", { name: "Report" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    const report = sent.find((request) => new URL(request.url).pathname === "/api/kernel/moderation/reports");
    expect(await report?.json()).toEqual({ target: { type: "comments.comment", id: "c1" }, reason: "spam", note: null });
  });
});

function queue(items: Queue["items"], given: Partial<Queue> = {}): Answer {
  const body: Queue = {
    items,
    counts: { waiting: items.length, approved: 4, spam: 1 },
    oldest_waiting_at: items.length ? "2026-11-26T09:00:00Z" : null,
    next_cursor: null,
    ...given,
  };
  return { status: 200, body };
}

const WAITING: Queue["items"][number] = {
  id: "q1",
  name: "Ama",
  kind: "guest",
  on: { title: "Unified Vibration", path: "/blog/unified-vibration" },
  at: "2026-11-26T09:00:00Z",
  body: "Loved it.",
  reason: "Guests always wait for approval",
  status: "waiting",
};

describe("Comments to approve", () => {
  it("draws the board's banner, tabs and a waiting row, and says what an action did", async () => {
    const user = userEvent.setup();
    const sent = routed({
      "GET /api/comments/admin": queue([WAITING]),
      "POST /api/comments/admin/q1/approve": { status: 200, body: { ...WAITING, status: "approved" } },
    });
    renderWithKernel(<AdminComments />, { modules: [comments], session: testUser({ roles: ["editor"], permissions: ["comments.comment.approve"] }) });
    expect(await screen.findByRole("heading", { name: "Comments to approve" })).toBeInTheDocument();
    expect(await screen.findByText("Comments are waiting for approval")).toBeInTheDocument();
    expect(screen.getByText(/Guests see a note that theirs is waiting\. The oldest has waited \d+ days?\./)).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Waiting (1)" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Approved (4)" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Spam (1)" })).toBeInTheDocument();
    expect(screen.getByText("Guests always wait for approval")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Unified Vibration" })).toHaveAttribute("href", "/blog/unified-vibration");
    expect(screen.getByText("Approved comments appear on the page and in what search engines read. Spam teaches the filter.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Approved. It shows on the page.")).toBeInTheDocument();
    // The row stays with its line, and the counts move, nothing read again.
    expect(screen.getByRole("tab", { name: "Waiting (0)" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Approved (5)" })).toBeInTheDocument();
    expect(sent.filter((request) => request.method === "GET")).toHaveLength(1);
  });

  it("says what Don't publish and Spam did", async () => {
    const user = userEvent.setup();
    const second = { ...WAITING, id: "q2", name: "Kofi" };
    routed({
      "GET /api/comments/admin": queue([WAITING, second]),
      "POST /api/comments/admin/q1/reject": { status: 200, body: { ...WAITING, status: "rejected" } },
      "POST /api/comments/admin/q2/spam": { status: 200, body: { ...second, status: "spam" } },
    });
    renderWithKernel(<AdminComments />, { modules: [comments], session: testUser({ permissions: ["comments.comment.approve"] }) });
    const rows = await screen.findAllByRole("listitem");
    await user.click(within(rows[0] as HTMLElement).getByRole("button", { name: "Don't publish" }));
    expect(await screen.findByText("Not published.")).toBeInTheDocument();
    await user.click(within(rows[1] as HTMLElement).getByRole("button", { name: "Spam" }));
    expect(await screen.findByText("Marked as spam. Never shown.")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Spam (2)" })).toBeInTheDocument();
  });

  it("approves a comment held as spam, the way out of the spam memory", async () => {
    const user = userEvent.setup();
    const held = { ...WAITING, status: "spam", reason: "Marked as spam before" };
    routed({
      "GET /api/comments/admin": (request) =>
        new URL(request.url).searchParams.get("status") === "spam" ? queue([held]) : queue([]),
      "POST /api/comments/admin/q1/approve": { status: 200, body: { ...held, status: "approved" } },
    });
    renderWithKernel(<AdminComments />, { modules: [comments], session: testUser({ permissions: ["comments.comment.approve"] }), path: "/admin/comments?tab=spam" });
    const row = await screen.findByRole("listitem");
    expect(within(row).queryByRole("button", { name: "Spam" })).toBeNull();
    await user.click(within(row).getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Approved. It shows on the page.")).toBeInTheDocument();
  });

  it("is all caught up when nothing waits", async () => {
    routed({ "GET /api/comments/admin": queue([]) });
    renderWithKernel(<AdminComments />, { modules: [comments], session: testUser({ permissions: ["comments.comment.approve"] }) });
    expect(await screen.findByText("All caught up")).toBeInTheDocument();
    expect(screen.queryByText("Comments are waiting for approval")).toBeNull();
  });

  it("says how long the oldest has waited", () => {
    const now = new Date("2026-11-28T12:00:00Z");
    expect(waited("2026-11-28T09:00:00Z", now)).toBe("The oldest came in today.");
    expect(waited("2026-11-27T09:00:00Z", now)).toBe("The oldest has waited 1 day.");
    expect(waited("2026-11-26T09:00:00Z", now)).toBe("The oldest has waited 2 days.");
  });
});
