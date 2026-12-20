// What's new to the reader in each channel (`dev plans/contracts/community-unread.md` §2):
// the counts beside the channels, kept in the overview's answer and moved as the socket
// speaks; the "New" line's place in a feed; and the mark the page leaves as they read.
import { hashKey, useQueryClient, type QueryClient, type QueryKey } from "@tanstack/react-query";
import { useEffect, useRef, useSyncExternalStore } from "react";

import { ApiProblem } from "@/kernel";

import { READ, api, keys, readDms, readOverview, readPins, sooner, type ChannelCard, type Community, type Earlier, type MessageView, type Messages } from "./api";

/** The most a count reads to, as the server's: past 99 it's "99+". */
export const MOST_UNREAD = 100;
/** How often the page says what's been read, at most. */
const READ_EVERY = 5_000;

/** How many reads each query has started, so a read knows whether a newer one has. */
const started = new WeakMap<object, number>();

/**
 * Starts a read of `queryKey`'s query and gives back whether a newer read of it has started
 * since, as one does when TanStack cancels a read for a newer one. A read cancelled so runs on,
 * and its answer may be older than the newer read's: it reads no more pages and writes
 * nothing. It never reads TanStack's `signal`, which marks the query, not the read, so a
 * cancelled read's late look would have the newer read cancelled and lost when the reader
 * leaves (cubic and CodeRabbit on #281).
 */
export function readTurn(client: QueryClient, queryKey: QueryKey): () => boolean {
  const query = client.getQueryCache().find({ queryKey, exact: true });
  if (!query) return () => false;
  const mine = (started.get(query) ?? 0) + 1;
  started.set(query, mine);
  return () => started.get(query) !== mine;
}

/** What each client will read again once its first read has answered, by key. */
const waiting = new WeakMap<QueryClient, Set<string>>();

/**
 * Reads `queryKey` again. A first read still on its way may have been answered before what's just
 * been heard, so it's let finish and then asked again, once however much is heard (CodeRabbit on #261).
 */
function again(client: QueryClient, queryKey: QueryKey, queryFn: () => Promise<unknown>): void {
  const now = client.getQueryState(queryKey);
  if (now?.data !== undefined || now?.fetchStatus !== "fetching") {
    void client.invalidateQueries({ queryKey });
    return;
  }
  const key = hashKey(queryKey);
  const waits = waiting.get(client) ?? new Set<string>();
  if (waits.has(key)) return;
  waiting.set(client, waits.add(key));
  const ask = () => {
    waits.delete(key);
    void client.invalidateQueries({ queryKey });
  };
  // The read on its way, not another: a query being fetched answers everyone who asks.
  client.query({ queryKey, queryFn }).then(ask, ask);
}

/**
 * Reads every query under `prefix` again, as `again` does, with no read of its own to name: one on
 * its first read is let finish and then asked again, as TanStack folds a read asked meanwhile into
 * the one on its way, which may have been answered before what was missed (0.4.2).
 */
export function readAllAgain(client: QueryClient, prefix: QueryKey): void {
  for (const query of client.getQueryCache().findAll({ queryKey: prefix })) {
    const { queryKey } = query;
    const running = query.state.data === undefined && query.state.fetchStatus === "fetching" ? query.promise : undefined;
    if (running === undefined) {
      void client.invalidateQueries({ queryKey, exact: true });
      continue;
    }
    const key = query.queryHash;
    const waits = waiting.get(client) ?? new Set<string>();
    if (waits.has(key)) continue;
    waiting.set(client, waits.add(key));
    const ask = () => {
      waits.delete(key);
      void client.invalidateQueries({ queryKey, exact: true });
    };
    running.then(ask, ask);
  }
}

/** Reads the channels again, after a first read still on its way. */
export function readChannelsAgain(client: QueryClient): void {
  again(client, keys.overview, readOverview);
}

/** Reads the list of what's pinned in `slug` again, after a first read still on its way. */
export function readPinsAgain(client: QueryClient, slug: string): void {
  again(client, keys.pins(slug), () => readPins(slug));
}

/** Reads the conversation's messages again if they're being read: that answer may be from before what's just been heard. */
export function readDmsAgain(client: QueryClient, id: string): void {
  if (client.getQueryState(keys.dm(id))?.fetchStatus === "fetching") again(client, keys.dm(id), () => readDms(id));
}

/**
 * The channel's card in the overview's answer, made `change` of what it was. The channels being
 * read again meanwhile may have been answered without this, so they're asked for again.
 */
function changeCard(client: QueryClient, slug: string, change: (card: ChannelCard) => ChannelCard): void {
  const channels = client.getQueryState<Community>(keys.overview);
  if (!channels?.data) {
    if (channels?.fetchStatus === "fetching") readChannelsAgain(client);
    return;
  }
  client.setQueryData<Community>(
    keys.overview,
    (now) =>
      now && {
        ...now,
        channels: now.channels.map((each) => (each.slug === slug && each.can_read ? change(each) : each)),
      },
    // As old as it was: a refused channel is settled by a read of them, never by a count (`useLive`).
    { updatedAt: channels.dataUpdatedAt },
  );
  if (channels.fetchStatus === "fetching") void client.invalidateQueries({ queryKey: keys.overview });
}

