// The live socket (`dev plans/contracts/community.md` §2, Live): writes go over HTTP,
// the socket only tells. It watches the channel on screen and puts what it hears in
// place in the page's and the thread's queries: a new message, an edit, a delete, a
// thread's count. It sends typing at most every 3 seconds and answers pings.
//
// Signed in, it opens with a 60-second ticket from `POST /live/ticket`; the server
// closes a signed-in socket after 10 minutes (4401) and it takes a new ticket at once.
// Any other close is a reconnect after 1, 2, 4… up to 30 seconds, and the page and an
// open thread are read again then, so a message edited, held or deleted meanwhile is
// right; while it can't connect, they're read every 20 seconds. A channel the server
// refuses (4403, 4404) is read again at once and watched again only once a read newer
// than the refusal still has it on screen. Each frame about a channel names it, and one
// for a channel no longer on screen is dropped. Once the server has the watch it says
// `watching`, and the page and an open thread are read again, for what was sent between
// their read and the watch (0.4.2).
//
// Direct messages (0.2.0) need no watch: a signed-in socket hears its account's
// `dm.new`, `dm.changed`, `dm.gone` and `dm.read`, put in place in the conversation's,
// the inbox's and the unread mark's queries wherever the reader is (`applyDm`), and
// the other's typing in a conversation (`dmTyping`); `typedDm` says the reader is.
//
// Unread counts (0.3.0) need none either: `channel.count` sets a channel's to what it is now,
// as messages come and go there and once the reader has read further in any of their tabs.
//
// Pinned messages (0.4.0) reach every reader who may open the channel: `channel.pins` is how many
// are pinned there now, and the message itself comes as `message.changed`.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { useSession } from "@/kernel";

import { LIVE, SAID_FOR, TICKET, api, keys, sooner, type Earlier, type MessageView, type Messages, type Online, type Pins, type Said, type ThreadView } from "./api";
import { hearCount, hearPins, readAllAgain, readChannelsAgain, readDmsAgain, readPinsAgain } from "./reads";

export type LiveStatus = "connecting" | "live" | "reconnecting";
export type Typing = { name: string; thread: string | null };
/** Someone typing in a conversation: the other participant. */
export type DmTyping = { conversation: string; id: string; name: string };

const BAD_TICKET = 4401;
const MAY_NOT_READ = 4403;
const NOT_THERE = 4404;
const TOO_MANY = 4429;
const MOST_WAIT = 30_000;
const READ_AGAIN = 20_000;
const TYPING_EVERY = 3_000;
/** How long a "typing" stays on screen without another. */
const TYPING_SHOWS = 5_000;

type Heard =
  | { type: "message.new" | "message.changed"; channel?: string; message: MessageView }
  | { type: "message.gone"; channel?: string; id: string }
  | { type: "thread.changed"; channel?: string; id: string; count: number; last_at: string | null }
  | { type: "typing"; channel?: string; conversation?: string; id?: string; name: string; thread?: string | null }
  | DmHeard
  | ({ type: "online" } & Online)
  | { type: "channels.changed" }
  | { type: "channel.count"; channel: string; unread: number }
  | { type: "channel.pins"; channel: string; pins: number }
  | { type: "watching"; channel: string }
  | { type: "ping"; n: number };

/** What a signed-in socket hears of its account's direct messages. */
export type DmHeard =
  | { type: "dm.new" | "dm.changed"; conversation: string; message: MessageView }
  | { type: "dm.gone"; conversation: string; id: string }
  | { type: "dm.read"; conversation: string }
  /** A block or an unblock changed the conversation's card for both (0.2.1): read it again. */
  | { type: "dm.card"; conversation: string };

/** Whether what the socket said is of a direct message. */
function isDm(heard: Heard): heard is DmHeard {
  return heard.type.startsWith("dm.");
}

function replace(items: MessageView[], message: MessageView): MessageView[] {
  return items.map((each) => (each.id === message.id ? message : each));
}

/**
 * `message` in its place among `items`: where one has its id (a placeholder a dismissal
 * lets through), else in time, so an older one let through late isn't put last (CodeRabbit on #214).
 */
