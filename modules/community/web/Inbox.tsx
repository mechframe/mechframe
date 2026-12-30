// The inbox (community 0.2.0; VM Website's Messages board, DW2, DW4, DW7): "Conversations",
// newest first, each row the other's mark (a green dot when online), name, badge, time and the
// last message's first words ("You: " before one's own), with the accent's dot, read as
// ", unread", while something from them waits. A new conversation reads "No messages yet.", a
// departed member's "A former member" with an empty mark. Blocked people opens from its foot.
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Link } from "react-router";

import { Button, Dialog, LoadError, TimeAgo, useToast } from "@/kernel";

import { BLOCK, BLOCKS, MESSAGES_PATH, api, keys, readInbox, type Blocked, type ConversationCard } from "./api";
import { Mark } from "./icons";
import { Badge } from "./Person";
import { initials } from "./words";

export const NONE_YET = "No messages yet.";
/** DW4, an empty inbox: its last word links Community. */
export function Empty() {
  return (
    <p className="mf-dm-empty">
      No messages yet. Message someone from their name in{" "}
      <Link className="mf-community-link" to="/community">
        Community
      </Link>
      .
    </p>
  );
}
export const FORMER = "A former member";

/**
 * The other's mark: an Artist's initials in the accent's circle, anyone else's dashed ring with
 * the person in it, a green dot when online; an empty ring once they've gone.
 */
export function OtherMark({ card, artists, online }: { card: ConversationCard; artists: ReadonlySet<string>; online?: boolean }) {
  const other = card.with;
  // No one is online across a block (CM28).
  const lit = !card.blocked && (online ?? other?.online);
  return (
    <span className="mf-dm-mark-wrap">
      {other && artists.has(other.id) ? (
        <span className="mf-community-mark mf-community-mark--site" aria-hidden="true">
          {initials(other.name)}
        </span>
      ) : other ? (
        <span className="mf-community-mark" aria-hidden="true">
          <Mark name="person" size={20} />
        </span>
      ) : (
        <span className="mf-community-mark mf-community-mark--gone" aria-hidden="true" />
      )}
      {lit ? <span className="mf-dm-online" aria-hidden="true" /> : null}
    </span>
  );
}

function Row({ card, open, artists }: { card: ConversationCard; open: boolean; artists: ReadonlySet<string> }) {
  const name = card.with?.name ?? FORMER;
  const last = card.last ? `${card.last.mine ? "You: " : ""}${card.last.excerpt}` : NONE_YET;
  return (
    <li>
      <Link className="mf-dm-row" to={`${MESSAGES_PATH}/${card.id}`} aria-current={open ? "page" : undefined}>
        <OtherMark card={card} artists={artists} />
        <span className="mf-dm-row-main">
          <span className="mf-dm-row-head">
            <span className="mf-dm-row-name">{name}</span>
            {card.with ? <Badge author={card.with} artists={artists} /> : null}
            {card.last ? <TimeAgo at={card.last.at} className="mf-dm-row-time" /> : null}
          </span>
          <span className="mf-dm-row-line">
            <span className={card.unread ? "mf-dm-row-last mf-dm-row-last--unread" : "mf-dm-row-last"}>{last}</span>
            {card.unread ? (
              <>
                <span className="mf-community-unread" aria-hidden="true" />
                <span className="mf-visually-hidden">, unread</span>
              </>
            ) : null}
          </span>
        </span>
      </Link>
    </li>
  );
}

