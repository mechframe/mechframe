/**
 * community 0.2.0's direct messages on the web (`dev plans/contracts/community-dms.md`, The
 * web, and §6's web list): the inbox (its rows, unread, empty, and the page gone with the
 * switch off), a conversation (read, marked read, sent with Enter, what the socket hears,
 * the other's typing and "Online now", a held message, block and its dialog, and why not in
 * the composer's place), and Community's ways in (Messages with its unread mark, a member's
 * card and its Message). Every answer comes from a fetch that answers by method and path;
 * the socket is a fake the test opens and speaks through.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import type { ChannelCard, Community, ConversationCard, MessageView } from "../../web/api";
import community from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const ANA = "a1111111-1111-4111-8111-111111111111";
const ME = "00000000-0000-4000-8000-000000000001";
const ARTIST = "b2222222-2222-4222-8222-222222222222";
const C1 = "c1111111-1111-4111-8111-111111111111";
const C2 = "c2222222-2222-4222-8222-222222222222";
const C3 = "c3333333-3333-4333-8333-333333333333";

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

function problem(status: number, code: string, detail: string): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code } };
}

const sentTo = (sent: Request[], method: string, path: string) => sent.filter((request) => request.method === method && new URL(request.url).pathname === path);

async function json(request: Request | undefined): Promise<unknown> {
  if (!request) throw new Error("Nothing was sent");
  return request.json() as Promise<unknown>;
}

class FakeSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  static made: FakeSocket[] = [];
  readyState = 0;
  sent: unknown[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;

  constructor(readonly url: string) {
    FakeSocket.made.push(this);
  }

  send(data: string) {
    this.sent.push(JSON.parse(data));
  }

  close() {
    this.readyState = 3;
  }

  open() {
    this.readyState = 1;
    act(() => {
      this.onopen?.();
    });
  }

  hear(message: object) {
    act(() => {
      this.onmessage?.({ data: JSON.stringify(message) });
    });
  }
}

async function socket(): Promise<FakeSocket> {
  await waitFor(() => {
    expect(FakeSocket.made.length).toBeGreaterThan(0);
  });
  const last = FakeSocket.made.at(-1);
  if (!last) throw new Error("No socket");
  return last;
}

beforeEach(() => {
  FakeSocket.made = [];
  vi.stubGlobal("WebSocket", FakeSocket);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function channel(slug: string, given: Partial<ChannelCard> = {}): ChannelCard {
  return {
    id: `id-${slug}`,
    slug,
    topic: null,
    announces: [],
    post: "members",
    can_read: true,
    can_post: true,
    offers: [],
    slow_seconds: 0,
    wait_seconds: 0,
    unread: null,
    pins: 0,
    can_pin: false,
    ...given,
  };
}

function overview(given: Partial<Community> = {}): Answer {
  const body: Community = {
    channels: [channel("general")],
    artists: [{ id: ARTIST, name: "J Tone", badge: "Artist", page: "/collective/j-tone" }],
    fans: 120,
    online: { people: [], count: 0 },
    sign_up: "open",
    lead: "Talk with other members, live.",
    messages_lead: "Talk one to one with other members.",
    some_post: "Only some members can post here.",
    timed_out_until: null,
    direct_messages: true,
    ...given,
  };
  return { status: 200, body };
}

function conversation(id: string, given: Partial<ConversationCard> = {}): ConversationCard {
  return {
    id,
    with: { id: ANA, name: "Ana", badge: "Fan", page: null, online: false },
    last: { at: new Date().toISOString(), excerpt: "See you there", mine: false },
    unread: false,
    blocked: false,
    ...given,
  };
}

function message(id: string, given: Partial<MessageView> = {}): MessageView {
  return {
    id,
    at: new Date().toISOString(),
    edited: false,
    author: { id: ANA, name: "Ana", badge: "Fan", page: null },
    html: `<p>Words of ${id}</p>`,
    source: null,
    reply_to: null,
    thread: null,
    thread_id: null,
    card: null,
    mentions: [],
    mine: false,
    held: false,
    pinned: false,
    ...given,
  };
}

const OVERVIEW = "GET /api/community";
const INBOX = "GET /api/community/dms";
const TICKET = { status: 200, body: { ticket: "t", expires_in: 60 } };
const cardOf = (id: string) => `GET /api/community/dms/${id}`;
const dmsOf = (id: string) => `GET /api/community/dms/${id}/messages`;
const inbox = (items: ConversationCard[]): Answer => ({ status: 200, body: { items, next_cursor: null } });
const page = (items: MessageView[]): Answer => ({ status: 200, body: { items, before: null } });
const member = testUser({ name: "Me" });

describe("the inbox", () => {
  it("says its line in the site's own words, when its code gives them", async () => {
    routed({ [OVERVIEW]: overview({ messages_lead: "Talk one to one with the crew." }), "POST /api/community/live/ticket": TICKET, [INBOX]: inbox([]) });
    renderApp({ path: "/community/messages", modules: [community], session: member });
    expect(await screen.findByText("Talk one to one with the crew.")).toBeInTheDocument();
  });

  it("lists the conversations as the board draws them, with nothing open beside them", async () => {
    routed({
      [OVERVIEW]: overview(),
      "POST /api/community/live/ticket": TICKET,
      [INBOX]: inbox([
        conversation(C1, { with: { id: ARTIST, name: "J Tone", badge: "Artist", page: "/collective/j-tone", online: true }, unread: true }),
        conversation(C2, { last: null }),
        conversation(C3, { with: null, last: { at: new Date().toISOString(), excerpt: "Bye", mine: true }, blocked: true }),
      ]),
    });
    renderApp({ path: "/community/messages", modules: [community], session: member });

    expect(await screen.findByRole("heading", { name: "Messages", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText("Talk one to one with other members.")).toBeInTheDocument();
    const hero = screen.getByRole("heading", { name: "Messages", level: 1 }).closest("section");
    if (!hero) throw new Error("No heading's section");
    expect(within(hero).getByRole("link", { name: "Community" })).toHaveAttribute("href", "/community");
    const rows = within(await screen.findByRole("navigation", { name: "Conversations" }));
    // DW2: the unread one read as such, a new one's "No messages yet.", one's own "You: ", a former member.
    expect(await rows.findByRole("link", { name: /J Tone.*See you there, unread/ })).toHaveAttribute("href", `/community/messages/${C1}`);
    expect(rows.getByRole("link", { name: /Ana.*No messages yet\./ })).toBeInTheDocument();
    expect(rows.getByRole("link", { name: /A former member.*You: Bye/ })).toBeInTheDocument();
    expect(rows.getByRole("button", { name: "Blocked people" })).toBeInTheDocument();
    // DW3.
    expect(screen.getByText(/Choose a conversation, or message someone from their name in/)).toBeInTheDocument();
  });

  it("says how to start when there are none (DW4)", async () => {
    routed({ [OVERVIEW]: overview(), "POST /api/community/live/ticket": TICKET, [INBOX]: inbox([]) });
    renderApp({ path: "/community/messages", modules: [community], session: member });
    expect(await screen.findByText(/No messages yet\. Message someone from their name in/)).toBeInTheDocument();
  });

  it("isn't there with direct messages off", async () => {
    routed({ [OVERVIEW]: overview({ direct_messages: false }), "POST /api/community/live/ticket": TICKET, [INBOX]: problem(404, "community.dms_off", "Direct messages are off on this site.") });
    renderApp({ path: "/community/messages", modules: [community], session: member });
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("lists whom the reader blocked, and unblocks one (DW7)", async () => {
    let blocked = [{ id: ANA, name: "Ana" }];
    const sent = routed({
      [OVERVIEW]: overview(),
      "POST /api/community/live/ticket": TICKET,
      [INBOX]: inbox([]),
      "GET /api/community/blocks": () => ({ status: 200, body: { items: blocked } }),
      [`DELETE /api/community/blocks/${ANA}`]: () => {
        blocked = [];
        return { status: 204 };
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/messages", modules: [community], session: member });
    await user.click(await screen.findByRole("button", { name: "Blocked people" }));
    const dialog = await screen.findByRole("dialog", { name: "Blocked people" });
    expect(within(dialog).getByText("Neither of you can message the other while they're blocked.")).toBeInTheDocument();
    await user.click(await within(dialog).findByRole("button", { name: "Unblock" }));
    expect(await within(dialog).findByText("You haven't blocked anyone.")).toBeInTheDocument();
    expect(sentTo(sent, "DELETE", `/api/community/blocks/${ANA}`)).toHaveLength(1);
  });
});

describe("a conversation", () => {
  const open = (given: Answers = {}, card: ConversationCard = conversation(C1)) =>
    routed({
      [OVERVIEW]: overview(),
      "POST /api/community/live/ticket": TICKET,
      [INBOX]: inbox([card]),
      [cardOf(C1)]: { status: 200, body: card },
      [dmsOf(C1)]: page([message("d1")]),
      "GET /api/community/blocks": { status: 200, body: { items: [] } },
      ...given,
    });

  it("shows the messages, marks them read, and sends with Enter", async () => {
    let read = false;
    const mine = message("d2", { author: { id: ME, name: "Me", badge: "Fan", page: null }, html: "<p>Hi Ana</p>", mine: true });
    const sent = open(
      {
        [cardOf(C1)]: () => ({ status: 200, body: conversation(C1, { unread: !read }) }),
        [`POST /api/community/dms/${C1}/read`]: () => {
          read = true;
          return { status: 204 };
        },
        [`POST /api/community/dms/${C1}/messages`]: { status: 201, body: mine },
      },
      conversation(C1, { unread: true }),
    );
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });

    const words = await screen.findByText("Words of d1");
    expect(screen.getByRole("heading", { name: "Ana", level: 2 })).toBeInTheDocument();
    await waitFor(() => {
      expect(sentTo(sent, "POST", `/api/community/dms/${C1}/read`)).toHaveLength(1);
    });
    // Read again once marked: the page draws again, and the words stay the same nodes, so a
    // selection in them stays too (a new `__html` each render set them again).
    await waitFor(() => {
      expect(sentTo(sent, "GET", `/api/community/dms/${C1}`).length).toBeGreaterThan(1);
    });
    await act(() => new Promise((done) => setTimeout(done, 20)));
    expect(words.isConnected).toBe(true);
    await user.type(screen.getByRole("textbox", { name: "Message Ana" }), "Hi Ana{Enter}");
    expect(await screen.findByText("Hi Ana")).toBeInTheDocument();
    expect(await json(sentTo(sent, "POST", `/api/community/dms/${C1}/messages`)[0])).toEqual({ body: "Hi Ana", reply_to: null });
    // A direct message has no reactions or threads: Reply and Report on theirs.
    const theirs = screen.getByText("Words of d1").closest("li");
    if (!theirs) throw new Error("No message");
    expect(within(theirs).getByRole("button", { name: "Reply" })).toBeInTheDocument();
    expect(within(theirs).getByRole("button", { name: "Report Ana's message" })).toBeInTheDocument();
    expect(within(theirs).queryByRole("button", { name: "Reply in thread" })).toBeNull();
  });

  it("puts what the socket hears in place: a new message, the other's typing, and who's online", async () => {
    open();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Words of d1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    expect(live.sent).toEqual([]);

    live.hear({ type: "typing", conversation: C1, id: ANA, name: "Ana" });
    expect(screen.getByText("Ana is typing…")).toBeInTheDocument();
    live.hear({ type: "dm.new", conversation: C1, message: message("d3", { html: "<p>Still there?</p>" }) });
    expect(await screen.findByText("Still there?")).toBeInTheDocument();
    expect(screen.queryByText("Ana is typing…")).toBeNull();
    live.hear({ type: "dm.gone", conversation: C1, id: "d3" });
    await waitFor(() => {
      expect(screen.queryByText("Still there?")).toBeNull();
    });
    // DW5: "Online now" once the socket names them among everyone online.
    live.hear({ type: "online", people: [{ id: ANA, name: "Ana", badge: "Fan", page: null }], count: 1 });
    expect(screen.getByText("Online now")).toBeInTheDocument();
  });

  it("stays at its newest as the foot or the words grow, and keeps the reader's own place up it", async () => {
    let content = 1000;
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(() => content);
    let tall = 400;
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(() => tall);
    const told: (() => void)[] = [];
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(tell: () => void) {
          told.push(tell);
        }
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    const resized = () => {
      act(() => {
        told.at(-1)?.();
      });
    };
    open();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Words of d1")).toBeInTheDocument();
    const feed = screen.getByText("Words of d1").closest(".mf-community-feed") as HTMLElement;
    resized();
    feed.scrollTop = 600; // the end: 1000 high, 400 of it in view
    fireEvent.scroll(feed);
    // The message box grows by 133, and the scroll before it is told first.
    tall = 267;
    fireEvent.scroll(feed);
    resized();
    expect(feed.scrollTop).toBe(1000);
    // An edit makes the words themselves longer.
    content = 1200;
    resized();
    expect(feed.scrollTop).toBe(1200);
    // The reader's own scroll away from it is theirs still.
    feed.scrollTop = 100;
    fireEvent.scroll(feed);
    tall = 200;
    resized();
    expect(feed.scrollTop).toBe(100);
    vi.restoreAllMocks();
  });

  it("keeps a message heard while the conversation is first read", async () => {
    let reads = 0;
    let finish: (answer: Answer) => void = () => undefined;
    open({
      [dmsOf(C1)]: () => {
        reads += 1;
        return reads === 1 ? new Promise<Answer>((done) => (finish = done)) : page([message("d1"), message("d2")]);
      },
    });
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    const live = await socket();
    live.open();
    await waitFor(() => {
      expect(reads).toBe(1);
    });
    live.hear({ type: "dm.new", conversation: C1, message: message("d2") });
    act(() => {
      finish(page([message("d1")])); // answered before it was sent
    });
    expect(await screen.findByText("Words of d1")).toBeInTheDocument();
    expect(await screen.findByText("Words of d2")).toBeInTheDocument();
  });

  it("reads the conversation again once the socket joins, after a first read still on its way", async () => {
    let reads = 0;
    let finish: (answer: Answer) => void = () => undefined;
    open({
      [dmsOf(C1)]: () => {
        reads += 1;
        return reads === 1 ? new Promise<Answer>((done) => (finish = done)) : page([message("d1"), message("d2")]);
      },
    });
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    const live = await socket();
    live.open();
    await waitFor(() => {
      expect(reads).toBe(1);
    });
    // d2 was sent after the server answered that read and before the socket joined: no socket heard it.
    live.hear({ type: "online", people: [], count: 0 });
    act(() => {
      finish(page([message("d1")]));
    });
    expect(await screen.findByText("Words of d1")).toBeInTheDocument();
    expect(await screen.findByText("Words of d2")).toBeInTheDocument();
  });

  it("shows no one online across a block, though the socket names them (CM28), and no dot on the head's mark (CM24)", async () => {
    open({}, conversation(C1, { blocked: true, with: { id: ANA, name: "Ana", badge: "Fan", page: null, online: false } }));
    const shown = renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Words of d1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    live.hear({ type: "online", people: [{ id: ANA, name: "Ana", badge: "Fan", page: null }], count: 1 });
    expect(screen.queryByText("Online now")).toBeNull();
    expect(shown.container.querySelector(".mf-dm-online")).toBeNull();
  });

  it("reads the card again when a block changes it (dm.card, CodeRabbit on #236)", async () => {
    let blocked = false;
    open({
      [cardOf(C1)]: () => ({ status: 200, body: conversation(C1, { blocked, with: { id: ANA, name: "Ana", badge: "Fan", page: null, online: !blocked } }) }),
    });
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Online now")).toBeInTheDocument();
    const live = await socket();
    live.open();
    blocked = true;
    live.hear({ type: "dm.card", conversation: C1 });
    expect(await screen.findByText("You can't message this member.")).toBeInTheDocument();
    expect(screen.queryByText("Online now")).toBeNull();
  });

  it("reads the card again once the socket is in the hub: a block between the page's read and the join (CodeRabbit on #236)", async () => {
    let blocked = false;
    const sent = open({
      [cardOf(C1)]: () => ({ status: 200, body: conversation(C1, { blocked, with: { id: ANA, name: "Ana", badge: "Fan", page: null, online: !blocked } }) }),
    });
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Online now")).toBeInTheDocument();
    const live = await socket();
    // Committed after the card's read and before the socket joined: its dm.card reached no socket.
    blocked = true;
    live.open();
    // The server's first word, said once the socket is in its hub.
    live.hear({ type: "online", people: [], count: 0 });
    expect(await screen.findByText("You can't message this member.")).toBeInTheDocument();
    // Only the first: who's online, said again, reads nothing again.
    await act(() => new Promise((done) => setTimeout(done, 20)));
    const reads = sentTo(sent, "GET", `/api/community/dms/${C1}`).length;
    live.hear({ type: "online", people: [], count: 0 });
    await act(() => new Promise((done) => setTimeout(done, 20)));
    expect(sentTo(sent, "GET", `/api/community/dms/${C1}`)).toHaveLength(reads);
  });

  it("reads every loaded page again: a block reaches a row past the first page, which stays (CodeRabbit on #236)", async () => {
    let blocked = false;
    routed({
      [OVERVIEW]: overview(),
      "POST /api/community/live/ticket": TICKET,
      [INBOX]: (request) =>
        new URL(request.url).searchParams.get("cursor") === "p2"
          ? { status: 200, body: { items: [conversation(C2, { blocked, with: { id: ANA, name: "Ana", badge: "Fan", page: null, online: !blocked } })], next_cursor: null } }
          : {
              status: 200,
              body: { items: [conversation(C1, { with: { id: ARTIST, name: "J Tone", badge: "Artist", page: "/collective/j-tone", online: false } })], next_cursor: "p2" },
            },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/messages", modules: [community], session: member });
    await user.click(await screen.findByRole("button", { name: "More conversations" }));
    const ana = async () => screen.findByRole("link", { name: /Ana/ });
    await waitFor(async () => {
      expect((await ana()).querySelector(".mf-dm-online")).not.toBeNull();
    });
    const live = await socket();
    live.open();
    blocked = true;
    live.hear({ type: "dm.card", conversation: C2 });
    await waitFor(async () => {
      expect((await ana()).querySelector(".mf-dm-online")).toBeNull();
    });
    expect(screen.getByRole("link", { name: /J Tone/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "More conversations" })).toBeNull();
  });

  it("keeps the conversations and says so when the next ones can't be read, and reads them again", async () => {
    let up = false;
    routed({
      [OVERVIEW]: overview(),
      "POST /api/community/live/ticket": TICKET,
      [INBOX]: (request) =>
        !new URL(request.url).searchParams.get("cursor")
          ? { status: 200, body: { items: [conversation(C1)], next_cursor: "p2" } }
          : up
            ? { status: 200, body: { items: [conversation(C2)], next_cursor: null } }
            : problem(500, "kernel.internal", "Broken."),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/messages", modules: [community], session: member });
    const row = (id: string) => document.querySelector(`a[href="/community/messages/${id}"]`);
    await user.click(await screen.findByRole("button", { name: "More conversations" }));
    expect(await screen.findByText("More conversations couldn't be loaded.")).toBeInTheDocument();
    expect(screen.queryByText("Your conversations couldn't be loaded.")).toBeNull();
    expect(row(C1)).not.toBeNull();
    up = true;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => {
      expect(row(C2)).not.toBeNull();
    });
    expect(screen.queryByText("More conversations couldn't be loaded.")).toBeNull();
  });

  it("lets a refresh the socket began finish before More conversations adds a page (CodeRabbit on #236)", async () => {
    let blocked = false;
    let release = () => {};
    const held = new Promise<void>((done) => {
      release = done;
    });
    const sent = routed({
      [OVERVIEW]: overview(),
      "POST /api/community/live/ticket": TICKET,
      [INBOX]: async (request) => {
        if (new URL(request.url).searchParams.get("cursor") === "p2") return { status: 200, body: { items: [conversation(C2)], next_cursor: null } };
        if (blocked) await held;
        return { status: 200, body: { items: [conversation(C1, { blocked, with: { id: ANA, name: "Ana", badge: "Fan", page: null, online: !blocked } })], next_cursor: "p2" } };
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/messages", modules: [community], session: member });
    const row = (id: string) => document.querySelector(`a[href="/community/messages/${id}"]`);
    await waitFor(() => {
      expect(row(C1)?.querySelector(".mf-dm-online")).not.toBeNull();
    });
    const live = await socket();
    live.open();
    blocked = true;
    live.hear({ type: "dm.card", conversation: C1 });
    const firsts = () => sent.filter((each) => each.url.endsWith("/api/community/dms")).length;
    await waitFor(() => {
      expect(firsts()).toBe(2);
    });
    await user.click(screen.getByRole("button", { name: "More conversations" }));
    release();
    await waitFor(() => {
      expect(row(C2)).not.toBeNull();
    });
    expect(row(C1)?.querySelector(".mf-dm-online")).toBeNull();
  });

  it("says when earlier messages can't be read, and reads them again", async () => {
    // Nothing was said at all: the button came back as it was.
    const PLACE = `${String(1_764_000_000_000_001)}.${"1".padStart(32, "0")}`;
    let up = false;
    open({
      [dmsOf(C1)]: (request) =>
        !new URL(request.url).searchParams.get("before")
          ? { status: 200, body: { items: [message("d1")], before: PLACE } }
          : up
            ? page([message("e1", { html: "<p>First words</p>" })])
            : problem(500, "kernel.internal", "Broken."),
    });
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    await user.click(await screen.findByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("Earlier messages couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByText("Words of d1")).toBeInTheDocument();
    up = true;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("First words")).toBeInTheDocument();
    expect(screen.queryByText("Earlier messages couldn't be loaded.")).toBeNull();
  });

  it("keeps earlier messages live: an edit, a delete, its own Delete and a reconnect's read (Codex on #233)", async () => {
    // The newest page, then the one before it: two of theirs and one of the reader's.
    let fixed = false;
    const PLACE = `${String(1_764_000_000_000_001)}.${"1".padStart(32, "0")}`;
    const mine = (id: string, html: string) => message(id, { author: { id: ME, name: "Me", badge: "Fan", page: null }, html, mine: true });
    const sent = open({
      [dmsOf(C1)]: (request) =>
        new URL(request.url).searchParams.get("before")
          ? page([message("e1", { html: "<p>First words</p>" }), mine("e2", "<p>Mine early</p>"), message("e3", { html: fixed ? "<p>Fixed meanwhile</p>" : "<p>Third words</p>" })])
          : { status: 200, body: { items: [message("d1")], before: PLACE } },
      [`DELETE /api/community/dms/${C1}/messages/e2`]: { status: 204 },
    });
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Words of d1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("First words")).toBeInTheDocument();

    // An edit and a delete heard reach an earlier message too.
    live.hear({ type: "dm.changed", conversation: C1, message: message("e1", { html: "<p>Changed words</p>", edited: true }) });
    expect(await screen.findByText("Changed words")).toBeInTheDocument();
    live.hear({ type: "dm.gone", conversation: C1, id: "e1" });
    await waitFor(() => {
      expect(screen.queryByText("Changed words")).toBeNull();
    });

    // The reader's own Delete on an earlier message takes it away.
    const early = screen.getByText("Mine early").closest("li");
    if (!early) throw new Error("No message");
    await user.click(within(early).getByRole("button", { name: "Delete" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Delete this message?" })).getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(screen.queryByText("Mine early")).toBeNull();
    });
    expect(sentTo(sent, "DELETE", `/api/community/dms/${C1}/messages/e2`)).toHaveLength(1);

    // An edit missed while the socket was away: the read after it reconnects has it, earlier pages and all.
    fixed = true;
    act(() => {
      live.onclose?.({ code: 1006 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made.length).toBe(2);
      },
      { timeout: 3000 },
    );
    FakeSocket.made[1]?.open();
    expect(await screen.findByText("Fixed meanwhile")).toBeInTheDocument();
    expect(screen.getByText("Words of d1")).toBeInTheDocument();
  });

  it("lets a read cancelled for a newer one write nothing when its old answer comes (CodeRabbit on #281)", async () => {
    const PLACE = `${String(1_764_000_000_000_001)}.${"1".padStart(32, "0")}`;
    let reads = 0;
    let earlier = 0;
    let finish: (answer: Answer) => void = () => undefined;
    const newest: Answer = { status: 200, body: { items: [message("d1")], before: PLACE } };
    open({
      [dmsOf(C1)]: (request) => {
        if (new URL(request.url).searchParams.get("before")) {
          earlier += 1;
          // The second read of the earlier page is the newer read's: e1 was edited before it.
          return page([message("e1", { html: earlier === 2 ? "<p>Better words</p>" : "<p>First words</p>", edited: earlier === 2 })]);
        }
        reads += 1;
        if (reads === 2) {
          return new Promise<Answer>((resolve) => {
            finish = resolve;
          });
        }
        return newest;
      },
    });
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Words of d1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("First words")).toBeInTheDocument();
    // A: the join reads the conversation again, its answer held.
    const live = await socket();
    live.open();
    live.hear({ type: "online", people: [], count: 0 });
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    // B: a reconnect reads it again while A is on its way, which cancels A, and B finishes first.
    act(() => {
      live.onclose?.({ code: 1006 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made.length).toBe(2);
      },
      { timeout: 3000 },
    );
    FakeSocket.made[1]?.open();
    expect(await screen.findByText("Better words")).toBeInTheDocument();
    // A's answer comes after all, and it reads on down to the earlier page: older words.
    act(() => {
      finish(newest);
    });
    await act(() => new Promise((done) => setTimeout(done, 30)));
    // Cancelled, it read no earlier page (cubic on #281): the first one's and B's alone.
    expect(earlier).toBe(2);
    expect(screen.getByText("Better words")).toBeInTheDocument();
    expect(screen.queryByText("First words")).toBeNull();
  });

  it("says the reader's typing over the socket, naming the conversation", async () => {
    open();
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    const live = await socket();
    live.open();
    await user.type(await screen.findByRole("textbox", { name: "Message Ana" }), "H");
    expect(live.sent).toContainEqual({ typing: "dm", conversation: C1 });
  });

  it("marks one's own held message and offers Edit and Delete alone", async () => {
    const held = message("d2", { author: { id: ME, name: "Me", badge: "Fan", page: null }, mine: true, held: true, source: "Mine" });
    open({ [dmsOf(C1)]: page([held]) });
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("Waiting for a moderator. Only you can see this.")).toBeInTheDocument();
    const item = screen.getByText("Words of d2").closest("li");
    if (!item) throw new Error("No message");
    expect(within(item).getByRole("button", { name: "Delete" })).toBeInTheDocument();
    expect(within(item).queryByRole("button", { name: "Reply" })).toBeNull();
  });

  it("blocks the other from the options, after asking (DW6)", async () => {
    let card = conversation(C1);
    const sent = open({
      [cardOf(C1)]: () => ({ status: 200, body: card }),
      [`PUT /api/community/blocks/${ANA}`]: () => {
        card = conversation(C1, { blocked: true });
        return { status: 204 };
      },
    });
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    const options = await screen.findByRole("button", { name: "Conversation options" });
    await user.click(options);
    expect(options).toHaveAttribute("aria-expanded", "true");
    await user.click(screen.getByRole("button", { name: "Block Ana" }));
    const dialog = await screen.findByRole("dialog", { name: "Block Ana?" });
    expect(within(dialog).getByText("Neither of you can message the other. They aren't told, and you can unblock them any time.")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Block" }));
    expect(await screen.findByText("You can't message this member.")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(sentTo(sent, "PUT", `/api/community/blocks/${ANA}`)).toHaveLength(1);
  });

  it("offers Unblock for one the reader blocked", async () => {
    open({ "GET /api/community/blocks": { status: 200, body: { items: [{ id: ANA, name: "Ana" }] } } }, conversation(C1, { blocked: true }));
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    await user.click(await screen.findByRole("button", { name: "Conversation options" }));
    expect(await screen.findByRole("button", { name: "Unblock Ana" })).toBeInTheDocument();
  });

  it("says a block that began meanwhile in the composer's place when a send meets it", async () => {
    let card = conversation(C1);
    open({
      [cardOf(C1)]: () => ({ status: 200, body: card }),
      [`POST /api/community/dms/${C1}/messages`]: () => {
        card = conversation(C1, { blocked: true });
        return problem(403, "community.dm_blocked", "You can't message this member.");
      },
    });
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    await user.type(await screen.findByRole("textbox", { name: "Message Ana" }), "Hello{Enter}");
    expect(await screen.findByText("You can't message this member.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("textbox")).toBeNull();
    });
  });

  it("says a former member's conversation can't be answered (DW8), with no options", async () => {
    open({}, conversation(C1, { with: null, blocked: true }));
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("You can't reply: this member's account is gone.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "A former member", level: 2 })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Conversation options" })).toBeNull();
  });

  it("tells a member who hasn't confirmed their address how to send (DW10)", async () => {
    open();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: testUser({ name: "Me", verified: false }) });
    expect(await screen.findByText(/Confirm your email address to send messages: the link is in the mail we sent you\./)).toBeInTheDocument();
    const conversation_ = screen.getByRole("region", { name: "Conversation with Ana" });
    expect(within(conversation_).getByRole("link", { name: "Your account" })).toHaveAttribute("href", "/account");
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("says a conversation that isn't the reader's isn't here", async () => {
    open({ [cardOf(C1)]: problem(404, "community.not_found", "Not found."), [dmsOf(C1)]: problem(404, "community.not_found", "Not found.") });
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    expect(await screen.findByText("This conversation isn't here.")).toBeInTheDocument();
  });
});

/** Each way a call fails with nothing the site worded: the client words those itself (KS16). */
const UNWORDED: [string, () => Answer][] = [
  [
    "the connection drops",
    () => {
      throw new TypeError("Failed to fetch");
    },
  ],
  ["a host answers for the site (502)", () => ({ status: 502 })],
  ["a proxy refuses it (413)", () => ({ status: 413 })],
];