/** The channel's count, made `change` of what it was. One never opened counts nothing till it's `opened`. */
export function recount(client: QueryClient, slug: string, change: (now: number) => number, opened = false): void {
  changeCard(client, slug, (card) => (opened || card.unread !== null ? { ...card, unread: change(card.unread ?? 0) } : card));
}

/** The socket says how many messages are pinned in the channel now (0.4.0): an open list of them is read again. */
export function hearPins(client: QueryClient, slug: string, pins: number): void {
  changeCard(client, slug, (card) => ({ ...card, pins }));
  readPinsAgain(client, slug);
}

/**
 * The id of the message the "New" line goes over, where the unread ones start: that message;
 * the next one once it's deleted; the first shown when it's on an earlier page. None when
 * everything shown is older.
 */
export function newLineAt(items: MessageView[], from: Messages["new_from"]): string | null {
  if (!from) return null;
  const at = items.find((each) => each.id === from.id) ?? items.find((each) => !sooner(each, from));
  return at?.id ?? null;
}

/** The newest message on the channel's page now. */
function newest(client: QueryClient, slug: string): string | null {
  const page = client.getQueryData<Messages>(keys.page(slug))?.items.at(-1);
  return (page ?? client.getQueryData<Earlier | null>(keys.earlier(slug))?.items.at(-1))?.id ?? null;
}

/** The reads on their way, and whether the socket has said their channel's count since each was sent. */
const sending = new Set<{ client: QueryClient; slug: string; counted: boolean }>();

/** The socket says how many are new in the channel now. */
export function hearCount(client: QueryClient, slug: string, unread: number): void {
  for (const each of sending) if (each.client === client && each.slug === slug) each.counted = true;
  recount(client, slug, () => unread, true);
}

async function markRead(client: QueryClient, slug: string, upto: string | null): Promise<void> {
  const mine = { client, slug, counted: false };
  sending.add(mine);
  try {
    await api.POST(READ, { params: { path: { slug } }, body: { message: upto } });
  } catch (error) {
    // It stays unread: the next message, or the next visit, says so again. One that isn't there
    // any more is off the page once it's read again, and the newest left is read in its place.
    if (error instanceof ApiProblem && error.status === 404) void client.invalidateQueries({ queryKey: keys.page(slug) });
    return;
  } finally {
    sending.delete(mine);
  }
  // The socket has said how many are left, what came meanwhile among them, and says so again
  // if this read left fewer (CodeRabbit on #259).
  if (mine.counted) return;
  // One that came since is still to be read: a mark of its own follows.
  if (newest(client, slug) === upto) recount(client, slug, () => 0, true);
}

/**
 * Marks the channel `slug` read up to its newest message, `upto` (null in an empty one),
 * while the reader is `reading` it and its `count` isn't 0 (null: never opened). At most
 * every 5 seconds, and the last at once when they stop: scrolled up, gone to another tab,
 * another channel or another page. While they're `following` its end and a message has just
 * come under it, not yet seen to show, they haven't stopped (CodeRabbit on #259).
 */
export function useMarkRead(slug: string | null, upto: string | null, count: number | null, reading: boolean, following: boolean): void {
  const client = useQueryClient();
  const last = useRef<{ slug: string; at: number } | null>(null);
  const waiting = useRef<{ slug: string; send: () => void; timer: ReturnType<typeof setTimeout> } | null>(null);
  useEffect(() => {
    const before = waiting.current;
    if (before && before.slug === slug && !reading && following && count !== 0) return;
    waiting.current = null;
    if (before) clearTimeout(before.timer);
    const here = reading ? slug : null;
    // They stopped reading with a mark still to go: now, unless another tab's read came first.
    if (before && before.slug !== here && !(before.slug === slug && count === 0)) before.send();
    if (here === null || count === 0) return;
    const send = () => {
      waiting.current = null;
      last.current = { slug: here, at: Date.now() };
      void markRead(client, here, upto);
    };
    const left = last.current?.slug === here ? last.current.at + READ_EVERY - Date.now() : 0;
    if (left <= 0) send();
    else waiting.current = { slug: here, send, timer: setTimeout(send, left) };
  }, [client, slug, upto, count, reading, following]);
  useEffect(
    () => () => {
      const before = waiting.current;
      if (!before) return;
      clearTimeout(before.timer);
      before.send();
    },
    [],
  );
}

function onVisibility(changed: () => void): () => void {
  document.addEventListener("visibilitychange", changed);
  return () => {
    document.removeEventListener("visibilitychange", changed);
  };
}

/** A phone's width, where the list of pinned messages covers the whole feed (`community.css`). */
const PHONE = "(max-width: 560px)";

function onPhoneChange(changed: () => void): () => void {
  if (typeof window.matchMedia !== "function") return () => undefined;
  const query = window.matchMedia(PHONE);
  query.addEventListener("change", changed);
  return () => {
    query.removeEventListener("change", changed);
  };
}

/** Whether the page is a phone's width. */
export function usePhone(): boolean {
  return useSyncExternalStore(onPhoneChange, () => typeof window.matchMedia === "function" && window.matchMedia(PHONE).matches);
}

/** Whether the reader has the tab in front. */
export function useTabVisible(): boolean {
  return useSyncExternalStore(onVisibility, () => document.visibilityState !== "hidden");
}
