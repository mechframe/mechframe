/**
 * community's web (`dev plans/contracts/community.md` §2, The web, and §9's web list): the
 * Community page as the board draws a visitor's view, a locked channel and its offers,
 * posting with Enter, the @mention picker, slow mode, the unverified line, what the live
 * socket hears, held, edit and delete on the reader's own, Report, a thread, the unread
 * counts and the "New" line (`community-unread.md` §2), the pinned messages
 * (`community-pins.md` §2), and the
 * Channels screen's order, new, edit, archive, restore and settings (Direct messages' switch
 * among them). Direct messages' own are in `dms.test.tsx`. Every answer comes
 * from a fetch that answers by method and path; the socket is a fake the test opens and
 * speaks through.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { defineModule } from "@/kernel";
import { dragRow, renderApp, testUser } from "@/kernel/testing";

import type { AdminChannel, ChannelCard, Community, MessageView, Messages, PinView } from "../../web/api";
import { typingWords } from "../../web/live";
import community from "../../web/module.web";
import { newLineAt } from "../../web/reads";
import { fromMentions, initials, mentionAt, sentLength, toMentions, whenWords } from "../../web/words";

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
    unread: null,
    pins: 0,
    can_pin: false,
    ...given,
  };
}

function overview(channels: ChannelCard[], given: Partial<Community> = {}): Answer {
  const body: Community = {
    channels,
    artists: [{ id: "b2222222-2222-4222-8222-222222222222", name: "J Tone", badge: "Artist", page: null }],
    fans: 120,
    online: { people: [], count: 3 },
    sign_up: "open",
    lead: "Talk with other members, live.",
    messages_lead: "Talk one to one with other members.",
    some_post: "Only some members can post here.",
    timed_out_until: null,
    // 0.1.x's tests run with direct messages off, as the board's 0.1.x states do.
    direct_messages: false,
    ...given,
  };
  return { status: 200, body };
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

const page = (items: MessageView[], before: string | null = null, start: Messages["new_from"] = null): Answer => ({
  status: 200,
  body: { items, before, new_from: start },
});
/** Where the unread messages start: at `one`, as the server says it. */
const from = (one: MessageView): Messages["new_from"] => ({ id: one.id, at: one.at });
/** A page's place, as the server writes one: microseconds since 1970, then a message id in hex. */
const place = (n: number) => `${String(1_764_000_000_000_000 + n)}.${n.toString(16).padStart(32, "0")}`;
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
    // 0.2.1's words mark each mention with its account (DM2).
    expect(fromMentions(`Hey <@${ANA}>`, `<p>Hey <span class="mention" data-account="${ANA}">@Ana</span></p>`)).toEqual({ text: "Hey @Ana", mentions });
    expect(mentionAt("Hey @an", 7)).toEqual({ start: 4, query: "an" });
    expect(mentionAt("mail@an", 7)).toBeNull();
    // "@an" typed in front of "abel": not a name being typed (CodeRabbit on #214).
    expect(mentionAt("@anabel", 3)).toBeNull();
    expect(mentionAt("@an abel", 3)).toEqual({ start: 0, query: "an" });
    expect(sentLength("😀😀", [])).toBe(2);
    expect(typingWords(["Ana"])).toBe("Ana is typing…");
    expect(typingWords(["Ana", "Bo"])).toBe("Ana and Bo are typing…");
    expect(typingWords(["Ana", "Bo", "Cy"])).toBe("Several people are typing…");
  });
});

describe("a name's initials", () => {
  it("takes whole characters, not halves of one (CodeRabbit on #218)", () => {
    expect(initials("J Tone")).toBe("JT");
    expect(initials("Vibrant Mindz")).toBe("VM");
    expect(initials("𐐨 Lane")).toBe("𐐀L");
    expect(initials("𐐨𐐩")).toBe("𐐀𐐁");
    expect(initials("  ")).toBe("");
  });
});

