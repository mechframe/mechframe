// What's new to the reader in each channel (`dev plans/contracts/community-unread.md` §2):
// the counts beside the channels, kept in the overview's answer and moved as the socket
// speaks; the "New" line's place in a feed; and the mark the page leaves as they read.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useSyncExternalStore } from "react";

import { ApiProblem } from "@/kernel";

import { READ, api, keys, sooner, type Community, type Earlier, type MessageView, type Messages } from "./api";

/** The most a count reads to, as the server's: past 99 it's "99+". */
export const MOST_UNREAD = 100;
/** How often the page says what's been read, at most. */
const READ_EVERY = 5_000;

/**
 * The channel's count, made `change` of what it was. One never opened counts nothing till
 * it's `opened`. The channels being read again meanwhile may have been answered without
 * this, so they're asked for again.
 */
export function recount(client: QueryClient, slug: string, change: (now: number) => number, opened = false): void {
  const channels = client.getQueryState<Community>(keys.overview);
  if (!channels?.data) return;
  client.setQueryData<Community>(
    keys.overview,
    (now) =>
      now && {
        ...now,
        channels: now.channels.map((each) =>
          each.slug === slug && each.can_read && (opened || each.unread !== null) ? { ...each, unread: change(each.unread ?? 0) } : each,
        ),
      },
    // As old as it was: a refused channel is settled by a read of them, never by a count (`useLive`).
    { updatedAt: channels.dataUpdatedAt },
  );
  if (channels.fetchStatus === "fetching") void client.invalidateQueries({ queryKey: keys.overview });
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

/** The reads on their way, and what the socket has said of their channel since each was sent. */
const sending = new Set<{ client: QueryClient; slug: string; counted: boolean; more: boolean }>();

/** The socket says one more is new in the channel. */
export function hearUnread(client: QueryClient, slug: string): void {
  for (const each of sending) if (each.client === client && each.slug === slug) each.more = true;
  recount(client, slug, (now) => Math.min(now + 1, MOST_UNREAD));
}

/** The socket says how many are new in the channel now. */
export function hearCount(client: QueryClient, slug: string, unread: number): void {
  for (const each of sending) if (each.client === client && each.slug === slug) each.counted = true;
  recount(client, slug, () => unread, true);
}

async function markRead(client: QueryClient, slug: string, upto: string | null): Promise<void> {
  const mine = { client, slug, counted: false, more: false };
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
  // The socket has said what's left, and added what came after it.
  if (mine.counted) return;
  // One that came since is still to be read: a mark of its own follows.
  if (newest(client, slug) !== upto) return;
  // One came once they had left, before this read or after it: the server knows (CodeRabbit on #259).
  if (mine.more) void client.invalidateQueries({ queryKey: keys.overview });
  else recount(client, slug, () => 0, true);
}

/**
 * Marks the channel `slug` read up to its newest message, `upto` (null in an empty one),
 * while the reader is `reading` it and its `count` isn't 0 (null: never opened). At most
 * every 5 seconds, and the last at once when they stop: scrolled up, gone to another tab,
 * another channel or another page.
 */
export function useMarkRead(slug: string | null, upto: string | null, count: number | null, reading: boolean): void {
  const client = useQueryClient();
  const last = useRef<{ slug: string; at: number } | null>(null);
  const waiting = useRef<{ slug: string; send: () => void; timer: ReturnType<typeof setTimeout> } | null>(null);
  useEffect(() => {
    const before = waiting.current;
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
  }, [client, slug, upto, count, reading]);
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

/** Whether the reader has the tab in front. */
export function useTabVisible(): boolean {
  return useSyncExternalStore(onVisibility, () => document.visibilityState !== "hidden");
}
