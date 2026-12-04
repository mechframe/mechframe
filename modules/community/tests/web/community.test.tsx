/**
 * community's web (`dev plans/contracts/community.md` §2, The web, and §9's web list): the
 * Community page as the board draws a visitor's view, a locked channel and its offers,
 * posting with Enter, the @mention picker, slow mode, the unverified line, what the live
 * socket hears, held, edit and delete on the reader's own, Report, a thread, and the
 * Channels screen's order, new, edit, archive, restore and settings. Every answer comes
 * from a fetch that answers by method and path; the socket is a fake the test opens and
 * speaks through.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import type { AdminChannel, ChannelCard, Community, MessageView } from "../../web/api";
import { typingWords } from "../../web/live";
import community from "../../web/module.web";
import { fromMentions, mentionAt, sentLength, toMentions } from "../../web/words";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const ANA = "a1111111-1111-4111-8111-111111111111";
const ME = "00000000-0000-4000-8000-000000000001";
const MANAGE = "community.channel.manage";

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

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Refused.", code, ...extra } };
}

const sentTo = (sent: Request[], method: string, path: string) => sent.filter((request) => request.method === method && new URL(request.url).pathname === path);

async function json(request: Request | undefined): Promise<unknown> {
  if (!request) throw new Error("Nothing was sent");
  return request.json() as Promise<unknown>;
}

/** The browser's WebSocket, as the page sees it: the test opens it and speaks through it. */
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

function card(slug: string, given: Partial<ChannelCard> = {}): ChannelCard {
  return {
    id: `id-${slug}`,
    slug,
    topic: null,
    announces: [],
    can_read: true,
    can_post: false,
    post: "members",
    offers: [],
    slow_seconds: 0,
    wait_seconds: 0,
    ...given,
  };
}

function overview(channels: ChannelCard[], given: Partial<Community> = {}): Answer {
  const body: Community = {
    channels,
    artists: [{ id: "b2222222-2222-4222-8222-222222222222", name: "J Tone", badge: "Artist" }],
    fans: 120,
    online: { names: [], count: 3 },
    sign_up: "open",
    ...given,
  };
  return { status: 200, body };
}

function message(id: string, given: Partial<MessageView> = {}): MessageView {
  return {
    id,
    at: new Date().toISOString(),
    edited: false,
    author: { id: ANA, name: "Ana", badge: "Fan" },
    html: `<p>Words of ${id}</p>`,
    source: null,
    reply_to: null,
    thread: null,
    thread_id: null,
    card: null,
    mine: false,
    held: false,
    ...given,
  };
}

const page = (items: MessageView[], before: string | null = null): Answer => ({ status: 200, body: { items, before } });
const OVERVIEW = "GET /api/community";
const messagesOf = (slug: string) => `GET /api/community/channels/${slug}/messages`;
const postTo = (slug: string) => `POST /api/community/channels/${slug}/messages`;
const TICKET = { status: 200, body: { ticket: "t", expires_in: 60 } };

const member = testUser({ name: "Me", permissions: [] });

describe("community's words", () => {
  it("turns picked names into stored mentions and back, and counts as the server does", () => {
    const mentions = [{ id: ANA, name: "Ana" }];
    expect(toMentions("Hey @Ana, hi", mentions)).toBe(`Hey <@${ANA}>, hi`);
    // Ana picked, @Anabel typed: Anabel stays as typed, and counts as typed (CodeRabbit on #214).
    expect(toMentions("@Ana and @Anabel", mentions)).toBe(`<@${ANA}> and @Anabel`);
    expect(sentLength("@Anabel", mentions)).toBe(7);
    expect(fromMentions(`Hey <@${ANA}>`, '<p>Hey <span class="mention">@Ana</span></p>')).toEqual({ text: "Hey @Ana", mentions });
    expect(mentionAt("Hey @an", 7)).toEqual({ start: 4, query: "an" });
    expect(mentionAt("mail@an", 7)).toBeNull();
    expect(sentLength("😀😀", [])).toBe(2);
    expect(typingWords(["Ana"])).toBe("Ana is typing…");
    expect(typingWords(["Ana", "Bo"])).toBe("Ana and Bo are typing…");
    expect(typingWords(["Ana", "Bo", "Cy"])).toBe("Several people are typing…");
  });
});