describe("the Community page", () => {
  const announcements = card("announcements", { post: "roles", announces: ["discography.release", "blog.post"], topic: "What's new" });
  const general = card("general", { topic: "Talk about anything" });
  const vip = card("vip", { can_read: false, offers: [{ module: "shop", label: "See the plans", link: "/shop/plans" }] });
  const release = message("m1", {
    author: { id: null, name: "Test Site", badge: "Automatic", page: null },
    html: null,
    card: { heading: "New release", title: "Catalyst", line: "Album, 2026", image: null, path: "/music/catalyst" },
  });

  it("says its line and who posts in the site's own words, when its code gives them", async () => {
    routed({
      [OVERVIEW]: overview([announcements], { lead: "Talk shop with the crew. Free to join.", some_post: "Only the crew posts here." }),
      [messagesOf("announcements")]: page([release]),
    });
    renderApp({ path: "/community", modules: [community] });

    expect(await screen.findByText("Talk shop with the crew. Free to join.")).toBeInTheDocument();
    expect(screen.getByText("Only the crew posts here. New releases and posts appear by themselves.")).toBeInTheDocument();
    expect(document.querySelector('meta[name="description"]')).toHaveAttribute("content", "Talk shop with the crew. Free to join.");
  });

  it("draws its heading alone while it reads, then the rest at once under the same one (VM Website's WD5)", async () => {
    let answer: (given: Answer) => void = () => undefined;
    routed({ [OVERVIEW]: () => new Promise<Answer>((done) => (answer = done)), [messagesOf("general")]: page([]) });
    renderApp({ path: "/community", modules: [community] });
    const heading = await screen.findByRole("heading", { level: 1, name: "Community" });
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Join free" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Chat" })).not.toBeInTheDocument();

    act(() => {
      answer(overview([general]));
    });
    expect(await screen.findByText("Talk with other members, live.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Chat" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Join free" })[0]).toBeInTheDocument();
    expect(screen.queryByText("Loading…")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Community" })).toBe(heading); // not drawn again: focus stays
  });

  describe.each([
    ["while it reads", () => new Promise<Answer>(() => undefined), () => screen.findByRole("heading", { level: 1, name: "Community" })],
    ["when the read fails", problem(500, "kernel.internal"), () => screen.findByRole("button", { name: "Try again" })],
  ])("the head %s", (_, answer, shows) => {
    /** The head as it stands when the page opens: the server's, or the page's the reader came from. */
    const standing = (path: string, title: string, description: string) => {
      for (const left of document.head.querySelectorAll('meta[name="description"], link[rel="canonical"]')) left.remove(); // an earlier test's
      document.title = title;
      const words = document.head.appendChild(document.createElement("meta"));
      words.name = "description";
      words.content = description;
      const address = document.head.appendChild(document.createElement("link"));
      address.rel = "canonical";
      address.href = `${location.origin}${path}`;
    };
    const canonical = () => document.querySelector<HTMLLinkElement>('link[rel="canonical"]')?.href;

    it("stays as the server wrote it, on the first page read (CodeRabbit on #260)", async () => {
      standing("/community", "Community · Test Site", "What the server wrote.");
      routed({ [OVERVIEW]: answer });
      renderApp({ path: "/community", modules: [community] });
      await shows();
      expect(document.title).toBe("Community · Test Site");
      expect(document.querySelector('meta[name="description"]')).toHaveAttribute("content", "What the server wrote.");
    });

    it("is Community's at once, coming from another page (VM Website's WD1)", async () => {
      standing("/contact", "Contact · Test Site", "Write to us.");
      routed({ [OVERVIEW]: answer });
      renderApp({ path: "/community", modules: [community] });
      await shows();
      await waitFor(() => {
        expect(document.title).toBe("Community · Test Site");
      });
      expect(canonical()).toBe(`${location.origin}/community`);
      expect(document.querySelector('meta[name="description"]')).toBeNull();
    });
  });

  it("shows a visitor the board's view: the heading, Join free, the channels, an announcement and who posts", async () => {
    routed({ [OVERVIEW]: overview([announcements, general, vip]), [messagesOf("announcements")]: page([release]) });
    renderApp({ path: "/community", modules: [community] });

    expect(await screen.findByRole("heading", { level: 1, name: "Community" })).toBeInTheDocument();
    expect(await screen.findByText("Talk with other members, live.")).toBeInTheDocument();
    expect((await screen.findAllByRole("link", { name: "Join free" }))[0]).toHaveAttribute("href", "/sign-up?next=%2Fcommunity");
    const channels = screen.getByRole("navigation", { name: "Channels" });
    expect(within(channels).getByRole("link", { name: "announcements" })).toHaveAttribute("aria-current", "page");
    expect(within(channels).getByRole("link", { name: "vip" })).toBeInTheDocument();
    expect(await screen.findByText("Catalyst")).toBeInTheDocument();
    expect(screen.getByText("New release").closest("a")).toHaveAttribute("href", "/music/catalyst");
    expect(screen.getByText("Only some members can post here. New releases and posts appear by themselves.")).toBeInTheDocument();
    expect(screen.getByText("J Tone")).toBeInTheDocument();
    expect(screen.getByText("120 members")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();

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
    const mine = message("m2", { author: { id: ME, name: "Me", badge: "Fan", page: null }, html: "<p>Hello there</p>", mine: true });
    const sent = routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      [postTo("general")]: { status: 201, body: mine },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    expect(await screen.findByText("No messages yet. Say hello.")).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Message #general" }), "Hello there{Enter}");
    expect(await screen.findByText("Hello there")).toBeInTheDocument();
    expect(await json(sentTo(sent, "POST", "/api/community/channels/general/messages")[0])).toEqual({ body: "Hello there", reply_to: null, thread: null });
    expect(screen.getByRole("textbox", { name: "Message #general" })).toHaveValue("");
  });

  it("looks people up after @, picks one with Enter and sends the mention as stored", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/channels/general/people": { status: 200, body: { items: [{ id: ANA, name: "Ana", badge: "Fan", page: null }] } },
      [postTo("general")]: { status: 201, body: message("m3", { mine: true }) },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    const box = await screen.findByRole("textbox", { name: "Message #general" });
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

  it("puts the caret after a picked name before the next key, not a frame later", async () => {
    // CI on #217: the caret was set in a frame, so a key typed before that frame ran had the
    // caret moved back behind it, and "hi" went as "ih". Frames asked for after the pick wait here.
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/channels/general/people": { status: 200, body: { items: [{ id: ANA, name: "Ana", badge: "Fan", page: null }] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    const box = await screen.findByRole("textbox", { name: "Message #general" });
    await user.type(box, "@an");
    await screen.findByRole("option", { name: /Ana/ });
    const frames: FrameRequestCallback[] = [];
    const held = vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
      frames.push(callback);
      return frames.length;
    });
    try {
      await user.keyboard("{Enter}");
      await user.keyboard("h");
      for (const frame of frames.splice(0)) frame(performance.now());
      await user.keyboard("i");
      expect(box).toHaveValue("@Ana hi");
    } finally {
      held.mockRestore();
    }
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
    await user.type(screen.getByRole("textbox", { name: "Message #general" }), "Again{Enter}");
    expect(await screen.findByText(/Slow mode: you can post again in (30|29) seconds\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toHaveAttribute("aria-disabled", "true");
  });

  it("tells a member who hasn't confirmed their address how to post", async () => {
    routed({ [OVERVIEW]: overview([card("general", { can_post: true })]), [messagesOf("general")]: page([]), "POST /api/community/live/ticket": TICKET });
    renderApp({ path: "/community/general", modules: [community], session: testUser({ name: "Me", verified: false }) });
    expect(await screen.findByText(/Confirm your email address to post/)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("says when a member's time-out ends in the composer's place", async () => {
    const until = "2030-01-02T15:04:00Z";
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })], { timed_out_until: until }),
      [messagesOf("general")]: page([message("m1")]),
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText(`You can't post until your time-out ends: ${whenWords(until)}.`)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    // Nor Reply, while they can't write.
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reply" })).toBeNull();
  });

  it("says a time-out before an unconfirmed address: confirming it wouldn't let them post yet", async () => {
    const until = "2030-01-02T15:04:00Z";
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })], { timed_out_until: until }),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: testUser({ name: "Me", verified: false }) });
    expect(await screen.findByText(`You can't post until your time-out ends: ${whenWords(until)}.`)).toBeInTheDocument();
    expect(screen.queryByText(/Confirm your email address to post/)).toBeNull();
  });

  it("says when a time-out that began meanwhile ends, when a send meets it", async () => {
    const until = "2030-01-02T15:04:00Z";
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      [postTo("general")]: problem(403, "kernel.timed_out", { until }),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await user.type(await screen.findByRole("textbox", { name: "Message #general" }), "Hello{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(`You can't post until your time-out ends: ${whenWords(until)}.`);
  });

  it("asks a visitor to sign in on a members' channel they can't read, with Join free beside it", async () => {
    routed({ [OVERVIEW]: overview([card("general"), card("crew", { can_read: false })]), [messagesOf("general")]: page([]) });
    renderApp({ path: "/community/crew", modules: [community] });
    expect(await screen.findByText("Sign in to read #crew.")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Sign in" }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "Join free" }).at(-1)).toHaveAttribute("href", "/sign-up?next=%2Fcommunity%2Fcrew");
  });

  it("reads the channel again once the server says it's watched: a message between the page's read and the watch", async () => {
    let reads = 0;
    const sent = routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: () => {
        reads += 1;
        return reads === 1 ? page([message("m1")]) : page([message("m1"), message("m2")]);
      },
    });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    expect(live.sent).toContainEqual({ watch: "general" });
    // m2 was sent after the page's read and before the server had the watch: no socket heard it.
    live.hear({ type: "watching", channel: "general" });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    // Said of a channel no longer on screen, it reads nothing.
    await act(() => new Promise((done) => setTimeout(done, 20)));
    const now = sentTo(sent, "GET", "/api/community/channels/general/messages").length;
    live.hear({ type: "watching", channel: "art" });
    await act(() => new Promise((done) => setTimeout(done, 20)));
    expect(sentTo(sent, "GET", "/api/community/channels/general/messages")).toHaveLength(now);
  });

  it("reads the channel again after a first read still on its way when the watch is in place", async () => {
    let reads = 0;
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: () => {
        reads += 1;
        return reads === 1 ? new Promise<Answer>((done) => (finish = done)) : page([message("m1"), message("m2")]);
      },
    });
    renderApp({ path: "/community/general", modules: [community] });
    const live = await socket();
    live.open();
    await waitFor(() => {
      expect(reads).toBe(1);
    });
    live.hear({ type: "watching", channel: "general" });
    act(() => {
      finish(page([message("m1")])); // answered before m2 was sent
    });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
  });

  it("reads an open thread again too once the watch is in place", async () => {
    let reads = 0;
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": () => {
        reads += 1;
        const first = message("r1", { thread_id: "m1" });
        return { status: 200, body: { channel: "general", root, items: reads === 1 ? [first] : [first, message("r2", { thread_id: "m1" })] } };
      },
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community] });
    const thread = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(thread).findByText("Words of r1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    live.hear({ type: "watching", channel: "general" });
    expect(await within(thread).findByText("Words of r2")).toBeInTheDocument();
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

    live.hear({ type: "typing", channel: "general", id: "b9", name: "Bo", thread: null });
    live.hear({ type: "typing", channel: "general", id: "b8", name: "Bo", thread: null });
    // Two people called Bo: each is someone typing (CodeRabbit on #214).
    expect(screen.getByText("Bo and Bo are typing…")).toBeInTheDocument();
    live.hear({ type: "message.new", channel: "general", message: message("m9", { author: { id: "b9", name: "Bo", badge: "Fan", page: null } }) });
    expect(await screen.findByText("Words of m9")).toBeInTheDocument();
    expect(screen.getByText("Bo is typing…")).toBeInTheDocument();
    live.hear({ type: "message.changed", channel: "general", message: message("m9", { html: "<p>Fixed it</p>", edited: true }) });
    expect(await screen.findByText("Fixed it")).toBeInTheDocument();
    live.hear({ type: "message.gone", channel: "general", id: "m9" });
    await waitFor(() => {
      expect(screen.queryByText("Fixed it")).toBeNull();
    });
    live.hear({
      type: "online",
      people: [
        { id: ANA, name: "Ana", badge: "Fan", page: null },
        { id: "b9", name: "Bo", badge: "Fan", page: null },
      ],
      count: 2,
    });
    expect(screen.getByText("2 online now")).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Online" })).getByText("Bo")).toBeInTheDocument();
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
      author: { id: ME, name: "Me", badge: "Fan", page: null },
      html: `<p>Hey <span class="mention">@Ana</span></p>`,
      source: `Hey <@${ANA}>`,
      mine: true,
    });
    const held = message("m2", { author: { id: ME, name: "Me", badge: "Fan", page: null }, mine: true, held: true });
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

  it("offers Edit on the thread's root to its writer who may post, and no Reply there (Codex on #224)", async () => {
    const root = message("m1", { author: { id: ME, name: "Me", badge: "Fan", page: null }, html: "<p>Mine</p>", mine: true, thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([root]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [message("r1", { thread_id: "m1", html: "<p>A reply</p>" })], channel: "general" } },
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });

    const thread = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(thread).findByText("A reply")).toBeInTheDocument();
    const rootItem = within(thread).getByText("Mine").closest("li") as HTMLElement;
    expect(within(rootItem).getByRole("button", { name: "Edit" })).toBeInTheDocument();
    expect(within(rootItem).queryByRole("button", { name: "Reply" })).toBeNull();
    expect(within(rootItem).queryByRole("button", { name: "Reply in thread" })).toBeNull();
  });

  it("asks a visitor to sign in to reply in a thread where nobody may join (CodeRabbit on #218)", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    const thread = { status: 200, body: { root, items: [message("r1", { thread_id: "m1" })], channel: "general" } };
    routed({
      [OVERVIEW]: overview([card("general")], { sign_up: "invite" }),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": thread,
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community] });
    const aside = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(aside).findByText(/to reply in the thread\./)).toHaveTextContent("Sign in to reply in the thread.");
    expect(within(aside).getByRole("link", { name: "Sign in" })).toBeInTheDocument();
    expect(within(aside).queryByText("Join free to reply in the thread.")).toBeNull();
  });

  it("asks a visitor to join free to reply in a thread where anyone may", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [], channel: "general" } },
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community] });
    const aside = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(aside).findByText("Join free to reply in the thread.")).toBeInTheDocument();
  });

  it("says Reconnecting… in an open thread too, which takes the messages' place on a phone (CodeRabbit on #218)", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [], channel: "general" } },
      "POST /api/community/live/ticket": problem(503, "kernel.unavailable"),
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });
    const aside = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(aside).findByRole("status")).toHaveTextContent("Reconnecting…");
  });

  it("says Reconnecting… in a thread still loading, or whose read failed (CodeRabbit's second look at #218)", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": problem(503, "kernel.unavailable"),
      "POST /api/community/live/ticket": problem(503, "kernel.unavailable"),
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });
    const aside = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(aside).findByText("The thread couldn't be loaded.")).toBeInTheDocument();
    expect(within(aside).getByRole("status")).toHaveTextContent("Reconnecting…");
  });

  it("says Reconnecting… in a thread whose read hasn't answered yet (CodeRabbit's third look at #218)", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([root]),
      // The thread's read never answers.
      "GET /api/community/messages/m1/thread": () => new Promise<Answer>(() => undefined),
      "POST /api/community/live/ticket": problem(503, "kernel.unavailable"),
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });
    const aside = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(aside).findByRole("status")).toHaveTextContent("Reconnecting…");
    expect(within(aside).queryByRole("list", { name: "Messages in the thread" })).toBeNull();
    expect(within(aside).queryByText("The thread couldn't be loaded.")).toBeNull();
  });

  it("keeps asking whether a time-out past its end has ended, till the server says so (CodeRabbit on #218)", async () => {
    const until = new Date(Date.now() + 300).toISOString();
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        // The server's clock behind this browser's: the second read still has it.
        return overview([card("general", { can_post: true })], { timed_out_until: reads <= 2 ? until : null });
      },
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText(/^You can't post until your time-out ends/)).toBeInTheDocument();
    expect(await screen.findByRole("textbox", { name: "Message #general" }, { timeout: 12_000 })).toBeInTheDocument();
    expect(reads).toBeGreaterThanOrEqual(3);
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

    await user.type(await screen.findByRole("textbox", { name: "Message #general" }), "First{Enter}");
    expect(await screen.findByText(/Slow mode: you can post again in (30|29) seconds\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toHaveAttribute("aria-disabled", "true");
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
    let answer: (found: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        if (reads === 1) return overview([card("general")]);
        return new Promise<Answer>((resolve) => {
          answer = resolve;
        });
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
    // The reconnect reads the channels again too: that read is the one to answer.
    await waitFor(() => {
      expect(reads).toBe(3);
    });
    // Not until the read newer than the refusal says it's open (CodeRabbit on #214).
    expect(second.sent).not.toContainEqual({ watch: "general" });
    act(() => {
      answer(overview([card("general")]));
    });
    await waitFor(() => {
      expect(second.sent).toContainEqual({ watch: "general" });
    });
  });

  it("keeps reading a refused channel that's still on screen while the channels can't be read", async () => {
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return reads === 1 ? overview([card("general")]) : problem(503, "kernel.unavailable");
      },
      [messagesOf("general")]: page([message("m1")]),
    });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const first = await socket();
    first.open();
    act(() => {
      first.onclose?.({ code: 4403 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    const second = await socket();
    second.open();
    await waitFor(() => {
      expect(reads).toBeGreaterThan(2);
    });
    // Open, but not watching what's on screen: not live, and the page goes on being read (CodeRabbit on #214).
    expect(second.sent).not.toContainEqual({ watch: "general" });
    expect(screen.getByText("Reconnecting…")).toBeInTheDocument();
  });

  it("holds a refusal against the channel it watched, not the one on screen now", async () => {
    let reads = 0;
    routed({
      // Only the first read answers: no read settles the refusal, so only where it points counts.
      [OVERVIEW]: () => {
        reads += 1;
        return reads === 1 ? overview([card("general"), card("art")]) : new Promise<Answer>(() => undefined);
      },
      [messagesOf("general")]: page([message("m1")]),
      [messagesOf("art")]: page([message("m2")]),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const first = await socket();
    first.open();
    first.close();
    await user.click(screen.getByRole("link", { name: /art/ }));
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    // The server refuses the watch it last heard, general's: art isn't refused.
    act(() => {
      first.onclose?.({ code: 4403 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    const second = await socket();
    second.open();
    expect(second.sent).toContainEqual({ watch: "art" });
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
    expect(await within(thread).findByText("This thread isn't here any more.")).toBeInTheDocument();
    expect(within(thread).queryByText("Words of m1")).toBeNull();
    expect(within(thread).queryByRole("textbox")).toBeNull();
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

  it("keeps words typed while a message sends, and leaves a reply chosen meanwhile", async () => {
    let done: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([message("m1"), message("m2")]),
      "POST /api/community/live/ticket": TICKET,
      [postTo("general")]: () =>
        new Promise<Answer>((resolve) => {
          done = resolve;
        }),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    const box = await screen.findByRole("textbox", { name: "Message #general" });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    const rows = within(screen.getByRole("list", { name: "Messages in #general" })).getAllByRole("listitem");
    await user.click(within(rows[0] as HTMLElement).getByRole("button", { name: "Reply" }));
    await user.type(box, "First{Enter}");
    await user.click(within(rows[1] as HTMLElement).getByRole("button", { name: "Reply" }));
    await user.type(box, " and more");
    act(() => {
      done({ status: 201, body: message("m3", { mine: true, html: "<p>First</p>" }) });
    });
    expect(await screen.findByText("First")).toBeInTheDocument();
    // What was typed after Send stays, and so does the reply chosen after it (CodeRabbit on #214).
    expect(box).toHaveValue("First and more");
    expect(screen.getByText(/Replying to Ana/)).toBeInTheDocument();
  });

  it("picks with Enter and Tab, but Shift+Enter and an input method's Enter don't pick", async () => {
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/channels/general/people": { status: 200, body: { items: [{ id: ANA, name: "Ana", badge: "Fan", page: null }] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });

    const box = await screen.findByRole("textbox", { name: "Message #general" });
    await user.type(box, "@an");
    await screen.findByRole("option", { name: /Ana/ });
    fireEvent.keyDown(box, { key: "Enter", isComposing: true });
    expect(box).toHaveValue("@an");
    await user.keyboard("{Shift>}{Enter}{/Shift}");
    expect(box).not.toHaveValue("@Ana ");
    // The caret leaves the name being typed: the picker lets it go (CodeRabbit on #214).
    await user.clear(box);
    await user.type(box, "hi @an");
    await screen.findByRole("option", { name: /Ana/ });
    (box as HTMLTextAreaElement).setSelectionRange(0, 0);
    fireEvent.select(box);
    await waitFor(() => {
      expect(screen.queryByRole("option", { name: /Ana/ })).toBeNull();
    });
  });

  it("starts the wait in both composers when one of them sends in slow mode", async () => {
    let reads = 0;
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview([card("general", { can_post: true, slow_seconds: 30, wait_seconds: reads > 1 ? 30 : 0 })]);
      },
      [messagesOf("general")]: page([root]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [], channel: "general" } },
      [postTo("general")]: { status: 201, body: message("r1", { mine: true, thread_id: "m1", html: "<p>In the thread</p>" }) },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });

    const thread = await screen.findByRole("complementary", { name: "Thread" });
    await user.type(await within(thread).findByRole("textbox", { name: "Message the thread" }), "Hi{Enter}");
    await waitFor(() => {
      expect(screen.getAllByText(/Slow mode: you can post again in (30|29) seconds\./)).toHaveLength(2);
    });
    for (const send of screen.getAllByRole("button", { name: "Send" })) expect(send).toHaveAttribute("aria-disabled", "true");
  });

  it("starts the thread composer's wait too when the channel's composer sends", async () => {
    let reads = 0;
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview([card("general", { can_post: true, slow_seconds: 30, wait_seconds: reads > 1 ? 30 : 0 })]);
      },
      [messagesOf("general")]: page([root]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [], channel: "general" } },
      [postTo("general")]: { status: 201, body: message("m2", { mine: true, html: "<p>In the channel</p>" }) },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });

    const thread = await screen.findByRole("complementary", { name: "Thread" });
    await within(thread).findByRole("textbox", { name: "Message the thread" });
    await user.type(screen.getByRole("textbox", { name: "Message #general" }), "Hi{Enter}");
    await waitFor(() => {
      expect(within(thread).getByText(/Slow mode: you can post again in (30|29) seconds\./)).toBeInTheDocument();
    });
    expect(within(thread).getByRole("button", { name: "Send" })).toHaveAttribute("aria-disabled", "true");
  });

  it("keeps the earlier messages it loaded when the page is read again, and drops one deleted meanwhile", async () => {
    let older: (answer: Answer) => void = () => undefined;
    let reads = 0;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        const before = new URL(request.url).searchParams.get("before");
        if (before === place(1)) return page([message("m0")]);
        if (before === place(3)) {
          return new Promise<Answer>((resolve) => {
            older = resolve;
          });
        }
        reads += 1;
        return page([message("m3")], place(3));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();
    const live = await socket();
    live.open();

    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    live.hear({ type: "message.gone", channel: "general", id: "m1" });
    act(() => {
      older(page([message("m1"), message("m2")], place(1)));
    });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    // m1 went while its page was on the way: it stays gone (CodeRabbit on #214).
    expect(screen.queryByText("Words of m1")).toBeNull();

    // A reconnect reads the page again, and as far back as the reader had loaded.
    live.close();
    act(() => {
      live.onclose?.({ code: 1012 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    (await socket()).open();
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    expect(screen.getByText("Words of m3")).toBeInTheDocument();
  });

  it("lets a read cancelled for a newer one write nothing when its old answer comes (CodeRabbit on #281)", async () => {
    let reads = 0;
    let earlier = 0;
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        if (new URL(request.url).searchParams.get("before") === place(5)) {
          earlier += 1;
          // The second read of the earlier page is the newer read's: m3 was edited before it.
          return page([message("m3", earlier === 2 ? { html: "<p>Better words</p>", edited: true } : {})], place(3));
        }
        reads += 1;
        if (reads === 2) {
          return new Promise<Answer>((resolve) => {
            finish = resolve;
          });
        }
        return page([message("m5")], place(5));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m5")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();
    const live = await socket();
    live.open();
    // A: read again, its answer held.
    live.hear({ type: "watching", channel: "general" });
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    // B: read again while A is on its way, which cancels A, and B finishes first.
    live.hear({ type: "watching", channel: "general" });
    expect(await screen.findByText("Better words")).toBeInTheDocument();
    // A's answer comes after all, and it reads on down to the earlier page: older words.
    act(() => {
      finish(page([message("m5")], place(5)));
    });
    await act(() => new Promise((done) => setTimeout(done, 30)));
    // Cancelled, it read no earlier page (cubic on #281): B's alone.
    expect(earlier).toBe(2);
    expect(screen.getByText("Better words")).toBeInTheDocument();
    expect(screen.queryByText("Words of m3")).toBeNull();
  });

  it("lets a newer read left before it's answered still land, after the one it replaced came late (CodeRabbit on #281)", async () => {
    let reads = 0;
    let first: (answer: Answer) => void = () => undefined;
    let second: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general"), card("art")]),
      [messagesOf("general")]: () => {
        reads += 1;
        if (reads === 1) return page([message("m5")]);
        return new Promise<Answer>((resolve) => {
          if (reads === 2) first = resolve;
          if (reads === 3) second = resolve;
        });
      },
      [messagesOf("art")]: page([message("a1")]),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m5")).toBeInTheDocument();
    const live = await socket();
    live.open();
    // A, then B, which cancels A.
    live.hear({ type: "watching", channel: "general" });
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    live.hear({ type: "watching", channel: "general" });
    await waitFor(() => {
      expect(reads).toBe(3);
    });
    // A's answer comes late, while B is still on its way.
    act(() => {
      first(page([message("m5", { html: "<p>Old words</p>" })]));
    });
    await act(() => new Promise((done) => setTimeout(done, 30)));
    // Replaced, A's answer is thrown away (cubic on #281).
    expect(screen.queryByText("Old words")).toBeNull();
    expect(screen.getByText("Words of m5")).toBeInTheDocument();
    // The reader leaves before B is answered, and B lands all the same.
    const channels = screen.getByRole("navigation", { name: "Channels" });
    await user.click(within(channels).getByRole("link", { name: "art" }));
    expect(await screen.findByText("Words of a1")).toBeInTheDocument();
    act(() => {
      second(page([message("m5", { html: "<p>New words</p>", edited: true })]));
    });
    await act(() => new Promise((done) => setTimeout(done, 30)));
    await user.click(within(channels).getByRole("link", { name: "general" }));
    expect(await screen.findByText("New words")).toBeInTheDocument();
    expect(screen.queryByText("Old words")).toBeNull();
    expect(reads).toBe(4);
  });

  it("lets a channel's read left before it's answered still land, for coming back to it (cubic on #281)", async () => {
    let reads = 0;
    const held: ((answer: Answer) => void)[] = [];
    routed({
      [OVERVIEW]: overview([card("general"), card("art")]),
      [messagesOf("general")]: () => {
        reads += 1;
        return new Promise<Answer>((resolve) => {
          held.push(resolve);
        });
      },
      [messagesOf("art")]: page([message("a1")]),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    await waitFor(() => {
      expect(reads).toBe(1);
    });
    const channels = await screen.findByRole("navigation", { name: "Channels" });
    await user.click(within(channels).getByRole("link", { name: "art" }));
    expect(await screen.findByText("Words of a1")).toBeInTheDocument();
    act(() => {
      held[0]?.(page([message("g1")]));
    });
    await act(() => new Promise((done) => setTimeout(done, 30)));
    await user.click(within(channels).getByRole("link", { name: "general" }));
    // The first read's answer is there while the second is on its way.
    expect(await screen.findByText("Words of g1")).toBeInTheDocument();
    expect(reads).toBe(2);
  });

  it("keeps earlier messages loaded while the page is read again", async () => {
    let fromFive = 0;
    let finish: (answer: Answer) => void = () => undefined;
    let reads = 0;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        const before = new URL(request.url).searchParams.get("before");
        if (before === place(5)) {
          fromFive += 1;
          if (fromFive === 1) return page([message("m3"), message("m4")], place(3));
          return new Promise<Answer>((resolve) => {
            finish = resolve;
          });
        }
        if (before === place(3)) return page([message("m1"), message("m2")], place(1));
        if (before === place(1)) return page([message("m0")]);
        reads += 1;
        return page([message("m5"), message("m6")], place(5));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m6")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();

    // A reconnect reads the page again; while it reads back, the reader loads earlier still.
    live.close();
    act(() => {
      live.onclose?.({ code: 1012 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    (await socket()).open();
    await waitFor(() => {
      expect(fromFive).toBe(2);
    });
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    act(() => {
      finish(page([message("m3"), message("m4", { html: "<p>m4, read again</p>" })], place(3)));
    });
    // The read again has landed, and doesn't put back its older picture over what loaded meanwhile (CodeRabbit on #214).
    expect(await screen.findByText("m4, read again")).toBeInTheDocument();
    expect(reads).toBe(2);
    expect(screen.getByText("Words of m1")).toBeInTheDocument();
    expect(screen.getByText("Words of m3")).toBeInTheDocument();
  });

  it("keeps a message gone however many go while earlier messages load", async () => {
    let older: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        if (new URL(request.url).searchParams.get("before") === place(3)) {
          return new Promise<Answer>((resolve) => {
            older = resolve;
          });
        }
        return page([message("m3")], place(3));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    live.hear({ type: "message.gone", channel: "general", id: "m1" });
    for (let n = 0; n < 200; n += 1) live.hear({ type: "message.gone", channel: "general", id: `other-${String(n)}` });
    act(() => {
      older(page([message("m1"), message("m2")], place(1)));
    });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    // 201 went while it loaded: the first is still gone (CodeRabbit on #214).
    expect(screen.queryByText("Words of m1")).toBeNull();
  });

  it("keeps the deletes it heard while a slow earlier page loads, whenever the cache collects", async () => {
    let older: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        if (new URL(request.url).searchParams.get("before") === place(3)) {
          return new Promise<Answer>((resolve) => {
            older = resolve;
          });
        }
        return page([message("m3")], place(3));
      },
    });
    const user = userEvent.setup();
    const { queryClient } = renderApp({ path: "/community/general", modules: [community] });
    // As the app's cache does, though sooner: what nothing watches is collected (CodeRabbit on #214).
    queryClient.setDefaultOptions({ queries: { ...queryClient.getDefaultOptions().queries, gcTime: 20 } });
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    live.hear({ type: "message.gone", channel: "general", id: "m1" });
    await act(async () => {
      await new Promise((done) => setTimeout(done, 120));
    });
    act(() => {
      older(page([message("m1"), message("m2")], place(1)));
    });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    expect(screen.queryByText("Words of m1")).toBeNull();
  });

  it("keeps an edit heard while the page is read again", async () => {
    let fromFive = 0;
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        const before = new URL(request.url).searchParams.get("before");
        if (before === place(5)) {
          fromFive += 1;
          if (fromFive === 1) return page([message("m3"), message("m4")], place(3));
          return new Promise<Answer>((resolve) => {
            finish = resolve;
          });
        }
        return page([message("m5"), message("m6")], place(5));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m6")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();

    live.close();
    act(() => {
      live.onclose?.({ code: 1012 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    const again = await socket();
    again.open();
    await waitFor(() => {
      expect(fromFive).toBe(2);
    });
    // m3 is edited while its page is read again, and the read answers with the words from before.
    again.hear({ type: "message.changed", channel: "general", message: message("m3", { html: "<p>Edited m3</p>", edited: true }) });
    expect(await screen.findByText("Edited m3")).toBeInTheDocument();
    act(() => {
      finish(page([message("m3"), message("m4", { html: "<p>m4, read again</p>" })], null));
    });
    // The read again has landed, and what the socket said meanwhile stays (CodeRabbit on #214).
    expect(await screen.findByText("m4, read again")).toBeInTheDocument();
    expect(screen.getByText("Edited m3")).toBeInTheDocument();
    expect(screen.queryByText("Words of m3")).toBeNull();
  });

  it("offers earlier messages, not 'no messages', when a page has none to show but more before it", async () => {
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([], place(3)),
    });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByRole("button", { name: "Earlier messages" })).toBeInTheDocument();
    // The newest rows were announcements of things gone: there's more before them (CodeRabbit on #214).
    expect(screen.queryByText("No messages yet.")).toBeNull();
  });

  it("keeps a thread's count heard while the page is read again", async () => {
    let fromFive = 0;
    let finish: (answer: Answer) => void = () => undefined;
    const last = new Date().toISOString();
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        const before = new URL(request.url).searchParams.get("before");
        if (before === place(5)) {
          fromFive += 1;
          if (fromFive === 1) return page([message("m3", { thread: { count: 1, last_at: last } }), message("m4")], place(3));
          return new Promise<Answer>((resolve) => {
            finish = resolve;
          });
        }
        return page([message("m5"), message("m6")], place(5));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m6")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("1 reply")).toBeInTheDocument();

    live.close();
    act(() => {
      live.onclose?.({ code: 1012 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    const again = await socket();
    again.open();
    await waitFor(() => {
      expect(fromFive).toBe(2);
    });
    again.hear({ type: "thread.changed", channel: "general", id: "m3", count: 2, last_at: last });
    expect(await screen.findByText("2 replies")).toBeInTheDocument();
    act(() => {
      finish(page([message("m3", { thread: { count: 1, last_at: last } }), message("m4", { html: "<p>m4, read again</p>" })], null));
    });
    expect(await screen.findByText("m4, read again")).toBeInTheDocument();
    // The count heard meanwhile stays (CodeRabbit on #214).
    expect(screen.getByText("2 replies")).toBeInTheDocument();
  });

  it("keeps the furthest place back when earlier messages answer after the page was read again", async () => {
    let older: (answer: Answer) => void = () => undefined;
    let fromFive = 0;
    const asked: (string | null)[] = [];
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        const before = new URL(request.url).searchParams.get("before");
        asked.push(before);
        if (before === place(5)) {
          fromFive += 1;
          // The second time, the read again reaches further back than Earlier messages will.
          return fromFive === 1 ? page([message("m3"), message("m4")], place(3)) : page([message("m1"), message("m2"), message("m3"), message("m4")], place(0));
        }
        if (before === place(3)) {
          return new Promise<Answer>((resolve) => {
            older = resolve;
          });
        }
        if (before === place(0)) return page([message("m00")]);
        return page([message("m5"), message("m6")], place(5));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m6")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));

    live.close();
    act(() => {
      live.onclose?.({ code: 1012 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    (await socket()).open();
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    act(() => {
      older(page([message("m1"), message("m2")], place(1)));
    });
    await user.click(await screen.findByRole("button", { name: "Earlier messages" }));
    // It goes on from the place the read again reached, not back to where the late answer stopped (CodeRabbit on #214).
    expect(await screen.findByText("Words of m00")).toBeInTheDocument();
    expect(asked).not.toContain(place(1));
  });

  it("lets a member send again at once when slow mode is turned off", async () => {
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview([card("general", { can_post: true, slow_seconds: reads > 2 ? 0 : 30, wait_seconds: reads === 2 ? 30 : 0 })]);
      },
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
      [postTo("general")]: { status: 201, body: message("m2", { mine: true, html: "<p>First</p>" }) },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await user.type(await screen.findByRole("textbox", { name: "Message #general" }), "First{Enter}");
    expect(await screen.findByText(/Slow mode: you can post again in/)).toBeInTheDocument();
    const live = await socket();
    live.open();
    live.hear({ type: "channels.changed" });
    await waitFor(() => {
      expect(reads).toBe(3);
    });
    // An admin turned slow mode off: the wait it had is over (CodeRabbit on #214).
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Send" })).not.toHaveAttribute("aria-disabled");
    });
  });

  it("counts slow mode's wait from when it began in a composer that sat idle", async () => {
    let clock = 1_800_000_000_000;
    vi.spyOn(Date, "now").mockImplementation(() => clock);
    let reads = 0;
    const root = message("m1", { thread: { count: 1, last_at: new Date(clock).toISOString() } });
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview([card("general", { can_post: true, slow_seconds: 30, wait_seconds: reads > 1 ? 30 : 0 })]);
      },
      [messagesOf("general")]: page([root]),
      "POST /api/community/live/ticket": TICKET,
      "GET /api/community/messages/m1/thread": { status: 200, body: { root, items: [], channel: "general" } },
      [postTo("general")]: { status: 201, body: message("m2", { mine: true, html: "<p>In the channel</p>" }) },
    });
    const user = userEvent.setup();
    try {
      renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });
      const thread = await screen.findByRole("complementary", { name: "Thread" });
      await within(thread).findByRole("textbox", { name: "Message the thread" });
      clock += 60_000; // the thread's composer sits a minute
      await user.type(screen.getByRole("textbox", { name: "Message #general" }), "Hi{Enter}");
      await waitFor(() => {
        expect(within(thread).getByRole("button", { name: "Send" })).toHaveAttribute("aria-disabled", "true");
      });
      // From when the wait began, not from the idle composer's last tick (CodeRabbit on #214).
      expect(within(thread).getByText(/Slow mode: you can post again in 30 seconds\./)).toBeInTheDocument();
    } finally {
      vi.restoreAllMocks();
    }
  });

  it("keeps the page and its words when reading the channels again fails", async () => {
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return reads === 1 ? overview([card("general", { can_post: true })]) : problem(503, "kernel.unavailable");
      },
      [messagesOf("general")]: page([message("m1")]),
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    const box = await screen.findByRole("textbox", { name: "Message #general" });
    await user.type(box, "half a thought");
    const live = await socket();
    live.open();
    live.hear({ type: "channels.changed" });
    expect(await screen.findByText("The community couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Message #general" })).toHaveValue("half a thought");
  });

  it("puts a message let through in its place in time, and drops a deleted root's last reply's placeholder", async () => {
    const early = new Date(Date.now() - 60_000).toISOString();
    const late = new Date().toISOString();
    const placeholder = message("m0", { author: null, html: null, at: early, thread: { count: 1, last_at: late } });
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([placeholder, message("m2", { at: late })]),
    });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    const live = await socket();
    live.open();
    live.hear({ type: "message.new", channel: "general", message: message("m1", { at: new Date(Date.now() - 30_000).toISOString() }) });
    await waitFor(() => {
      expect(within(screen.getByRole("list", { name: "Messages in #general" })).getAllByRole("listitem").map((each) => each.id)).toEqual([
        "message-m0",
        "message-m1",
        "message-m2",
      ]);
    });
    live.hear({ type: "thread.changed", channel: "general", id: "m0", count: 0, last_at: null });
    await waitFor(() => {
      expect(screen.queryByText("This message was deleted.")).toBeNull();
    });
  });

  it("stays at its newest as the foot grows, though a scroll of its own is told only then", async () => {
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(1000);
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
    routed({ [OVERVIEW]: overview([card("general")]), [messagesOf("general")]: page([message("m1")]) });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const feed = screen.getByText("Words of m1").closest(".mf-community-feed") as HTMLElement;
    resized();
    feed.scrollTop = 600; // the end: 1000 high, 400 of it in view
    fireEvent.scroll(feed);
    // The foot grows by 133, and the scroll before it is told first.
    tall = 267;
    fireEvent.scroll(feed);
    resized();
    expect(feed.scrollTop).toBe(1000);
    // The reader's own scroll away from it is theirs still.
    feed.scrollTop = 100;
    fireEvent.scroll(feed);
    tall = 200;
    resized();
    expect(feed.scrollTop).toBe(100);
    vi.restoreAllMocks();
  });

  it("starts each channel at its newest message, however far the last was scrolled", async () => {
    routed({
      [OVERVIEW]: overview([card("general"), card("art")]),
      [messagesOf("general")]: page([message("m1")]),
      [messagesOf("art")]: page([message("m5")]),
    });
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(1000);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(200);
    const scrolled = vi.spyOn(Element.prototype, "scrollTop", "set");
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const feed = screen.getByRole("list", { name: "Messages in #general" }).parentElement as HTMLElement;
    vi.spyOn(feed, "scrollTop", "get").mockReturnValue(0);
    fireEvent.scroll(feed); // read back up in #general
    scrolled.mockClear();
    await user.click(screen.getByRole("link", { name: /art/ }));
    expect(await screen.findByText("Words of m5")).toBeInTheDocument();
    // Another channel starts at its newest (CodeRabbit on #214).
    await waitFor(() => {
      expect(scrolled).toHaveBeenCalledWith(1000);
    });
    vi.restoreAllMocks();
  });

  it("offers a retry when a thread doesn't load", async () => {
    let asks = 0;
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general"), card("art")]),
      [messagesOf("general")]: page([root]),
      [messagesOf("art")]: page([message("m5")]),
      "GET /api/community/messages/m1/thread": () => {
        asks += 1;
        return asks === 1 ? problem(503, "kernel.unavailable") : { status: 200, body: { root, items: [], channel: "general" } };
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general?thread=m1", modules: [community] });
    const thread = await screen.findByRole("complementary", { name: "Thread" });
    await user.click(await within(thread).findByRole("button", { name: "Try again" }));
    await waitFor(() => {
      expect(asks).toBe(2);
    });
    expect(within(thread).queryByText(/This thread isn.t here any more/)).toBeNull();
  });

  it("keeps what's heard of a thread's replies while it's first read: a new one, an edit and a delete", async () => {
    let finish: (answer: Answer) => void = () => undefined;
    const root = message("m1", { thread: { count: 3, last_at: new Date().toISOString() } });
    const early = new Date(Date.now() - 60_000).toISOString();
    const reply = (id: string, given: Partial<MessageView> = {}) => message(id, { thread_id: "m1", at: early, ...given });
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": () => new Promise<Answer>((done) => (finish = done)),
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community] });
    const thread = await screen.findByRole("complementary", { name: "Thread" });
    const feed = await screen.findByRole("list", { name: "Messages in #general" });
    expect(await within(feed).findByText("Words of m1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    live.hear({ type: "message.new", channel: "general", message: reply("r4", { at: new Date().toISOString() }) });
    live.hear({ type: "message.changed", channel: "general", message: reply("r2", { html: "<p>Better words</p>" }) });
    live.hear({ type: "message.gone", channel: "general", id: "r3" });
    // Another thread's, heard meanwhile too: not this one's.
    live.hear({ type: "message.new", channel: "general", message: message("x1", { thread_id: "m9" }) });
    act(() => {
      // Answered before any of that.
      finish({ status: 200, body: { channel: "general", root, items: [reply("r1"), reply("r2"), reply("r3")] } });
    });
    expect(await within(thread).findByText("Words of r1")).toBeInTheDocument();
    expect(within(thread).getByText("Words of r4")).toBeInTheDocument();
    expect(within(thread).getByText("Better words")).toBeInTheDocument();
    expect(within(thread).queryByText("Words of r3")).toBeNull();
    expect(within(thread).queryByText("Words of x1")).toBeNull();
    // Replies are the thread's alone: the channel's feed has none, read again or not.
    expect(within(feed).queryByText("Words of r4")).toBeNull();
  });

  it("keeps a reply heard while the thread is read again, and out of the channel's feed", async () => {
    let finish: (answer: Answer) => void = () => undefined;
    let reads = 0;
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    const answer: Answer = { status: 200, body: { channel: "general", root, items: [message("r1", { thread_id: "m1" })] } };
    let finishPage: (answer: Answer) => void = () => undefined;
    let pages = 0;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: () => {
        pages += 1;
        return pages === 1 ? page([root]) : new Promise<Answer>((done) => (finishPage = done));
      },
      "GET /api/community/messages/m1/thread": () => {
        reads += 1;
        return reads === 1 ? answer : new Promise<Answer>((done) => (finish = done));
      },
    });
    const { queryClient } = renderApp({ path: "/community/general?thread=m1", modules: [community] });
    const thread = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(thread).findByText("Words of r1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    act(() => {
      void queryClient.invalidateQueries({ queryKey: ["community", "thread", "m1"] });
      void queryClient.invalidateQueries({ queryKey: ["community", "page", "general"] });
    });
    await waitFor(() => {
      expect([reads, pages]).toEqual([2, 2]);
    });
    live.hear({ type: "message.new", channel: "general", message: message("r2", { thread_id: "m1" }) });
    expect(await within(thread).findByText("Words of r2")).toBeInTheDocument();
    await act(async () => {
      finish(answer);
      finishPage(page([root]));
      await new Promise((done) => setTimeout(done, 50));
    });
    expect(within(thread).getByText("Words of r2")).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Messages in #general" })).queryByText("Words of r2")).toBeNull();
  });

  it("counts a reply heard in the open thread's own line", async () => {
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": { status: 200, body: { channel: "general", root, items: [message("r1", { thread_id: "m1" })] } },
    });
    renderApp({ path: "/community/general?thread=m1", modules: [community] });
    const thread = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(thread).findByText("1 reply")).toBeInTheDocument();
    const live = await socket();
    live.open();
    live.hear({ type: "message.new", channel: "general", message: message("r2", { thread_id: "m1" }) });
    live.hear({ type: "thread.changed", channel: "general", id: "m1", count: 2, last_at: new Date().toISOString() });
    expect(await within(thread).findByText("Words of r2")).toBeInTheDocument();
    expect(within(thread).getByText("2 replies")).toBeInTheDocument();
  });

  it("holds the Fire pill's place till it comes, where something on the site draws one", async () => {
    let load: (part: { default: () => ReactNode }) => void = () => undefined;
    const reacting = defineModule({
      id: "reacting",
      routes: { public: [], member: [], admin: [] },
      slots: { "content.reactions": [{ id: "row", lazy: () => new Promise((done) => (load = done)) }] },
    });
    const answers = { [OVERVIEW]: overview([card("general")]), [messagesOf("general")]: page([message("m1"), message("m2", { held: true, mine: true })]) };
    routed(answers);
    const reactive = renderApp({ path: "/community/general", modules: [community, reacting] });
    const words = await screen.findByText("Words of m1");
    const places = reactive.container.querySelectorAll(".mf-community-fire");
    // A held message has no reactions, so no place for them.
    expect(places).toHaveLength(1);
    expect(words.closest("li")).toContainElement(places[0] as HTMLElement);
    expect(places[0]).toBeEmptyDOMElement();
    await act(async () => {
      load({ default: () => <button type="button">Fire, 3</button> });
      await Promise.resolve();
    });
    expect(places[0]).toContainElement(await screen.findByRole("button", { name: "Fire, 3" }));
    reactive.unmount();

    routed(answers);
    const plain = renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    expect(plain.container.querySelector(".mf-community-fire")).toBeNull();
  });

  it("stops showing a thread that's gone when it's read again", async () => {
    let asks = 0;
    const root = message("m1", { thread: { count: 1, last_at: new Date().toISOString() } });
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true })]),
      [messagesOf("general")]: page([root]),
      "GET /api/community/messages/m1/thread": () => {
        asks += 1;
        return asks === 1 ? { status: 200, body: { root, items: [message("r1")], channel: "general" } } : problem(404, "community.not_found");
      },
      "POST /api/community/live/ticket": TICKET,
    });
    const { queryClient } = renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });
    const thread = await screen.findByRole("complementary", { name: "Thread" });
    expect(await within(thread).findByText("Words of r1")).toBeInTheDocument();
    await act(async () => {
      await queryClient.refetchQueries({ queryKey: ["community", "thread", "m1"] });
    });
    // A 404 says it's gone: what was read before isn't shown under it (CodeRabbit on #214).
    expect(await within(thread).findByText(/This thread isn.t here any more/)).toBeInTheDocument();
    expect(within(thread).queryByText("Words of r1")).toBeNull();
    expect(within(thread).queryByRole("textbox")).toBeNull();
  });

  it("reads the page again back to the oldest message it had loaded, however many came meanwhile", async () => {
    let fresh = false;
    let reads = 0;
    routed({
      [OVERVIEW]: overview([card("general")]),
      [messagesOf("general")]: (request) => {
        const before = new URL(request.url).searchParams.get("before");
        if (before === place(5)) return page([message("m3"), message("m4")], place(3));
        if (before === place(3)) return page([message("m1"), message("m2")], place(1));
        if (before === place(1)) return page([message("m0")]);
        reads += 1;
        return fresh ? page([message("m5"), message("m6")], place(5)) : page([message("m3"), message("m4")], place(3));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m4")).toBeInTheDocument();
    const live = await socket();
    live.open();
    await user.click(screen.getByRole("button", { name: "Earlier messages" }));
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();

    // Two came while the socket was away: the read again goes back to m1, not just two messages back.
    fresh = true;
    live.close();
    act(() => {
      live.onclose?.({ code: 1012 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    (await socket()).open();
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    expect(await screen.findByText("Words of m6")).toBeInTheDocument();
    expect(screen.getByText("Words of m1")).toBeInTheDocument();
    expect(screen.getByText("Words of m3")).toBeInTheDocument();
    expect(screen.queryByText("Words of m0")).toBeNull();
  });
});

describe("what's new to a member in each channel", () => {
  const readOf = (slug: string) => `/api/community/channels/${slug}/read`;
  const READ: Answer = { status: 204 };
  const at = (minute: number) => new Date(Date.UTC(2026, 11, 13, 12, minute)).toISOString();
  const channels = () => screen.getByRole("navigation", { name: "Channels" });
  const link = (name: string) => within(channels()).getByRole("link", { name });
  /** The same, once the page has drawn what the socket just said. */
  const linked = (name: string) => within(channels()).findByRole("link", { name });
  const feedOf = (slug: string) => screen.getByRole("list", { name: `Messages in #${slug}` });
  /** The feed's lines in order: each message's words, and "New" where its line is. */
  const lines = (slug: string) => within(feedOf(slug)).getAllByRole("listitem").map((each) => (each.classList.contains("mf-community-new") ? each.textContent : (each.querySelector("p")?.textContent ?? "")));

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("counts each channel up to 99+, in its link's name too, and nothing read, locked or never opened", async () => {
    routed({
      [OVERVIEW]: overview([
        card("general", { unread: 0 }),
        card("announcements", { unread: 3 }),
        card("new-music", { unread: 99 }),
        card("rap-battles", { unread: 100 }),
        card("art", { unread: null }),
        card("vip", { can_read: false, unread: null }),
      ]),
      [messagesOf("general")]: page([]),
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });

    const counted = await screen.findByRole("link", { name: "announcements, 3 unread" });
    expect(within(counted).getByText("3")).toHaveAttribute("aria-hidden", "true");
    expect(within(link("new-music, 99 unread")).getByText("99")).toBeInTheDocument();
    expect(within(link("rap-battles, more than 99 unread")).getByText("99+")).toBeInTheDocument();
    for (const name of ["general", "art", "vip"]) expect(link(name)).toBeInTheDocument();
    expect(channels().querySelectorAll("[data-unread]")).toHaveLength(3);
  });

  it("reads a channel it opens at its newest message, and draws New over the first unread till it's left", async () => {
    const [old, first, last] = [message("m1", { at: at(1) }), message("m2", { at: at(2) }), message("m3", { at: at(3) })];
    const later = message("m4", { at: at(4) });
    let reads = 0;
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 0 }), card("art", { unread: 2 })]),
      [messagesOf("general")]: page([message("g1")]),
      // Read again, the server says nothing's new: the line stays where it was (§2).
      [messagesOf("art")]: () => {
        reads += 1;
        return reads === 1 ? page([old, first, last], null, from(first)) : page([old, first, last, later]);
      },
      [`POST ${readOf("art")}`]: READ,
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    const live = await socket();
    live.open();

    await user.click(await screen.findByRole("link", { name: "art, 2 unread" }));
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("art"))).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "POST", readOf("art"))[0])).toEqual({ message: "m3" });
    await waitFor(() => {
      expect(link("art")).not.toHaveAttribute("data-unread");
    });
    expect(lines("art")).toEqual(["Words of m1", "New", "Words of m2", "Words of m3"]);

    // One that comes while they're there adds no line, nor moves it; nor does pressing the channel again.
    live.hear({ type: "message.new", channel: "art", message: later });
    live.hear({ type: "channel.count", channel: "art", unread: 1 });
    await user.click(link("art"));
    expect(await screen.findByText("Words of m4")).toBeInTheDocument();
    expect(lines("art")).toEqual(["Words of m1", "New", "Words of m2", "Words of m3", "Words of m4"]);
    expect(link("art")).not.toHaveAttribute("data-unread");

    // Left and opened again, they've read it: no line.
    await user.click(link("general"));
    expect(await screen.findByText("Words of g1")).toBeInTheDocument();
    await user.click(link("art"));
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    await waitFor(() => {
      expect(lines("art")).toEqual(["Words of m1", "Words of m2", "Words of m3", "Words of m4"]);
    });
  });

  it("sets a channel's count as the socket says, to 99+, and takes another tab's read", async () => {
    routed({
      [OVERVIEW]: overview([card("general", { unread: 0 }), card("art", { unread: 0 }), card("news", { unread: 99 }), card("new", { unread: null })]),
      [messagesOf("general")]: page([message("g1")]),
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText("Words of g1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    for (const unread of [1, 2]) live.hear({ type: "channel.count", channel: "art", unread });
    live.hear({ type: "channel.count", channel: "news", unread: 100 });
    expect(await linked("art, 2 unread")).toBeInTheDocument();
    expect(await linked("news, more than 99 unread")).toBeInTheDocument();
    expect(link("new")).toBeInTheDocument(); // never opened: nothing to count from
    live.hear({ type: "channel.count", channel: "art", unread: 1 });
    expect(await linked("art, 1 unread")).toBeInTheDocument();
    live.hear({ type: "channel.count", channel: "art", unread: 0 });
    expect(await linked("art")).toBeInTheDocument();
    live.hear({ type: "channel.count", channel: "new", unread: 0 }); // opened in another tab
    live.hear({ type: "channel.count", channel: "new", unread: 1 });
    expect(await linked("new, 1 unread")).toBeInTheDocument();
  });

  it("makes the mark of a channel opened for the first time, an empty one's too, and none for a visitor", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general"), card("art")]),
      [messagesOf("general")]: page([message("g1")]),
      [messagesOf("art")]: page([]),
      [`POST ${readOf("general")}`]: READ,
      [`POST ${readOf("art")}`]: READ,
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    const visitor = renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of g1")).toBeInTheDocument();
    expect(sent.filter((request) => request.method === "POST")).toEqual([]);
    visitor.unmount();

    renderApp({ path: "/community/general", modules: [community], session: member });
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
    });
    await user.click(link("art"));
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("art"))).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "POST", readOf("art"))[0])).toEqual({ message: null });
    // Its mark made, it isn't asked for again.
    await user.click(link("general"));
    expect(await screen.findByText("Words of g1")).toBeInTheDocument();
    expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
  });

  it("counts the open channel while the reader is scrolled up, and reads it at the end again", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 0 })]),
      [messagesOf("general")]: page([message("m1", { at: at(1) })]),
      [`POST ${readOf("general")}`]: READ,
      "POST /api/community/live/ticket": TICKET,
    });
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(1000);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(200);
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    const feed = feedOf("general").parentElement as HTMLElement;
    const top = vi.spyOn(feed, "scrollTop", "get").mockReturnValue(0);
    fireEvent.scroll(feed);
    live.hear({ type: "message.new", channel: "general", message: message("m2", { at: at(2) }) });
    live.hear({ type: "channel.count", channel: "general", unread: 1 });
    expect(await linked("general, 1 unread")).toHaveAttribute("aria-current", "page");
    expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(0);

    top.mockReturnValue(800);
    fireEvent.scroll(feed);
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "POST", readOf("general"))[0])).toEqual({ message: "m2" });
    expect(await linked("general")).toBeInTheDocument();
  });

  it("counts the open channel while its tab is hidden, and reads it when they come back", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 0 })]),
      [messagesOf("general")]: page([message("m1")]),
      [`POST ${readOf("general")}`]: READ,
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    const seen = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    fireEvent(document, new Event("visibilitychange"));
    live.hear({ type: "channel.count", channel: "general", unread: 1 });
    expect(await linked("general, 1 unread")).toBeInTheDocument();
    expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(0);
    seen.mockReturnValue("visible");
    fireEvent(document, new Event("visibilitychange"));
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
    });
  });

  it("reads a channel only once its newest message shows on the screen, not its feed's top alone (Codex on #259)", async () => {
    // The browser's IntersectionObserver, as the page uses it: the test says what shows.
    const seen: { node: Element; say: (on: boolean) => void }[] = [];
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(private readonly tell: (entries: { isIntersecting: boolean }[]) => void) {}
        observe(node: Element) {
          seen.push({
            node,
            say: (on) => {
              act(() => {
                this.tell([{ isIntersecting: on }]);
              });
            },
          });
        }
        disconnect() {
          return undefined;
        }
      },
    );
    const shows = async (id: string, on: boolean) => {
      await waitFor(() => {
        expect(seen.at(-1)?.node).toHaveAttribute("id", `message-${id}`);
      });
      seen.at(-1)?.say(on);
    };
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 2 })]),
      [messagesOf("general")]: page([message("m1", { at: at(1) }), message("m2", { at: at(2) })]),
      [`POST ${readOf("general")}`]: READ,
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });
    const live = await socket();
    live.open();
    await shows("m2", false); // below the window's foot
    expect(await linked("general, 2 unread")).toBeInTheDocument();
    expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(0);
    await shows("m2", true);
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
    });
    expect(await linked("general")).toBeInTheDocument();

    // One that arrives isn't read till it's seen too; meanwhile its count doesn't flash beside what they're reading.
    live.hear({ type: "message.new", channel: "general", message: message("m3", { at: at(3) }) });
    live.hear({ type: "channel.count", channel: "general", unread: 1 });
    expect(await screen.findByText("Words of m3")).toBeInTheDocument();
    expect(link("general")).not.toHaveAttribute("data-unread");
    await shows("m3", false);
    expect(await linked("general, 1 unread")).toBeInTheDocument();
  });

  it("says what's read at most every 5 seconds, and the last of it as the reader leaves", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 1 }), card("art", { unread: 0 })]),
      [messagesOf("general")]: page([message("m1", { at: at(1) })]),
      [messagesOf("art")]: page([message("a1")]),
      [`POST ${readOf("general")}`]: READ,
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    const live = await socket();
    live.open();
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
    });
    const began = Date.now();
    const arrives = (id: string, minute: number) => {
      live.hear({ type: "message.new", channel: "general", message: message(id, { at: at(minute) }) });
      live.hear({ type: "channel.count", channel: "general", unread: 1 });
    };
    arrives("m2", 2);
    arrives("m3", 3);
    expect(link("general")).toBeInTheDocument(); // at its end: nothing unread to them
    await waitFor(
      () => {
        expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(2);
      },
      { timeout: 8_000 },
    );
    expect(Date.now() - began).toBeGreaterThan(4_000);
    expect(await json(sentTo(sent, "POST", readOf("general"))[1])).toEqual({ message: "m3" });

    arrives("m4", 4);
    await user.click(link("art"));
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(3);
    });
    expect(await json(sentTo(sent, "POST", readOf("general"))[2])).toEqual({ message: "m4" });
    await waitFor(() => {
      expect(link("general")).not.toHaveAttribute("data-unread");
    });
  });

  it("keeps to every 5 seconds as messages arrive, and says the last they saw at once when they leave its end (CodeRabbit on #259)", async () => {
    const seen: { node: Element; say: (on: boolean) => void }[] = [];
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(private readonly tell: (entries: { isIntersecting: boolean }[]) => void) {}
        observe(node: Element) {
          seen.push({
            node,
            say: (on) => {
              act(() => {
                this.tell([{ isIntersecting: on }]);
              });
            },
          });
        }
        disconnect() {
          return undefined;
        }
      },
    );
    const shows = async (id: string, on: boolean) => {
      await waitFor(() => {
        expect(seen.at(-1)?.node).toHaveAttribute("id", `message-${id}`);
      });
      seen.at(-1)?.say(on);
    };
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 1 })]),
      [messagesOf("general")]: page([message("m1", { at: at(1) })]),
      [`POST ${readOf("general")}`]: READ,
      "POST /api/community/live/ticket": TICKET,
    });
    const reads = () => sentTo(sent, "POST", readOf("general"));
    renderApp({ path: "/community/general", modules: [community], session: member });
    const live = await socket();
    live.open();
    await shows("m1", true);
    await waitFor(() => {
      expect(reads()).toHaveLength(1);
    });
    const began = Date.now();
    const arrives = async (id: string, minute: number) => {
      live.hear({ type: "message.new", channel: "general", message: message(id, { at: at(minute) }) });
      live.hear({ type: "channel.count", channel: "general", unread: 1 });
      expect(await screen.findByText(`Words of ${id}`)).toBeInTheDocument();
    };
    for (const [id, minute] of [["m2", 2], ["m3", 3], ["m4", 4]] as const) {
      await arrives(id, minute);
      await shows(id, true);
    }
    await arrives("m5", 5); // not looked at yet when the five seconds are far from over
    expect(Date.now() - began).toBeLessThan(4_000);
    expect(reads()).toHaveLength(1);
    await shows("m5", false); // below the window's foot: they've left the end
    await waitFor(() => {
      expect(reads()).toHaveLength(2);
    });
    expect(Date.now() - began).toBeLessThan(4_500);
    expect(await json(reads()[1])).toEqual({ message: "m4" });
  });

  it("keeps the count when the read doesn't go through", async () => {
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 4 }), card("art", { unread: 0 })]),
      [messagesOf("general")]: page([message("m1")]),
      [messagesOf("art")]: page([message("a1")]),
      [`POST ${readOf("general")}`]: problem(500, "kernel.error"),
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
    });
    await user.click(link("art"));
    expect(await screen.findByText("Words of a1")).toBeInTheDocument();
    expect(link("general, 4 unread")).toBeInTheDocument();
  });

  it("keeps what came while a slow read was on its way (CodeRabbit on #259)", async () => {
    let overviews = 0;
    const answers: (() => void)[] = [];
    const slow = () =>
      new Promise<Answer>((done) => {
        answers.push(() => {
          done(READ);
        });
      });
    const counts: Record<string, number> = { general: 2, art: 2 };
    const sent = routed({
      [OVERVIEW]: () => {
        overviews += 1;
        return overview([card("general", { unread: counts.general ?? 0 }), card("art", { unread: counts.art ?? 0 }), card("news", { unread: 0 })]);
      },
      [messagesOf("general")]: page([message("g1")]),
      [messagesOf("art")]: page([message("a1")]),
      [messagesOf("news")]: page([message("n1")]),
      [`POST ${readOf("general")}`]: slow,
      [`POST ${readOf("art")}`]: slow,
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    const live = await socket();
    live.open();
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(1);
    });
    // The socket says the read went through, then that one more came once they had left.
    live.hear({ type: "channel.count", channel: "general", unread: 0 });
    await user.click(link("art, 2 unread"));
    await waitFor(() => {
      expect(sentTo(sent, "POST", readOf("art"))).toHaveLength(1);
    });
    live.hear({ type: "channel.count", channel: "general", unread: 1 });
    expect(await linked("general, 1 unread")).toBeInTheDocument();
    const before = overviews;
    await act(async () => {
      answers[0]?.();
      await Promise.resolve();
    });
    await user.click(link("news"));
    expect(await screen.findByText("Words of n1")).toBeInTheDocument();
    expect(link("general, 1 unread")).toBeInTheDocument();
    expect(overviews).toBe(before);

    // With no word of it from the socket, what they read to the end has nothing left.
    await act(async () => {
      answers[1]?.();
      await Promise.resolve();
    });
    expect(await linked("art")).toBeInTheDocument();
    expect(overviews).toBe(before);
  });

  it("reads the page again when the message it read to isn't there any more", async () => {
    let pages = 0;
    const sent = routed({
      [OVERVIEW]: overview([card("general", { unread: 1 })]),
      [messagesOf("general")]: () => {
        pages += 1;
        return page(pages === 1 ? [message("m1", { at: at(1) }), message("m2", { at: at(2) })] : [message("m1", { at: at(1) })]);
      },
      [`POST ${readOf("general")}`]: async (request) => (((await request.json()) as { message: string }).message === "m2" ? problem(404, "community.not_found") : READ),
      "POST /api/community/live/ticket": TICKET,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });
    await waitFor(
      () => {
        expect(sentTo(sent, "POST", readOf("general"))).toHaveLength(2);
      },
      { timeout: 8_000 },
    );
    expect(await json(sentTo(sent, "POST", readOf("general"))[1])).toEqual({ message: "m1" });
    expect(await linked("general")).toBeInTheDocument();
  });

  it("puts the line by its place when its message is gone or further back, and nowhere once all are older", () => {
    const items = [message("m2", { at: at(2) }), message("m4", { at: at(4) })];
    expect(newLineAt(items, null)).toBeNull();
    expect(newLineAt(items, { id: "m4", at: at(4) })).toBe("m4");
    expect(newLineAt(items, { id: "m3", at: at(3) })).toBe("m4"); // deleted since
    expect(newLineAt(items, { id: "m1", at: at(1) })).toBe("m2"); // on an earlier page: over the first shown
    expect(newLineAt(items, { id: "m5", at: at(5) })).toBeNull();
    // To the microsecond, as the server orders them: Date keeps milliseconds alone (CodeRabbit on #259).
    const close = [message("f", { at: "2026-12-13T12:00:00.000100+00:00" }), message("0", { at: "2026-12-13T12:00:00.000300+00:00" })];
    expect(newLineAt(close, { id: "8", at: "2026-12-13T12:00:00.000200+00:00" })).toBe("0");
    expect(newLineAt([message("9", { at: "2026-12-13T12:00:00+00:00" })], { id: "8", at: "2026-12-13T12:00:00.000001+00:00" })).toBeNull();
  });
});