// The box keeps what was typed, so its note says what didn't happen (VM Website's KS17, the
// owner, 2026-12-25); what the site words itself still shows as it's worded.
describe("a failure the site put no words to", () => {
  it.each(UNWORDED)("says a message didn't send, and keeps it, when %s", async (_, fails) => {
    let answer = fails;
    routed({
      [OVERVIEW]: overview(),
      [INBOX]: inbox([conversation(C1)]),
      [cardOf(C1)]: { status: 200, body: conversation(C1) },
      [dmsOf(C1)]: page([]),
      "GET /api/community/blocks": { status: 200, body: { items: [] } },
      "POST /api/community/live/ticket": TICKET,
      [`POST /api/community/dms/${C1}/messages`]: () => answer(),
    });
    const user = userEvent.setup();
    renderApp({ path: `/community/messages/${C1}`, modules: [community], session: member });
    const box = await screen.findByRole("textbox", { name: "Message Ana" });
    await user.type(box, "Hello{Enter}");
    expect(await screen.findByText("Your message didn't send. Try again in a moment.")).toBeInTheDocument();
    expect(box).toHaveValue("Hello");
    answer = () => problem(403, "community.dms_off", "Direct messages are off.");
    await user.type(box, "{Enter}");
    expect(await screen.findByText("Direct messages are off.")).toBeInTheDocument();
  });

  it.each(UNWORDED)("says a conversation didn't open, on the card it was asked from, when %s", async (_, fails) => {
    let answer = fails;
    routed({
      [OVERVIEW]: overview(),
      "GET /api/community/channels/general/messages": page([message("m1")]),
      "GET /api/community/dms/unread": { status: 200, body: { unread: false } },
      "POST /api/community/live/ticket": TICKET,
      "POST /api/community/dms": () => answer(),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community", modules: [community], session: member });
    await user.click(await screen.findByRole("button", { name: "Ana" }));
    const open = within(screen.getByRole("group", { name: "Ana" })).getByRole("button", { name: "Message" });
    await user.click(open);
    expect(await screen.findByText("That didn't open. Try again in a moment.")).toBeInTheDocument();
    answer = () => problem(403, "community.dm_blocked", "You can't message this member.");
    await user.click(open);
    expect(await screen.findByText("You can't message this member.")).toBeInTheDocument();
  });
});

describe("Community's ways in", () => {
  const community_ = (given: Answers = {}) =>
    routed({
      [OVERVIEW]: overview(),
      "GET /api/community/channels/general/messages": page([message("m1")]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/dms/unread": { status: 200, body: { unread: true } },
      ...given,
    });

  it("shows Messages with its unread mark to a member (DW11)", async () => {
    community_();
    renderApp({ path: "/community", modules: [community], session: member });
    expect(await screen.findByRole("link", { name: "Messages, unread" })).toHaveAttribute("href", "/community/messages");
  });

  it("opens a member's card from their name, and Message opens the conversation (DW12)", async () => {
    const sent = community_({
      [INBOX]: inbox([conversation(C1)]),
      "POST /api/community/dms": { status: 200, body: conversation(C1) },
      [cardOf(C1)]: { status: 200, body: conversation(C1) },
      [dmsOf(C1)]: page([]),
      "GET /api/community/blocks": { status: 200, body: { items: [] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community", modules: [community], session: member });
    const name = await screen.findByRole("button", { name: "Ana" });
    expect(name).toHaveAttribute("aria-expanded", "false");
    await user.click(name);
    expect(name).toHaveAttribute("aria-expanded", "true");
    const card = screen.getByRole("group", { name: "Ana" });
    await user.click(within(card).getByRole("button", { name: "Message" }));
    expect(await json(sentTo(sent, "POST", "/api/community/dms")[0])).toEqual({ to: ANA });
    expect(await screen.findByRole("heading", { name: "Ana", level: 2 })).toBeInTheDocument();
  });

  it("links an Artist's page from their card (DM1), and keeps the link on the name for a visitor", async () => {
    community_();
    const user = userEvent.setup();
    const shown = renderApp({ path: "/community", modules: [community], session: member });
    const people = within(await screen.findByRole("list", { name: "Artists" }));
    await user.click(people.getByRole("button", { name: "J Tone" }));
    expect(within(screen.getByRole("group", { name: "J Tone" })).getByRole("link", { name: "J Tone" })).toHaveAttribute("href", "/collective/j-tone");
    shown.unmount();

    community_();
    renderApp({ path: "/community", modules: [community] });
    expect(within(await screen.findByRole("list", { name: "Artists" })).getByRole("link", { name: "J Tone" })).toHaveAttribute("href", "/collective/j-tone");
  });

  it("opens a mentioned member's card from the @mention in a message's words (DM2), the words as they were for anyone else", async () => {
    const jTone = { id: ARTIST, name: "J Tone", badge: "Artist", page: "/collective/j-tone" };
    const me = { id: ME, name: "Me", badge: "Fan", page: null };
    const words =
      `<p>Hi <span class="mention" data-account="${ARTIST}">@J Tone</span> and <span class="mention">@someone</span>, ` +
      `<span class="mention" data-account="${ME}">@Me</span><br>see <a href="https://example.com/a" rel="ugc nofollow noopener">https://example.com/a</a></p>` +
      `<p>again <span class="mention" data-account="${ARTIST}">@J Tone</span></p>`;
    const said = { "GET /api/community/channels/general/messages": page([message("m1", { html: words, mentions: [jTone, me] })]) };
    community_(said);
    const user = userEvent.setup();
    const shown = renderApp({ path: "/community", modules: [community], session: member });
    const [first, second] = await screen.findAllByRole("button", { name: "@J Tone" });
    if (!first || !second) throw new Error("Both mentions of J Tone are buttons.");
    expect(first).toHaveAttribute("aria-expanded", "false");
    await user.click(first);
    expect(first).toHaveAttribute("aria-expanded", "true");
    expect(second).toHaveAttribute("aria-expanded", "true");
    const card = screen.getByRole("group", { name: "J Tone" });
    expect(first).toHaveAttribute("aria-controls", card.id);
    expect(within(card).getByRole("link", { name: "J Tone" })).toHaveAttribute("href", "/collective/j-tone");
    expect(within(card).getByRole("button", { name: "Message" })).toBeInTheDocument();
    // The rest of the words are drawn as they were: the link, the line break, a gone account's
    // "@someone" and the reader's own mention.
    expect(screen.getByRole("link", { name: "https://example.com/a" })).toHaveAttribute("rel", "ugc nofollow noopener");
    expect(screen.getByText("@someone")).toHaveClass("mention");
    expect(screen.getByText("@Me")).toHaveClass("mention");
    expect(screen.queryByRole("button", { name: "@Me" })).toBeNull();
    // One card at a time: the author's name shuts it, and Escape shuts the author's.
    await user.click(screen.getByRole("button", { name: "Ana" }));
    expect(first).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("group", { name: "J Tone" })).toBeNull();
    shown.unmount();

    community_(said);
    renderApp({ path: "/community", modules: [community] });
    const words_ = await screen.findAllByText("@J Tone");
    expect(words_.map((each) => each.tagName)).toEqual(["SPAN", "SPAN"]);
    expect(words_[0]).toHaveClass("mention");
    expect(screen.queryByRole("button", { name: "@J Tone" })).toBeNull();
  });

  it("opens only the card of the copy clicked when a thread's root shows in the feed and the thread (CodeRabbit on #236)", async () => {
    const jTone = { id: ARTIST, name: "J Tone", badge: "Artist", page: "/collective/j-tone" };
    const root = message("m1", {
      html: `<p>Hi <span class="mention" data-account="${ARTIST}">@J Tone</span></p>`,
      mentions: [jTone],
      thread: { count: 1, last_at: new Date().toISOString() },
    });
    community_({
      "GET /api/community/channels/general/messages": page([root]),
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [message("r1", { thread_id: "m1", html: "<p>A reply</p>" })], channel: "general" } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });
    await screen.findByText("A reply");
    const [inFeed, inThread] = await screen.findAllByRole("button", { name: "@J Tone" });
    if (!inFeed || !inThread) throw new Error("The root shows twice.");
    await user.click(inFeed);
    expect(screen.getAllByRole("group", { name: "J Tone" })).toHaveLength(1);
    expect(inFeed).toHaveAttribute("aria-expanded", "true");
    expect(inThread).toHaveAttribute("aria-expanded", "false");
    const [byFeed, byThread] = screen.getAllByRole("button", { name: "Ana" });
    if (!byFeed || !byThread) throw new Error("The root's author shows twice.");
    await user.click(byThread);
    expect(screen.getAllByRole("group", { name: "Ana" })).toHaveLength(1);
    expect(byFeed).toHaveAttribute("aria-expanded", "false");
  });

  it("keeps names plain, and Messages away, with direct messages off", async () => {
    community_({ [OVERVIEW]: overview({ direct_messages: false }) });
    renderApp({ path: "/community", modules: [community], session: member });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ana" })).toBeNull();
    expect(screen.queryByRole("link", { name: /Messages/ })).toBeNull();
  });
});