function upsert(items: MessageView[], message: MessageView): MessageView[] {
  if (items.some((each) => each.id === message.id)) return replace(items, message);
  const at = items.findIndex((each) => sooner(message, each));
  return at < 0 ? [...items, message] : [...items.slice(0, at), message, ...items.slice(at)];
}

/** `items` with the message `id` pinned no more, and nothing else of it changed. */
function unpin(items: MessageView[], id: string): MessageView[] {
  return items.map((each) => (each.id === id ? { ...each, pinned: false } : each));
}

/** A deleted channel message whose thread is empty now: nothing is left to keep it for. */
function bare(message: MessageView): boolean {
  return message.author === null && message.html === null && message.card === null;
}

/** Keeps what the socket said of a channel message a while, for a read on its way (CodeRabbit on #214). */
function remember(client: QueryClient, slug: string, said: Said): void {
  client.setQueryData<Said[]>(keys.said(slug), (now) => [...(now ?? []).filter((each) => each.at > said.at - SAID_FOR), said]);
}

/** `items` with the message `id`'s thread now `thread`: a deleted one whose last reply went goes too. */
function threaded(items: MessageView[], id: string, thread: MessageView["thread"]): MessageView[] {
  return items.flatMap((each) => (each.id !== id ? [each] : thread === null && bare(each) ? [] : [{ ...each, thread }]));
}

/**
 * A read of `slug` that began at `since`, its newest messages and the earlier ones, brought up to
 * what the socket said meanwhile, in the order it said it: what went stays gone, an edit stays, and
 * a new message is put in its place among the newest (CodeRabbit on #214). The channel's own feed,
 * or with `thread` that thread's replies: a new message is put in the one it's in alone.
 */
export function caughtUp(
  client: QueryClient,
  slug: string,
  since: number,
  newest: MessageView[],
  older: MessageView[],
  thread: string | null = null,
): { newest: MessageView[]; older: MessageView[] } {
  let top = newest;
  let rest = older;
  for (const each of client.getQueryData<Said[]>(keys.said(slug)) ?? []) {
    if (each.at < since) continue;
    if (each.kind === "gone") {
      top = top.filter((one) => one.id !== each.id);
      rest = rest.filter((one) => one.id !== each.id);
    } else if (each.kind === "thread") {
      // Its count only, so an edit heard apart from it stays (CodeRabbit on #214).
      top = threaded(top, each.id, each.thread);
      rest = threaded(rest, each.id, each.thread);
    } else if (each.kind === "unpinned") {
      top = unpin(top, each.id);
      rest = unpin(rest, each.id);
    } else if (top.some((one) => one.id === each.id)) {
      top = replace(top, each.message);
    } else if (rest.some((one) => one.id === each.id)) {
      rest = replace(rest, each.message);
    } else if (each.fresh && each.message.thread_id === thread) {
      top = upsert(top, each.message);
    }
  }
  return { newest: top, older: rest };
}

