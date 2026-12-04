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
// for a channel no longer on screen is dropped.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { useSession } from "@/kernel";

import { LIVE, TICKET, api, keys, type MessageView, type Messages, type Online, type ThreadView } from "./api";

export type LiveStatus = "connecting" | "live" | "reconnecting";
export type Typing = { name: string; thread: string | null };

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
  | { type: "typing"; channel?: string; name: string; thread: string | null }
  | ({ type: "online" } & Online)
  | { type: "channels.changed" }
  | { type: "ping"; n: number };

function replace(items: MessageView[], message: MessageView): MessageView[] {
  return items.map((each) => (each.id === message.id ? message : each));
}

/** `message` in its place among `items` when one has its id (a placeholder a dismissal lets through), else at the end. */
function upsert(items: MessageView[], message: MessageView): MessageView[] {
  return items.some((each) => each.id === message.id) ? replace(items, message) : [...items, message];
}

/** Puts what the socket heard in place in the queries of `slug`'s page and its threads. */
export function apply(client: QueryClient, slug: string, heard: Heard): void {
  const page = keys.page(slug);
  if (heard.type === "message.new") {
    const { message } = heard;
    // A message held after an edit reads as deleted to the others; a dismissal sends it as new,
    // and it takes its placeholder's place, in the feed and as an open thread's root (Codex on #214).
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
    client.setQueryData<Messages>(page, (now) => (now ? { ...now, items: replace(now.items, message) } : now));
    for (const [key, now] of client.getQueriesData<ThreadView>({ queryKey: ["community", "thread"] })) {
      if (!now) continue;
      client.setQueryData<ThreadView>(key, {
        ...now,
        root: now.root.id === message.id ? message : now.root,
        items: replace(now.items, message),
      });
    }
    return;
  }
  if (heard.type === "message.gone") {
    client.setQueryData<Messages>(page, (now) => (now ? { ...now, items: now.items.filter((each) => each.id !== heard.id) } : now));
    for (const [key, now] of client.getQueriesData<ThreadView>({ queryKey: ["community", "thread"] })) {
      if (now) client.setQueryData<ThreadView>(key, { ...now, items: now.items.filter((each) => each.id !== heard.id) });
    }
    client.removeQueries({ queryKey: keys.thread(heard.id) });
    return;
  }
  if (heard.type === "thread.changed") {
    const thread = heard.count > 0 && heard.last_at ? { count: heard.count, last_at: heard.last_at } : null;
    client.setQueryData<Messages>(page, (now) =>
      now ? { ...now, items: now.items.map((each) => (each.id === heard.id ? { ...each, thread } : each)) } : now,
    );
    return;
  }
  if (heard.type === "channels.changed") {
    void client.invalidateQueries({ queryKey: keys.overview });
  }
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
  const [typing, setTyping] = useState<(Typing & { until: number; slug: string | null })[]>([]);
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
  const threadRef = useRef<string | null>(thread);
  const lastTyped = useRef(0);
  useEffect(() => {
    threadRef.current = thread;
  }, [thread]);

  const readAgain = useCallback(() => {
    const now = watching.current;
    if (now) void client.invalidateQueries({ queryKey: keys.page(now) });
    if (threadRef.current) void client.invalidateQueries({ queryKey: keys.thread(threadRef.current) });
    void client.invalidateQueries({ queryKey: keys.overview });
  }, [client]);

  useEffect(() => {
    if (account === null) return undefined;
    let over = false;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let reading: ReturnType<typeof setInterval> | undefined;

    const stopReading = () => {
      if (reading !== undefined) clearInterval(reading);
      reading = undefined;
    };

    // Another try after 1, 2, 4… up to 30 seconds, reading the page again meanwhile.
    const later = (code?: number) => {
      tries += 1;
      setStatus("reconnecting");
      if (reading === undefined) reading = setInterval(readAgain, READ_AGAIN);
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
      opened.onopen = () => {
        if (tries > 0) readAgain();
        tries = 0;
        stopReading();
        setStatus("live");
        if (watching.current && watching.current !== refused.current?.slug) opened.send(JSON.stringify({ watch: watching.current }));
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
          setOnline({ names: heard.names, count: heard.count });
        } else if (heard.type === "channels.changed") {
          // With a channel on screen or none (CodeRabbit on #214).
          void client.invalidateQueries({ queryKey: keys.overview });
        } else if (!watching.current || heard.channel !== watching.current) {
          // From a channel that was on screen as it was sent: it's not this one's (CodeRabbit on #214).
        } else if (heard.type === "typing") {
          const until = Date.now() + TYPING_SHOWS;
          const where = watching.current;
          setTyping((now) => [...now.filter((each) => each.name !== heard.name), { name: heard.name, thread: heard.thread, until, slug: where }]);
        } else {
          if (heard.type === "message.new") {
            setTyping((now) => now.filter((each) => each.name !== heard.message.author?.name));
          }
          apply(client, watching.current, heard);
        }
      };
      opened.onclose = (event) => {
        if (socket.current === opened) socket.current = null;
        if (over) return;
        if (event.code === MAY_NOT_READ || event.code === NOT_THERE) {
          // Read again at once: the page learns it's closed, or a newer read lets it be watched again (CodeRabbit on #214).
          refused.current = watching.current ? { slug: watching.current, at: Date.now() } : null;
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
    if ((moved || settled) && slug && slug !== refused.current?.slug && now && now.readyState === WebSocket.OPEN) {
      now.send(JSON.stringify({ watch: slug }));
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

  const typed = useCallback((inThread: string | null) => {
    const now = socket.current;
    const at = Date.now();
    if (!watching.current || !now || now.readyState !== WebSocket.OPEN || at - lastTyped.current < TYPING_EVERY) return;
    lastTyped.current = at;
    now.send(JSON.stringify(inThread ? { typing: watching.current, thread: inThread } : { typing: watching.current }));
  }, []);

  const here = typing.filter((each) => each.slug === slug).map(({ name, thread: where }) => ({ name, thread: where }));
  return { status, online, typing: here, typed };
}

/** Who's typing, in words: "Ana is typing…", "Ana and Bo are typing…", "Several people are typing…". */
export function typingWords(names: string[]): string | null {
  const [first, second] = names;
  if (first === undefined) return null;
  if (second === undefined) return `${first} is typing…`;
  if (names.length === 2) return `${first} and ${second} are typing…`;
  return "Several people are typing…";
}