export function Inbox({ open, artists }: { open: string | null; artists: ReadonlySet<string> }) {
  // Every page "More conversations" loaded is one query, so the socket's word reads them all
  // again, each from the cursor the page before it now gives (CodeRabbit on #236).
  const inbox = useInfiniteQuery({
    queryKey: keys.inbox,
    initialPageParam: "",
    queryFn: ({ pageParam }) => readInbox(pageParam || null),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const client = useQueryClient();
  const [loading, setLoading] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const blockedRef = useRef<HTMLButtonElement>(null);
  const loadMore = async () => {
    setLoading(true);
    try {
      // A read the socket began runs to its end first: fetchNextPage would cancel it and add the
      // page to the rows it was replacing (CodeRabbit on #236).
      if (client.isFetching({ queryKey: keys.inbox })) await inbox.refetch({ cancelRefetch: false });
      await inbox.fetchNextPage({ cancelRefetch: false });
    } finally {
      setLoading(false);
    }
  };
  // A conversation that moved up between two reads is shown once.
  const items = (inbox.data?.pages.flatMap((page) => page.items) ?? []).filter((card, at, all) => all.findIndex((one) => one.id === card.id) === at);
  return (
    <nav className="mf-dm-inbox" aria-label="Conversations">
      <span className="mf-community-label mf-dm-label">Conversations</span>
      {inbox.isError && !inbox.isFetchNextPageError ? <LoadError what="Your conversations" error={inbox.error} onRetry={() => void inbox.refetch()} inline /> : null}
      {inbox.data && !items.length ? <Empty /> : null}
      {/* CM32: an empty inbox draws its words alone. */}
      {items.length ? (
        <ul className="mf-dm-rows">
          {items.map((card) => (
            <Row key={card.id} card={card} open={card.id === open} artists={artists} />
          ))}
        </ul>
      ) : null}
      {inbox.isFetchNextPageError ? (
        <LoadError what="More conversations" error={inbox.error} onRetry={() => void loadMore()} inline />
      ) : inbox.hasNextPage ? (
        <Button size="small" className="mf-dm-more" disabled={loading} onClick={() => void loadMore()}>
          {loading ? "Loading…" : "More conversations"}
        </Button>
      ) : null}
      <div className="mf-dm-inbox-foot">
        <button
          type="button"
          className="mf-community-act mf-community-act--wide"
          ref={blockedRef}
          onClick={() => {
            setBlocked(true);
          }}
        >
          <Mark name="block" />
          <span className="mf-community-act-label">Blocked people</span>
        </button>
      </div>
      {blocked ? (
        <BlockedPeople
          returnTo={blockedRef}
          onClose={() => {
            setBlocked(false);
          }}
        />
      ) : null}
    </nav>
  );
}

/** DW7: whom the reader blocked, each with Unblock. */
export function BlockedPeople({ returnTo, onClose }: { returnTo: React.RefObject<HTMLButtonElement | null>; onClose: () => void }) {
  const client = useQueryClient();
  const toast = useToast();
  const blocks = useQuery({
    queryKey: keys.blocks,
    queryFn: async (): Promise<Blocked[]> => {
      const { data } = await api.GET(BLOCKS);
      return data?.items ?? [];
    },
  });
  const [busy, setBusy] = useState<string | null>(null);
  const unblock = async (person: Blocked) => {
    setBusy(person.id);
    try {
      await api.DELETE(BLOCK, { params: { path: { account: person.id } } });
      await client.invalidateQueries({ queryKey: ["community", "dms"] });
    } catch {
      toast({ tone: "danger", text: `${person.name} wasn't unblocked. Try again in a moment.` });
    } finally {
      setBusy(null);
    }
  };
  return (
    <Dialog title="Blocked people" returnTo={returnTo} onClose={onClose}>
      {blocks.isError ? <LoadError what="Who you blocked" error={blocks.error} onRetry={() => void blocks.refetch()} inline /> : null}
      {blocks.data && !blocks.data.length ? <p className="mf-community-dialog-words">You haven&apos;t blocked anyone.</p> : null}
      {blocks.data?.length ? (
        <>
          <ul className="mf-dm-blocked">
            {blocks.data.map((person) => (
              <li key={person.id}>
                {/* CM29: their mark before their name. */}
                <span className="mf-community-mark" aria-hidden="true">
                  <Mark name="person" size={20} />
                </span>
                <span className="mf-dm-blocked-name">{person.name}</span>
                <Button size="small" className="mf-dm-unblock" disabled={busy === person.id} onClick={() => void unblock(person)}>
                  Unblock
                </Button>
              </li>
            ))}
          </ul>
          <p className="mf-community-dialog-words mf-dm-blocked-note">Neither of you can message the other while they&apos;re blocked.</p>
        </>
      ) : null}
      <div className="mf-community-dialog-end">
        <Button className="mf-community-dialog-stop" onClick={onClose}>
          Close
        </Button>
      </div>
    </Dialog>
  );
}