/** Puts what the socket heard in place in the queries of `slug`'s page and its threads. */
export function apply(client: QueryClient, slug: string, heard: Heard): void {
  const page = keys.page(slug);
  const earlier = keys.earlier(slug);
  if (heard.type === "message.new") {
    const { message } = heard;
    // A message held after an edit reads as deleted to the others; a dismissal sends it as new,
    // and it takes its placeholder's place, in the feed and as an open thread's root (Codex on #214).
    remember(client, slug, { at: Date.now(), id: message.id, kind: "message", message, fresh: true });
    if (message.thread_id === null) {
      client.setQueryData<Messages>(page, (now) => (now ? { ...now, items: upsert(now.items, message) } : now));
      client.setQueryData<ThreadView>(keys.thread(message.id), (now) => (now ? { ...now, root: message } : now));
    } else {
      client.setQueryData<ThreadView>(keys.thread(message.thread_id), (now) => (now ? { ...now, items: upsert(now.items, message) } : now));
    }
    return;
  }
  if (heard.type === "message.changed") {
    const { message } = heard;
    remember(client, slug, { at: Date.now(), id: message.id, kind: "message", message, fresh: false });
    client.setQueryData<Messages>(page, (now) => (now ? { ...now, items: replace(now.items, message) } : now));
    client.setQueryData<Earlier>(earlier, (now) => (now ? { ...now, items: replace(now.items, message) } : now));
    for (const [key, now] of client.getQueriesData<ThreadView>({ queryKey: ["community", "thread"] })) {
      if (!now) continue;
      client.setQueryData<ThreadView>(key, {
        ...now,
        root: now.root.id === message.id ? message : now.root,
        items: replace(now.items, message),
      });
    }
    // Pinned now, or still in the list of them: its words, or whether it's there, may have changed.
    if (message.pinned || client.getQueryData<Pins>(keys.pins(slug))?.items.some((each) => each.message.id === message.id)) {
      readPinsAgain(client, slug);
    }
    return;
  }
  if (heard.type === "message.gone") {
    client.setQueryData<Messages>(page, (now) => (now ? { ...now, items: now.items.filter((each) => each.id !== heard.id) } : now));
    client.setQueryData<Earlier>(earlier, (now) => (now ? { ...now, items: now.items.filter((each) => each.id !== heard.id) } : now));
    // Kept a while: an earlier page on its way when it went leaves it out (CodeRabbit on #214).
    remember(client, slug, { at: Date.now(), id: heard.id, kind: "gone" });
    for (const [key, now] of client.getQueriesData<ThreadView>({ queryKey: ["community", "thread"] })) {
      if (now) client.setQueryData<ThreadView>(key, { ...now, items: now.items.filter((each) => each.id !== heard.id) });
    }
    client.removeQueries({ queryKey: keys.thread(heard.id) });
    return;
  }
  if (heard.type === "thread.changed") {
    const thread = heard.count > 0 && heard.last_at ? { count: heard.count, last_at: heard.last_at } : null;
    // A deleted message whose last reply went goes too, as a read of the page would leave it out (CodeRabbit on #214).
    remember(client, slug, { at: Date.now(), id: heard.id, kind: "thread", thread });
    client.setQueryData<Messages>(page, (now) => (now ? { ...now, items: threaded(now.items, heard.id, thread) } : now));
    client.setQueryData<Earlier>(earlier, (now) => (now ? { ...now, items: threaded(now.items, heard.id, thread) } : now));
    // The open thread counts its replies over them too.
    client.setQueryData<ThreadView>(keys.thread(heard.id), (now) => (now ? { ...now, root: { ...now.root, thread } } : now));
    return;
  }
  if (heard.type === "channels.changed") {
    void client.invalidateQueries({ queryKey: keys.overview });
  }
}

/**
 * Takes the pin off the message `id` wherever it's drawn in the channel `slug`, and nothing else:
 * its words or its replies may have moved on since the reader's copy of it was read. It's kept a
 * while too: a read of the page on its way has it pinned still (Codex on #261).
 */
export function unpinned(client: QueryClient, slug: string, id: string): void {
  remember(client, slug, { at: Date.now(), id, kind: "unpinned" });
  client.setQueryData<Messages>(keys.page(slug), (now) => (now ? { ...now, items: unpin(now.items, id) } : now));
  client.setQueryData<Earlier>(keys.earlier(slug), (now) => (now ? { ...now, items: unpin(now.items, id) } : now));
  client.setQueryData<ThreadView>(keys.thread(id), (now) => (now ? { ...now, root: { ...now.root, pinned: false } } : now));
  client.setQueryData<Pins>(keys.pins(slug), (now) => (now ? { items: now.items.filter((each) => each.message.id !== id) } : now));
}

/**
 * Puts a direct message's event in place: the conversation's messages, its card and the inbox,
 * and the Messages button's mark: lit by one from the other, read again on a read.
 */