describe("the Community page", () => {
  const announcements = card("announcements", { post: "roles", announces: ["discography.release", "blog.post"], topic: "What's new" });
  const general = card("general", { topic: "Talk about anything" });
  const vip = card("vip", { can_read: false, offers: [{ module: "shop", label: "See the plans", link: "/shop/plans" }] });
  const release = message("m1", {
    author: { id: null, name: "Test Site", badge: "Automatic" },
    html: null,
    card: { heading: "New release", title: "Catalyst", line: "Album, 2026", image: null, path: "/music/catalyst" },
  });

  it("shows a visitor the board's view: the heading, Join free, the channels, an announcement and who posts", async () => {
    routed({ [OVERVIEW]: overview([announcements, general, vip]), [messagesOf("announcements")]: page([release]) });
    renderApp({ path: "/community", modules: [community] });

    expect(await screen.findByRole("heading", { level: 1, name: "Community" })).toBeInTheDocument();
    expect(screen.getByText("Talk music, art and battles with the collective and other fans. Free to join.")).toBeInTheDocument();
    expect((await screen.findAllByRole("link", { name: "Join free" }))[0]).toHaveAttribute("href", "/sign-up?next=%2Fcommunity");
    const channels = screen.getByRole("navigation", { name: "Channels" });
    expect(within(channels).getByRole("link", { name: "announcements" })).toHaveAttribute("aria-current", "page");
    expect(within(channels).getByRole("link", { name: "vip" })).toBeInTheDocument();
    expect(await screen.findByText("Catalyst")).toBeInTheDocument();
    expect(screen.getByText("New release").closest("a")).toHaveAttribute("href", "/music/catalyst");
    expect(screen.getByText("Only some members post here. New releases and posts appear by themselves.")).toBeInTheDocument();
    expect(screen.getByText("J Tone")).toBeInTheDocument();
    expect(screen.getByText("120 members")).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();

    // Signed out, the socket opens without a ticket and watches the channel on screen.
    const live = await socket();
    expect(live.url).toMatch(/\/api\/community\/live$/);
    live.open();
    expect(live.sent).toContainEqual({ watch: "announcements" });
  });

  it("asks a visitor to join on a members' channel, and a locked channel offers its plans", async () => {
    routed({ [OVERVIEW]: overview([announcements, general, vip]), [messagesOf("general")]: page([message("m1")]) });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });

    expect(await screen.findByText("Join free to chat in #general.")).toBeInTheDocument();
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    await user.click(within(screen.getByRole("navigation", { name: "Channels" })).getByRole("link", { name: "vip" }));
    expect(await screen.findByText("#vip is for members of a plan.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See the plans" })).toHaveAttribute("href", "/shop/plans");
  });

  it("answers a channel that isn't there with the 404 page", async () => {
    routed({ [OVERVIEW]: overview([general]) });
    renderApp({ path: "/community/nope", modules: [community] });
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("sends a member's message with Enter and shows it", async () => {
    const mine = message("m2", { author: { id: ME, name: "Me", badge: "Fan" }, html: "<p>Hello there</p>", mine: true });
    const sent = routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      [postTo("general")]: { status: 201, body: mine },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    expect(await screen.findByText("No messages yet. Say hello.")).toBeInTheDocument();
    await user.type(screen.getByRole("combobox", { name: "Message #general" }), "Hello there{Enter}");
    expect(await screen.findByText("Hello there")).toBeInTheDocument();
    expect(await json(sentTo(sent, "POST", "/api/community/channels/general/messages")[0])).toEqual({ body: "Hello there", reply_to: null, thread: null });
    expect(screen.getByRole("combobox", { name: "Message #general" })).toHaveValue("");
  });

  it("looks people up after @, picks one with Enter and sends the mention as stored", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/channels/general/people": { status: 200, body: { items: [{ id: ANA, name: "Ana", badge: "Fan" }] } },
      [postTo("general")]: { status: 201, body: message("m3", { mine: true }) },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    const box = await screen.findByRole("combobox", { name: "Message #general" });
    await user.type(box, "@an");
    const option = await screen.findByRole("option", { name: /Ana/ });
    expect(option).toHaveAttribute("aria-selected", "true");
    expect(new URL(sentTo(sent, "GET", "/api/community/channels/general/people").at(-1)?.url ?? "http://x").searchParams.get("q")).toBe("an");
    await user.keyboard("{Enter}");
    expect(box).toHaveValue("@Ana ");
    await user.type(box, "hi{Enter}");
    await waitFor(() => {
      expect(sentTo(sent, "POST", "/api/community/channels/general/messages")).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "POST", "/api/community/channels/general/messages")[0])).toMatchObject({ body: `<@${ANA}> hi` });
  });

  it("holds Send for slow mode's wait when the server says so", async () => {
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true, slow_seconds: 30 })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      [postTo("general")]: problem(429, "community.slow", { wait_seconds: 30 }),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    expect(await screen.findByText("Slow mode: one message every 30 seconds.")).toBeInTheDocument();
    await user.type(screen.getByRole("combobox", { name: "Message #general" }), "Again{Enter}");
    expect(await screen.findByText(/Slow mode: you can post again in (30|29) seconds\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("tells a member who hasn't confirmed their address how to post", async () => {
    routed({ [OVERVIEW]: overview([card("general", { can_post: true })]), [messagesOf("general")]: page([]), "POST /api/community/live/ticket": TICKET });
    renderApp({ path: "/community/general", modules: [community], session: testUser({ name: "Me", verified: false }) });
    expect(await screen.findByText(/Confirm your email address to post/)).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("shows what the socket hears at once: a new message, typing, an edit and a delete", async () => {
    routed({ [OVERVIEW]: overview([card("general", { can_post: true })]), [messagesOf("general")]: page([message("m1")]), "POST /api/community/live/ticket": TICKET });
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();

    const live = await socket();
    expect(live.url).toMatch(/\?ticket=t$/);
    live.open();
    expect(live.sent).toContainEqual({ watch: "general" });
    live.hear({ type: "ping", n: 4 });
    expect(live.sent).toContainEqual({ pong: 4 });

    live.hear({ type: "typing", channel: "general", name: "Bo", thread: null });
    expect(screen.getByText("Bo is typing…")).toBeInTheDocument();
    live.hear({ type: "message.new", channel: "general", message: message("m9", { author: { id: "b9", name: "Bo", badge: "Fan" } }) });
    expect(await screen.findByText("Words of m9")).toBeInTheDocument();
    expect(screen.queryByText("Bo is typing…")).toBeNull();
    live.hear({ type: "message.changed", channel: "general", message: message("m9", { html: "<p>Fixed it</p>", edited: true }) });
    expect(await screen.findByText("Fixed it")).toBeInTheDocument();
    live.hear({ type: "message.gone", channel: "general", id: "m9" });
    await waitFor(() => {
      expect(screen.queryByText("Fixed it")).toBeNull();
    });
    live.hear({ type: "online", names: ["Ana", "Bo"], count: 2 });
    expect(screen.getByText("2 online now")).toBeInTheDocument();
  });

  it("puts a message back in place of its placeholder when a moderator lets it through", async () => {
    // Held after an edit, a message its thread hangs on reads as deleted for everyone else; a
    // dismissal sends it again as new, which takes the placeholder's place (Codex on #214).
    const placeholder = message("m1", { author: null, html: null, thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([placeholder]),
      "GET /api/community/messages/m1/thread": { status: 200, body: { root: placeholder, items: [message("r1", { thread_id: "m1", html: "<p>A reply</p>" })], channel: "general" } },
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community] });
    expect(await screen.findByText("A reply")).toBeInTheDocument();
    expect(screen.getAllByText("This message was deleted.")).toHaveLength(2);

    const live = await socket();
    live.open();
    live.hear({ type: "message.new", channel: "general", message: message("m1", { html: "<p>Back again</p>", thread: placeholder.thread }) });
    await waitFor(() => {
      expect(screen.getAllByText("Back again")).toHaveLength(2);
    });
    expect(screen.queryByText("This message was deleted.")).toBeNull();
  });

  it("never opens a signed-in reader's socket without a ticket: it waits and asks again", async () => {
    let asked = 0;
    const sent = routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([message("m1")]),
      "POST /api/community/live/ticket": () => {
        asked += 1;
        return asked === 1 ? problem(503, "kernel.unavailable") : TICKET;
      },
    });
    renderApp({ path: "/community/general", modules: [community], session: member });

    expect(await screen.findByText("Reconnecting…")).toBeInTheDocument();
    expect(FakeSocket.made).toHaveLength(0);
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(1);
      },
      { timeout: 3000 },
    );
    expect(FakeSocket.made[0]?.url).toMatch(/\?ticket=t$/);
    expect(sentTo(sent, "POST", "/api/community/live/ticket")).toHaveLength(2);
  });

  it("marks my held message, edits mine with its mention kept, and asks before deleting", async () => {
    const mine = message("m1", {
      author: { id: ME, name: "Me", badge: "Fan" },
      html: `<p>Hey <span class="mention">@Ana</span></p>`,
      source: `Hey <@${ANA}>`,
      mine: true,
    });
    const held = message("m2", { author: { id: ME, name: "Me", badge: "Fan" }, mine: true, held: true });
    const sent = routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([mine, held]),
      "POST /api/community/live/ticket": TICKET,
      "PATCH /api/community/messages/m1": { status: 200, body: { ...mine, html: "<p>Hey again</p>", edited: true } },
      "DELETE /api/community/messages/m1": { status: 204 },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    expect(await screen.findByText("Waiting for a moderator. Only you can see this.")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "Edit" })[0] as HTMLElement);
    const box = screen.getByRole("textbox", { name: "Edit your message" });
    expect(box).toHaveValue("Hey @Ana");
    await user.type(box, " again");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Hey again")).toBeInTheDocument();
    expect(await json(sentTo(sent, "PATCH", "/api/community/messages/m1")[0])).toEqual({ body: `Hey <@${ANA}> again` });

    await user.click(screen.getAllByRole("button", { name: "Delete" })[0] as HTMLElement);
    const dialog = await screen.findByRole("dialog", { name: "Delete this message?" });
    await user.click(within(dialog).getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(sentTo(sent, "DELETE", "/api/community/messages/m1")).toHaveLength(1);
    });
    await waitFor(() => {
      expect(screen.queryByText("Hey again")).toBeNull();
    });
  });

  it("asks why a message is reported and sends it to the kernel's queue", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([message("m1")]),
      "POST /api/community/live/ticket": TICKET,
      "POST /api/kernel/moderation/reports": { status: 201, body: { received: true } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    await user.click(await screen.findByRole("button", { name: "Report Ana's message" }));
    const dialog = await screen.findByRole("dialog", { name: "Report this message" });
    await user.click(within(dialog).getByRole("button", { name: "Report" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Choose why you're reporting it.");
    await user.click(within(dialog).getByRole("radio", { name: "Spam" }));
    await user.click(within(dialog).getByRole("button", { name: "Report" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(await json(sentTo(sent, "POST", "/api/kernel/moderation/reports")[0])).toEqual({ target: { type: "community.message", id: "m1" }, reason: "spam", note: null });
  });

  it("opens a thread beside the feed from ?thread=, and closes it", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [message("r1", { thread_id: "m1", html: "<p>A reply</p>" })], channel: "general" } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general?thread=m1", modules: [community] });

    const thread = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(thread).findByText("A reply")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^1 reply/ })).toBeInTheDocument();
    await user.click(within(thread).getByRole("button", { name: "Close the thread" }));
    await waitFor(() => {
      expect(screen.queryByRole("complementary", { name: "Thread" })).toBeNull();
    });
  });

  it("starts slow mode's wait once a message goes, from the channel read again", async () => {
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview([card("general", { can_post: true, slow_seconds: 30, wait_seconds: reads > 1 ? 30 : 0 })]);
      },
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      [postTo("general")]: { status: 201, body: message("m2", { mine: true, html: "<p>First</p>" }) },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    await user.type(await screen.findByRole("combobox", { name: "Message #general" }), "First{Enter}");
    expect(await screen.findByText(/Slow mode: you can post again in (30|29) seconds\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("reads the channels again when they change, with no channel on screen", async () => {
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview(reads > 1 ? [card("general")] : []);
      },
      [messagesOf("general")]: page([]),
    });
    renderApp({ path: "/community", modules: [community] });

    const live = await socket();
    live.open();
    live.hear({ type: "channels.changed" });
    expect(await within(screen.getByRole("navigation", { name: "Channels" })).findByRole("link", { name: /general/ })).toBeInTheDocument();
  });

  it("puts nothing heard from another channel in the one on screen", async () => {
    routed({ [OVERVIEW]: overview([card("general")]), [messagesOf("general")]: page([message("m1")]) });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();

    const live = await socket();
    live.open();
    live.hear({ type: "message.new", channel: "art", message: message("m7") });
    live.hear({ type: "typing", channel: "art", name: "Bo", thread: null });
    live.hear({ type: "message.new", channel: "general", message: message("m8") });
    expect(await screen.findByText("Words of m8")).toBeInTheDocument();
    expect(screen.queryByText("Words of m7")).toBeNull();
    expect(screen.queryByText("Bo is typing…")).toBeNull();
  });

  it("watches a refused channel again once a fresh read says it's open", async () => {
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview([card("general")]);
      },
      [messagesOf("general")]: page([message("m1")]),
    });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();

    const first = await socket();
    first.open();
    expect(first.sent).toContainEqual({ watch: "general" });
    act(() => {
      first.onclose?.({ code: 4403 });
    });
    await waitFor(() => {
      expect(reads).toBeGreaterThan(1);
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    const second = await socket();
    second.open();
    expect(second.sent).toContainEqual({ watch: "general" });
  });

  it("shows no thread from another channel under this one", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [], channel: "art" } },
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });

    const thread = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(thread).findByText(/This thread isn.t here any more\./)).toBeInTheDocument();
    expect(within(thread).queryByText("Words of m1")).toBeNull();
    expect(within(thread).queryByRole("combobox")).toBeNull();
  });

  it("keeps what's heard while earlier messages load, and offers a retry when they don't", async () => {
    let asks = 0;
    let release: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        if (!new URL(request.url).searchParams.get("before")) return page([message("m1")], "m1");
        asks += 1;
        if (asks === 1) return problem(503, "kernel.unavailable");
        return new Promise<Answer>((resolve) => {
          release = resolve;
        });
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const live = await socket();
    live.open();

    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    const failed = await screen.findByText("Earlier messages couldn't be loaded.");
    expect(screen.getByText("Words of m1")).toBeInTheDocument();
    await user.click(within(failed.closest("[role=alert]") as HTMLElement).getByRole("button", { name: "Try again" }));
    await waitFor(() => {
      expect(asks).toBe(2);
    });
    live.hear({ type: "message.new", channel: "general", message: message("m9") });
    expect(await screen.findByText("Words of m9")).toBeInTheDocument();
    act(() => {
      release(page([message("m0")]));
    });
    expect(await screen.findByText("Words of m0")).toBeInTheDocument();
    expect(screen.getByText("Words of m1")).toBeInTheDocument();
    expect(screen.getByText("Words of m9")).toBeInTheDocument();
    expect(screen.queryByText("Earlier messages couldn't be loaded.")).toBeNull();
  });
});