describe("a channel's pinned messages", () => {
  const PINS = "GET /api/community/channels/general/pins";
  const pinOf = (id: string) => `/api/community/messages/${id}/pin`;
  const first = message("m1", { pinned: true, at: "2026-12-01T10:00:00.000000+00:00" });
  const second = message("m2", { at: "2026-12-02T10:00:00.000000+00:00" });
  const old = message("m0", { pinned: true, at: "2026-11-01T10:00:00.000000+00:00", mentions: [{ id: ANA, name: "Ana", badge: "Fan", page: null }] });
  const pin = (one: MessageView, by: string | null = "Dana"): PinView => ({ message: one, pinned_at: "2026-12-03T10:00:00.000000+00:00", by });
  const list = (...items: PinView[]): Answer => ({ status: 200, body: { items } });
  const button = (name: string) => screen.findByRole("button", { name });
  const panel = () => screen.findByRole("region", { name: "Pinned messages" });
  const rows = async () => within(await panel()).findAllByRole("listitem");
  const inFeed = (id: string) => {
    const found = document.getElementById(`message-${id}`);
    if (!found) throw new Error(`No ${id} in the feed`);
    return found;
  };

  it("says how many in the channel's head, marks them in the feed and lists them, for a visitor too", async () => {
    routed({
      [OVERVIEW]: overview([card("general", { pins: 2 }), card("art")]),
      [messagesOf("general")]: page([first, second]),
      [messagesOf("art")]: page([message("a1")]),
      [PINS]: list(pin(first), pin(old, null)),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });

    const opens = await button("Pinned, 2 messages");
    expect(opens).toHaveAttribute("aria-expanded", "false");
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    expect(within(inFeed("m1")).getByText("Pinned")).toBeInTheDocument();
    expect(within(inFeed("m2")).queryByText("Pinned")).toBeNull();
    expect(screen.queryByRole("button", { name: "Pin" })).toBeNull();

    await user.click(opens);
    expect(opens).toHaveAttribute("aria-expanded", "true");
    const open = await panel();
    expect(opens).toHaveAttribute("aria-controls", open.id);
    expect(within(open).getByRole("heading", { name: "Pinned messages" })).toHaveFocus();
    const [one, other] = await rows();
    expect(one).toHaveTextContent("Words of m1");
    expect(one).toHaveTextContent("Pinned by Dana");
    expect(other).toHaveTextContent("Words of m0");
    expect(other).toHaveTextContent("Pinned by a former member");
    // Only one the feed has loaded can be shown there, and a reader takes none off.
    expect(within(open).getAllByRole("button", { name: "Show in the channel" })).toHaveLength(1);
    expect(within(open).queryByRole("button", { name: "Unpin" })).toBeNull();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("region", { name: "Pinned messages" })).toBeNull();
    expect(opens).toHaveFocus();
    // A channel with nothing pinned has no button.
    await user.click(within(screen.getByRole("navigation", { name: "Channels" })).getByRole("link", { name: "art" }));
    expect(await screen.findByText("Words of a1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Pinned/ })).toBeNull();
  });

  it("shows one in the channel: the list shuts and the message has the focus and a ground of its own till it opens again", async () => {
    routed({ [OVERVIEW]: overview([card("general", { pins: 1 })]), [messagesOf("general")]: page([first, second]), [PINS]: list(pin(first)) });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    await user.click(await button("Pinned, 1 message"));
    await user.click(await button("Show in the channel"));
    expect(screen.queryByRole("region", { name: "Pinned messages" })).toBeNull();
    expect(inFeed("m1")).toHaveFocus();
    expect(inFeed("m1")).toHaveAttribute("data-found", "true");
    expect(inFeed("m2")).not.toHaveAttribute("data-found");
    await user.click(await button("Pinned, 1 message"));
    expect(inFeed("m1")).not.toHaveAttribute("data-found");
    // The button shuts it too.
    await user.click(await button("Pinned, 1 message"));
    expect(screen.queryByRole("region", { name: "Pinned messages" })).toBeNull();
  });

  it("shuts for another channel and for a thread, and opens no card from its names", async () => {
    const threaded = message("m1", { pinned: true, thread: { count: 1, last_at: "2026-12-01T11:00:00.000000+00:00" } });
    routed({
      [OVERVIEW]: overview([card("general", { pins: 1, can_post: true }), card("art")], { direct_messages: true }),
      [messagesOf("general")]: page([threaded]),
      [messagesOf("art")]: page([]),
      [PINS]: list(pin(threaded)),
      "GET /api/community/messages/m1/thread": { status: 200, body: { root: threaded, items: [], channel: "general" } },
      "GET /api/community/dms/unread": { status: 200, body: { unread: false } },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    const open = async () => {
      await user.click(await button("Pinned, 1 message"));
      return panel();
    };
    const shut = () => {
      expect(screen.queryByRole("region", { name: "Pinned messages" })).toBeNull();
    };
    // In the feed a member's name opens their card; in the list it's a name.
    await user.click(within(inFeed(await screen.findByText("Words of m1").then(() => "m1"))).getByRole("button", { name: "Ana" }));
    expect(screen.getByRole("group", { name: "Ana" })).toBeInTheDocument();
    expect(within(await open()).queryByRole("button", { name: "Ana" })).toBeNull();
    expect(screen.queryByRole("group", { name: "Ana" })).toBeNull();

    const channels = screen.getByRole("navigation", { name: "Channels" });
    await user.click(within(channels).getByRole("link", { name: "art" }));
    shut();
    await user.click(within(channels).getByRole("link", { name: "general" }));
    expect(await button("Pinned, 1 message")).toHaveAttribute("aria-expanded", "false");
    shut();
    await open();
    await user.click(within(inFeed("m1")).getByRole("button", { name: /^1 reply/ }));
    shut();
    // Opened beside the thread, it stays as the thread shuts.
    await open();
    await user.click(await button("Close the thread"));
    expect(await panel()).toBeInTheDocument();
  });

  it("pins and unpins from the feed, for those who may, an announcement too", async () => {
    const release = message("m3", {
      author: { id: null, name: "Test Site", badge: "Automatic", page: null },
      html: null,
      card: { heading: "New release", title: "Catalyst", line: "Album, 2026", image: null, path: "/music/catalyst" },
      at: "2026-12-03T10:00:00.000000+00:00",
    });
    let pins = 0;
    const sent = routed({
      [OVERVIEW]: () => overview([card("general", { pins, can_pin: true })]),
      [messagesOf("general")]: page([second, message("held", { held: true, mine: true }), release]),
      [`PUT ${pinOf("m2")}`]: () => {
        pins = 1;
        return { status: 200, body: pin({ ...second, pinned: true }) };
      },
      [`DELETE ${pinOf("m2")}`]: () => {
        pins = 0;
        return { status: 204 };
      },
      [`PUT ${pinOf("m3")}`]: { status: 200, body: pin({ ...release, pinned: true }) },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText("Words of m2")).toBeInTheDocument();
    expect(within(inFeed("held")).queryByRole("button", { name: "Pin" })).toBeNull();

    const act = within(inFeed("m2")).getByRole("button", { name: "Pin" });
    await user.click(act);
    expect(await within(inFeed("m2")).findByRole("button", { name: "Unpin" })).toBe(act); // the same button, its focus kept
    expect(act).toHaveFocus();
    expect(within(inFeed("m2")).getByText("Pinned")).toBeInTheDocument();
    // With the socket away, the count comes from the channels read again.
    expect(await button("Pinned, 1 message")).toBeInTheDocument();
    await user.click(act);
    expect(await within(inFeed("m2")).findByRole("button", { name: "Pin" })).toBe(act);
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: /^Pinned/ })).toBeNull();
    });
    await user.click(within(inFeed("m3")).getByRole("button", { name: "Pin" }));
    expect(await within(inFeed("m3")).findByText("Pinned")).toBeInTheDocument();
    expect(sent.filter((request) => request.method !== "GET" && request.url.includes("/pin")).map((request) => request.method)).toEqual(["PUT", "DELETE", "PUT"]);
  });

  it("says the channel is full in the server's words, or that it didn't go through", async () => {
    let answer = problem(409, "community.pins_full", { detail: "This channel has 10 pinned messages, the most it can have. Unpin one first." });
    routed({
      [OVERVIEW]: overview([card("general", { pins: 10, can_pin: true })]),
      [messagesOf("general")]: page([second]),
      [`PUT ${pinOf("m2")}`]: () => answer,
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await user.click(await button("Pin"));
    expect(await screen.findByText("This channel has 10 pinned messages, the most it can have. Unpin one first.")).toBeInTheDocument();
    expect(await button("Pin")).toBeInTheDocument();
    answer = problem(500, "kernel.internal");
    await user.click(await button("Pin"));
    expect(await screen.findByText("That message wasn't pinned. Try again in a moment.")).toBeInTheDocument();
  });

  it("takes one off in the list, to its title each time, and stays open, with no number, once none is left", async () => {
    let left = [pin(first), pin(old)];
    routed({
      [OVERVIEW]: () => overview([card("general", { pins: left.length, can_pin: true, can_post: true })]),
      [messagesOf("general")]: page([first, second]),
      [PINS]: () => list(...left),
      [`DELETE ${pinOf("m1")}`]: () => {
        left = left.filter((each) => each.message.id !== "m1");
        return { status: 204 };
      },
      [`DELETE ${pinOf("m0")}`]: () => {
        left = [];
        return { status: 204 };
      },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await user.click(await button("Pinned, 2 messages"));
    const open = await panel();
    const title = within(open).getByRole("heading", { name: "Pinned messages" });
    const [one] = await rows();
    if (!one) throw new Error("No row");
    await user.click(within(one).getByRole("button", { name: "Unpin" }));
    await waitFor(async () => {
      expect(await rows()).toHaveLength(1);
    });
    expect(title).toHaveFocus();
    expect(within(inFeed("m1")).getByRole("button", { name: "Pin" })).toBeInTheDocument();
    await user.click(within(open).getByRole("button", { name: "Unpin" }));
    expect(await within(open).findByText("Nothing is pinned here now.")).toBeInTheDocument();
    expect(title).toHaveFocus();
    expect(await button("Pinned")).toHaveAttribute("aria-expanded", "true");
    // Its button goes as it shuts: focus goes to the message box.
    await user.click(within(open).getByRole("button", { name: "Close the pinned messages" }));
    expect(screen.queryByRole("button", { name: /^Pinned/ })).toBeNull();
    expect(screen.getByRole("textbox")).toHaveFocus();
  });

  it("takes one off that was deleted a moment ago, with no note about it", async () => {
    let left = [pin(first), pin(old)];
    routed({
      [OVERVIEW]: () => overview([card("general", { pins: left.length, can_pin: true })]),
      [messagesOf("general")]: page([first, second]),
      [PINS]: () => list(...left),
      [`DELETE ${pinOf("m0")}`]: () => {
        left = [pin(first)];
        return problem(404, "community.not_found", { detail: "That isn't here." });
      },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await user.click(await button("Pinned, 2 messages"));
    const [, gone] = await rows();
    if (!gone) throw new Error("No second row");
    await user.click(within(gone).getByRole("button", { name: "Unpin" }));
    expect(await button("Pinned, 1 message")).toBeInTheDocument();
    expect(await rows()).toHaveLength(1);
    expect(screen.queryByText("That isn't here.")).toBeNull();
    expect(within(await panel()).getByRole("heading", { name: "Pinned messages" })).toHaveFocus();
  });

  it("takes only the pin off: what came since the list was read stays, a delete among it", async () => {
    const root = message("m1", { pinned: true, thread: { count: 1, last_at: "2026-12-01T11:00:00.000000+00:00" } });
    const deleted = { ...root, author: null, html: null, pinned: false };
    let refuse: ((answer: Answer) => void) | null = null;
    let took = 0;
    routed({
      [OVERVIEW]: overview([card("general", { pins: 1, can_pin: true })]),
      [messagesOf("general")]: () => page([took > 1 ? deleted : root, second]),
      [PINS]: list(pin(root)),
      [`DELETE ${pinOf("m1")}`]: () => {
        took += 1;
        return took === 1 ? { status: 204 } : new Promise<Answer>((done) => (refuse = done));
      },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await user.click(await button("Pinned, 1 message"));
    expect(await rows()).toHaveLength(1);
    const live = await socket();
    live.open();
    // A reply came since the list was read: the feed knows, the list's copy doesn't.
    live.hear({ type: "thread.changed", channel: "general", id: "m1", count: 2, last_at: "2026-12-01T12:00:00.000000+00:00" });
    expect(await within(inFeed("m1")).findByRole("button", { name: /^2 replies/ })).toBeInTheDocument();
    await user.click(within(await panel()).getByRole("button", { name: "Unpin" }));
    expect(await within(inFeed("m1")).findByRole("button", { name: "Pin" })).toBeInTheDocument();
    expect(within(inFeed("m1")).getByRole("button", { name: /^2 replies/ })).toBeInTheDocument();

    // Deleted as they take it off: its place in the feed stays "deleted", its words don't come back.
    await user.click(await within(await panel()).findByRole("button", { name: "Unpin" }));
    await waitFor(() => {
      expect(refuse).not.toBeNull();
    });
    live.hear({ type: "message.changed", channel: "general", message: deleted });
    await act(async () => {
      refuse?.(problem(404, "community.not_found", { detail: "That isn't here." }));
      await new Promise((done) => setTimeout(done, 50));
    });
    expect(within(inFeed("m1")).getByText("This message was deleted.")).toBeInTheDocument();
    expect(within(inFeed("m1")).queryByText("Words of m1")).toBeNull();
  });

  it("puts the focus on a message the feed doesn't know is pinned yet (CodeRabbit on #261)", async () => {
    routed({
      [OVERVIEW]: overview([card("general", { pins: 1 })]),
      [messagesOf("general")]: page([second]),
      [PINS]: list(pin({ ...second, pinned: true })),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    await user.click(await button("Pinned, 1 message"));
    await user.click(await button("Show in the channel"));
    expect(inFeed("m2")).toHaveFocus();
    expect(inFeed("m2")).toHaveAttribute("data-found", "true");
  });

  it("keeps a count heard before the channels were first read (CodeRabbit on #261)", async () => {
    let answer: (given: Answer) => void = () => undefined;
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return reads === 1 ? new Promise<Answer>((done) => (answer = done)) : overview([card("general", { pins: 1 })]);
      },
      [messagesOf("general")]: page([first]),
    });
    renderApp({ path: "/community/general", modules: [community] });
    const live = await socket();
    live.open();
    for (let k = 0; k < 2; k += 1) live.hear({ type: "channel.pins", channel: "general", pins: 1 });
    act(() => {
      answer(overview([card("general", { pins: 0 })])); // read before it was pinned
    });
    expect(await button("Pinned, 1 message")).toBeInTheDocument();
    expect(reads).toBe(2); // once more, however many were heard
  });

  it("reads the channels again once a visitor's socket is in the hub: a pin between the read and the join (CodeRabbit on #261)", async () => {
    let pins = 0;
    let reads = 0;
    routed({
      [OVERVIEW]: () => {
        reads += 1;
        return overview([card("general", { pins })]);
      },
      [messagesOf("general")]: page([first]),
    });
    renderApp({ path: "/community/general", modules: [community] });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Pinned/ })).toBeNull();
    pins = 1;
    const live = await socket();
    live.open();
    live.hear({ type: "online", people: [], count: 1 }); // said first, once the socket is in its hub
    expect(await button("Pinned, 1 message")).toBeInTheDocument();
    live.hear({ type: "online", people: [], count: 2 });
    await act(() => new Promise((done) => setTimeout(done, 20)));
    expect(reads).toBe(2); // once a socket
  });

  it("keeps a pin off when a read of the page that began before answers after (Codex on #261)", async () => {
    let reads = 0;
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general", { pins: 1, can_pin: true })]),
      [messagesOf("general")]: () => {
        reads += 1;
        return reads === 1 ? page([first, second]) : new Promise<Answer>((done) => (finish = done));
      },
      [PINS]: list(),
      [`DELETE ${pinOf("m1")}`]: { status: 204 },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    expect(await screen.findByText("Words of m1")).toBeInTheDocument();
    const live = await socket();
    live.open();
    live.close();
    act(() => {
      live.onclose?.({ code: 1012 });
    });
    await waitFor(
      () => {
        expect(FakeSocket.made).toHaveLength(2);
      },
      { timeout: 3000 },
    );
    (await socket()).open();
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    await user.click(within(inFeed("m1")).getByRole("button", { name: "Unpin" }));
    expect(await within(inFeed("m1")).findByRole("button", { name: "Pin" })).toBeInTheDocument();
    // The read has m1 as it was, pinned, with words edited and a reply since: those it keeps.
    act(() => {
      finish(page([message("m1", { ...first, html: "<p>m1, read again</p>", edited: true, thread: { count: 2, last_at: second.at } }), second]));
    });
    expect(await screen.findByText("m1, read again")).toBeInTheDocument();
    expect(within(inFeed("m1")).getByRole("button", { name: "Pin" })).toBeInTheDocument();
    expect(within(inFeed("m1")).queryByText("Pinned")).toBeNull();
    expect(within(inFeed("m1")).getByRole("button", { name: /^2 replies/ })).toBeInTheDocument();
  });

  it("keeps a pin off in a thread whose first read had it, till it's pinned again (CodeRabbit on #261)", async () => {
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general", { pins: 1, can_pin: true })]),
      [messagesOf("general")]: page([first, second]),
      [PINS]: list(),
      "GET /api/community/messages/m1/thread": () => new Promise<Answer>((done) => (finish = done)),
      [`DELETE ${pinOf("m1")}`]: { status: 204 },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general?thread=m1", modules: [community], session: member });
    const aside = await screen.findByRole("complementary", { name: "Thread" });
    const live = await socket();
    live.open();
    await user.click(within(inFeed("m1")).getByRole("button", { name: "Unpin" }));
    expect(await within(inFeed("m1")).findByRole("button", { name: "Pin" })).toBeInTheDocument();
    act(() => {
      finish({ status: 200, body: { channel: "general", root: { ...first, html: "<p>m1, as read</p>" }, items: [message("r1", { thread_id: "m1" })] } });
    });
    // Its words and its replies as they were read, and no pin.
    expect(await within(aside).findByText("m1, as read")).toBeInTheDocument();
    expect(within(aside).getByText("Words of r1")).toBeInTheDocument();
    expect(within(aside).queryByText("Pinned")).toBeNull();
    live.hear({ type: "message.changed", channel: "general", message: first });
    expect(await within(aside).findByText("Pinned")).toBeInTheDocument();
  });

  it("reads the list of pins again when one went as it was first read (CodeRabbit on #261)", async () => {
    let reads = 0;
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [OVERVIEW]: overview([card("general", { pins: 2 })]),
      [messagesOf("general")]: page([first, second]),
      [PINS]: () => {
        reads += 1;
        return reads === 1 ? new Promise<Answer>((done) => (finish = done)) : list(pin(second));
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    await user.click(await button("Pinned, 2 messages"));
    const live = await socket();
    live.open();
    for (let k = 0; k < 2; k += 1) live.hear({ type: "channel.pins", channel: "general", pins: 1 });
    act(() => {
      finish(list(pin(first), pin(second))); // answered before m1's pin came off
    });
    const pinned = await screen.findByRole("region", { name: "Pinned messages" });
    await waitFor(() => {
      expect(within(pinned).getAllByRole("listitem")).toHaveLength(1);
    });
    expect(reads).toBe(2); // once more, however much was heard
  });

  it("keeps the count and an open list as the socket says, and puts focus on the channel's name with no box to write in", async () => {
    let now = [pin(first)];
    routed({
      [OVERVIEW]: overview([card("general", { pins: 1 }), card("art")]),
      [messagesOf("general")]: page([first, second]),
      [PINS]: () => list(...now),
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community] });
    await user.click(await button("Pinned, 1 message"));
    expect(await rows()).toHaveLength(1);
    const live = await socket();
    live.open();
    const both = { ...second, pinned: true };
    now = [pin(both), ...now];
    live.hear({ type: "channel.pins", channel: "general", pins: 2 });
    expect(await button("Pinned, 2 messages")).toBeInTheDocument();
    await waitFor(async () => {
      expect(await rows()).toHaveLength(2);
    });
    live.hear({ type: "message.changed", channel: "general", message: both });
    expect(await within(inFeed("m2")).findByText("Pinned")).toBeInTheDocument();
    // New words in one of them: the list has them too.
    const edited = { ...both, html: "<p>Doors at 9</p>", edited: true };
    now = [pin(edited), ...now.slice(1)];
    live.hear({ type: "message.changed", channel: "general", message: edited });
    expect(await within(await panel()).findByText("Doors at 9")).toBeInTheDocument();
    // Another channel's are its own.
    live.hear({ type: "channel.pins", channel: "art", pins: 5 });
    expect(await button("Pinned, 2 messages")).toBeInTheDocument();
    now = [];
    live.hear({ type: "channel.pins", channel: "general", pins: 0 });
    expect(await screen.findByText("Nothing is pinned here now.")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.getByRole("heading", { name: "#general" })).toHaveFocus();
  });

  it("reads nothing under the list on a phone, where it covers the feed, till it's shut", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query === "(max-width: 560px)", addEventListener: () => undefined, removeEventListener: () => undefined }));
    const sent = routed({
      [OVERVIEW]: overview([card("general", { pins: 1, unread: 0 })]),
      [messagesOf("general")]: page([first]),
      [PINS]: list(pin(first)),
      "POST /api/community/channels/general/read": { status: 204 },
      "POST /api/community/live/ticket": TICKET,
    });
    const user = userEvent.setup();
    renderApp({ path: "/community/general", modules: [community], session: member });
    await user.click(await button("Pinned, 1 message"));
    await panel();
    const live = await socket();
    live.open();
    live.hear({ type: "message.new", channel: "general", message: second });
    live.hear({ type: "channel.count", channel: "general", unread: 1 });
    expect(await screen.findByRole("link", { name: "general, 1 unread" })).toBeInTheDocument();
    expect(sentTo(sent, "POST", "/api/community/channels/general/read")).toHaveLength(0);
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(sentTo(sent, "POST", "/api/community/channels/general/read")).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "POST", "/api/community/channels/general/read")[0])).toEqual({ message: "m2" });
  });

  it("keeps the keyboard out of the feed while the list covers it, on a phone only (CodeRabbit on #261)", async () => {
    let phone = true;
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: phone && query === "(max-width: 560px)", addEventListener: () => undefined, removeEventListener: () => undefined }));
    routed({ [OVERVIEW]: overview([card("general", { pins: 1 })]), [messagesOf("general")]: page([first, second]), [PINS]: list(pin(first)) });
    const user = userEvent.setup();
    const { unmount } = renderApp({ path: "/community/general", modules: [community] });
    const opens = await button("Pinned, 1 message");
    const covered = () => inFeed("m1").closest("[inert]");
    await waitFor(() => {
      expect(covered()).toBeNull();
    });
    await user.click(opens);
    await panel();
    expect(covered()).toHaveClass("mf-community-feed");
    // Shown there, the message takes the focus, so the feed is open to it again first.
    await user.click(await within(await panel()).findByRole("button", { name: "Show in the channel" }));
    expect(covered()).toBeNull();
    expect(inFeed("m1")).toHaveFocus();
    unmount();

    // Wider, the list leaves some of the feed in view.
    phone = false;
    renderApp({ path: "/community/general", modules: [community] });
    await user.click(await button("Pinned, 1 message"));
    await within(await panel()).findByRole("button", { name: "Show in the channel" });
    expect(covered()).toBeNull();
  });

  it("says while it reads, and when it can't, with another try", async () => {
    let answer: Answer | Promise<Answer> = new Promise<Answer>(() => undefined);
    routed({ [OVERVIEW]: overview([card("general", { pins: 1 })]), [messagesOf("general")]: page([second]), [PINS]: () => answer });
    const user = userEvent.setup();
    const { unmount } = renderApp({ path: "/community/general", modules: [community] });
    await user.click(await button("Pinned, 1 message"));
    expect(within(await panel()).getByRole("status")).toHaveTextContent("Loading…");
    unmount();

    answer = problem(404, "community.not_found");
    renderApp({ path: "/community/general", modules: [community] });
    await user.click(await button("Pinned, 1 message"));
    expect(await within(await panel()).findByRole("alert")).toHaveTextContent("The pinned messages couldn't be loaded.");
    answer = list(pin(old));
    await user.click(await button("Try again"));
    expect(within(await panel()).getByRole("heading", { name: "Pinned messages" })).toHaveFocus();
    expect(await rows()).toHaveLength(1);
    // Nothing in it to press: the list itself takes the keyboard, to be scrolled.
    expect(within(await panel()).getByRole("group", { name: "Pinned messages" })).toHaveAttribute("tabindex", "0");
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
  const mine = message("m1", { author: { id: ME, name: "Me", badge: "Fan", page: null }, source: "Hello", mine: true });
  const pin = "/api/community/messages/m1/pin";

  async function opened(answers: Answers, shown = mine) {
    routed({
      [OVERVIEW]: overview([card("general", { can_post: true, can_pin: true })]),
      [messagesOf("general")]: page([shown]),
      "POST /api/community/live/ticket": TICKET,
      ...answers,
    });
    renderApp({ path: "/community/general", modules: [community], session: member });
    await screen.findByText("Words of m1");
    return userEvent.setup();
  }

  it.each(UNWORDED)("says a message didn't send, and keeps it, when %s", async (_, fails) => {
    let answer = fails;
    const user = await opened({ "POST /api/community/channels/general/messages": () => answer() });
    const box = screen.getByRole("textbox", { name: "Message #general" });
    await user.type(box, "Hello{Enter}");
    expect(await screen.findByText("Your message didn't send. Try again in a moment.")).toBeInTheDocument();
    expect(box).toHaveValue("Hello");
    answer = () => problem(403, "community.locked", { detail: "This channel is for buyers." });
    await user.type(box, "{Enter}");
    expect(await screen.findByText("This channel is for buyers.")).toBeInTheDocument();
  });

  it.each(UNWORDED)("says an edit didn't save, and keeps it, when %s", async (_, fails) => {
    let answer = fails;
    const user = await opened({ "PATCH /api/community/messages/m1": () => answer() });
    await user.click(screen.getByRole("button", { name: "Edit" }));
    const box = screen.getByRole("textbox", { name: "Edit your message" });
    await user.type(box, " again");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Your edit didn't save. Try again in a moment.")).toBeInTheDocument();
    expect(box).toHaveValue("Hello again");
    answer = () => problem(403, "community.locked", { detail: "This channel is for buyers." });
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("This channel is for buyers.")).toBeInTheDocument();
  });

  it.each(UNWORDED)("says a message wasn't pinned when %s", async (_, fails) => {
    const user = await opened({ [`PUT ${pin}`]: fails });
    await user.click(screen.getByRole("button", { name: "Pin" }));
    expect(await screen.findByText("That message wasn't pinned. Try again in a moment.")).toBeInTheDocument();
  });

  it.each(UNWORDED)("says a message wasn't unpinned when %s", async (_, fails) => {
    const user = await opened({ [`DELETE ${pin}`]: fails }, { ...mine, pinned: true });
    await user.click(screen.getByRole("button", { name: "Unpin" }));
    expect(await screen.findByText("That message wasn't unpinned. Try again in a moment.")).toBeInTheDocument();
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
      version: 1,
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
    artists_only: null,
  };
  const CHANNELS = "/api/community/admin/channels";
  const staff = testUser({ name: "Staff", roles: ["member", "editor"], second_factor: true, permissions: [MANAGE] });
  const SETTINGS_READ = {
    status: 200,
    body: { version: 2, values: { hold_new_member_links: true, new_member_days: 7, hold_repeats: true, badges: ["artist"], member_badge: "Fan" } },
  };
  const owner = testUser({ name: "Owner", roles: ["member", "admin"], second_factor: true, permissions: [MANAGE, "kernel.settings.manage"] });
  /** The standing card, by its title: "Edit channel" or "New channel". */
  const card = (title: string) => screen.findByRole("region", { name: title });
  /** A row's pick button: its name starts with the channel's. */
  const pick = (slug: string) => screen.getByRole("button", { name: new RegExp(`^#${slug}(?![\\w-])`) });

  it("says who posts where only the artists do in the site's own words, when its code gives them", async () => {
    routed({ [`GET ${CHANNELS}`]: { status: 200, body: { ...listed, artists_only: "The crew only" } } });
    renderApp({ path: "/admin/community", modules: [community], session: staff });
    const rows = within(await screen.findByRole("list", { name: "Channels" })).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("The crew only");
    expect(rows[1]).toHaveTextContent("Signed-in members");
  });

  it("lists the channels with their kind and who posts, edits the first, and moves one down from its grip", async () => {
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [`PUT ${CHANNELS}/order`]: { status: 200, body: { ...listed, items: [listed.items[1], listed.items[0], listed.items[2]] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    const list = await screen.findByRole("list", { name: "Channels" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("#announcements");
    expect(rows[0]).toHaveTextContent("Posts by itself");
    expect(rows[0]).toHaveTextContent("Artist only");
    expect(rows[1]).toHaveTextContent("Chat");
    expect(rows[1]).toHaveTextContent("Signed-in members");
    // No Edit button, and the move buttons wait for the grip: it moves a row, the row itself opens it.
    expect(screen.queryByRole("button", { name: /^Move #announcements (up|down)$/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Edit #general" })).toBeNull();
    expect(pick("announcements")).toHaveAttribute("aria-pressed", "true");
    expect(within(await card("Edit channel")).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
    expect(screen.getByText("#old")).toBeInTheDocument();
    expect(screen.getByText("12 messages")).toBeInTheDocument();
    expect(screen.queryByText("Community settings")).toBeNull();
    expect(screen.getByRole("link", { name: "View Community" })).toHaveAttribute("href", "/community");

    // The top row's grip goes no higher.
    const grip = screen.getByRole("button", { name: "Move #announcements" });
    grip.focus();
    await user.keyboard("{ArrowUp}");
    expect(sentTo(sent, "PUT", `${CHANNELS}/order`)).toHaveLength(0);
    await user.keyboard("{ArrowDown}");
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/order`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/order`)[0])).toEqual({ ids: ["id-general", "id-announcements"] });
    expect(await screen.findByText("The new order is saved.")).toBeInTheDocument();
  });

  it("keeps the first channel's card and its draft when that channel is moved (Codex on #218)", async () => {
    routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [`PUT ${CHANNELS}/order`]: { status: 200, body: { ...listed, items: [listed.items[1], listed.items[0], listed.items[2]] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    const topic = within(await card("Edit channel")).getByRole("textbox", { name: "Topic" });
    await user.type(topic, "Half a topic");
    screen.getByRole("button", { name: "Move #announcements" }).focus();
    await user.keyboard("{ArrowDown}");
    expect(await screen.findByText("The new order is saved.")).toBeInTheDocument();
    const form = await card("Edit channel");
    expect(within(form).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
    expect(within(form).getByRole("textbox", { name: "Topic" })).toHaveValue("Half a topic");
    expect(pick("announcements")).toHaveAttribute("aria-pressed", "true");
  });

  it("asks nothing when the row the card shows is clicked again, and keeps the draft (CodeRabbit on #218)", async () => {
    routed({ [`GET ${CHANNELS}`]: { status: 200, body: listed } });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    await user.type(within(await card("Edit channel")).getByRole("textbox", { name: "Topic" }), "A draft");
    await user.click(pick("announcements"));
    expect(screen.queryByText(/^Drop your changes/)).toBeNull();
    expect(within(await card("Edit channel")).getByRole("textbox", { name: "Topic" })).toHaveValue("A draft");
  });

  it("keeps a draft for a channel archived elsewhere till it's dropped, then asks nothing more (CodeRabbit's second look at #218)", async () => {
    let reads = 0;
    routed({
      [`GET ${CHANNELS}`]: () => {
        reads += 1;
        // #general archived elsewhere by the second read.
        return { status: 200, body: reads === 1 ? listed : { ...listed, items: [listed.items[0], channel("general", { archived: true, version: 2 }), listed.items[2]] } };
      },
    });
    const user = userEvent.setup();
    const { queryClient } = renderApp({ path: "/admin/community", modules: [community], session: staff });

    await card("Edit channel");
    await user.click(pick("general"));
    await user.type(within(await card("Edit channel")).getByRole("textbox", { name: "Topic" }), " and more");
    await act(async () => {
      await queryClient.refetchQueries({ predicate: (query) => JSON.stringify(query.queryKey).includes("/admin/channels") });
    });
    const form = await card("Edit channel");
    expect(await within(form).findByText(/^#general was archived meanwhile, so these changes can't be saved to it\./)).toBeInTheDocument();
    expect(within(form).getByRole("textbox", { name: "Name" })).toHaveValue("general");
    expect(within(form).getByRole("textbox", { name: "Topic" })).toHaveValue("Talk about anything and more");
    expect(within(form).getByRole("button", { name: "Save" })).toBeDisabled();
    await user.click(within(form).getByRole("button", { name: "Drop them" }));
    await waitFor(() => {
      expect(within(screen.getByRole("region", { name: "Edit channel" })).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
    });
    await user.click(screen.getByRole("button", { name: "New channel" }));
    expect(screen.queryByText(/^Drop your changes/)).toBeNull();
    expect(await card("New channel")).toBeInTheDocument();
  });

  it("moves the card to the first channel when the one it shows is archived elsewhere with no draft", async () => {
    let reads = 0;
    routed({
      [`GET ${CHANNELS}`]: () => {
        reads += 1;
        return { status: 200, body: reads === 1 ? listed : { ...listed, items: [listed.items[0], channel("general", { archived: true, version: 2 }), listed.items[2]] } };
      },
    });
    const user = userEvent.setup();
    const { queryClient } = renderApp({ path: "/admin/community", modules: [community], session: staff });

    await card("Edit channel");
    await user.click(pick("general"));
    await act(async () => {
      await queryClient.refetchQueries({ predicate: (query) => JSON.stringify(query.queryKey).includes("/admin/channels") });
    });
    await waitFor(() => {
      expect(within(screen.getByRole("region", { name: "Edit channel" })).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
    });
    expect(screen.queryByText(/was archived meanwhile/)).toBeNull();
  });

  it("puts focus in the card's first field each time it opens again, not as the page loads (CodeRabbit on #218)", async () => {
    routed({ [`GET ${CHANNELS}`]: { status: 200, body: listed } });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    const name = within(await card("Edit channel")).getByRole("textbox", { name: "Name" });
    expect(name).not.toHaveFocus();
    await user.click(screen.getByRole("button", { name: "New channel" }));
    await waitFor(async () => {
      expect(within(await card("New channel")).getByRole("textbox", { name: "Name" })).toHaveFocus();
    });
    await user.click(pick("general"));
    await waitFor(async () => {
      expect(within(await card("Edit channel")).getByRole("textbox", { name: "Name" })).toHaveFocus();
    });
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

    await card("Edit channel");
    await user.click(screen.getByRole("button", { name: "New channel" }));
    let form = await card("New channel");
    expect(within(form).getByRole("textbox", { name: "Name" })).toHaveValue("");
    await user.type(within(form).getByRole("textbox", { name: "Name" }), "Art");
    await user.selectOptions(within(form).getByRole("combobox", { name: "Who can post" }), "roles");
    await user.type(within(form).getByRole("textbox", { name: "The roles that post in it" }), "artist, moderator");
    await user.selectOptions(within(form).getByRole("combobox", { name: "Slow mode: time between someone's messages" }), "60");
    // The board's words for what a channel posts by itself.
    expect(within(form).getByRole("switch", { name: "A new blog post" })).not.toBeChecked();
    await user.click(within(form).getByRole("switch", { name: "A new release" }));
    await user.click(within(form).getByRole("button", { name: "Open the channel" }));
    expect(await screen.findByText("#art is open.")).toBeInTheDocument();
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

    await user.click(pick("general"));
    expect(pick("general")).toHaveAttribute("aria-pressed", "true");
    form = await card("Edit channel");
    expect(within(form).getByRole("textbox", { name: "Topic" })).toHaveValue("Talk about anything");
    await user.selectOptions(within(form).getByRole("combobox", { name: "Who can read" }), "members");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/id-general`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/id-general`)[0])).toMatchObject({ slug: "general", read: "members", topic: "Talk about anything" });

    // Still #general's card once it's saved.
    form = await card("Edit channel");
    expect(within(form).getByRole("textbox", { name: "Name" })).toHaveValue("general");
    await user.click(within(form).getByRole("button", { name: "Archive channel" }));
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

    await card("Edit channel");
    await user.click(screen.getByRole("button", { name: "New channel" }));
    const form = await card("New channel");
    await user.type(within(form).getByRole("textbox", { name: "Name" }), "general");
    await user.click(within(form).getByRole("button", { name: "Open the channel" }));
    expect(await within(form).findByText("Another channel is called general.")).toBeInTheDocument();
  });

  it("puts a dragged channel where it's dropped, and back when the list changed during the drag", async () => {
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
      [`PUT ${CHANNELS}/order`]: { status: 200, body: { ...four, items: [...four.items.slice(1, 4), channel("old")] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    const list = await screen.findByRole("list", { name: "Channels" });
    const grip = (slug: string) => screen.getByRole("button", { name: `Move #${slug}` });
    dragRow(grip("b"), 2, { letGo: false });
    fireEvent.click(screen.getByRole("button", { name: "Restore #old" }));
    await waitFor(() => {
      expect(within(list).queryByText("#a")).toBeNull();
    });
    fireEvent.pointerUp(window, { pointerId: 1 });
    expect(sentTo(sent, "PUT", `${CHANNELS}/order`)).toHaveLength(0);
    dragRow(grip("b"), 2, { pointerType: "touch" });
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/order`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/order`)[0])).toEqual({ ids: ["id-c", "id-d", "id-b", "id-old"] });
    // Pressed instead, the grip shows its buttons: nobody has to drag.
    await screen.findByText("The new order is saved.");
    await user.click(grip("c"));
    await user.click(screen.getByRole("button", { name: "Move #c up" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/order`)).toHaveLength(2);
    });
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

    const form = await card("Edit channel");
    const stored = await within(form).findByRole("checkbox", { name: "Member" });
    expect(stored).toBeChecked();
    await user.click(stored);
    await user.click(within(form).getByRole("checkbox", { name: "Artist" }));
    await user.click(within(form).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/id-general`)).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/id-general`)[0])).toMatchObject({ read_roles: ["artist"] });
  });

  it("lets a save that ends late leave the card on the channel chosen since", async () => {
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

    await card("Edit channel");
    await user.click(pick("general"));
    await user.click(within(await card("Edit channel")).getByRole("button", { name: "Save" }));
    await user.click(pick("announcements"));
    expect(within(await card("Edit channel")).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
    act(() => {
      finish({ status: 200, body: channel("general") });
    });
    expect(await screen.findByText("#general is saved.")).toBeInTheDocument();
    expect(within(await card("Edit channel")).getByRole("textbox", { name: "Name" })).toHaveValue("announcements");
    expect(pick("announcements")).toHaveAttribute("aria-pressed", "true");
  });

  it("keeps the channel card and its draft when reading the channels again fails", async () => {
    let reads = 0;
    routed({
      [`GET ${CHANNELS}`]: () => {
        reads += 1;
        return reads === 1 ? { status: 200, body: listed } : problem(503, "kernel.unavailable");
      },
    });
    const user = userEvent.setup();
    const { queryClient } = renderApp({ path: "/admin/community", modules: [community], session: staff });
    await card("Edit channel");
    await user.click(pick("general"));
    const topic = within(await card("Edit channel")).getByRole("textbox", { name: "Topic" });
    await user.clear(topic);
    await user.type(topic, "Half a new topic");
    await act(async () => {
      await queryClient.refetchQueries({ predicate: (query) => JSON.stringify(query.queryKey).includes("/admin/channels") });
    });
    // The list stays with a way to read it again, and the card with its words (CodeRabbit on #214).
    expect(await screen.findByText("The channels couldn't be loaded.")).toBeInTheDocument();
    expect(within(await card("Edit channel")).getByRole("textbox", { name: "Topic" })).toHaveValue("Half a new topic");
  });

  it("says when the sign-up mode can't be read, with a retry", async () => {
    let reads = 0;
    routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [OVERVIEW]: () => {
        reads += 1;
        return reads === 1 ? problem(503, "kernel.unavailable") : overview([], { sign_up: "closed" });
      },
      "GET /api/kernel/admin/settings/community": SETTINGS_READ,
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: owner });

    const failed = await screen.findByText("The sign-up mode couldn't be loaded.");
    expect(screen.queryByText("Reading the sign-up mode…")).toBeNull();
    await user.click(within(failed.closest("[role=alert]") as HTMLElement).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/Nobody can make an account: sign-up is closed\./)).toBeInTheDocument();
  });

  it("asks before a changed draft is dropped, names what's saving, and lists a type no longer offered", async () => {
    let finish: (answer: Answer) => void = () => undefined;
    routed({
      [`GET ${CHANNELS}`]: { status: 200, body: { ...listed, items: [channel("general", { announces: ["shop.product"] })] } },
      [`PUT ${CHANNELS}/id-general`]: () =>
        new Promise<Answer>((resolve) => {
          finish = resolve;
        }),
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    let form = await card("Edit channel");
    const marketplace = within(form).getByRole("switch", { name: "Something new in the Marketplace" });
    expect(marketplace).toBeChecked();
    await user.type(within(form).getByRole("textbox", { name: "Topic" }), "New words");
    await user.click(screen.getByRole("button", { name: "New channel" }));
    expect(within(form).getByText("Drop your changes to #general?")).toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Keep editing" }));
    expect(within(form).queryByText("Drop your changes to #general?")).toBeNull();
    expect(within(form).getByRole("textbox", { name: "Topic" })).toHaveValue("New words");
    await user.click(within(form).getByRole("switch", { name: "Something new in the Marketplace" }));
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(within(form).getByRole("button", { name: "Saving…" })).toBeDisabled();
    act(() => {
      finish({ status: 200, body: channel("general") });
    });
    expect(await screen.findByText("#general is saved.")).toBeInTheDocument();

    // Dropped when the person says so: the card starts a new channel.
    form = await card("Edit channel");
    await user.type(within(form).getByRole("textbox", { name: "Topic" }), "More");
    await user.click(screen.getByRole("button", { name: "New channel" }));
    await user.click(within(form).getByRole("button", { name: "Drop them" }));
    expect(within(await card("New channel")).getByRole("textbox", { name: "Name" })).toHaveValue("");
  });

  it("sends the version it opened, and offers theirs or yours when someone saved since", async () => {
    let saves = 0;
    const theirs = channel("general", { topic: "Their topic", version: 3 });
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [`PUT ${CHANNELS}/id-general`]: () => {
        saves += 1;
        return saves === 1 ? problem(409, "community.channel_changed", { channel: theirs }) : { status: 200, body: channel("general", { version: 4 }) };
      },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: staff });

    await card("Edit channel");
    await user.click(pick("general"));
    const form = await card("Edit channel");
    await user.selectOptions(within(form).getByRole("combobox", { name: "Who can read" }), "members");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(await within(form).findByText(/Someone saved #general since you opened it\./)).toBeInTheDocument();
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/id-general`)[0])).toMatchObject({ version: 1 });
    await user.click(within(form).getByRole("button", { name: "Save mine over theirs" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", `${CHANNELS}/id-general`)).toHaveLength(2);
    });
    expect(await json(sentTo(sent, "PUT", `${CHANNELS}/id-general`)[1])).toMatchObject({ version: 3, read: "members" });
  });

  it("names the sign-up mode and saves community's settings through the kernel", async () => {
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [OVERVIEW]: overview([], { sign_up: "invite" }),
      "GET /api/kernel/admin/settings/community": SETTINGS_READ,
      "PUT /api/kernel/admin/settings/community": { status: 200, body: { version: 3, changed: ["hold_repeats"], merged: [] } },
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/community", modules: [community], session: owner });

    const settings = await card("Community settings");
    expect(within(settings).getByText("Anyone can join")).toBeInTheDocument();
    expect(await within(settings).findByText(/Only someone with an invite can make an account\./)).toBeInTheDocument();
    expect(within(settings).getByRole("link", { name: "Change it in Settings › Site" })).toHaveAttribute("href", "/admin/settings");
    expect(within(settings).getByText("Until they've been around for 7 days.")).toBeInTheDocument();
    await user.click(within(settings).getByRole("switch", { name: /Repeated messages wait for a moderator/ }));
    // CA5 (0.2.0): Direct messages, on until turned off.
    const direct = within(settings).getByRole("switch", { name: /Direct messages/ });
    expect(direct).toBeChecked();
    expect(within(settings).getByText("Members can message each other")).toBeInTheDocument();
    await user.click(direct);
    await user.click(within(screen.getByRole("region", { name: "Changes not saved" })).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", "/api/kernel/admin/settings/community")).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", "/api/kernel/admin/settings/community")[0])).toEqual({ version: 2, changes: { hold_repeats: false, direct_messages: false } });
  });

  it("draws Badges as chips to take off, with Add a role for the roles not chosen", async () => {
    const sent = routed({
      [`GET ${CHANNELS}`]: { status: 200, body: listed },
      [OVERVIEW]: overview([], { sign_up: "open" }),
      "GET /api/kernel/admin/settings/community": SETTINGS_READ,
      "GET /api/auth/admin/roles": {
        status: 200,
        body: {
          roles: [
            { id: "owner", name: "Owner", builtin: true, permissions: [] },
            { id: "admin", name: "Admin", builtin: true, permissions: [] },
            { id: "artist", name: "Artist", builtin: true, permissions: [] },
            { id: "member", name: "Member", builtin: true, permissions: [] },
          ],
        },
      },
      "PUT /api/kernel/admin/settings/community": { status: 200, body: { version: 3, changed: ["badges"], merged: [] } },
    });
    const user = userEvent.setup();
    renderApp({
      path: "/admin/community",
      modules: [community],
      session: testUser({ name: "Owner", roles: ["member", "admin"], second_factor: true, permissions: [MANAGE, "kernel.settings.manage", "auth.user.manage"] }),
    });

    const settings = await card("Community settings");
    const badges = await within(settings).findByRole("group", { name: "Badges" });
    expect(badges).toHaveAccessibleDescription("The roles whose name shows beside a member's. Their holders are the Artists.");
    expect(within(badges).getByText("Artist")).toBeInTheDocument();
    const add = within(badges).getByRole("combobox", { name: "Add a role" });
    // Not the owner's role, not Member (every member holds it), and not one already chosen.
    expect(within(add).getAllByRole("option").map((each) => each.textContent)).toEqual(["Add a role", "Admin"]);
    await user.selectOptions(add, "admin");
    await user.click(within(badges).getByRole("button", { name: "Remove Artist" }));
    expect(within(badges).queryByRole("button", { name: "Remove Artist" })).toBeNull();
    expect(within(badges).getByRole("button", { name: "Remove Admin" })).toBeInTheDocument();
    await user.click(within(screen.getByRole("region", { name: "Changes not saved" })).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sentTo(sent, "PUT", "/api/kernel/admin/settings/community")).toHaveLength(1);
    });
    expect(await json(sentTo(sent, "PUT", "/api/kernel/admin/settings/community")[0])).toEqual({ version: 2, changes: { badges: ["admin"] } });
  });
});