export function applyDm(client: QueryClient, heard: DmHeard): void {
  const messages = keys.dm(heard.conversation);
  if (heard.type === "dm.new" || heard.type === "dm.changed" || heard.type === "dm.gone") readDmsAgain(client, heard.conversation);
  if (heard.type === "dm.new") {
    const { message } = heard;
    client.setQueryData<Messages>(messages, (now) => (now ? { ...now, items: upsert(now.items, message) } : now));
    if (!message.mine) client.setQueryData<boolean>(keys.unread, true);
  } else if (heard.type === "dm.changed") {
    const { message } = heard;
    client.setQueryData<Messages>(messages, (now) => (now ? { ...now, items: replace(now.items, message) } : now));
    // An earlier message too, loaded apart from the newest (Codex on #233).
    client.setQueryData<Earlier | null>(keys.dmEarlier(heard.conversation), (now) => (now ? { ...now, items: replace(now.items, message) } : now));
  } else if (heard.type === "dm.gone") {
    client.setQueryData<Messages>(messages, (now) => (now ? { ...now, items: now.items.filter((each) => each.id !== heard.id) } : now));
    client.setQueryData<Earlier | null>(keys.dmEarlier(heard.conversation), (now) =>
      now ? { ...now, items: now.items.filter((each) => each.id !== heard.id) } : now,
    );
  } else if (heard.type === "dm.read") {
    void client.invalidateQueries({ queryKey: keys.unread });
  } else {
    // dm.card: who the reader blocked, for their other tabs' options (CodeRabbit on #236).
    void client.invalidateQueries({ queryKey: keys.blocks });
  }
  void client.invalidateQueries({ queryKey: keys.inbox });
  void client.invalidateQueries({ queryKey: keys.conversation(heard.conversation) });
}