describe("the Channels screen", () => {
  function channel(slug: string, given: Partial<AdminChannel> = {}): AdminChannel {
    return {
      id: `id-${slug}`,
      slug,
      topic: null,
      position: 0,
      read: "everyone",
      post: "members",
      read_roles: [],
      post_roles: [],
      slow_seconds: 0,
      announces: [],
      archived: false,
      messages: 4,
      ...given,
    };
  }
  const listed = {
    items: [
      channel("announcements", { post: "roles", post_roles: ["artist"], announces: ["discography.release"] }),
      channel("general", { position: 1, topic: "Talk about anything" }),
      channel("old", { archived: true, messages: 12 }),
    ],
    announceable: [
      { type: "discography.release", label: "Music" },
      { type: "blog.post", label: "Blog" },
    ],
  };
  const CHANNELS = "/api/community/admin/channels";
  const staff = testUser({ name: "Staff", roles: ["member", "editor"], second_factor: true, permissions: [MANAGE] });

  it("lists the channels with their kind and who posts, and moves one down", async () => {
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [`PUT ${CHANNELS}/order`]: { status: 200, body: { ...listed, items: [listed.items[1], listed.items[0], listed.items[2]] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    const list = await screen.findByRole("list", { name: "Channels, in order" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("#announcements");
    expect(rows[0]).toHaveTextContent("Posts by itself");
    expect(rows[0]).toHaveTextContent("The collective only");
    expect(rows[1]).toHaveTextContent("Chat");
    expect(rows[1]).toHaveTextContent("Signed-in members");
    expect(screen.getByText("#old")).toBeInTheDocument();
    expect(screen.getByText("12 messages")).toBeInTheDocument();
    expect(screen.queryByText("Community settings")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Move #announcements down" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/order`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/order`)[0])).toEqual({ ids: ["id-general", "id-announcements"] });
  });

  it("opens a new channel, saves an edit, archives one and restores one", async () => {
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [`POST ${CHANNELS}`]: { status: 201, body: channel("art") },
      [`PUT ${CHANNELS}/id-general`]: { status: 200, body: channel("general") },
      [`POST ${CHANNELS}/id-general/archive`]: { status: 200, body: channel("general", { archived: true }) },
      [`POST ${CHANNELS}/id-old/restore`]: { status: 200, body: channel("old") },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    await user.click(await screen.findByRole("button", { name: "New channel" }));
    let dialog = await screen.findByRole("dialog", { name: "New channel" });
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "Art");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Who can post" }), "roles");
    await user.type(within(dialog).getByRole("textbox", { name: "The roles that post in it" }), "artist, moderator");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Slow mode: time between someone's messages" }), "60");
    await user.click(within(dialog).getByRole("checkbox", { name: "Something new in Music" }));
    await user.click(within(dialog).getByRole("button", { name: "Open the channel" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(await json(sentTo(sent, "POST", CHANNELS)[0])).toEqual({
      slug: "art",
      topic: null,
      read: "everyone",
      post: "roles",
      read_roles: [],
      post_roles: ["artist", "moderator"],
      slow_seconds: 60,
      announces: ["discography.release"],
    });

    await user.click(screen.getByRole("button", { name: "Edit #general" }));
    dialog = await screen.findByRole("dialog", { name: "Edit channel" });
    expect(within(dialog).getByRole("textbox", { name: "Topic" })).toHaveValue("Talk about anything");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Who can read" }), "members");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/id-general`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/id-general`)[0])).toMatchObject({ slug: "general", read: "members", topic: "Talk about anything" });

    await user.click(screen.getByRole("button", { name: "Edit #general" }));
    dialog = await screen.findByRole("dialog", { name: "Edit channel" });
    await user.click(within(dialog).getByRole("button", { name: "Archive channel" }));
    await waitFor(() => {
      expect(sentTo(sent, "POST", `${CHANNELS}/id-general/archive`)).toHaveLength(1);
    });

    await user.click(screen.getByRole("button", { name: "Restore #old" }));
    await waitFor(() => {
      expect(sentTo(sent, "POST", `${CHANNELS}/id-old/restore`)).toHaveLength(1);
    });
  });

  it("shows a name the server refuses beside its field", async () => {
    routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [`POST ${CHANNELS}`]: problem(409, "community.slug_taken", { detail: "Another channel is called general." }),
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    await user.click(await screen.findByRole("button", { name: "New channel" }));
    const dialog = await screen.findByRole("dialog", { name: "New channel" });
    await user.type(within(dialog).getByRole("textbox", { name: "Name" }), "general");
    await user.click(within(dialog).getByRole("button", { name: "Open the channel" }));
    expect(await within(dialog).findByText("Another channel is called general.")).toBeInTheDocument();
  });

  it("moves the channel dragged, by its id, though the list changed during the drag", async () => {
    const four = {
      ...listed,
      items: [channel("a"), channel("b", { position: 1 }), channel("c", { position: 2 }), channel("d", { position: 3 }), channel("old", { archived: true })],
    };
    let reads = 0;
    const sent = routed({
      [`GET ${CHANNELS}`]: () => {
        reads += 1;
        return { status: 200, body: reads === 1 ? four : { ...four, items: four.items.slice(1, 4).concat(channel("old")) } };
      },
      [`POST ${CHANNELS}/id-old/restore`]: { status: 200, body: channel("old") },
      [`PUT ${CHANNELS}/order`]: { status: 200, body: four },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    const list = await screen.findByRole("list", { name: "Channels, in order" });
    const row = (slug: string) => within(list).getAllByRole("listitem").find((each) => each.textContent.includes(`#${slug}`)) as HTMLElement;
    fireEvent.dragStart(row("b"), { dataTransfer: { setData: () => undefined, effectAllowed: "" } });
    await user.click(screen.getByRole("button", { name: "Restore #old" }));
    await waitFor(() => {
      expect(within(list).queryByText("#a")).toBeNull();
    });
    fireEvent.dragOver(row("d"));
    fireEvent.drop(row("d"));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/order`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/order`)[0])).toEqual({ ids: ["id-c", "id-d", "id-b", "id-old"] });
  });

  it("shows a stored role the list leaves out, so it can be taken off", async () => {
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: { ...listed, items: [channel("general", { read: "roles", read_roles: ["member"] })] } },
      "GET /api/auth/admin/roles": {
        status: 200,
        body: { roles: [{ id: "member", name: "Member", builtin: true, permissions: [] }, { id: "artist", name: "Artist", builtin: true, permissions: [] }] },
      },
      [`PUT ${CHANNELS}/id-general`]: { status: 200, body: channel("general") },
    });
    const user = userEvent.setup();
    renderApp({
      path: "/admin/community",
      modules: [community],
      session: testUser({ name: "Staff", roles: ["member", "admin"], second_factor: true, permissions: [MANAGE, "auth.user.manage"] }),
    });

    await user.click(await screen.findByRole("button", { name: "Edit #general" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit channel" });
    const stored = await within(dialog).findByRole("checkbox", { name: "Member" });
    expect(stored).toBeChecked();
    await user.click(stored);
    await user.click(within(dialog).getByRole("checkbox", { name: "Artist" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/id-general`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/id-general`)[0])).toMatchObject({ read_roles: ["artist"] });
  });

  it("lets a save that ends late close only its own dialog", async () => {
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [`PUT ${CHANNELS}/id-general`]: () =>
        new Promise<Answer>((resolve) => {
          finish = resolve;
        }),
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    await user.click(await screen.findByRole("button", { name: "Edit #general" }));
    let dialog = await screen.findByRole("dialog", { name: "Edit channel" });
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Edit #announcements" }));
    dialog = await screen.findByRole("dialog", { name: "Edit channel" });
    expect(within(dialog).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
    act(() => {
      finish({ status: 200, body: channel("general") });
    });
    expect(await screen.findByText("#general is saved.")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Edit channel" })).toBeInTheDocument();
    expect(within(screen.getByRole("dialog", { name: "Edit channel" })).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
  });

  it("says when the sign-up mode can't be read, with a retry", async () => {
    let reads = 0;
    routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [OVERVIEW]: () => {
        reads += 1;
        return reads === 1 ? problem(503, "kernel.unavailable") : overview([], { sign_up: "closed" });
      },
      "GET /api/kernel/admin/settings/community": {
        status: 200,
        body: { version: 2, values: { hold_new_member_links: true, new_member_days: 7, hold_repeats: true, badges: ["artist"], member_badge: "Fan" } },
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: testUser({ name: "Owner", roles: ["member", "admin"], second_factor: true, permissions: [MANAGE, "kernel.settings.manage"] }) });

    const failed = await screen.findByText("The sign-up mode couldn't be loaded.");
    expect(screen.queryByText("Reading the sign-up mode…")).toBeNull();
    await user.click(within(failed.closest("[role=alert]") as HTMLElement).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/Nobody can make an account: sign-up is closed\./)).toBeInTheDocument();
  });

  it("names the sign-up mode and saves community's settings through the kernel", async () => {
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [OVERVIEW]: overview([], { sign_up: "invite" }),
      "GET /api/kernel/admin/settings/community": {
        status: 200,
        body: { version: 2, values: { hold_new_member_links: true, new_member_days: 7, hold_repeats: true, badges: ["artist"], member_badge: "Fan" } },
      },
      "PUT /api/kernel/admin/settings/community": { status: 200, body: { version: 3, changed: ["hold_repeats"], merged: [] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: testUser({ name: "Owner", roles: ["member", "admin"], second_factor: true, permissions: [MANAGE, "kernel.settings.manage"] }) });

    expect(await screen.findByText(/Only someone with an invite can make an account\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Change it in Settings › Site" })).toHaveAttribute("href", "/admin/settings");
    expect(screen.getByText("Until they've been around for 7 days.")).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: /Repeated messages wait for a moderator/ }));
    await user.click(await screen.findByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", "/api/kernel/admin/settings/community")).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", "/api/kernel/admin/settings/community")[0])).toEqual({ version: 2, changes: { hold_repeats: false } });
  });
});