function address(ticket: string | null): string {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}${LIVE}${ticket ? `?ticket=${encodeURIComponent(ticket)}` : ""}`;
}

/**
 * The socket for the channel `slug` (null while no channel may be watched), with
 * `thread` open beside it: how it stands, who's typing, who's online, and `typed`
 * to say the reader is typing (sent at most every 3 seconds). `readAt` is when the
 * channels were last read, which settles a refusal.
 */
export function useLive(slug: string | null, thread: string | null, readAt = 0) {
  const client = useQueryClient();
  const session = useSession();
  const account = session.status === "signed-in" ? session.user.id : session.status === "signed-out" ? "" : null;
  const [status, setStatus] = useState<LiveStatus>("connecting");
  const [online, setOnline] = useState<Online | null>(null);
  // Each one typing with the channel they were heard in, so another channel on screen shows none of them.
  // Each by their account: two people with one name are two people typing (CodeRabbit on #214).
  const [typing, setTyping] = useState<(Typing & { id: string; until: number; slug: string | null })[]>([]);
  // The other participant typing in each conversation, faded as a channel's is.
  const [dmTyping, setDmTyping] = useState<(DmTyping & { until: number })[]>([]);
  // A new account (signed in or out) is a new socket: connecting again, set while rendering as React asks.
  const [socketFor, setSocketFor] = useState(account);
  if (socketFor !== account) {
    setSocketFor(account);
    setStatus("connecting");
  }
  const socket = useRef<WebSocket | null>(null);
  const watching = useRef<string | null>(slug);
  // The channel the server last refused, and when: not watched again until a newer read has it.
  const refused = useRef<{ slug: string; at: number } | null>(null);
  // The channel this socket last asked to watch: a refusal is of that one, wherever the page is now (#214).
  const asked = useRef<string | null>(null);
  // Reading the page again every 20 seconds, while nothing live comes for what's on screen.
  const reading = useRef<ReturnType<typeof setInterval> | undefined>(undefined);
  const threadRef = useRef<string | null>(thread);
  const lastTyped = useRef(0);
  useEffect(() => {
    threadRef.current = thread;
  }, [thread]);

  const readAgain = useCallback(() => {
    const now = watching.current;
    if (now) void client.invalidateQueries({ queryKey: keys.page(now) });
    if (now) readPinsAgain(client, now);
    if (threadRef.current) void client.invalidateQueries({ queryKey: keys.thread(threadRef.current) });
    void client.invalidateQueries({ queryKey: keys.overview });
    // Direct messages missed meanwhile: the conversation on screen, the inbox and its mark.
    void client.invalidateQueries({ queryKey: ["community", "dms"] });
  }, [client]);

  useEffect(() => {
    if (account === null) return undefined;
    let over = false;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const stopReading = () => {
      if (reading.current !== undefined) clearInterval(reading.current);
      reading.current = undefined;
    };

    // Another try after 1, 2, 4… up to 30 seconds, reading the page again meanwhile.
    const later = (code?: number) => {
      tries += 1;
      setStatus("reconnecting");
      reading.current ??= setInterval(readAgain, READ_AGAIN);
      const wait = code === TOO_MANY ? MOST_WAIT : Math.min(1000 * 2 ** (tries - 1), MOST_WAIT);
      timer = setTimeout(() => void open(), wait);
    };

    const open = async () => {
      let ticket: string | null = null;
      if (account) {
        try {
          const { data } = await api.POST(TICKET);
          ticket = data?.ticket ?? null;
        } catch {
          ticket = null;
        }
        if (over) return;
        // Signed in, never a socket without a ticket: it would miss the reader's own held
        // messages and be refused their channels (Codex on #214). It tries again instead.
        if (ticket === null) {
          later();
          return;
        }
      }
      if (over) return;
      const opened = new WebSocket(address(ticket));
      socket.current = opened;
      // The server says who's online first once this socket is in its hub (`presence_for`).
      let inHub = false;
      opened.onopen = () => {
        if (tries > 0) readAgain();
        tries = 0;
        asked.current = null;
        if (watching.current && watching.current === refused.current?.slug) {
          // Open, but what's on screen was refused and no newer read has it yet: it isn't live,
          // and the page goes on being read until one does (CodeRabbit on #214).
          reading.current ??= setInterval(readAgain, READ_AGAIN);
          setStatus("reconnecting");
          return;
        }
        stopReading();
        setStatus("live");
        if (watching.current) {
          asked.current = watching.current;
          opened.send(JSON.stringify({ watch: watching.current }));
        }
      };
      opened.onmessage = (event: MessageEvent<string>) => {
        let heard: Heard;
        try {
          heard = JSON.parse(event.data) as Heard;
        } catch {
          return;
        }
        if (heard.type === "ping") {
          opened.send(JSON.stringify({ pong: heard.n }));
        } else if (heard.type === "online") {
          setOnline({ people: heard.people, count: heard.count });
          if (!inHub) {
            // A message, a read or a block between the page's read and the join reached no
            // socket: the direct messages are read again now, once a socket (CodeRabbit on #236).
            // The channels too, for a member's unread counts and how many are pinned in each
            // (a visitor's as well: CodeRabbit on #261).
            inHub = true;
            // A conversation on its first read is let finish first: that answer may be from
            // before what the socket missed (0.4.2).
            readAllAgain(client, ["community", "dms"]);
            readChannelsAgain(client);
          }
        } else if (heard.type === "watching") {
          // The server has the watch: what's sent from now on comes here, and what was sent
          // between the page's read and the watch is read again, the open thread's too (0.4.2).
          if (heard.channel === watching.current) {
            readAllAgain(client, keys.page(heard.channel));
            if (threadRef.current) readAllAgain(client, keys.thread(threadRef.current));
          }
        } else if (isDm(heard)) {
          // A direct message's: wherever the reader is, with no watch.
          if (heard.type === "dm.new") {
            const author = heard.message.author?.id;
            setDmTyping((now) => now.filter((each) => each.id !== author));
          }
          applyDm(client, heard);
        } else if (heard.type === "typing" && heard.conversation !== undefined) {
          const conversation = heard.conversation;
          const who = heard.id ?? heard.name;
          const until = Date.now() + TYPING_SHOWS;
          setDmTyping((now) => [...now.filter((each) => !(each.id === who && each.conversation === conversation)), { conversation, id: who, name: heard.name, until }]);
        } else if (heard.type === "channels.changed") {
          // With a channel on screen or none (CodeRabbit on #214).
          void client.invalidateQueries({ queryKey: keys.overview });
        } else if (heard.type === "channel.count") {
          hearCount(client, heard.channel, heard.unread);
        } else if (heard.type === "channel.pins") {
          hearPins(client, heard.channel, heard.pins);
        } else if (!watching.current || heard.channel !== watching.current) {
          // From a channel that was on screen as it was sent: it's not this one's (CodeRabbit on #214).
        } else if (heard.type === "typing") {
          const until = Date.now() + TYPING_SHOWS;
          const where = watching.current;
          const who = heard.id ?? heard.name;
          setTyping((now) => [...now.filter((each) => each.id !== who), { id: who, name: heard.name, thread: heard.thread ?? null, until, slug: where }]);
        } else {
          if (heard.type === "message.new") {
            const author = heard.message.author?.id;
            setTyping((now) => now.filter((each) => each.id !== author));
          }
          apply(client, watching.current, heard);
        }
      };
      opened.onclose = (event) => {
        if (socket.current === opened) socket.current = null;
        if (over) return;
        if (event.code === MAY_NOT_READ || event.code === NOT_THERE) {
          // Read again at once: the page learns it's closed, or a newer read lets it be watched again (CodeRabbit on #214).
          refused.current = asked.current ? { slug: asked.current, at: Date.now() } : null;
          readAgain();
        }
        // A signed-in socket's 10 minutes: a new ticket at once, nothing missed to read.
        if (event.code === BAD_TICKET && tries === 0) {
          tries = 1;
          void open();
          return;
        }
        later(event.code);
      };
    };

    void open();
    return () => {
      over = true;
      if (timer !== undefined) clearTimeout(timer);
      stopReading();
      socket.current?.close(1000);
      socket.current = null;
    };
  }, [account, client, readAgain]);

  // Another channel on screen, or a read newer than a refusal that still has it: the same socket watches it.
  useEffect(() => {
    const moved = watching.current !== slug;
    watching.current = slug;
    const was = refused.current;
    const settled = was !== null && (was.slug !== slug || readAt >= was.at);
    if (settled) refused.current = null;
    const now = socket.current;
    if ((moved || settled) && now && now.readyState === WebSocket.OPEN && slug !== refused.current?.slug) {
      // Watching what's on screen (or nothing to watch): live again, no more reading.
      if (reading.current !== undefined) clearInterval(reading.current);
      reading.current = undefined;
      setStatus("live");
      if (slug) {
        asked.current = slug;
        now.send(JSON.stringify({ watch: slug }));
      }
    }
  }, [slug, readAt]);

  // Typing fades on its own.
  useEffect(() => {
    if (!typing.length) return undefined;
    const next = Math.min(...typing.map((each) => each.until)) - Date.now();
    const timer = setTimeout(() => {
      setTyping((now) => now.filter((each) => each.until > Date.now()));
    }, Math.max(next, 50));
    return () => {
      clearTimeout(timer);
    };
  }, [typing]);

  useEffect(() => {
    if (!dmTyping.length) return undefined;
    const next = Math.min(...dmTyping.map((each) => each.until)) - Date.now();
    const timer = setTimeout(() => {
      setDmTyping((now) => now.filter((each) => each.until > Date.now()));
    }, Math.max(next, 50));
    return () => {
      clearTimeout(timer);
    };
  }, [dmTyping]);

  /** The reader is typing in the conversation `conversation`: the other hears so, at most every 3 seconds. */
  const typedDm = useCallback((conversation: string) => {
    const now = socket.current;
    const at = Date.now();
    if (!now || now.readyState !== WebSocket.OPEN || at - lastTyped.current < TYPING_EVERY) return;
    lastTyped.current = at;
    now.send(JSON.stringify({ typing: "dm", conversation }));
  }, []);

  const typed = useCallback((inThread: string | null) => {
    const now = socket.current;
    const at = Date.now();
    if (!watching.current || !now || now.readyState !== WebSocket.OPEN || at - lastTyped.current < TYPING_EVERY) return;
    lastTyped.current = at;
    now.send(JSON.stringify(inThread ? { typing: watching.current, thread: inThread } : { typing: watching.current }));
  }, []);

  const here = typing.filter((each) => each.slug === slug).map(({ name, thread: where }) => ({ name, thread: where }));
  const others = dmTyping.map(({ conversation, id, name }) => ({ conversation, id, name }));
  return { status, online, typing: here, typed, dmTyping: others, typedDm };
}

/** Who's typing, in words: "Ana is typing…", "Ana and Bo are typing…", "Several people are typing…". */
export function typingWords(names: string[]): string | null {
  const [first, second] = names;
  if (first === undefined) return null;
  if (second === undefined) return `${first} is typing…`;
  if (names.length === 2) return `${first} and ${second} are typing…`;
  return "Several people are typing…";
}
